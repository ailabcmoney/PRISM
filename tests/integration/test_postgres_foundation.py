"""PostgreSQL migration and persistence-model contract tests."""

import os
import unittest

from sqlalchemy import inspect, text

from backend.adapters.postgres.database import create_engine_and_sessions
from backend.adapters.postgres.repositories import job_from_record, job_to_record
from backend.adapters.postgres.unit_of_work import PostgresUnitOfWorkFactory
from backend.application.create_batch import CreateBatchCommand, CreateGenerationBatch
from backend.application.register_source import RegisterSourceCommand, RegisterSourceMedia
from backend.domain.batches import SourceMedia
from backend.domain.jobs import Job, JobProgress, JobState, JobType
from tests.foundation_fakes import FakeClock, FakeIdFactory


DATABASE_URL = os.environ.get(
    "PRISM_TEST_DATABASE_URL",
    "postgresql+psycopg://prism:prism@localhost:5432/prism",
)


class PostgresMigrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine, _ = create_engine_and_sessions(DATABASE_URL)
        self.addAsyncCleanup(self.engine.dispose)

    async def schema_inventory(self) -> dict[str, set[str]]:
        async with self.engine.connect() as connection:
            return await connection.run_sync(
                lambda sync_connection: {
                    table: {
                        column["name"]
                        for column in inspect(sync_connection).get_columns(table)
                    }
                    for table in inspect(sync_connection).get_table_names()
                }
            )

    async def test_foundation_tables_exist_after_migration(self) -> None:
        inventory = await self.schema_inventory()
        self.assertTrue(
            {
                "source_media",
                "generation_batches",
                "analysis_runs",
                "jobs",
                "job_attempts",
                "job_events",
                "artifacts",
                "outbox_messages",
                "idempotency_keys",
            }.issubset(inventory)
        )

    async def test_schema_keeps_progress_attempt_lineage_and_reconnect_cursor(
        self,
    ) -> None:
        inventory = await self.schema_inventory()
        self.assertTrue(
            {
                "probe_status",
                "duration_ms",
                "video_tracks",
                "audio_tracks",
                "lifecycle_state",
            }.issubset(inventory["source_media"])
        )
        self.assertTrue(
            {
                "progress",
                "input_artifact_ids",
                "output_artifact_ids",
                "cancel_requested_at",
                "canceled_at",
            }.issubset(inventory["jobs"])
        )
        self.assertTrue(
            {"trace_id", "attempt_number", "outcome"}.issubset(
                inventory["job_attempts"]
            )
        )
        self.assertTrue(
            {"producer_attempt_id", "provenance", "retention_class"}.issubset(
                inventory["artifacts"]
            )
        )
        self.assertIn("event_id", inventory["job_events"])


class PostgresUnitOfWorkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine, sessions = create_engine_and_sessions(DATABASE_URL)
        self.addAsyncCleanup(self.engine.dispose)
        async with self.engine.begin() as connection:
            await connection.execute(
                text(
                    "TRUNCATE TABLE idempotency_keys, outbox_messages, artifacts, "
                    "job_events, job_attempts, analysis_runs, jobs, "
                    "generation_batches, source_media RESTART IDENTITY CASCADE"
                )
            )
        self.uows = PostgresUnitOfWorkFactory(sessions)
        self.ids = FakeIdFactory()
        self.clock = FakeClock()
        self.register_source = RegisterSourceMedia(
            self.uows, self.ids, self.clock
        )
        self.create_batch = CreateGenerationBatch(self.uows, self.ids, self.clock)

    async def test_create_batch_commits_graph_event_and_task_atomically(self) -> None:
        source = await self.register_source.execute(
            RegisterSourceCommand(
                "file:///tmp/source.mp4", content_sha256="a" * 64
            ),
            idempotency_key="source-1",
        )
        batch = await self.create_batch.execute(
            CreateBatchCommand(source.source_media_id),
            idempotency_key="batch-1",
        )

        async with self.uows() as uow:
            stored_source = await uow.get_source(source.source_media_id)
            stored_batch = await uow.get_batch(batch.batch_id)
            jobs = await uow.list_jobs_for_batch(batch.batch_id)
            events = await uow.list_events_after(batch.batch_id, 0, 100)
            tasks = await uow.list_pending_tasks(batch.batch_id)

        self.assertEqual(source, stored_source)
        self.assertEqual(batch, stored_batch)
        self.assertEqual(10, len(jobs))
        self.assertEqual(["batch.started"], [event.event_type for event in events])
        self.assertEqual(1, len(tasks))
        self.assertEqual(events[0].event_id, await self.latest_event_id(batch.batch_id))

    async def latest_event_id(self, batch_id: str) -> int:
        async with self.uows() as uow:
            return await uow.latest_event_id(batch_id)

    async def test_idempotency_conflict_does_not_create_a_second_batch(self) -> None:
        source = await self.register_source.execute(
            RegisterSourceCommand("file:///tmp/source.mp4"),
            idempotency_key="source-2",
        )
        batch = await self.create_batch.execute(
            CreateBatchCommand(source.source_media_id),
            idempotency_key="collision",
        )

        with self.assertRaisesRegex(ValueError, "idempotency_conflict"):
            await self.create_batch.execute(
                CreateBatchCommand(
                    source.source_media_id, profile_ids=("hot.tiktok",)
                ),
                idempotency_key="collision",
            )

        async with self.uows() as uow:
            jobs = await uow.list_jobs_for_batch(batch.batch_id)
            tasks = await uow.list_pending_tasks(batch.batch_id)
        self.assertEqual(10, len(jobs))
        self.assertEqual(1, len(tasks))

    async def test_context_exit_rolls_back_uncommitted_values(self) -> None:
        source = SourceMedia(
            "source-rollback",
            "file:///tmp/rollback.mp4",
            self.clock.now(),
        )
        with self.assertRaisesRegex(RuntimeError, "force rollback"):
            async with self.uows() as uow:
                await uow.add_source(source)
                raise RuntimeError("force rollback")

        async with self.uows() as uow:
            self.assertIsNone(await uow.get_source(source.source_media_id))

    def test_job_mapper_round_trip_preserves_typed_progress_and_errors(self) -> None:
        job = Job(
            job_id="job-map",
            batch_id="batch-map",
            job_type=JobType.VARIANT,
            state=JobState.FAILED,
            stage="director.variant",
            profile_id="hot.tiktok",
            created_at=self.clock.now(),
            updated_at=self.clock.now(),
            input_artifact_ids=("input-1",),
            output_artifact_ids=("output-1",),
            progress=JobProgress(2, 5),
            attempt_number=1,
            warnings=({"code": "low_confidence"},),
            terminal_error={"code": "provider_timeout", "retryable": True},
        )

        self.assertEqual(job, job_from_record(job_to_record(job)))


if __name__ == "__main__":
    unittest.main()
