"""Leased worker integration tests for one shared analysis and nine variants."""

import unittest

from backend.domain.jobs import JobState, JobType
from backend.workers.handlers import handle_fake_analysis, handle_fake_variant
from backend.workers.runner import WorkerRunner
from tests.integration.foundation_harness import PostgresFoundationHarness


class FakeWorkerPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.harness = await PostgresFoundationHarness.create(clean_database=True)
        self.addAsyncCleanup(self.harness.close)

    async def test_one_analysis_fans_out_to_nine_variant_jobs(self) -> None:
        batch = await self.harness.create_default_batch()
        processed = 0
        while await self.harness.runner.run_once():
            processed += 1
            self.assertLessEqual(processed, 10)

        async with self.harness.uows() as uow:
            jobs = await uow.list_jobs_for_batch(batch.batch_id)
            events = await uow.list_events_after(batch.batch_id, 0, 100)

        self.assertEqual(10, processed)
        self.assertEqual(1, sum(job.job_type is JobType.ANALYSIS for job in jobs))
        self.assertEqual(9, sum(job.job_type is JobType.VARIANT for job in jobs))
        self.assertTrue(all(job.state is JobState.SUCCEEDED for job in jobs))
        self.assertEqual(10, sum(len(job.output_artifact_ids) for job in jobs))
        self.assertEqual(10, sum(event.event_type == "job.started" for event in events))
        self.assertEqual(
            1, sum(event.event_type == "analysis.completed" for event in events)
        )
        self.assertEqual(
            9, sum(event.event_type == "variant.completed" for event in events)
        )
        self.assertEqual(21, len(events))

    async def test_expired_lease_is_reclaimed_and_stale_claim_cannot_ack(self) -> None:
        batch = await self.harness.create_default_batch()
        first = await self.harness.dispatcher.claim_next(
            "worker-a", self.harness.clock.now(), lease_ms=1_000
        )
        self.assertIsNotNone(first)
        before_expiry = await self.harness.dispatcher.claim_next(
            "worker-b", self.harness.clock.at(milliseconds=999), lease_ms=1_000
        )
        self.assertIsNone(before_expiry)
        reclaimed = await self.harness.dispatcher.claim_next(
            "worker-b", self.harness.clock.at(milliseconds=1_001), lease_ms=1_000
        )
        self.assertIsNotNone(reclaimed)
        self.assertEqual(first.message_id, reclaimed.message_id)
        self.assertNotEqual(first.lease_token, reclaimed.lease_token)
        self.assertFalse(
            await self.harness.dispatcher.ack(
                first.message_id,
                first.lease_token,
                self.harness.clock.at(milliseconds=1_002),
            )
        )

        await self.harness.runner.handle_claim(reclaimed)
        await self.harness.runner.handle_claim(first)
        async with self.harness.uows() as uow:
            events = await uow.list_events_after(batch.batch_id, 0, 100)
        self.assertEqual(
            1, sum(event.event_type == "analysis.completed" for event in events)
        )

    async def test_retryable_failure_releases_with_backoff_and_uses_new_attempt(
        self,
    ) -> None:
        calls = 0

        async def flaky_analysis(context, job, attempt) -> None:
            nonlocal calls
            calls += 1
            if calls == 1:
                raise RuntimeError("fixture transient failure")
            await handle_fake_analysis(context, job, attempt)

        runner = WorkerRunner(
            dispatcher=self.harness.dispatcher,
            uows=self.harness.uows,
            context=self.harness.context,
            handlers={
                JobType.ANALYSIS: flaky_analysis,
                JobType.VARIANT: handle_fake_variant,
            },
            ids=self.harness.ids,
            clock=self.harness.clock,
            worker_id="worker-retry",
            lease_ms=30_000,
        )
        batch = await self.harness.create_default_batch()

        self.assertTrue(await runner.run_once())
        self.assertFalse(await runner.run_once())
        self.harness.clock.advance(milliseconds=1_000)
        processed_after_retry = 0
        while await runner.run_once():
            processed_after_retry += 1
            self.assertLessEqual(processed_after_retry, 10)

        async with self.harness.uows() as uow:
            jobs = await uow.list_jobs_for_batch(batch.batch_id)
            events = await uow.list_events_after(batch.batch_id, 0, 100)
        analysis = next(job for job in jobs if job.job_type is JobType.ANALYSIS)
        self.assertEqual(2, calls)
        self.assertEqual(2, analysis.attempt_number)
        self.assertEqual(JobState.SUCCEEDED, analysis.state)
        self.assertEqual(10, processed_after_retry)
        self.assertEqual(
            1, sum(event.event_type == "job.retry_scheduled" for event in events)
        )


if __name__ == "__main__":
    unittest.main()
