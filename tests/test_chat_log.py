import csv
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import tempfile
import unittest

from backend.adapters.chat_log import AutoDetectChatLogReader
from backend.domain.model import AudienceEventKind


class AutoDetectChatLogReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.reader = AutoDetectChatLogReader()

    def test_reads_clark_commentlog_jsonl(self) -> None:
        path = self.root / "comments.jsonl"
        records = [
            {
                "seq": 1,
                "video_time_s": 1.25,
                "type": "chat",
                "user": "viewer",
                "text": "哈哈哈",
                "confidence": 0.9,
            },
            {
                "seq": 2,
                "video_time_s": 2,
                "type": "system",
                "text": "system message",
            },
        ]
        path.write_text(
            "\n".join(json.dumps(item, ensure_ascii=False) for item in records),
            encoding="utf-8",
        )

        result = self.reader.read(str(path))

        self.assertEqual("clark-commentlog-jsonl", result.format)
        self.assertEqual(2, result.record_count)
        self.assertEqual(2, len(result.events))
        self.assertEqual(1_250, result.events[0].at_ms)
        self.assertEqual(AudienceEventKind.CHAT, result.events[0].kind)
        self.assertEqual("embedded-relative-timestamp", result.alignment_method)

    def test_reads_anri_normalized_event_json(self) -> None:
        path = self.root / "events.json"
        path.write_text(
            json.dumps(
                {
                    "events": [
                        {
                            "t": 12.345,
                            "type": "gift",
                            "user": "fan",
                            "gift": "rocket",
                            "value": 100,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )

        result = self.reader.read(str(path))

        self.assertEqual("normalized-events-json", result.format)
        self.assertEqual(12_345, result.events[0].at_ms)
        self.assertEqual(AudienceEventKind.GIFT, result.events[0].kind)
        self.assertEqual("rocket", result.events[0].gift_name)

    def test_uses_video_end_and_duration_instead_of_room_created_as_origin(self) -> None:
        path = self.root / "lang-live.csv"
        origin = datetime(2026, 6, 17, 11, 24, tzinfo=timezone.utc)
        origin_ms = int(origin.timestamp() * 1000)
        payloads = [
            {
                "time": "2026-06-17T11:24:00.000Z",
                "msg": "onRoomCreated",
                "live_id": "live-1",
            },
            {
                "time": "2026-06-17T11:24:01.250Z",
                "msg": "msg",
                "live_id": "live-1",
                "c": {
                    "at": origin_ms + 1_250,
                    "type": 0,
                    "name": "viewer",
                    "msg": "太強了",
                },
            },
            {
                "time": "2026-06-17T11:24:10.000Z",
                "msg": "owner_leave",
                "live_id": "live-1",
            },
            {
                "time": "2026-06-17T11:24:09.000Z",
                "msg": "duration",
                "live_id": "live-1",
            },
        ]
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=["@timestamp", "message", "msg"])
        writer.writeheader()
        for payload in payloads:
            writer.writerow(
                {
                    "@timestamp": "unused",
                    "message": json.dumps(payload, ensure_ascii=False),
                    "msg": payload["msg"],
                }
            )
        path.write_text(buffer.getvalue(), encoding="utf-8")

        result = self.reader.read(str(path), video_duration_ms=8_000)

        self.assertEqual("lang-live-kibana-csv", result.format)
        self.assertEqual("owner_leave-minus-video-duration", result.alignment_method)
        self.assertEqual(2_000, result.alignment_offset_ms)
        self.assertEqual("2026-06-17T11:24:02Z", result.time_origin)
        self.assertEqual(4, result.record_count)
        self.assertEqual(0, len(result.events))

    def test_maps_lang_live_chat_into_video_time(self) -> None:
        path = self.root / "aligned.csv"
        origin = datetime(2026, 6, 17, 11, 24, tzinfo=timezone.utc)
        origin_ms = int(origin.timestamp() * 1000)
        payloads = [
            {"time": "2026-06-17T11:24:00.000Z", "msg": "onRoomCreated"},
            {
                "time": "2026-06-17T11:24:03.250Z",
                "msg": "msg",
                "c": {
                    "at": origin_ms + 3_250,
                    "type": 0,
                    "name": "viewer",
                    "msg": "太強了",
                },
            },
            {"time": "2026-06-17T11:24:10.000Z", "msg": "owner_leave"},
        ]
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=["@timestamp", "message", "msg"])
        writer.writeheader()
        for payload in payloads:
            writer.writerow(
                {
                    "@timestamp": "unused",
                    "message": json.dumps(payload, ensure_ascii=False),
                    "msg": payload["msg"],
                }
            )
        path.write_text(buffer.getvalue(), encoding="utf-8")

        result = self.reader.read(str(path), video_duration_ms=8_000)

        self.assertEqual(1, len(result.events))
        self.assertEqual(1_250, result.events[0].at_ms)
        self.assertEqual("太強了", result.events[0].text)


if __name__ == "__main__":
    unittest.main()
