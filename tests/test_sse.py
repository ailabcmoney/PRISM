"""SSE encoding, replay cursor, reconnect, and resync contract tests."""

from dataclasses import replace
from datetime import datetime, timezone
import unittest

import httpx

from backend.api.app import create_app
from backend.api.sse import encode_event, encode_heartbeat, select_cursor
from backend.application.create_batch import CreateBatchCommand
from backend.application.register_source import RegisterSourceCommand
from backend.application.stream_events import StreamBatchEvents
from backend.domain.jobs import JobEvent
from tests.foundation_fakes import InMemoryEventReader, make_api_container


NOW = datetime(2026, 7, 14, tzinfo=timezone.utc)


def event(event_id: int, batch_id: str = "batch-1") -> JobEvent:
    return JobEvent(
        event_id=event_id,
        event_type="variant.progress",
        batch_id=batch_id,
        job_id="job-1",
        occurred_at=NOW,
        payload={"state": "running", "progress": {"completed": event_id, "total": 3}},
    )


class SseContractTests(unittest.IsolatedAsyncioTestCase):
    def test_last_event_id_header_wins_over_after_query(self) -> None:
        self.assertEqual(12, select_cursor(after=3, last_event_id="12"))
        self.assertEqual(3, select_cursor(after=3, last_event_id=None))
        with self.assertRaises(ValueError):
            select_cursor(after=0, last_event_id="not-an-integer")
        with self.assertRaises(ValueError):
            select_cursor(after=-1, last_event_id=None)

    def test_encoding_has_id_event_retry_and_single_line_json_data(self) -> None:
        frame = encode_event(event(7), retry_ms=3_000).decode("utf-8")
        self.assertTrue(
            frame.startswith(
                "id: 7\nevent: variant.progress\nretry: 3000\ndata: "
            )
        )
        self.assertTrue(frame.endswith("\n\n"))
        self.assertNotIn("\n", frame.split("data: ", 1)[1].removesuffix("\n\n"))
        self.assertEqual(b": heartbeat\n\n", encode_heartbeat())

    async def test_replay_returns_only_events_after_cursor(self) -> None:
        reader = InMemoryEventReader(events=(event(1), event(2), event(3)))
        page = await StreamBatchEvents(reader).read_page(
            "batch-1", after=1, limit=100
        )
        self.assertEqual((2, 3), tuple(item.event_id for item in page.events))
        self.assertEqual(3, page.current_cursor)
        self.assertFalse(page.resync_required)

    async def test_retention_gap_or_ahead_cursor_requires_rest_resync(self) -> None:
        reader = InMemoryEventReader(
            events=(event(10), event(11), event(12)),
            earliest=10,
            latest=12,
        )
        behind = await StreamBatchEvents(reader).read_page(
            "batch-1", after=4, limit=100
        )
        ahead = await StreamBatchEvents(reader).read_page(
            "batch-1", after=20, limit=100
        )
        self.assertTrue(behind.resync_required)
        self.assertTrue(ahead.resync_required)
        self.assertEqual(12, behind.current_cursor)
        self.assertEqual((), behind.events)


class SseHttpTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        base_container = make_api_container()
        source = await base_container.register_source.execute(
            RegisterSourceCommand("file:///tmp/source.mp4"),
            idempotency_key="sse-source",
        )
        batch = await base_container.create_batch.execute(
            CreateBatchCommand(source.source_media_id),
            idempotency_key="sse-batch",
        )
        events = tuple(event(item, batch.batch_id) for item in (1, 2, 3))
        reader = InMemoryEventReader(events=events, terminal=True)
        container = replace(
            base_container,
            event_stream=StreamBatchEvents(reader),
        )
        self.batch_id = batch.batch_id
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(container)),
            base_url="http://test",
        )
        self.addAsyncCleanup(self.client.aclose)

    async def test_initial_replay_has_ordered_unique_ids_and_stream_headers(self) -> None:
        response = await self.client.get(
            f"/v1/generation-batches/{self.batch_id}/events?after=0"
        )
        self.assertEqual(200, response.status_code, response.text)
        self.assertTrue(response.headers["content-type"].startswith("text/event-stream"))
        self.assertEqual("no-cache, no-transform", response.headers["cache-control"])
        self.assertEqual("no", response.headers["x-accel-buffering"])
        self.assertEqual(["1", "2", "3"], self.event_ids(response.text))

    async def test_last_event_id_reconnect_header_wins_over_query(self) -> None:
        response = await self.client.get(
            f"/v1/generation-batches/{self.batch_id}/events?after=0",
            headers={"Last-Event-ID": "1"},
        )
        self.assertEqual(["2", "3"], self.event_ids(response.text))

    async def test_expired_cursor_emits_resync_required_then_closes(self) -> None:
        response = await self.client.get(
            f"/v1/generation-batches/{self.batch_id}/events?after=0",
            headers={"Last-Event-ID": "99"},
        )
        self.assertIn("event: resync_required", response.text)
        self.assertIn('"currentCursor":3', response.text)

    @staticmethod
    def event_ids(payload: str) -> list[str]:
        return [line.removeprefix("id: ") for line in payload.splitlines() if line.startswith("id: ")]


if __name__ == "__main__":
    unittest.main()
