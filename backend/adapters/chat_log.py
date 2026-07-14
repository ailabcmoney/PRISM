"""Normalize Clark JSONL and Anri-style event JSON into audience events."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import io
import json
from pathlib import Path
import re
from typing import Any

from backend.application.generate_project import ChatLogReadResult
from backend.domain.model import AudienceEvent, AudienceEventKind, DomainValidationError


class ChatLogFormatError(ValueError):
    pass


_KIND_ALIASES = {
    "chat": AudienceEventKind.CHAT,
    "msg": AudienceEventKind.CHAT,
    "message": AudienceEventKind.CHAT,
    "comment": AudienceEventKind.CHAT,
    "gift": AudienceEventKind.GIFT,
    "viewers": AudienceEventKind.VIEWERS,
    "viewer": AudienceEventKind.VIEWERS,
    "sticker": AudienceEventKind.STICKER,
    "system": AudienceEventKind.SYSTEM,
}
_TIMECODE = re.compile(r"^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$")


class AutoDetectChatLogReader:
    def read(
        self,
        locator: str,
        *,
        video_duration_ms: int | None = None,
    ) -> ChatLogReadResult:
        path = Path(locator).expanduser()
        if not path.exists():
            raise ChatLogFormatError(f"chat log does not exist: {path}")
        if not path.is_file():
            raise ChatLogFormatError(f"chat log is not a file: {path}")
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise ChatLogFormatError("chat log must be UTF-8 encoded") from exc

        if path.suffix.lower() == ".csv":
            if video_duration_ms is None or video_duration_ms <= 0:
                raise ChatLogFormatError(
                    "Lang Live CSV alignment requires a positive video_duration_ms"
                )
            return self._lang_live_csv(path, raw, text, video_duration_ms)

        records, source_format = self._records(text, path.suffix.lower())
        events: list[AudienceEvent] = []
        warnings: list[str] = []
        used_ids: set[str] = set()
        for index, record in enumerate(records, start=1):
            try:
                normalized = self._event(record, index, used_ids)
            except (DomainValidationError, InvalidOperation, TypeError, ValueError) as exc:
                raise ChatLogFormatError(f"invalid chat log record {index}: {exc}") from exc
            if normalized is None:
                raw_kind = record.get("type", record.get("kind", "<missing>"))
                warnings.append(f"Ignored record {index} with unsupported event type {raw_kind!r}.")
                continue
            if normalized.at_ms < 0:
                warnings.append(f"Ignored record {index} with a negative timestamp.")
                continue
            events.append(normalized)

        events.sort(key=lambda event: (event.at_ms, event.event_id))
        return ChatLogReadResult(
            locator=str(path.resolve()),
            format=source_format,
            content_sha256=hashlib.sha256(raw).hexdigest(),
            record_count=len(records),
            events=tuple(events),
            alignment_method="embedded-relative-timestamp",
            warnings=tuple(warnings),
        )

    def _lang_live_csv(
        self,
        path: Path,
        raw: bytes,
        text: str,
        video_duration_ms: int,
    ) -> ChatLogReadResult:
        try:
            rows = list(csv.DictReader(io.StringIO(text)))
        except csv.Error as exc:
            raise ChatLogFormatError(f"invalid CSV chat log: {exc}") from exc
        if not rows or "message" not in rows[0]:
            raise ChatLogFormatError("Lang Live CSV must contain a message column")

        decoded: list[tuple[int, Mapping[str, Any]]] = []
        for index, row in enumerate(rows, start=1):
            try:
                payload = json.loads(row.get("message", ""))
            except json.JSONDecodeError as exc:
                raise ChatLogFormatError(
                    f"invalid JSON in CSV message column at record {index}: {exc.msg}"
                ) from exc
            if not isinstance(payload, Mapping):
                raise ChatLogFormatError(f"CSV message at record {index} must be a JSON object")
            decoded.append((index, payload))

        room_origins = [
            self._absolute_datetime(payload.get("time"))
            for _, payload in decoded
            if payload.get("msg") == "onRoomCreated" and payload.get("time")
        ]
        if not room_origins:
            raise ChatLogFormatError(
                "Lang Live CSV has no onRoomCreated event for video-time alignment"
            )
        room_origin = min(room_origins)
        owner_leaves = [
            self._absolute_datetime(payload.get("time"))
            for _, payload in decoded
            if payload.get("msg") == "owner_leave" and payload.get("time")
        ]
        if not owner_leaves:
            raise ChatLogFormatError(
                "Lang Live CSV has no owner_leave event for video-time alignment"
            )
        video_end = max(owner_leaves)
        video_origin = video_end - timedelta(milliseconds=video_duration_ms)
        alignment_offset_ms = round((video_origin - room_origin).total_seconds() * 1000)
        used_ids: set[str] = set()
        events: list[AudienceEvent] = []
        ignored_before_origin = 0
        for index, payload in decoded:
            if payload.get("msg") != "msg":
                continue
            content = payload.get("c")
            if not isinstance(content, Mapping):
                continue
            if content.get("type", 0) != 0:
                continue

            absolute_time = self._content_datetime(content, payload)
            at_ms = round((absolute_time - video_origin).total_seconds() * 1000)
            if at_ms < 0:
                ignored_before_origin += 1
                continue
            raw_id = content.get("at", f"row-{index}")
            event_id = f"event.lang-live-{raw_id}"
            if event_id in used_ids:
                event_id = f"{event_id}-{index}"
            used_ids.add(event_id)
            try:
                events.append(
                    AudienceEvent(
                        event_id=event_id,
                        at_ms=at_ms,
                        kind=AudienceEventKind.CHAT,
                        author=self._optional_text(content.get("name")),
                        text=self._optional_text(content.get("msg")),
                        confidence=1.0,
                    )
                )
            except DomainValidationError as exc:
                raise ChatLogFormatError(f"invalid Lang Live chat at record {index}: {exc}") from exc

        events.sort(key=lambda event: (event.at_ms, event.event_id))
        ignored_count = len(rows) - len(events)
        warnings = [
            f"Ignored {ignored_count} record(s) that did not become in-video display chat events.",
            (
                "Aligned Lang Live timestamps with owner_leave - video duration "
                f"({alignment_offset_ms}ms after onRoomCreated)."
            ),
        ]
        if ignored_before_origin:
            warnings.append(
                f"Ignored {ignored_before_origin} chat event(s) before the room-created origin."
            )
        return ChatLogReadResult(
            locator=str(path.resolve()),
            format="lang-live-kibana-csv",
            content_sha256=hashlib.sha256(raw).hexdigest(),
            record_count=len(rows),
            events=tuple(events),
            alignment_method="owner_leave-minus-video-duration",
            alignment_offset_ms=alignment_offset_ms,
            time_origin=video_origin.isoformat().replace("+00:00", "Z"),
            warnings=tuple(warnings),
        )

    @staticmethod
    def _absolute_datetime(value: object) -> datetime:
        if not value:
            raise ChatLogFormatError("missing absolute event time")
        try:
            parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except ValueError as exc:
            raise ChatLogFormatError(f"invalid absolute event time {value!r}") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)

    def _content_datetime(
        self,
        content: Mapping[str, Any],
        payload: Mapping[str, Any],
    ) -> datetime:
        epoch_ms = content.get("at")
        if epoch_ms is not None:
            try:
                return datetime.fromtimestamp(float(epoch_ms) / 1000, tz=timezone.utc)
            except (OverflowError, TypeError, ValueError) as exc:
                raise ChatLogFormatError(f"invalid Lang Live content timestamp {epoch_ms!r}") from exc
        return self._absolute_datetime(payload.get("time"))

    def _records(self, text: str, suffix: str) -> tuple[list[Mapping[str, Any]], str]:
        stripped = text.strip()
        if not stripped:
            return [], "empty-json-log"
        if suffix == ".jsonl":
            return self._json_lines(stripped), "clark-commentlog-jsonl"
        try:
            payload = json.loads(stripped)
        except json.JSONDecodeError:
            return self._json_lines(stripped), "generic-event-jsonl"

        if isinstance(payload, Mapping):
            if "events" in payload:
                records = payload["events"]
                source_format = "normalized-events-json"
            else:
                records = [payload]
                source_format = "single-event-json"
        elif isinstance(payload, list):
            records = payload
            source_format = "event-list-json"
        else:
            raise ChatLogFormatError("chat log JSON must be an object, event list, or JSONL")
        return self._ensure_records(records), source_format

    def _json_lines(self, text: str) -> list[Mapping[str, Any]]:
        records: list[Mapping[str, Any]] = []
        for line_number, line in enumerate(text.splitlines(), start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ChatLogFormatError(f"invalid JSON on line {line_number}: {exc.msg}") from exc
            if not isinstance(payload, Mapping):
                raise ChatLogFormatError(f"JSONL line {line_number} must contain an object")
            records.append(payload)
        return records

    @staticmethod
    def _ensure_records(value: object) -> list[Mapping[str, Any]]:
        if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
            raise ChatLogFormatError("events must be an array")
        records: list[Mapping[str, Any]] = []
        for index, item in enumerate(value, start=1):
            if not isinstance(item, Mapping):
                raise ChatLogFormatError(f"event {index} must be an object")
            records.append(item)
        return records

    def _event(
        self,
        record: Mapping[str, Any],
        index: int,
        used_ids: set[str],
    ) -> AudienceEvent | None:
        raw_kind = str(record.get("type", record.get("kind", ""))).strip().lower()
        kind = _KIND_ALIASES.get(raw_kind)
        if kind is None:
            return None
        at_ms = self._timestamp_ms(record)
        raw_id = record.get("event_id", record.get("id", record.get("seq", index)))
        event_id = f"event.log-{raw_id}"
        if event_id in used_ids:
            event_id = f"{event_id}-{index}"
        used_ids.add(event_id)

        confidence_raw = record.get("confidence", 1.0)
        confidence = 1.0 if confidence_raw is None else float(confidence_raw)
        units_raw = record.get("gift_count", 0)
        gift_units = int(units_raw or 0) if kind is AudienceEventKind.GIFT else 0
        gift_value_raw = record.get("value")
        gift_value = float(gift_value_raw) if gift_value_raw is not None else None
        return AudienceEvent(
            event_id=event_id,
            at_ms=at_ms,
            kind=kind,
            author=self._optional_text(record.get("user", record.get("author"))),
            text=self._optional_text(record.get("text")),
            gift_name=self._optional_text(record.get("gift_name", record.get("gift"))),
            gift_units=gift_units,
            gift_value=gift_value,
            confidence=confidence,
        )

    def _timestamp_ms(self, record: Mapping[str, Any]) -> int:
        for key in ("at_ms", "timestamp_ms", "time_ms"):
            if key in record and record[key] is not None:
                return self._decimal_to_ms(record[key], already_ms=True)
        for key in ("t", "video_time_s", "time_s", "timestamp"):
            if key in record and record[key] is not None:
                return self._decimal_to_ms(record[key], already_ms=False)
        timecode = record.get("timecode")
        if timecode:
            return self._timecode_ms(str(timecode))
        raise ValueError("missing timestamp (expected at_ms, t, video_time_s, or timecode)")

    @staticmethod
    def _decimal_to_ms(value: object, *, already_ms: bool) -> int:
        decimal = Decimal(str(value))
        if not decimal.is_finite():
            raise ValueError("timestamp must be finite")
        millis = decimal if already_ms else decimal * Decimal(1000)
        return int(millis.quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @staticmethod
    def _timecode_ms(value: str) -> int:
        match = _TIMECODE.fullmatch(value.strip())
        if match is None:
            raise ValueError(f"invalid timecode {value!r}")
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2))
        seconds = Decimal(match.group(3))
        if minutes >= 60 or seconds >= 60:
            raise ValueError(f"invalid timecode {value!r}")
        total = Decimal(hours * 3600 + minutes * 60) + seconds
        return int((total * Decimal(1000)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    @staticmethod
    def _optional_text(value: object) -> str | None:
        if value is None:
            return None
        text = str(value).strip()
        return text or None


# Temporary compatibility name for callers written before CSV support was added.
JsonChatLogReader = AutoDetectChatLogReader
