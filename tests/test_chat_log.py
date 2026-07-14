"""Lang Live Kibana CSV parser。

這支 parser 是三個專案裡唯一讀得懂 ~/langlive-hackathon-data/*_log.csv 的程式碼。
它的真實格式（見 backend/ingest/chat_log.py::_lang_live_csv）：

  CSV 欄位            @timestamp / message / msg
  message             一坨 JSON 字串，裡面混雜大量系統事件
  display chat        payload["msg"] == "msg" 且 payload["c"]["type"] == 0
  chat 內容           payload["c"]["msg"]
  chat 作者           payload["c"]["name"]
  chat 時間           payload["c"]["at"]（epoch 毫秒）
  時間對齊            影片 0ms = owner_leave - 影片長度；另需 onRoomCreated 當 room origin
"""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from backend.ingest.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.ingest.events import AudienceEventKind

FIXTURE = Path(__file__).parent / "fixtures" / "langlive_sample.csv"

ROOM_CREATED = "2026-06-17T13:00:00.000Z"
OWNER_LEAVE = "2026-06-17T13:01:00.000Z"
VIDEO_DURATION_MS = 60_000  # 影片 0ms 因此落在 13:00:00


def _epoch_ms(iso: str) -> int:
    return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000)


def _chat(iso: str, text: str, author: str) -> dict:
    return {
        "msg": "msg",
        "time": iso,
        "c": {"type": 0, "at": _epoch_ms(iso), "msg": text, "name": author},
    }


def _write_csv(path: Path, payloads: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["@timestamp", "message", "msg"])
        writer.writeheader()
        for p in payloads:
            writer.writerow(
                {
                    "@timestamp": "",
                    "message": json.dumps(p, ensure_ascii=False),
                    "msg": p.get("msg", ""),
                }
            )


def test_csv_without_owner_leave_is_rejected(tmp_path):
    """沒有 owner_leave 就無法把絕對 UTC 推回影片時間。必須明確報錯，不得用猜的。"""
    path = tmp_path / "no_leave.csv"
    _write_csv(path, [
        {"msg": "onRoomCreated", "time": ROOM_CREATED},
        _chat("2026-06-17T13:00:30.000Z", "笑死", "阿明"),
    ])
    with pytest.raises(ChatLogFormatError, match="owner_leave"):
        AutoDetectChatLogReader().read(path, video_duration_ms=VIDEO_DURATION_MS)


def test_csv_without_room_created_is_rejected(tmp_path):
    path = tmp_path / "no_room.csv"
    _write_csv(path, [
        {"msg": "owner_leave", "time": OWNER_LEAVE},
        _chat("2026-06-17T13:00:30.000Z", "笑死", "阿明"),
    ])
    with pytest.raises(ChatLogFormatError, match="onRoomCreated"):
        AutoDetectChatLogReader().read(path, video_duration_ms=VIDEO_DURATION_MS)


def test_display_chat_is_aligned_to_video_time(tmp_path):
    """影片 0ms = owner_leave - 影片長度。13:00:30 的留言 → 影片 30000ms。"""
    path = tmp_path / "aligned.csv"
    _write_csv(path, [
        {"msg": "onRoomCreated", "time": ROOM_CREATED},
        {"msg": "owner_leave", "time": OWNER_LEAVE},
        _chat("2026-06-17T13:00:30.000Z", "笑死", "阿明"),
    ])

    result = AutoDetectChatLogReader().read(path, video_duration_ms=VIDEO_DURATION_MS)

    assert result.format == "lang-live-kibana-csv"
    assert result.alignment_method == "owner_leave-minus-video-duration"
    chats = [e for e in result.events if e.kind is AudienceEventKind.CHAT]
    assert len(chats) == 1
    assert chats[0].at_ms == 30_000
    assert chats[0].text == "笑死"
    assert chats[0].author == "阿明"


def test_system_log_noise_is_ignored(tmp_path):
    """真實的 Kibana log 混了大量系統事件（relation_pfid_notmatch 之類），
    只有 msg=="msg" 且 c.type==0 的 display chat 算數。"""
    path = tmp_path / "noisy.csv"
    _write_csv(path, [
        {"msg": "onRoomCreated", "time": ROOM_CREATED},
        {"msg": "owner_leave", "time": OWNER_LEAVE},
        {"msg": "relation_pfid_notmatch", "time": "2026-06-17T13:00:10.000Z", "pfid": 6851482},
        {"msg": "heartbeat", "time": "2026-06-17T13:00:20.000Z"},
        _chat("2026-06-17T13:00:30.000Z", "笑死", "阿明"),
        # c.type != 0 的不是 display chat（例如系統廣播）
        {"msg": "msg", "time": "2026-06-17T13:00:40.000Z",
         "c": {"type": 5, "at": _epoch_ms("2026-06-17T13:00:40.000Z"), "msg": "系統公告"}},
    ])

    result = AutoDetectChatLogReader().read(path, video_duration_ms=VIDEO_DURATION_MS)

    assert len(result.events) == 1
    assert result.events[0].text == "笑死"
    assert result.record_count == 6  # 全部的列都算進 record_count
    assert any("Ignored 5 record" in w for w in result.warnings)


def test_chat_before_the_video_starts_is_dropped(tmp_path):
    """開播前（影片 0ms 之前）的留言不屬於這支影片。"""
    path = tmp_path / "early.csv"
    _write_csv(path, [
        {"msg": "onRoomCreated", "time": "2026-06-17T12:55:00.000Z"},
        {"msg": "owner_leave", "time": OWNER_LEAVE},
        _chat("2026-06-17T12:56:00.000Z", "還沒開始", "早鳥"),  # 影片 0ms 之前
        _chat("2026-06-17T13:00:30.000Z", "笑死", "阿明"),
    ])

    result = AutoDetectChatLogReader().read(path, video_duration_ms=VIDEO_DURATION_MS)

    assert [e.text for e in result.events] == ["笑死"]
    assert any("before the room-created origin" in w for w in result.warnings)


def test_real_langlive_csv_parses_without_crashing():
    """真實 Kibana CSV 的前 200 行。可能沒有 onRoomCreated/owner_leave（它們在檔案頭尾），
    那樣會明確報 ChatLogFormatError —— 那是正確行為，不是 bug。
    重點是：不得拋出非預期的例外。"""
    try:
        result = AutoDetectChatLogReader().read(FIXTURE, video_duration_ms=4_438_633)
    except ChatLogFormatError:
        return
    assert result.format == "lang-live-kibana-csv"
    assert result.record_count > 0
