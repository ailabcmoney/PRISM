"""Create durable Foundation aggregates, events, artifacts, and outbox.

Revision ID: 0001_foundation
Revises: None
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0001_foundation"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "source_media",
        sa.Column("source_media_id", sa.String(100), primary_key=True),
        sa.Column("schema_version", sa.String(100), nullable=False),
        sa.Column("original_locator", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64)),
        sa.Column("size_bytes", sa.BigInteger()),
        sa.Column("probe_status", sa.String(40), nullable=False),
        sa.Column("duration_ms", sa.BigInteger()),
        sa.Column("video_tracks", postgresql.JSONB(), nullable=False),
        sa.Column("audio_tracks", postgresql.JSONB(), nullable=False),
        sa.Column("chat_log_artifact_id", sa.String(100)),
        sa.Column("lifecycle_state", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_source_media_content_sha256", "source_media", ["content_sha256"])
    op.create_index("ix_source_media_probe_status", "source_media", ["probe_status"])
    op.create_index("ix_source_media_lifecycle_state", "source_media", ["lifecycle_state"])

    op.create_table(
        "generation_batches",
        sa.Column("batch_id", sa.String(100), primary_key=True),
        sa.Column("schema_version", sa.String(100), nullable=False),
        sa.Column(
            "source_media_id",
            sa.String(100),
            sa.ForeignKey("source_media.source_media_id"),
            nullable=False,
        ),
        sa.Column("analysis_run_id", sa.String(100), nullable=False, unique=True),
        sa.Column("profile_ids", postgresql.JSONB(), nullable=False),
        sa.Column("variant_job_ids", postgresql.JSONB(), nullable=False),
        sa.Column("default_target_duration_ms", sa.BigInteger(), nullable=False),
        sa.Column("per_profile_target_duration_ms", postgresql.JSONB(), nullable=False),
        sa.Column("analysis_config", postgresql.JSONB(), nullable=False),
        sa.Column("editorial_config", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_generation_batches_source_media_id",
        "generation_batches",
        ["source_media_id"],
    )

    op.create_table(
        "jobs",
        sa.Column("job_id", sa.String(100), primary_key=True),
        sa.Column("schema_version", sa.String(100), nullable=False),
        sa.Column(
            "batch_id",
            sa.String(100),
            sa.ForeignKey("generation_batches.batch_id"),
            nullable=False,
        ),
        sa.Column("parent_job_id", sa.String(100)),
        sa.Column("job_type", sa.String(40), nullable=False),
        sa.Column("state", sa.String(40), nullable=False),
        sa.Column("stage", sa.String(120), nullable=False),
        sa.Column("profile_id", sa.String(100)),
        sa.Column("depends_on", postgresql.JSONB(), nullable=False),
        sa.Column("input_artifact_ids", postgresql.JSONB(), nullable=False),
        sa.Column("output_artifact_ids", postgresql.JSONB(), nullable=False),
        sa.Column("progress", postgresql.JSONB(), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("warnings", postgresql.JSONB(), nullable=False),
        sa.Column("terminal_error", postgresql.JSONB()),
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True)),
        sa.Column("canceled_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in ("batch_id", "parent_job_id", "job_type", "state", "profile_id"):
        op.create_index(f"ix_jobs_{column}", "jobs", [column])

    op.create_table(
        "analysis_runs",
        sa.Column("analysis_run_id", sa.String(100), primary_key=True),
        sa.Column("schema_version", sa.String(100), nullable=False),
        sa.Column(
            "batch_id",
            sa.String(100),
            sa.ForeignKey("generation_batches.batch_id"),
            nullable=False,
        ),
        sa.Column(
            "job_id", sa.String(100), sa.ForeignKey("jobs.job_id"), nullable=False, unique=True
        ),
        sa.Column("compatibility_key", sa.String(64), nullable=False),
        sa.Column("config_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("stage_job_ids", postgresql.JSONB(), nullable=False),
        sa.Column("output_artifact_ids", postgresql.JSONB(), nullable=False),
    )
    op.create_index("ix_analysis_runs_batch_id", "analysis_runs", ["batch_id"])
    op.create_index(
        "ix_analysis_runs_compatibility_key", "analysis_runs", ["compatibility_key"]
    )

    op.create_table(
        "job_attempts",
        sa.Column("attempt_id", sa.String(100), primary_key=True),
        sa.Column("job_id", sa.String(100), sa.ForeignKey("jobs.job_id"), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("worker_id", sa.String(160), nullable=False),
        sa.Column("trace_id", sa.String(160), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("outcome", sa.String(40)),
        sa.Column("error", postgresql.JSONB()),
        sa.UniqueConstraint("job_id", "attempt_number"),
    )
    op.create_index("ix_job_attempts_job_id", "job_attempts", ["job_id"])
    op.create_index("ix_job_attempts_trace_id", "job_attempts", ["trace_id"])

    op.create_table(
        "job_events",
        sa.Column("event_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("event_type", sa.String(120), nullable=False),
        sa.Column(
            "batch_id",
            sa.String(100),
            sa.ForeignKey("generation_batches.batch_id"),
            nullable=False,
        ),
        sa.Column("job_id", sa.String(100), sa.ForeignKey("jobs.job_id")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("schema_version", sa.String(100), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
    )
    for column in ("event_type", "batch_id", "job_id"):
        op.create_index(f"ix_job_events_{column}", "job_events", [column])

    op.create_table(
        "artifacts",
        sa.Column("artifact_id", sa.String(100), primary_key=True),
        sa.Column("artifact_type", sa.String(120), nullable=False),
        sa.Column("schema_version", sa.String(120), nullable=False),
        sa.Column("locator", sa.Text(), nullable=False, unique=True),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("media_type", sa.String(200), nullable=False),
        sa.Column(
            "producer_job_id", sa.String(100), sa.ForeignKey("jobs.job_id"), nullable=False
        ),
        sa.Column(
            "producer_attempt_id",
            sa.String(100),
            sa.ForeignKey("job_attempts.attempt_id"),
        ),
        sa.Column("input_artifact_ids", postgresql.JSONB(), nullable=False),
        sa.Column("provenance", postgresql.JSONB(), nullable=False),
        sa.Column("lifecycle", sa.String(40), nullable=False),
        sa.Column("retention_class", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    for column in (
        "artifact_type",
        "content_sha256",
        "producer_job_id",
        "producer_attempt_id",
        "lifecycle",
        "retention_class",
    ):
        op.create_index(f"ix_artifacts_{column}", "artifacts", [column])

    op.create_table(
        "outbox_messages",
        sa.Column("message_id", sa.String(200), primary_key=True),
        sa.Column("message_type", sa.String(120), nullable=False),
        sa.Column(
            "batch_id",
            sa.String(100),
            sa.ForeignKey("generation_batches.batch_id"),
            nullable=False,
        ),
        sa.Column("job_id", sa.String(100), sa.ForeignKey("jobs.job_id"), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_owner", sa.String(160)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("delivery_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("delivered_at", sa.DateTime(timezone=True)),
    )
    for column in (
        "message_type",
        "batch_id",
        "job_id",
        "available_at",
        "lease_until",
        "delivered_at",
    ):
        op.create_index(f"ix_outbox_messages_{column}", "outbox_messages", [column])
    op.create_index(
        "ix_outbox_claim",
        "outbox_messages",
        ["delivered_at", "available_at", "lease_until"],
    )

    op.create_table(
        "idempotency_keys",
        sa.Column("record_id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("scope", sa.String(120), nullable=False),
        sa.Column("idempotency_key", sa.String(200), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("result", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("scope", "idempotency_key"),
    )


def downgrade() -> None:
    op.drop_table("idempotency_keys")
    op.drop_table("outbox_messages")
    op.drop_table("artifacts")
    op.drop_table("job_events")
    op.drop_table("job_attempts")
    op.drop_table("analysis_runs")
    op.drop_table("jobs")
    op.drop_table("generation_batches")
    op.drop_table("source_media")
