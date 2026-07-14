"""Explicit domain-to-HTTP schema presenters."""

from backend.api.schemas import (
    ArtifactMetadataResponse,
    BatchCreatedResponse,
    BatchSnapshotResponse,
    JobProgressResponse,
    JobResponse,
    SourceMediaResponse,
)
from backend.application.queries import BatchSnapshot
from backend.domain.artifacts import Artifact
from backend.domain.batches import GenerationBatch, SourceMedia
from backend.domain.jobs import Job


def present_source(value: SourceMedia) -> SourceMediaResponse:
    return SourceMediaResponse(
        source_media_id=value.source_media_id,
        schema_version=value.schema_version,
        original_locator=value.original_locator,
        content_sha256=value.content_sha256,
        size_bytes=value.size_bytes,
        probe_status=value.probe_status.value,
        duration_ms=value.duration_ms,
        video_tracks=tuple(dict(item) for item in value.video_tracks),
        audio_tracks=tuple(dict(item) for item in value.audio_tracks),
        chat_log_artifact_id=value.chat_log_artifact_id,
        lifecycle_state=value.lifecycle_state.value,
        created_at=value.created_at,
    )


def present_job(value: Job) -> JobResponse:
    return JobResponse(
        job_id=value.job_id,
        batch_id=value.batch_id,
        parent_job_id=value.parent_job_id,
        job_type=value.job_type.value,
        state=value.state.value,
        stage=value.stage,
        profile_id=value.profile_id,
        depends_on=value.depends_on,
        input_artifact_ids=value.input_artifact_ids,
        output_artifact_ids=value.output_artifact_ids,
        progress=JobProgressResponse(
            completed=value.progress.completed,
            total=value.progress.total,
        ),
        attempt_number=value.attempt_number,
        max_attempts=value.max_attempts,
        warnings=tuple(dict(item) for item in value.warnings),
        terminal_error=(
            dict(value.terminal_error)
            if value.terminal_error is not None
            else None
        ),
        cancel_requested_at=value.cancel_requested_at,
        canceled_at=value.canceled_at,
        schema_version=value.schema_version,
        created_at=value.created_at,
        updated_at=value.updated_at,
    )


def present_batch_created(value: GenerationBatch) -> BatchCreatedResponse:
    return BatchCreatedResponse(
        batch_id=value.batch_id,
        source_media_id=value.source_media_id,
        analysis_run_id=value.analysis_run_id,
        profile_ids=value.profile_ids,
        variant_job_ids=value.variant_job_ids,
        default_target_duration_ms=value.default_target_duration_ms,
        per_profile_target_duration_ms=dict(value.per_profile_target_duration_ms),
        analysis_config=dict(value.analysis_config),
        editorial_config=dict(value.editorial_config),
        schema_version=value.schema_version,
        created_at=value.created_at,
    )


def present_batch_snapshot(value: BatchSnapshot) -> BatchSnapshotResponse:
    created = present_batch_created(value.batch)
    return BatchSnapshotResponse(
        **created.model_dump(),
        state=value.state,
        jobs=tuple(present_job(job) for job in value.jobs),
        output_artifact_ids=value.output_artifact_ids,
        event_cursor=value.event_cursor,
    )


def present_artifact(value: Artifact) -> ArtifactMetadataResponse:
    return ArtifactMetadataResponse(
        artifact_id=value.artifact_id,
        artifact_type=value.artifact_type,
        schema_version=value.schema_version,
        locator=value.locator,
        content_sha256=value.content_sha256,
        size_bytes=value.size_bytes,
        media_type=value.media_type,
        producer_job_id=value.producer_job_id,
        producer_attempt_id=value.producer_attempt_id,
        input_artifact_ids=value.input_artifact_ids,
        provenance=dict(value.provenance),
        lifecycle=value.lifecycle.value,
        retention_class=value.retention_class,
        created_at=value.created_at,
    )
