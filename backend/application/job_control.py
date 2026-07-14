"""Idempotent retry and cooperative Job/Batch cancellation use cases."""

from dataclasses import replace

from backend.application.idempotency import (
    canonical_request_hash,
    require_idempotency_key,
)
from backend.application.ports import Clock, IdFactory, UnitOfWorkFactory
from backend.domain.jobs import (
    Job,
    JobEvent,
    JobProgress,
    JobState,
    TaskMessage,
)


class RetryJob:
    def __init__(
        self, uows: UnitOfWorkFactory, ids: IdFactory, clock: Clock
    ) -> None:
        self._uows = uows
        self._ids = ids
        self._clock = clock

    async def execute(self, job_id: str, *, idempotency_key: str) -> Job:
        key = require_idempotency_key(idempotency_key)
        request_hash = canonical_request_hash({"jobId": job_id})
        now = self._clock.now()
        async with self._uows() as uow:
            previous = await uow.get_idempotent_result(
                "retry-job", key, request_hash
            )
            if previous is not None:
                existing = await uow.get_job(str(previous["jobId"]))
                if existing is None:
                    raise RuntimeError("retry result references a missing job")
                return existing
            job = await uow.get_job(job_id)
            if job is None:
                raise LookupError("job not found")
            queued = replace(
                job.transition_to(JobState.QUEUED, now),
                progress=JobProgress(),
                output_artifact_ids=(),
                warnings=(),
                terminal_error=None,
            )
            message_id = (
                f"execute:{job.job_id}:attempt:{job.attempt_number + 1}"
            )
            await uow.save_job(queued)
            await uow.append_event(
                JobEvent(
                    event_id=None,
                    event_type="job.retry_queued",
                    batch_id=job.batch_id,
                    job_id=job.job_id,
                    occurred_at=now,
                    payload={"attemptNumber": job.attempt_number + 1},
                )
            )
            if not await uow.task_exists(message_id):
                await uow.enqueue_task(
                    TaskMessage(
                        message_id=message_id,
                        message_type="job.execute",
                        batch_id=job.batch_id,
                        job_id=job.job_id,
                        payload={"attemptNumber": job.attempt_number + 1},
                        available_at=now,
                    )
                )
            await uow.save_idempotent_result(
                "retry-job", key, request_hash, {"jobId": job.job_id}
            )
            await uow.commit()
            return queued


class CancelJob:
    def __init__(self, uows: UnitOfWorkFactory, clock: Clock) -> None:
        self._uows = uows
        self._clock = clock

    async def execute(self, job_id: str, *, idempotency_key: str) -> Job:
        key = require_idempotency_key(idempotency_key)
        request_hash = canonical_request_hash({"jobId": job_id})
        now = self._clock.now()
        async with self._uows() as uow:
            previous = await uow.get_idempotent_result(
                "cancel-job", key, request_hash
            )
            if previous is not None:
                existing = await uow.get_job(str(previous["jobId"]))
                if existing is None:
                    raise RuntimeError("cancel result references a missing job")
                return existing
            job = await uow.get_job(job_id)
            if job is None:
                raise LookupError("job not found")
            if job.state in (JobState.CANCEL_REQUESTED, JobState.CANCELED):
                result = job
                event_type = None
            else:
                requested = job.transition_to(JobState.CANCEL_REQUESTED, now)
                result = (
                    requested.transition_to(JobState.CANCELED, now)
                    if job.state is JobState.QUEUED
                    else requested
                )
                event_type = (
                    "job.canceled"
                    if result.state is JobState.CANCELED
                    else "job.cancel_requested"
                )
                await uow.save_job(result)
                await uow.append_event(
                    JobEvent(
                        event_id=None,
                        event_type=event_type,
                        batch_id=job.batch_id,
                        job_id=job.job_id,
                        occurred_at=now,
                        payload={"state": result.state.value},
                    )
                )
            await uow.save_idempotent_result(
                "cancel-job", key, request_hash, {"jobId": job.job_id}
            )
            await uow.commit()
            return result


class CancelGenerationBatch:
    def __init__(self, uows: UnitOfWorkFactory, clock: Clock) -> None:
        self._uows = uows
        self._clock = clock

    async def execute(
        self, batch_id: str, *, idempotency_key: str
    ) -> tuple[Job, ...]:
        key = require_idempotency_key(idempotency_key)
        request_hash = canonical_request_hash({"batchId": batch_id})
        now = self._clock.now()
        async with self._uows() as uow:
            previous = await uow.get_idempotent_result(
                "cancel-batch", key, request_hash
            )
            if previous is not None:
                return tuple(await uow.list_jobs_for_batch(str(previous["batchId"])))
            if await uow.get_batch(batch_id) is None:
                raise LookupError("generation batch not found")
            jobs = tuple(await uow.list_jobs_for_batch(batch_id))
            results: list[Job] = []
            changed = 0
            for job in jobs:
                if job.state is JobState.QUEUED:
                    result = job.transition_to(
                        JobState.CANCEL_REQUESTED, now
                    ).transition_to(JobState.CANCELED, now)
                    event_type = "job.canceled"
                elif job.state is JobState.RUNNING:
                    result = job.transition_to(JobState.CANCEL_REQUESTED, now)
                    event_type = "job.cancel_requested"
                else:
                    results.append(job)
                    continue
                await uow.save_job(result)
                await uow.append_event(
                    JobEvent(
                        event_id=None,
                        event_type=event_type,
                        batch_id=batch_id,
                        job_id=job.job_id,
                        occurred_at=now,
                        payload={"state": result.state.value},
                    )
                )
                changed += 1
                results.append(result)
            if changed:
                await uow.append_event(
                    JobEvent(
                        event_id=None,
                        event_type="batch.cancel_requested",
                        batch_id=batch_id,
                        occurred_at=now,
                        payload={"changedJobCount": changed},
                    )
                )
            await uow.save_idempotent_result(
                "cancel-batch", key, request_hash, {"batchId": batch_id}
            )
            await uow.commit()
            return tuple(results)
