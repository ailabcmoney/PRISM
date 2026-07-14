"""Persistence-only SQLAlchemy records for Foundation aggregates."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class SourceMediaRecord(Base):
    __tablename__ = "source_media"

    source_media_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(100))
    original_locator: Mapped[str] = mapped_column(Text)
    content_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    probe_status: Mapped[str] = mapped_column(String(40), index=True)
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)
    video_tracks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    audio_tracks: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    chat_log_artifact_id: Mapped[str | None] = mapped_column(String(100))
    lifecycle_state: Mapped[str] = mapped_column(String(40), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GenerationBatchRecord(Base):
    __tablename__ = "generation_batches"

    batch_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(100))
    source_media_id: Mapped[str] = mapped_column(
        ForeignKey("source_media.source_media_id"), index=True
    )
    analysis_run_id: Mapped[str] = mapped_column(String(100), unique=True)
    profile_ids: Mapped[list[str]] = mapped_column(JSONB)
    variant_job_ids: Mapped[list[str]] = mapped_column(JSONB)
    default_target_duration_ms: Mapped[int] = mapped_column(BigInteger)
    per_profile_target_duration_ms: Mapped[list[list[Any]]] = mapped_column(JSONB)
    analysis_config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    editorial_config: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[SourceMediaRecord] = relationship()


class JobRecord(Base):
    __tablename__ = "jobs"

    job_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(100))
    batch_id: Mapped[str] = mapped_column(
        ForeignKey("generation_batches.batch_id"), index=True
    )
    parent_job_id: Mapped[str | None] = mapped_column(String(100), index=True)
    job_type: Mapped[str] = mapped_column(String(40), index=True)
    state: Mapped[str] = mapped_column(String(40), index=True)
    stage: Mapped[str] = mapped_column(String(120))
    profile_id: Mapped[str | None] = mapped_column(String(100), index=True)
    depends_on: Mapped[list[str]] = mapped_column(JSONB)
    input_artifact_ids: Mapped[list[str]] = mapped_column(JSONB)
    output_artifact_ids: Mapped[list[str]] = mapped_column(JSONB)
    progress: Mapped[dict[str, Any]] = mapped_column(JSONB)
    attempt_number: Mapped[int] = mapped_column(Integer)
    max_attempts: Mapped[int] = mapped_column(Integer)
    warnings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    terminal_error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    cancel_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    batch: Mapped[GenerationBatchRecord] = relationship()


class AnalysisRunRecord(Base):
    __tablename__ = "analysis_runs"

    analysis_run_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    schema_version: Mapped[str] = mapped_column(String(100))
    batch_id: Mapped[str] = mapped_column(
        ForeignKey("generation_batches.batch_id"), index=True
    )
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"), unique=True)
    compatibility_key: Mapped[str] = mapped_column(String(64), index=True)
    config_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    stage_job_ids: Mapped[list[str]] = mapped_column(JSONB)
    output_artifact_ids: Mapped[list[str]] = mapped_column(JSONB)
    batch: Mapped[GenerationBatchRecord] = relationship()
    job: Mapped[JobRecord] = relationship()


class JobAttemptRecord(Base):
    __tablename__ = "job_attempts"
    __table_args__ = (UniqueConstraint("job_id", "attempt_number"),)

    attempt_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"), index=True)
    attempt_number: Mapped[int] = mapped_column(Integer)
    worker_id: Mapped[str] = mapped_column(String(160))
    trace_id: Mapped[str] = mapped_column(String(160), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(String(40))
    error: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    job: Mapped[JobRecord] = relationship()


class JobEventRecord(Base):
    __tablename__ = "job_events"

    event_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    event_type: Mapped[str] = mapped_column(String(120), index=True)
    batch_id: Mapped[str] = mapped_column(
        ForeignKey("generation_batches.batch_id"), index=True
    )
    job_id: Mapped[str | None] = mapped_column(
        ForeignKey("jobs.job_id"), index=True
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    schema_version: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    batch: Mapped[GenerationBatchRecord] = relationship()
    job: Mapped[JobRecord | None] = relationship()


class ArtifactRecord(Base):
    __tablename__ = "artifacts"

    artifact_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    artifact_type: Mapped[str] = mapped_column(String(120), index=True)
    schema_version: Mapped[str] = mapped_column(String(120))
    locator: Mapped[str] = mapped_column(Text, unique=True)
    content_sha256: Mapped[str] = mapped_column(String(64), index=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    media_type: Mapped[str] = mapped_column(String(200))
    producer_job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.job_id"), index=True
    )
    producer_attempt_id: Mapped[str | None] = mapped_column(
        ForeignKey("job_attempts.attempt_id"), index=True
    )
    input_artifact_ids: Mapped[list[str]] = mapped_column(JSONB)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB)
    lifecycle: Mapped[str] = mapped_column(String(40), index=True)
    retention_class: Mapped[str] = mapped_column(String(80), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    producer_job: Mapped[JobRecord] = relationship()
    producer_attempt: Mapped[JobAttemptRecord | None] = relationship()


class OutboxMessageRecord(Base):
    __tablename__ = "outbox_messages"

    message_id: Mapped[str] = mapped_column(String(200), primary_key=True)
    message_type: Mapped[str] = mapped_column(String(120), index=True)
    batch_id: Mapped[str] = mapped_column(
        ForeignKey("generation_batches.batch_id"), index=True
    )
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.job_id"), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    lease_owner: Mapped[str | None] = mapped_column(String(160))
    lease_token: Mapped[str | None] = mapped_column(String(100), index=True)
    lease_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    delivery_attempts: Mapped[int] = mapped_column(Integer, default=0)
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    batch: Mapped[GenerationBatchRecord] = relationship()
    job: Mapped[JobRecord] = relationship()


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("scope", "idempotency_key"),)

    record_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=True
    )
    scope: Mapped[str] = mapped_column(String(120))
    idempotency_key: Mapped[str] = mapped_column(String(200))
    request_hash: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


Index(
    "ix_outbox_claim",
    OutboxMessageRecord.delivered_at,
    OutboxMessageRecord.available_at,
    OutboxMessageRecord.lease_until,
)
