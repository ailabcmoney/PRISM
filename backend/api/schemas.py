"""Pydantic v2 request and response schemas for the Foundation API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(item.capitalize() for item in rest)


class ApiModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class RegisterSourceRequest(ApiModel):
    original_locator: str = Field(min_length=1)
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    size_bytes: int | None = Field(default=None, ge=0)


class SourceMediaResponse(ApiModel):
    source_media_id: str
    schema_version: str
    original_locator: str
    content_sha256: str | None
    size_bytes: int | None
    probe_status: str
    duration_ms: int | None
    video_tracks: tuple[dict[str, Any], ...]
    audio_tracks: tuple[dict[str, Any], ...]
    chat_log_artifact_id: str | None
    lifecycle_state: str
    created_at: datetime


class CreateBatchRequest(ApiModel):
    source_media_id: str = Field(min_length=1)
    profile_ids: tuple[str, ...] = ()
    default_target_duration_ms: int = Field(default=120_000, gt=0)
    per_profile_target_duration_ms: dict[str, int] = Field(default_factory=dict)
    analysis_config: dict[str, Any] = Field(default_factory=dict)
    editorial_config: dict[str, Any] = Field(default_factory=dict)


class JobProgressResponse(ApiModel):
    completed: int
    total: int | None


class JobResponse(ApiModel):
    job_id: str
    batch_id: str
    parent_job_id: str | None
    job_type: str
    state: str
    stage: str
    profile_id: str | None
    depends_on: tuple[str, ...]
    input_artifact_ids: tuple[str, ...]
    output_artifact_ids: tuple[str, ...]
    progress: JobProgressResponse
    attempt_number: int
    max_attempts: int
    warnings: tuple[dict[str, Any], ...]
    terminal_error: dict[str, Any] | None
    cancel_requested_at: datetime | None
    canceled_at: datetime | None
    schema_version: str
    created_at: datetime
    updated_at: datetime


class BatchCreatedResponse(ApiModel):
    batch_id: str
    source_media_id: str
    analysis_run_id: str
    profile_ids: tuple[str, ...]
    variant_job_ids: tuple[str, ...]
    default_target_duration_ms: int
    per_profile_target_duration_ms: dict[str, int]
    analysis_config: dict[str, Any]
    editorial_config: dict[str, Any]
    schema_version: str
    created_at: datetime


class BatchSnapshotResponse(BatchCreatedResponse):
    state: str
    jobs: tuple[JobResponse, ...]
    output_artifact_ids: tuple[str, ...]
    event_cursor: int


class ArtifactMetadataResponse(ApiModel):
    artifact_id: str
    artifact_type: str
    schema_version: str
    locator: str
    content_sha256: str
    size_bytes: int
    media_type: str
    producer_job_id: str
    producer_attempt_id: str | None
    input_artifact_ids: tuple[str, ...]
    provenance: dict[str, Any]
    lifecycle: str
    retention_class: str
    created_at: datetime


class EventEnvelope(ApiModel):
    """JSON payload carried by one persisted Server-Sent Event frame."""

    event_id: int = Field(gt=0)
    event_type: str = Field(min_length=1)
    batch_id: str = Field(min_length=1)
    job_id: str | None
    occurred_at: datetime
    schema_version: str = "prism.job-event/1"
    payload: dict[str, Any]


class ErrorResponse(ApiModel):
    schema_version: str = "prism.error/1"
    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    trace_id: str
