"""Durable Job, attempt, event, and task-message domain contracts."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Any, Mapping


class JobState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    SUCCEEDED_WITH_WARNINGS = "succeeded_with_warnings"
    FAILED = "failed"
    BLOCKED = "blocked"
    CANCEL_REQUESTED = "cancel_requested"
    CANCELED = "canceled"


class JobType(StrEnum):
    ANALYSIS = "analysis"
    VARIANT = "variant"
    RENDER = "render"
    PUBLISH = "publish"


class InvalidJobTransition(ValueError):
    """Raised when a Job state transition violates the shared state machine."""


ALLOWED_TRANSITIONS: Mapping[JobState, frozenset[JobState]] = {
    JobState.QUEUED: frozenset({JobState.RUNNING, JobState.CANCEL_REQUESTED}),
    JobState.RUNNING: frozenset(
        {
            JobState.SUCCEEDED,
            JobState.SUCCEEDED_WITH_WARNINGS,
            JobState.FAILED,
            JobState.BLOCKED,
            JobState.CANCEL_REQUESTED,
        }
    ),
    JobState.CANCEL_REQUESTED: frozenset({JobState.CANCELED}),
    JobState.FAILED: frozenset({JobState.QUEUED}),
    JobState.BLOCKED: frozenset({JobState.QUEUED}),
    JobState.CANCELED: frozenset({JobState.QUEUED}),
    JobState.SUCCEEDED: frozenset(),
    JobState.SUCCEEDED_WITH_WARNINGS: frozenset(),
}


@dataclass(frozen=True, slots=True)
class JobProgress:
    """Completed/total units, where total may be unknown during discovery."""

    completed: int = 0
    total: int | None = None

    def __post_init__(self) -> None:
        if self.completed < 0:
            raise ValueError("completed units must be nonnegative")
        if self.total is not None:
            if self.total < 0:
                raise ValueError("total units must be nonnegative")
            if self.completed > self.total:
                raise ValueError("completed units cannot exceed total units")


@dataclass(frozen=True, slots=True)
class Job:
    """Stable logical Job identity across retried execution attempts."""

    job_id: str
    batch_id: str
    job_type: JobType
    state: JobState
    stage: str
    created_at: datetime
    updated_at: datetime
    parent_job_id: str | None = None
    profile_id: str | None = None
    depends_on: tuple[str, ...] = ()
    input_artifact_ids: tuple[str, ...] = ()
    output_artifact_ids: tuple[str, ...] = ()
    progress: JobProgress = field(default_factory=JobProgress)
    attempt_number: int = 0
    max_attempts: int = 3
    warnings: tuple[Mapping[str, Any], ...] = ()
    terminal_error: Mapping[str, Any] | None = None
    cancel_requested_at: datetime | None = None
    canceled_at: datetime | None = None
    schema_version: str = "prism.job/1"

    def __post_init__(self) -> None:
        if self.attempt_number < 0:
            raise ValueError("attempt_number must be nonnegative")
        if self.max_attempts <= 0:
            raise ValueError("max_attempts must be positive")

    def transition_to(self, target: JobState, at: datetime) -> "Job":
        """Return a new Job after validating and timestamping a transition."""

        if target not in ALLOWED_TRANSITIONS[self.state]:
            raise InvalidJobTransition(f"cannot transition {self.state} to {target}")
        changes: dict[str, Any] = {"state": target, "updated_at": at}
        if target is JobState.CANCEL_REQUESTED:
            changes["cancel_requested_at"] = at
        elif target is JobState.CANCELED:
            changes["canceled_at"] = at
        elif target is JobState.QUEUED:
            changes["cancel_requested_at"] = None
            changes["canceled_at"] = None
        return replace(self, **changes)


@dataclass(frozen=True, slots=True)
class JobAttempt:
    """One leased execution attempt for a stable logical Job."""

    attempt_id: str
    job_id: str
    attempt_number: int
    worker_id: str
    trace_id: str
    started_at: datetime
    finished_at: datetime | None = None
    outcome: str | None = None
    error: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class JobEvent:
    """Persisted, monotonically identified event used for REST/SSE progress."""

    event_id: int | None
    event_type: str
    batch_id: str
    occurred_at: datetime
    payload: Mapping[str, Any]
    job_id: str | None = None
    schema_version: str = "prism.job-event/1"


@dataclass(frozen=True, slots=True)
class TaskMessage:
    """Small outbox command; payloads reference artifacts instead of embedding them."""

    message_id: str
    message_type: str
    batch_id: str
    job_id: str
    payload: Mapping[str, Any]
    available_at: datetime
