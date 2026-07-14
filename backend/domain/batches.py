"""Source-media, analysis-run, and generation-batch domain values."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
import re
from typing import Any, Mapping


_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class ProbeStatus(StrEnum):
    """Media probe lifecycle independent of the source upload lifecycle."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class SourceMediaState(StrEnum):
    """Lifecycle of a registered source object."""

    REGISTERED = "registered"
    SEALED = "sealed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class SourceMedia:
    """Registered source media and its immutable probe summary."""

    source_media_id: str
    original_locator: str
    created_at: datetime
    content_sha256: str | None = None
    size_bytes: int | None = None
    probe_status: ProbeStatus = ProbeStatus.PENDING
    duration_ms: int | None = None
    video_tracks: tuple[Mapping[str, Any], ...] = ()
    audio_tracks: tuple[Mapping[str, Any], ...] = ()
    chat_log_artifact_id: str | None = None
    lifecycle_state: SourceMediaState = SourceMediaState.REGISTERED
    schema_version: str = "prism.source-media/1"

    def __post_init__(self) -> None:
        if self.content_sha256 is not None and not _SHA256_PATTERN.fullmatch(
            self.content_sha256
        ):
            raise ValueError("content_sha256 must be 64 lowercase hex characters")
        if self.size_bytes is not None and self.size_bytes < 0:
            raise ValueError("size_bytes must be nonnegative")
        if self.duration_ms is not None and self.duration_ms < 0:
            raise ValueError("duration_ms must be nonnegative")


@dataclass(frozen=True, slots=True)
class AnalysisRun:
    """One reusable shared analysis for every selected output profile."""

    analysis_run_id: str
    batch_id: str
    job_id: str
    compatibility_key: str
    config_snapshot: Mapping[str, Any] = field(default_factory=dict)
    stage_job_ids: tuple[str, ...] = ()
    output_artifact_ids: tuple[str, ...] = ()
    schema_version: str = "prism.analysis-run/1"


@dataclass(frozen=True, slots=True)
class GenerationBatch:
    """Parent aggregate for one shared analysis and N output variants."""

    DEFAULT_TARGET_DURATION_MS = 120_000

    batch_id: str
    source_media_id: str
    analysis_run_id: str
    profile_ids: tuple[str, ...]
    default_target_duration_ms: int
    created_at: datetime
    variant_job_ids: tuple[str, ...]
    per_profile_target_duration_ms: tuple[tuple[str, int], ...] = ()
    analysis_config: Mapping[str, Any] = field(default_factory=dict)
    editorial_config: Mapping[str, Any] = field(default_factory=dict)
    schema_version: str = "prism.generation-batch/1"

    def __post_init__(self) -> None:
        if self.default_target_duration_ms <= 0:
            raise ValueError("default_target_duration_ms must be positive")
        if len(self.profile_ids) != len(self.variant_job_ids):
            raise ValueError("each selected profile must have one variant job")
        if len(set(self.profile_ids)) != len(self.profile_ids):
            raise ValueError("selected profiles must be unique")
        override_profiles = tuple(item[0] for item in self.per_profile_target_duration_ms)
        if len(set(override_profiles)) != len(override_profiles):
            raise ValueError("duration overrides must be unique by profile")
        if any(value <= 0 for _, value in self.per_profile_target_duration_ms):
            raise ValueError("duration overrides must be positive")
        if any(profile not in self.profile_ids for profile in override_profiles):
            raise ValueError("duration overrides must target selected profiles")

    def target_duration_ms_for(self, profile_id: str) -> int:
        """Resolve a selected profile's override or the Batch default."""

        if profile_id not in self.profile_ids:
            raise ValueError(f"profile is not selected: {profile_id}")
        return dict(self.per_profile_target_duration_ms).get(
            profile_id, self.default_target_duration_ms
        )
