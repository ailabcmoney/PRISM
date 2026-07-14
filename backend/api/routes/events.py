"""Reconnectable per-Batch SSE event stream."""

import asyncio
from datetime import datetime, timezone
from time import monotonic
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from starlette.responses import StreamingResponse

from backend.api.dependencies import ApiContainer, get_container
from backend.api.sse import encode_event, encode_heartbeat, select_cursor
from backend.domain.jobs import JobEvent
from backend.observability import METRICS


router = APIRouter(tags=["events"])
Container = Annotated[ApiContainer, Depends(get_container)]


@router.get("/generation-batches/{batchId}/events")
async def stream_generation_batch_events(
    batchId: str,
    request: Request,
    container: Container,
    after: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[
        str | None, Header(alias="Last-Event-ID")
    ] = None,
) -> StreamingResponse:
    await container.queries.get_batch_snapshot(batchId)
    initial_cursor = select_cursor(
        after=after,
        last_event_id=last_event_id,
    )
    poll_seconds = container.settings.sse_poll_interval_ms / 1_000
    heartbeat_seconds = container.settings.sse_heartbeat_ms / 1_000

    async def generate():
        cursor = initial_cursor
        last_output_at = monotonic()
        METRICS.increment("sse_connections_total")
        while True:
            if await request.is_disconnected():
                return
            page = await container.event_stream.read_page(
                batchId, after=cursor, limit=100
            )
            if page.resync_required:
                METRICS.increment("sse_resync_total")
                yield encode_event(
                    JobEvent(
                        event_id=page.current_cursor,
                        event_type="resync_required",
                        batch_id=batchId,
                        occurred_at=datetime.now(timezone.utc),
                        payload={"currentCursor": page.current_cursor},
                    ),
                    retry_ms=3_000,
                )
                return
            if page.events:
                METRICS.increment("sse_replayed_events_total", len(page.events))
                for event in page.events:
                    event_id = int(event.event_id or 0)
                    if event_id <= cursor:
                        continue
                    yield encode_event(event, retry_ms=3_000)
                    cursor = event_id
                    last_output_at = monotonic()
                continue
            if await container.event_stream.is_terminal(batchId):
                return
            if monotonic() - last_output_at >= heartbeat_seconds:
                yield encode_heartbeat()
                last_output_at = monotonic()
            await asyncio.sleep(poll_seconds)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
