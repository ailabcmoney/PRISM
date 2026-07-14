"""Strict Server-Sent Events cursor and frame encoding."""

import json

from backend.domain.jobs import JobEvent


def select_cursor(*, after: int, last_event_id: str | None) -> int:
    try:
        value = int(last_event_id) if last_event_id is not None else after
    except ValueError as error:
        raise ValueError("Last-Event-ID must be a nonnegative integer") from error
    if value < 0:
        raise ValueError("event cursor cannot be negative")
    return value


def encode_event(event: JobEvent, *, retry_ms: int | None = None) -> bytes:
    if event.event_id is None:
        raise ValueError("persisted SSE event requires an event_id")
    envelope = {
        "eventId": event.event_id,
        "eventType": event.event_type,
        "batchId": event.batch_id,
        "jobId": event.job_id,
        "occurredAt": event.occurred_at.isoformat().replace("+00:00", "Z"),
        "schemaVersion": event.schema_version,
        "payload": event.payload,
    }
    lines = [f"id: {event.event_id}", f"event: {event.event_type}"]
    if retry_ms is not None:
        lines.append(f"retry: {retry_ms}")
    lines.append(
        "data: "
        + json.dumps(
            envelope,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    return ("\n".join(lines) + "\n\n").encode("utf-8")


def encode_heartbeat() -> bytes:
    return b": heartbeat\n\n"
