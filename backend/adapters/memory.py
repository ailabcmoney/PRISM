"""Process-local adapters used by contract tooling and lightweight demos."""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Mapping

from backend.adapters.postgres.task_dispatcher import ClaimedTask
from backend.application.ports import IdFactory
from backend.domain.artifacts import Artifact
from backend.domain.batches import AnalysisRun, GenerationBatch, SourceMedia
from backend.domain.jobs import Job, JobAttempt, JobEvent, TaskMessage


_TERMINAL_STATES = {
    "succeeded",
    "succeeded_with_warnings",
    "failed",
    "blocked",
    "canceled",
}


@dataclass
class MemoryState:
    sources: dict[str, SourceMedia] = field(default_factory=dict)
    batches: dict[str, GenerationBatch] = field(default_factory=dict)
    runs: dict[str, AnalysisRun] = field(default_factory=dict)
    jobs: dict[str, Job] = field(default_factory=dict)
    attempts: dict[str, JobAttempt] = field(default_factory=dict)
    events: list[JobEvent] = field(default_factory=list)
    tasks: dict[str, TaskMessage] = field(default_factory=dict)
    artifacts: dict[str, Artifact] = field(default_factory=dict)
    idempotency: dict[tuple[str, str], tuple[str, Mapping[str, Any]]] = field(
        default_factory=dict
    )


class MemoryUnitOfWork:
    """Copy-on-write transaction over one process-local state snapshot."""

    def __init__(self, factory: "MemoryUnitOfWorkFactory") -> None:
        self._factory = factory
        self._state = deepcopy(factory.snapshot)

    async def __aenter__(self) -> "MemoryUnitOfWork":
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        return None

    async def get_source(self, source_media_id: str) -> SourceMedia | None:
        return self._state.sources.get(source_media_id)

    async def add_source(self, source: SourceMedia) -> None:
        self._state.sources[source.source_media_id] = source

    async def get_batch(self, batch_id: str) -> GenerationBatch | None:
        return self._state.batches.get(batch_id)

    async def add_batch(self, batch: GenerationBatch) -> None:
        self._state.batches[batch.batch_id] = batch

    async def add_analysis_run(self, run: AnalysisRun) -> None:
        self._state.runs[run.analysis_run_id] = run

    async def get_job(self, job_id: str) -> Job | None:
        return self._state.jobs.get(job_id)

    async def add_job(self, job: Job) -> None:
        self._state.jobs[job.job_id] = job

    async def save_job(self, job: Job) -> None:
        if job.job_id not in self._state.jobs:
            raise LookupError("job not found")
        self._state.jobs[job.job_id] = job

    async def add_job_attempt(self, attempt: JobAttempt) -> None:
        self._state.attempts[attempt.attempt_id] = attempt

    async def finish_job_attempt(self, attempt: JobAttempt) -> None:
        if attempt.attempt_id not in self._state.attempts:
            raise LookupError("job attempt not found")
        self._state.attempts[attempt.attempt_id] = attempt

    async def append_event(self, event: JobEvent) -> JobEvent:
        next_id = max(
            (int(item.event_id or 0) for item in self._state.events),
            default=0,
        ) + 1
        stored = replace(event, event_id=next_id)
        self._state.events.append(stored)
        return stored

    async def enqueue_task(self, task: TaskMessage) -> None:
        self._state.tasks.setdefault(task.message_id, task)

    async def task_exists(self, message_id: str) -> bool:
        return message_id in self._state.tasks

    async def add_artifact(self, artifact: Artifact) -> None:
        self._state.artifacts[artifact.artifact_id] = artifact

    async def get_artifact(self, artifact_id: str) -> Artifact | None:
        return self._state.artifacts.get(artifact_id)

    async def list_jobs_for_batch(self, batch_id: str) -> tuple[Job, ...]:
        return tuple(
            job for job in self._state.jobs.values() if job.batch_id == batch_id
        )

    async def list_events_after(
        self, batch_id: str, after: int, limit: int
    ) -> tuple[JobEvent, ...]:
        return tuple(
            event
            for event in self._state.events
            if event.batch_id == batch_id and int(event.event_id or 0) > after
        )[:limit]

    async def latest_event_id(self, batch_id: str) -> int:
        return max(
            (
                int(event.event_id or 0)
                for event in self._state.events
                if event.batch_id == batch_id
            ),
            default=0,
        )

    async def earliest_event_id(self, batch_id: str) -> int | None:
        values = tuple(
            int(event.event_id or 0)
            for event in self._state.events
            if event.batch_id == batch_id
        )
        return min(values) if values else None

    async def list_pending_tasks(self, batch_id: str) -> tuple[TaskMessage, ...]:
        return tuple(
            task
            for task in self._state.tasks.values()
            if task.batch_id == batch_id
        )

    async def is_batch_terminal(self, batch_id: str) -> bool:
        jobs = await self.list_jobs_for_batch(batch_id)
        return bool(jobs) and all(
            job.state.value in _TERMINAL_STATES for job in jobs
        )

    async def get_idempotent_result(
        self, scope: str, key: str, request_hash: str
    ) -> Mapping[str, Any] | None:
        item = self._state.idempotency.get((scope, key))
        if item is None:
            return None
        if item[0] != request_hash:
            raise ValueError("idempotency_conflict")
        return item[1]

    async def save_idempotent_result(
        self,
        scope: str,
        key: str,
        request_hash: str,
        result: Mapping[str, Any],
    ) -> None:
        self._state.idempotency[(scope, key)] = (
            request_hash,
            dict(result),
        )

    async def commit(self) -> None:
        self._factory.snapshot = deepcopy(self._state)


class MemoryUnitOfWorkFactory:
    def __init__(self) -> None:
        self.snapshot = MemoryState()

    def __call__(self) -> MemoryUnitOfWork:
        return MemoryUnitOfWork(self)


@dataclass(frozen=True, slots=True)
class _Lease:
    token: str
    owner: str
    until: datetime


class MemoryTaskDispatcher:
    """Small leased dispatcher matching the PostgreSQL dispatcher's semantics."""

    def __init__(
        self, uows: MemoryUnitOfWorkFactory, ids: IdFactory
    ) -> None:
        self._uows = uows
        self._ids = ids
        self._leases: dict[str, _Lease] = {}
        self._delivered: set[str] = set()
        self._delivery_attempts: dict[str, int] = {}

    async def claim_next(
        self, worker_id: str, now: datetime, *, lease_ms: int
    ) -> ClaimedTask | None:
        available = sorted(
            (
                task
                for task in self._uows.snapshot.tasks.values()
                if task.message_id not in self._delivered
                and task.available_at <= now
                and (
                    task.message_id not in self._leases
                    or self._leases[task.message_id].until < now
                )
            ),
            key=lambda item: (item.available_at, item.message_id),
        )
        if not available:
            return None
        task = available[0]
        token = self._ids.new("lease")
        until = now + timedelta(milliseconds=lease_ms)
        self._leases[task.message_id] = _Lease(token, worker_id, until)
        attempts = self._delivery_attempts.get(task.message_id, 0) + 1
        self._delivery_attempts[task.message_id] = attempts
        return ClaimedTask(
            message_id=task.message_id,
            message_type=task.message_type,
            batch_id=task.batch_id,
            job_id=task.job_id,
            payload=dict(task.payload),
            available_at=task.available_at,
            lease_owner=worker_id,
            lease_token=token,
            lease_until=until,
            delivery_attempts=attempts,
        )

    async def ack(
        self, message_id: str, lease_token: str, at: datetime
    ) -> bool:
        lease = self._leases.get(message_id)
        if lease is None or lease.token != lease_token:
            return False
        del self._leases[message_id]
        self._delivered.add(message_id)
        return True

    async def release(
        self, message_id: str, lease_token: str, available_at: datetime
    ) -> bool:
        lease = self._leases.get(message_id)
        if lease is None or lease.token != lease_token:
            return False
        del self._leases[message_id]
        task = self._uows.snapshot.tasks[message_id]
        self._uows.snapshot.tasks[message_id] = replace(
            task, available_at=available_at
        )
        return True

    async def extend(
        self,
        message_id: str,
        lease_token: str,
        now: datetime,
        *,
        lease_ms: int,
    ) -> datetime | None:
        lease = self._leases.get(message_id)
        if lease is None or lease.token != lease_token:
            return None
        until = now + timedelta(milliseconds=lease_ms)
        self._leases[message_id] = _Lease(lease.token, lease.owner, until)
        return until
