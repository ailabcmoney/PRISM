"""Immutable artifact metadata and lineage contracts."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
import re
from typing import Any, Mapping


_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")


class ArtifactLifecycle(StrEnum):
    PENDING = "pending"
    AVAILABLE = "available"
    FAILED = "failed"
    EXPIRED = "expired"


@dataclass(frozen=True, slots=True)
class Artifact:
    """Metadata for one immutable object-store payload."""

    artifact_id: str
    artifact_type: str
    schema_version: str
    locator: str
    content_sha256: str
    size_bytes: int
    media_type: str
    producer_job_id: str
    producer_attempt_id: str | None
    created_at: datetime
    input_artifact_ids: tuple[str, ...] = ()
    provenance: Mapping[str, Any] = field(default_factory=dict)
    lifecycle: ArtifactLifecycle = ArtifactLifecycle.AVAILABLE
    retention_class: str = "standard"

    def __post_init__(self) -> None:
        if not _SHA256_PATTERN.fullmatch(self.content_sha256):
            raise ValueError("content_sha256 must be 64 lowercase hex characters")
        if self.size_bytes < 0:
            raise ValueError("size_bytes must be nonnegative")
        if not self.locator:
            raise ValueError("locator must not be empty")
