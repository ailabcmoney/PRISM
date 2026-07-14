"""Idempotent retry and cooperative Job/Batch cancellation contracts."""

from dataclasses import replace
import unittest

from backend.application.create_batch import CreateBatchCommand, CreateGenerationBatch
from backend.application.job_control import CancelGenerationBatch, CancelJob, RetryJob
from backend.application.register_source import RegisterSourceCommand, RegisterSourceMedia
from backend.domain.jobs import InvalidJobTransition, Job, JobState, JobType
from tests.foundation_fakes import FakeClock, FakeIdFactory, InMemoryUnitOfWorkFactory


class JobControlTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.uows = InMemoryUnitOfWorkFactory()
        self.ids = FakeIdFactory()
        self.clock = FakeClock()

    def seed_job(self, state: JobState) -> Job:
        job = Job(
            job_id="job-control",
            batch_id="batch-control",
            job_type=JobType.VARIANT,
            state=state,
            stage="director.variant",
            profile_id="hot.tiktok",
            created_at=self.clock.now(),
            updated_at=self.clock.now(),
            attempt_number=1,
            output_artifact_ids=("partial-output",),
            terminal_error={"code": "provider_timeout", "retryable": True},
        )
        self.uows.snapshot.jobs[job.job_id] = job
        return job

    async def test_retry_requeues_terminal_job_and_enqueues_one_task(self) -> None:
        job = self.seed_job(JobState.FAILED)
        use_case = RetryJob(self.uows, self.ids, self.clock)

        first = await use_case.execute(job.job_id, idempotency_key="retry-1")
        second = await use_case.execute(job.job_id, idempotency_key="retry-1")

        self.assertEqual(JobState.QUEUED, first.state)
        self.assertEqual(first, second)
        self.assertIsNone(first.terminal_error)
        self.assertEqual((), first.output_artifact_ids)
        self.assertEqual(1, len(self.uows.snapshot.tasks))
        self.assertEqual("job.retry_queued", self.uows.snapshot.events[-1].event_type)

    async def test_retry_succeeded_job_is_rejected_without_side_effect(self) -> None:
        job = self.seed_job(JobState.SUCCEEDED)
        with self.assertRaises(InvalidJobTransition):
            await RetryJob(self.uows, self.ids, self.clock).execute(
                job.job_id, idempotency_key="retry-succeeded"
            )
        self.assertEqual({}, self.uows.snapshot.tasks)
        self.assertEqual([], self.uows.snapshot.events)

    async def test_cancel_queued_job_moves_to_canceled_idempotently(self) -> None:
        job = self.seed_job(JobState.QUEUED)
        use_case = CancelJob(self.uows, self.clock)

        first = await use_case.execute(job.job_id, idempotency_key="cancel-queued")
        second = await use_case.execute(job.job_id, idempotency_key="cancel-queued")

        self.assertEqual(JobState.CANCELED, first.state)
        self.assertEqual(first, second)
        self.assertEqual("job.canceled", self.uows.snapshot.events[-1].event_type)
        self.assertEqual(1, len(self.uows.snapshot.events))

    async def test_cancel_running_job_stays_requested_for_worker_ack(self) -> None:
        job = self.seed_job(JobState.RUNNING)
        result = await CancelJob(self.uows, self.clock).execute(
            job.job_id, idempotency_key="cancel-running"
        )
        self.assertEqual(JobState.CANCEL_REQUESTED, result.state)
        self.assertEqual("job.cancel_requested", self.uows.snapshot.events[-1].event_type)

    async def test_cancel_batch_cancels_queued_and_requests_running_job(self) -> None:
        register = RegisterSourceMedia(self.uows, self.ids, self.clock)
        source = await register.execute(
            RegisterSourceCommand("file:///tmp/source.mp4"),
            idempotency_key="batch-cancel-source",
        )
        batch = await CreateGenerationBatch(
            self.uows, self.ids, self.clock
        ).execute(
            CreateBatchCommand(source.source_media_id),
            idempotency_key="batch-cancel-create",
        )
        analysis = next(
            job
            for job in self.uows.snapshot.jobs.values()
            if job.job_type is JobType.ANALYSIS
        )
        self.uows.snapshot.jobs[analysis.job_id] = analysis.transition_to(
            JobState.RUNNING, self.clock.now()
        )
        before_event_count = len(self.uows.snapshot.events)

        use_case = CancelGenerationBatch(self.uows, self.clock)
        jobs = await use_case.execute(
            batch.batch_id, idempotency_key="cancel-batch"
        )
        replay = await use_case.execute(
            batch.batch_id, idempotency_key="cancel-batch"
        )

        self.assertEqual(9, sum(job.state is JobState.CANCELED for job in jobs))
        self.assertEqual(
            1, sum(job.state is JobState.CANCEL_REQUESTED for job in jobs)
        )
        self.assertEqual(jobs, replay)
        self.assertEqual(
            "batch.cancel_requested", self.uows.snapshot.events[-1].event_type
        )
        self.assertEqual(before_event_count + 11, len(self.uows.snapshot.events))


if __name__ == "__main__":
    unittest.main()
