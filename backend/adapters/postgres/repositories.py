"""Explicit domain/record mappers for the PostgreSQL boundary."""

from backend.adapters.postgres.models import (
    AnalysisRunRecord,
    ArtifactRecord,
    GenerationBatchRecord,
    JobAttemptRecord,
    JobEventRecord,
    JobRecord,
    OutboxMessageRecord,
    SourceMediaRecord,
)
from backend.domain.artifacts import Artifact, ArtifactLifecycle
from backend.domain.batches import (
    AnalysisRun,
    GenerationBatch,
    ProbeStatus,
    SourceMedia,
    SourceMediaState,
)
from backend.domain.jobs import (
    Job,
    JobAttempt,
    JobEvent,
    JobProgress,
    JobState,
    JobType,
    TaskMessage,
)


def source_to_record(value: SourceMedia) -> SourceMediaRecord:
    return SourceMediaRecord(
        source_media_id=value.source_media_id,
        schema_version=value.schema_version,
        original_locator=value.original_locator,
        content_sha256=value.content_sha256,
        size_bytes=value.size_bytes,
        probe_status=value.probe_status.value,
        duration_ms=value.duration_ms,
        video_tracks=[dict(item) for item in value.video_tracks],
        audio_tracks=[dict(item) for item in value.audio_tracks],
        chat_log_artifact_id=value.chat_log_artifact_id,
        lifecycle_state=value.lifecycle_state.value,
        created_at=value.created_at,
    )


def source_from_record(value: SourceMediaRecord) -> SourceMedia:
    return SourceMedia(
        source_media_id=value.source_media_id,
        schema_version=value.schema_version,
        original_locator=value.original_locator,
        content_sha256=value.content_sha256,
        size_bytes=value.size_bytes,
        probe_status=ProbeStatus(value.probe_status),
        duration_ms=value.duration_ms,
        video_tracks=tuple(dict(item) for item in value.video_tracks),
        audio_tracks=tuple(dict(item) for item in value.audio_tracks),
        chat_log_artifact_id=value.chat_log_artifact_id,
        lifecycle_state=SourceMediaState(value.lifecycle_state),
        created_at=value.created_at,
    )


def batch_to_record(value: GenerationBatch) -> GenerationBatchRecord:
    return GenerationBatchRecord(
        batch_id=value.batch_id,
        schema_version=value.schema_version,
        source_media_id=value.source_media_id,
        analysis_run_id=value.analysis_run_id,
        profile_ids=list(value.profile_ids),
        variant_job_ids=list(value.variant_job_ids),
        default_target_duration_ms=value.default_target_duration_ms,
        per_profile_target_duration_ms=[
            [profile_id, duration_ms]
            for profile_id, duration_ms in value.per_profile_target_duration_ms
        ],
        analysis_config=dict(value.analysis_config),
        editorial_config=dict(value.editorial_config),
        created_at=value.created_at,
    )


def batch_from_record(value: GenerationBatchRecord) -> GenerationBatch:
    return GenerationBatch(
        batch_id=value.batch_id,
        schema_version=value.schema_version,
        source_media_id=value.source_media_id,
        analysis_run_id=value.analysis_run_id,
        profile_ids=tuple(value.profile_ids),
        variant_job_ids=tuple(value.variant_job_ids),
        default_target_duration_ms=value.default_target_duration_ms,
        per_profile_target_duration_ms=tuple(
            (str(item[0]), int(item[1]))
            for item in value.per_profile_target_duration_ms
        ),
        analysis_config=dict(value.analysis_config),
        editorial_config=dict(value.editorial_config),
        created_at=value.created_at,
    )


def analysis_run_to_record(value: AnalysisRun) -> AnalysisRunRecord:
    return AnalysisRunRecord(
        analysis_run_id=value.analysis_run_id,
        schema_version=value.schema_version,
        batch_id=value.batch_id,
        job_id=value.job_id,
        compatibility_key=value.compatibility_key,
        config_snapshot=dict(value.config_snapshot),
        stage_job_ids=list(value.stage_job_ids),
        output_artifact_ids=list(value.output_artifact_ids),
    )


def analysis_run_from_record(value: AnalysisRunRecord) -> AnalysisRun:
    return AnalysisRun(
        analysis_run_id=value.analysis_run_id,
        schema_version=value.schema_version,
        batch_id=value.batch_id,
        job_id=value.job_id,
        compatibility_key=value.compatibility_key,
        config_snapshot=dict(value.config_snapshot),
        stage_job_ids=tuple(value.stage_job_ids),
        output_artifact_ids=tuple(value.output_artifact_ids),
    )


def job_to_record(value: Job) -> JobRecord:
    return JobRecord(
        job_id=value.job_id,
        schema_version=value.schema_version,
        batch_id=value.batch_id,
        parent_job_id=value.parent_job_id,
        job_type=value.job_type.value,
        state=value.state.value,
        stage=value.stage,
        profile_id=value.profile_id,
        depends_on=list(value.depends_on),
        input_artifact_ids=list(value.input_artifact_ids),
        output_artifact_ids=list(value.output_artifact_ids),
        progress={
            "completed": value.progress.completed,
            "total": value.progress.total,
        },
        attempt_number=value.attempt_number,
        max_attempts=value.max_attempts,
        warnings=[dict(item) for item in value.warnings],
        terminal_error=(
            dict(value.terminal_error)
            if value.terminal_error is not None
            else None
        ),
        cancel_requested_at=value.cancel_requested_at,
        canceled_at=value.canceled_at,
        created_at=value.created_at,
        updated_at=value.updated_at,
    )


def job_from_record(value: JobRecord) -> Job:
    return Job(
        job_id=value.job_id,
        schema_version=value.schema_version,
        batch_id=value.batch_id,
        parent_job_id=value.parent_job_id,
        job_type=JobType(value.job_type),
        state=JobState(value.state),
        stage=value.stage,
        profile_id=value.profile_id,
        depends_on=tuple(value.depends_on),
        input_artifact_ids=tuple(value.input_artifact_ids),
        output_artifact_ids=tuple(value.output_artifact_ids),
        progress=JobProgress(
            completed=int(value.progress["completed"]),
            total=(
                int(value.progress["total"])
                if value.progress.get("total") is not None
                else None
            ),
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
        created_at=value.created_at,
        updated_at=value.updated_at,
    )


def job_attempt_to_record(value: JobAttempt) -> JobAttemptRecord:
    return JobAttemptRecord(
        attempt_id=value.attempt_id,
        job_id=value.job_id,
        attempt_number=value.attempt_number,
        worker_id=value.worker_id,
        trace_id=value.trace_id,
        started_at=value.started_at,
        finished_at=value.finished_at,
        outcome=value.outcome,
        error=dict(value.error) if value.error is not None else None,
    )


def job_attempt_from_record(value: JobAttemptRecord) -> JobAttempt:
    return JobAttempt(
        attempt_id=value.attempt_id,
        job_id=value.job_id,
        attempt_number=value.attempt_number,
        worker_id=value.worker_id,
        trace_id=value.trace_id,
        started_at=value.started_at,
        finished_at=value.finished_at,
        outcome=value.outcome,
        error=dict(value.error) if value.error is not None else None,
    )


def event_to_record(value: JobEvent) -> JobEventRecord:
    values = dict(
        event_type=value.event_type,
        batch_id=value.batch_id,
        job_id=value.job_id,
        occurred_at=value.occurred_at,
        schema_version=value.schema_version,
        payload=dict(value.payload),
    )
    if value.event_id is not None:
        values["event_id"] = value.event_id
    return JobEventRecord(**values)


def event_from_record(value: JobEventRecord) -> JobEvent:
    return JobEvent(
        event_id=value.event_id,
        event_type=value.event_type,
        batch_id=value.batch_id,
        job_id=value.job_id,
        occurred_at=value.occurred_at,
        schema_version=value.schema_version,
        payload=dict(value.payload),
    )


def artifact_to_record(value: Artifact) -> ArtifactRecord:
    return ArtifactRecord(
        artifact_id=value.artifact_id,
        artifact_type=value.artifact_type,
        schema_version=value.schema_version,
        locator=value.locator,
        content_sha256=value.content_sha256,
        size_bytes=value.size_bytes,
        media_type=value.media_type,
        producer_job_id=value.producer_job_id,
        producer_attempt_id=value.producer_attempt_id,
        input_artifact_ids=list(value.input_artifact_ids),
        provenance=dict(value.provenance),
        lifecycle=value.lifecycle.value,
        retention_class=value.retention_class,
        created_at=value.created_at,
    )


def artifact_from_record(value: ArtifactRecord) -> Artifact:
    return Artifact(
        artifact_id=value.artifact_id,
        artifact_type=value.artifact_type,
        schema_version=value.schema_version,
        locator=value.locator,
        content_sha256=value.content_sha256,
        size_bytes=value.size_bytes,
        media_type=value.media_type,
        producer_job_id=value.producer_job_id,
        producer_attempt_id=value.producer_attempt_id,
        input_artifact_ids=tuple(value.input_artifact_ids),
        provenance=dict(value.provenance),
        lifecycle=ArtifactLifecycle(value.lifecycle),
        retention_class=value.retention_class,
        created_at=value.created_at,
    )


def task_to_record(value: TaskMessage) -> OutboxMessageRecord:
    return OutboxMessageRecord(
        message_id=value.message_id,
        message_type=value.message_type,
        batch_id=value.batch_id,
        job_id=value.job_id,
        payload=dict(value.payload),
        available_at=value.available_at,
        delivery_attempts=0,
    )


def task_from_record(value: OutboxMessageRecord) -> TaskMessage:
    return TaskMessage(
        message_id=value.message_id,
        message_type=value.message_type,
        batch_id=value.batch_id,
        job_id=value.job_id,
        payload=dict(value.payload),
        available_at=value.available_at,
    )
