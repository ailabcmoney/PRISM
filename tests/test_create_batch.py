"""Application contracts for source registration and the 1+N Job graph."""

import unittest

from backend.application.create_batch import CreateBatchCommand, CreateGenerationBatch
from backend.application.register_source import RegisterSourceCommand, RegisterSourceMedia
from backend.domain.jobs import JobType
from tests.foundation_fakes import FakeClock, FakeIdFactory, InMemoryUnitOfWorkFactory


class CreateGenerationBatchTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.uows = InMemoryUnitOfWorkFactory()
        self.ids = FakeIdFactory()
        self.clock = FakeClock()
        self.register_source = RegisterSourceMedia(self.uows, self.ids, self.clock)
        self.create_batch = CreateGenerationBatch(self.uows, self.ids, self.clock)
        self.source = await self.register_source.execute(
            RegisterSourceCommand(
                original_locator="file:///tmp/source.mp4",
                content_sha256="a" * 64,
                size_bytes=1024,
            ),
            idempotency_key="source-request-1",
        )

    async def test_default_request_creates_one_analysis_and_nine_dependent_variants(
        self,
    ) -> None:
        result = await self.create_batch.execute(
            CreateBatchCommand(source_media_id=self.source.source_media_id),
            idempotency_key="batch-request-1",
        )

        snapshot = self.uows.snapshot
        self.assertEqual(9, len(result.profile_ids))
        self.assertEqual(9, len(result.variant_job_ids))
        self.assertEqual(10, len(snapshot.jobs))
        analysis = next(
            job for job in snapshot.jobs.values() if job.job_type is JobType.ANALYSIS
        )
        variants = [
            job for job in snapshot.jobs.values() if job.job_type is JobType.VARIANT
        ]
        self.assertTrue(all(job.depends_on == (analysis.job_id,) for job in variants))
        self.assertEqual(1, len(snapshot.runs))
        self.assertEqual(analysis.job_id, next(iter(snapshot.runs.values())).job_id)
        self.assertEqual(1, len(snapshot.tasks))
        self.assertEqual(analysis.job_id, next(iter(snapshot.tasks.values())).job_id)
        self.assertEqual(["batch.started"], [event.event_type for event in snapshot.events])

    async def test_explicit_subset_and_duration_override_create_only_selected_jobs(
        self,
    ) -> None:
        result = await self.create_batch.execute(
            CreateBatchCommand(
                source_media_id=self.source.source_media_id,
                profile_ids=("warm.facebook_reels", "hot.tiktok"),
                default_target_duration_ms=120_000,
                per_profile_target_duration_ms=(("hot.tiktok", 45_000),),
                analysis_config={"languagePolicy": "auto"},
                editorial_config={"selector": "evidence-first"},
            ),
            idempotency_key="batch-subset",
        )

        self.assertEqual(
            ("warm.facebook_reels", "hot.tiktok"), result.profile_ids
        )
        self.assertEqual(45_000, result.target_duration_ms_for("hot.tiktok"))
        self.assertEqual(3, len(self.uows.snapshot.jobs))

    async def test_same_idempotency_key_returns_original_batch(self) -> None:
        command = CreateBatchCommand(source_media_id=self.source.source_media_id)
        first = await self.create_batch.execute(command, idempotency_key="same-key")
        second = await self.create_batch.execute(command, idempotency_key="same-key")

        self.assertEqual(first.batch_id, second.batch_id)
        self.assertEqual(1, len(self.uows.snapshot.batches))
        self.assertEqual(10, len(self.uows.snapshot.jobs))

    async def test_reused_key_with_different_request_is_rejected_atomically(self) -> None:
        await self.create_batch.execute(
            CreateBatchCommand(source_media_id=self.source.source_media_id),
            idempotency_key="collision",
        )
        with self.assertRaisesRegex(ValueError, "idempotency_conflict"):
            await self.create_batch.execute(
                CreateBatchCommand(
                    source_media_id=self.source.source_media_id,
                    profile_ids=("hot.tiktok",),
                ),
                idempotency_key="collision",
            )

        self.assertEqual(1, len(self.uows.snapshot.batches))

    async def test_missing_source_is_rejected_without_partial_graph(self) -> None:
        with self.assertRaisesRegex(LookupError, "source media"):
            await self.create_batch.execute(
                CreateBatchCommand(source_media_id="missing"),
                idempotency_key="missing-source",
            )

        self.assertEqual({}, self.uows.snapshot.batches)
        self.assertEqual({}, self.uows.snapshot.jobs)

    async def test_analysis_compatibility_depends_on_source_and_analysis_config_only(
        self,
    ) -> None:
        first = await self.create_batch.execute(
            CreateBatchCommand(
                source_media_id=self.source.source_media_id,
                profile_ids=("hot.tiktok",),
                analysis_config={"modelVersion": "fixture-1"},
                editorial_config={"selector": "hot"},
            ),
            idempotency_key="compatibility-1",
        )
        second = await self.create_batch.execute(
            CreateBatchCommand(
                source_media_id=self.source.source_media_id,
                profile_ids=("warm.tiktok",),
                analysis_config={"modelVersion": "fixture-1"},
                editorial_config={"selector": "warm"},
            ),
            idempotency_key="compatibility-2",
        )

        first_run = self.uows.snapshot.runs[first.analysis_run_id]
        second_run = self.uows.snapshot.runs[second.analysis_run_id]
        self.assertEqual(first_run.compatibility_key, second_run.compatibility_key)


class RegisterSourceTests(unittest.IsolatedAsyncioTestCase):
    async def test_same_key_returns_same_source_without_duplicate(self) -> None:
        uows = InMemoryUnitOfWorkFactory()
        use_case = RegisterSourceMedia(uows, FakeIdFactory(), FakeClock())
        command = RegisterSourceCommand("file:///tmp/source.mp4")

        first = await use_case.execute(command, idempotency_key="same-source")
        second = await use_case.execute(command, idempotency_key="same-source")

        self.assertEqual(first.source_media_id, second.source_media_id)
        self.assertEqual(1, len(uows.snapshot.sources))
        self.assertEqual("prism.source-media/1", first.schema_version)


if __name__ == "__main__":
    unittest.main()
