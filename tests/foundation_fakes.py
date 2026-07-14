"""Deterministic in-memory adapters shared by Foundation unit tests."""

from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Mapping

from backend.domain.artifacts import Artifact
from backend.domain.batches import AnalysisRun, GenerationBatch, SourceMedia
from backend.domain.jobs import Job, JobAttempt, JobEvent, TaskMessage


class FakeClock:
    def now(self) -> datetime:
        return datetime(2026, 7, 14, tzinfo=timezone.utc)


class AdjustableClock:
    def __init__(self) -> None:
        self._now = datetime(2026, 7, 14, tzinfo=timezone.utc)

    def now(self) -> datetime:
        return self._now

    def advance(self, *, milliseconds: int) -> datetime:
        self._now += timedelta(milliseconds=milliseconds)
        return self._now

    def at(self, *, milliseconds: int) -> datetime:
        return self._now + timedelta(milliseconds=milliseconds)


class FakeIdFactory:
    def __init__(self) -> None:
        self._value = 0

    def new(self, prefix: str) -> str:
        self._value += 1
        return f"{prefix}-{self._value}"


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


class InMemoryUnitOfWork:
    def __init__(self, factory: "InMemoryUnitOfWorkFactory") -> None:
        self.factory = factory
        self.state = deepcopy(factory.snapshot)

    async def __aenter__(self) -> "InMemoryUnitOfWork":
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        return None

    async def get_source(self, source_media_id: str) -> SourceMedia | None:
        return self.state.sources.get(source_media_id)

    async def add_source(self, source: SourceMedia) -> None:
        self.state.sources[source.source_media_id] = source

    async def get_batch(self, batch_id: str) -> GenerationBatch | None:
        return self.state.batches.get(batch_id)

    async def add_batch(self, batch: GenerationBatch) -> None:
        self.state.batches[batch.batch_id] = batch

    async def add_analysis_run(self, run: AnalysisRun) -> None:
        self.state.runs[run.analysis_run_id] = run

    async def get_job(self, job_id: str) -> Job | None:
        return self.state.jobs.get(job_id)

    async def add_job(self, job: Job) -> None:
        self.state.jobs[job.job_id] = job

    async def save_job(self, job: Job) -> None:
        if job.job_id not in self.state.jobs:
            raise LookupError("job not found")
        self.state.jobs[job.job_id] = job

    async def add_job_attempt(self, attempt: JobAttempt) -> None:
        self.state.attempts[attempt.attempt_id] = attempt

    async def finish_job_attempt(self, attempt: JobAttempt) -> None:
        if attempt.attempt_id not in self.state.attempts:
            raise LookupError("job attempt not found")
        self.state.attempts[attempt.attempt_id] = attempt

    async def append_event(self, event: JobEvent) -> JobEvent:
        stored = replace(event, event_id=len(self.state.events) + 1)
        self.state.events.append(stored)
        return stored

    async def enqueue_task(self, task: TaskMessage) -> None:
        if task.message_id in self.state.tasks:
            return
        self.state.tasks[task.message_id] = task

    async def task_exists(self, message_id: str) -> bool:
        return message_id in self.state.tasks

    async def add_artifact(self, artifact: Artifact) -> None:
        self.state.artifacts[artifact.artifact_id] = artifact

    async def get_idempotent_result(
        self, scope: str, key: str, request_hash: str
    ) -> Mapping[str, Any] | None:
        item = self.state.idempotency.get((scope, key))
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
        self.state.idempotency[(scope, key)] = (request_hash, dict(result))

    async def commit(self) -> None:
        self.factory.snapshot = deepcopy(self.state)


class InMemoryUnitOfWorkFactory:
    def __init__(self) -> None:
        self.snapshot = MemoryState()

    def __call__(self) -> InMemoryUnitOfWork:
        return InMemoryUnitOfWork(self)
