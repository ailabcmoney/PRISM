"""Transaction-scoped PostgreSQL implementation of the Foundation UoW."""

from datetime import datetime, timezone
from typing import Any, Mapping, Sequence

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.adapters.postgres import models
from backend.adapters.postgres import repositories as mapping
from backend.domain.artifacts import Artifact
from backend.domain.batches import AnalysisRun, GenerationBatch, SourceMedia
from backend.domain.jobs import (
    Job,
    JobAttempt,
    JobEvent,
    JobState,
    TaskMessage,
)


_TERMINAL_STATES = (
    JobState.SUCCEEDED.value,
    JobState.SUCCEEDED_WITH_WARNINGS.value,
    JobState.FAILED.value,
    JobState.BLOCKED.value,
    JobState.CANCELED.value,
)


class PostgresUnitOfWork:
    """One explicit SQLAlchemy transaction and its repository operations."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions
        self.session: AsyncSession | None = None
        self._pending_batches: dict[str, models.GenerationBatchRecord] = {}
        self._pending_jobs: dict[str, models.JobRecord] = {}
        self._pending_analysis_by_job: dict[
            str, list[models.AnalysisRunRecord]
        ] = {}

    async def __aenter__(self) -> "PostgresUnitOfWork":
        self.session = self._sessions()
        await self.session.begin()
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        if self.session is None:
            return
        if self.session.in_transaction():
            await self.session.rollback()
        await self.session.close()
        self.session = None

    def _session(self) -> AsyncSession:
        if self.session is None:
            raise RuntimeError("unit of work is not active")
        return self.session

    async def commit(self) -> None:
        await self._session().commit()

    async def get_source(self, source_media_id: str) -> SourceMedia | None:
        record = await self._session().get(models.SourceMediaRecord, source_media_id)
        return mapping.source_from_record(record) if record is not None else None

    async def add_source(self, source: SourceMedia) -> None:
        self._session().add(mapping.source_to_record(source))

    async def get_batch(self, batch_id: str) -> GenerationBatch | None:
        record = await self._session().get(models.GenerationBatchRecord, batch_id)
        return mapping.batch_from_record(record) if record is not None else None

    async def add_batch(self, batch: GenerationBatch) -> None:
        record = mapping.batch_to_record(batch)
        self._pending_batches[batch.batch_id] = record
        self._session().add(record)

    async def add_analysis_run(self, run: AnalysisRun) -> None:
        record = mapping.analysis_run_to_record(run)
        pending_batch = self._pending_batches.get(run.batch_id)
        if pending_batch is not None:
            record.batch = pending_batch
        pending_job = self._pending_jobs.get(run.job_id)
        if pending_job is not None:
            record.job = pending_job
        else:
            self._pending_analysis_by_job.setdefault(run.job_id, []).append(record)
        self._session().add(record)

    async def get_job(self, job_id: str) -> Job | None:
        record = await self._session().get(models.JobRecord, job_id)
        return mapping.job_from_record(record) if record is not None else None

    async def add_job(self, job: Job) -> None:
        record = mapping.job_to_record(job)
        pending_batch = self._pending_batches.get(job.batch_id)
        if pending_batch is not None:
            record.batch = pending_batch
        self._pending_jobs[job.job_id] = record
        for analysis in self._pending_analysis_by_job.pop(job.job_id, []):
            analysis.job = record
        self._session().add(record)

    async def save_job(self, job: Job) -> None:
        record = await self._session().get(models.JobRecord, job.job_id)
        if record is None:
            raise LookupError("job not found")
        replacement = mapping.job_to_record(job)
        for field_name in (
            "state",
            "stage",
            "depends_on",
            "input_artifact_ids",
            "output_artifact_ids",
            "progress",
            "attempt_number",
            "max_attempts",
            "warnings",
            "terminal_error",
            "cancel_requested_at",
            "canceled_at",
            "updated_at",
        ):
            setattr(record, field_name, getattr(replacement, field_name))

    async def add_job_attempt(self, attempt: JobAttempt) -> None:
        self._session().add(mapping.job_attempt_to_record(attempt))

    async def finish_job_attempt(self, attempt: JobAttempt) -> None:
        record = await self._session().get(
            models.JobAttemptRecord, attempt.attempt_id
        )
        if record is None:
            raise LookupError("job attempt not found")
        record.finished_at = attempt.finished_at
        record.outcome = attempt.outcome
        record.error = dict(attempt.error) if attempt.error is not None else None

    async def append_event(self, event: JobEvent) -> JobEvent:
        record = mapping.event_to_record(event)
        pending_batch = self._pending_batches.get(event.batch_id)
        if pending_batch is not None:
            record.batch = pending_batch
        if event.job_id is not None:
            pending_job = self._pending_jobs.get(event.job_id)
            if pending_job is not None:
                record.job = pending_job
        self._session().add(record)
        await self._session().flush()
        return mapping.event_from_record(record)

    async def enqueue_task(self, task: TaskMessage) -> None:
        if await self.task_exists(task.message_id):
            return
        record = mapping.task_to_record(task)
        pending_batch = self._pending_batches.get(task.batch_id)
        if pending_batch is not None:
            record.batch = pending_batch
        pending_job = self._pending_jobs.get(task.job_id)
        if pending_job is not None:
            record.job = pending_job
        self._session().add(record)

    async def task_exists(self, message_id: str) -> bool:
        return (
            await self._session().get(models.OutboxMessageRecord, message_id)
            is not None
        )

    async def add_artifact(self, artifact: Artifact) -> None:
        self._session().add(mapping.artifact_to_record(artifact))

    async def get_artifact(self, artifact_id: str) -> Artifact | None:
        record = await self._session().get(models.ArtifactRecord, artifact_id)
        return mapping.artifact_from_record(record) if record is not None else None

    async def list_jobs_for_batch(self, batch_id: str) -> Sequence[Job]:
        records = (
            await self._session().scalars(
                select(models.JobRecord)
                .where(models.JobRecord.batch_id == batch_id)
                .order_by(models.JobRecord.created_at, models.JobRecord.job_id)
            )
        ).all()
        return tuple(mapping.job_from_record(record) for record in records)

    async def list_events_after(
        self, batch_id: str, after: int, limit: int
    ) -> Sequence[JobEvent]:
        records = (
            await self._session().scalars(
                select(models.JobEventRecord)
                .where(
                    models.JobEventRecord.batch_id == batch_id,
                    models.JobEventRecord.event_id > after,
                )
                .order_by(models.JobEventRecord.event_id)
                .limit(limit)
            )
        ).all()
        return tuple(mapping.event_from_record(record) for record in records)

    async def latest_event_id(self, batch_id: str) -> int:
        value = await self._session().scalar(
            select(func.coalesce(func.max(models.JobEventRecord.event_id), 0)).where(
                models.JobEventRecord.batch_id == batch_id
            )
        )
        return int(value or 0)

    async def earliest_event_id(self, batch_id: str) -> int | None:
        value = await self._session().scalar(
            select(func.min(models.JobEventRecord.event_id)).where(
                models.JobEventRecord.batch_id == batch_id
            )
        )
        return int(value) if value is not None else None

    async def list_pending_tasks(self, batch_id: str) -> Sequence[TaskMessage]:
        records = (
            await self._session().scalars(
                select(models.OutboxMessageRecord)
                .where(
                    models.OutboxMessageRecord.batch_id == batch_id,
                    models.OutboxMessageRecord.delivered_at.is_(None),
                )
                .order_by(
                    models.OutboxMessageRecord.available_at,
                    models.OutboxMessageRecord.message_id,
                )
            )
        ).all()
        return tuple(mapping.task_from_record(record) for record in records)

    async def is_batch_terminal(self, batch_id: str) -> bool:
        total = await self._session().scalar(
            select(func.count(models.JobRecord.job_id)).where(
                models.JobRecord.batch_id == batch_id
            )
        )
        nonterminal = await self._session().scalar(
            select(func.count(models.JobRecord.job_id)).where(
                models.JobRecord.batch_id == batch_id,
                models.JobRecord.state.not_in(_TERMINAL_STATES),
            )
        )
        return int(total or 0) > 0 and int(nonterminal or 0) == 0

    async def get_idempotent_result(
        self, scope: str, key: str, request_hash: str
    ) -> Mapping[str, Any] | None:
        lock_key = f"{scope}:{key}"
        await self._session().execute(
            text(
                "SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"
            ),
            {"lock_key": lock_key},
        )
        record = await self._session().scalar(
            select(models.IdempotencyRecord).where(
                models.IdempotencyRecord.scope == scope,
                models.IdempotencyRecord.idempotency_key == key,
            )
        )
        if record is None:
            return None
        if record.request_hash != request_hash:
            raise ValueError("idempotency_conflict")
        return dict(record.result)

    async def save_idempotent_result(
        self,
        scope: str,
        key: str,
        request_hash: str,
        result: Mapping[str, Any],
    ) -> None:
        self._session().add(
            models.IdempotencyRecord(
                scope=scope,
                idempotency_key=key,
                request_hash=request_hash,
                result=dict(result),
                created_at=datetime.now(timezone.utc),
            )
        )


class PostgresUnitOfWorkFactory:
    """Callable factory matching the application-layer UoW port."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    def __call__(self) -> PostgresUnitOfWork:
        return PostgresUnitOfWork(self._sessions)
