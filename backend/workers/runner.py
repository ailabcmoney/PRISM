"""One-shot and continuous leased worker orchestration."""

import asyncio
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Mapping, Protocol

from backend.adapters.postgres.task_dispatcher import ClaimedTask
from backend.application.ports import Clock, IdFactory, UnitOfWorkFactory
from backend.domain.jobs import (
    Job,
    JobAttempt,
    JobEvent,
    JobProgress,
    JobState,
    JobType,
)
from backend.workers.handlers import Handler, WorkerContext


_TERMINAL_STATES = {
    JobState.SUCCEEDED,
    JobState.SUCCEEDED_WITH_WARNINGS,
    JobState.FAILED,
    JobState.BLOCKED,
    JobState.CANCELED,
}


class TaskDispatcher(Protocol):
    async def claim_next(
        self, worker_id: str, now: datetime, *, lease_ms: int
    ) -> ClaimedTask | None: ...

    async def ack(
        self, message_id: str, lease_token: str, at: datetime
    ) -> bool: ...

    async def release(
        self, message_id: str, lease_token: str, available_at: datetime
    ) -> bool: ...


class WorkerRunner:
    """Claim one task, create an attempt, and dispatch its typed handler."""

    def __init__(
        self,
        *,
        dispatcher: TaskDispatcher,
        uows: UnitOfWorkFactory,
        context: WorkerContext,
        handlers: Mapping[JobType, Handler],
        ids: IdFactory,
        clock: Clock,
        worker_id: str,
        lease_ms: int,
    ) -> None:
        self._dispatcher = dispatcher
        self._uows = uows
        self._context = context
        self._handlers = dict(handlers)
        self._ids = ids
        self._clock = clock
        self._worker_id = worker_id
        self._lease_ms = lease_ms

    async def run_once(self) -> bool:
        claim = await self._dispatcher.claim_next(
            self._worker_id,
            self._clock.now(),
            lease_ms=self._lease_ms,
        )
        if claim is None:
            return False
        await self.handle_claim(claim)
        return True

    async def handle_claim(self, claim: ClaimedTask) -> None:
        started = await self._start_attempt(claim)
        if started is None:
            await self._dispatcher.ack(
                claim.message_id, claim.lease_token, self._clock.now()
            )
            return
        job, attempt = started
        try:
            handler = self._handlers[job.job_type]
            await handler(self._context, job, attempt)
        except Exception as error:
            retry = await self._record_failure(job, attempt, error)
            if retry:
                backoff_ms = min(1_000 * (2 ** (attempt.attempt_number - 1)), 30_000)
                await self._dispatcher.release(
                    claim.message_id,
                    claim.lease_token,
                    self._clock.now() + timedelta(milliseconds=backoff_ms),
                )
            else:
                await self._dispatcher.ack(
                    claim.message_id, claim.lease_token, self._clock.now()
                )
            return
        await self._dispatcher.ack(
            claim.message_id, claim.lease_token, self._clock.now()
        )

    async def _start_attempt(
        self, claim: ClaimedTask
    ) -> tuple[Job, JobAttempt] | None:
        now = self._clock.now()
        async with self._uows() as uow:
            job = await uow.get_job(claim.job_id)
            if job is None or job.state in _TERMINAL_STATES:
                return None
            if job.state is JobState.CANCEL_REQUESTED:
                canceled = job.transition_to(JobState.CANCELED, now)
                await uow.save_job(canceled)
                await uow.append_event(
                    JobEvent(
                        event_id=None,
                        event_type="job.canceled",
                        batch_id=job.batch_id,
                        job_id=job.job_id,
                        occurred_at=now,
                        payload={"state": JobState.CANCELED.value},
                    )
                )
                await uow.commit()
                return None
            if job.state is JobState.RUNNING:
                job = job.transition_to(JobState.FAILED, now).transition_to(
                    JobState.QUEUED, now
                )
            next_attempt = job.attempt_number + 1
            running = replace(
                job.transition_to(JobState.RUNNING, now),
                attempt_number=next_attempt,
                progress=JobProgress(),
            )
            attempt = JobAttempt(
                attempt_id=f"attempt:{job.job_id}:{next_attempt}",
                job_id=job.job_id,
                attempt_number=next_attempt,
                worker_id=claim.lease_owner,
                trace_id=self._ids.new("trace"),
                started_at=now,
            )
            await uow.save_job(running)
            await uow.add_job_attempt(attempt)
            await uow.append_event(
                JobEvent(
                    event_id=None,
                    event_type="job.started",
                    batch_id=job.batch_id,
                    job_id=job.job_id,
                    occurred_at=now,
                    payload={
                        "state": JobState.RUNNING.value,
                        "attemptNumber": next_attempt,
                    },
                )
            )
            await uow.commit()
            return running, attempt

    async def _record_failure(
        self, job: Job, attempt: JobAttempt, error: Exception
    ) -> bool:
        now = self._clock.now()
        typed_error = {
            "code": "worker_exception",
            "category": type(error).__name__,
            "message": str(error),
            "retryable": attempt.attempt_number < job.max_attempts,
        }
        async with self._uows() as uow:
            current = await uow.get_job(job.job_id)
            if (
                current is None
                or current.state is not JobState.RUNNING
                or current.attempt_number != attempt.attempt_number
            ):
                return False
            await uow.finish_job_attempt(
                replace(
                    attempt,
                    finished_at=now,
                    outcome="failed",
                    error=typed_error,
                )
            )
            failed = replace(
                current.transition_to(JobState.FAILED, now),
                terminal_error=typed_error,
            )
            retry = attempt.attempt_number < current.max_attempts
            result = failed.transition_to(JobState.QUEUED, now) if retry else failed
            await uow.save_job(result)
            await uow.append_event(
                JobEvent(
                    event_id=None,
                    event_type="job.retry_scheduled" if retry else "job.failed",
                    batch_id=job.batch_id,
                    job_id=job.job_id,
                    occurred_at=now,
                    payload={
                        "state": result.state.value,
                        "attemptNumber": attempt.attempt_number,
                        "error": typed_error,
                    },
                )
            )
            await uow.commit()
            return retry

    async def run_forever(self, *, idle_wait_ms: int = 500) -> None:
        while True:
            handled = await self.run_once()
            if not handled:
                await asyncio.sleep(idle_wait_ms / 1_000)
