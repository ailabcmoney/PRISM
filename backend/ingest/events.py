"""chat_log.py 需要的最小型別集合。

從舊 backend/domain/model.py 抽出，只保留 audience event 相關的部分。
時間在這一層仍是 integer milliseconds（parser 的原生單位）；
轉成 domain 的秒是 Phase 2 的事。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math


class DomainValidationError(ValueError):
    """輸入違反不變量。"""


def _require_id(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise DomainValidationError(f"{field_name} must be a non-empty string")


def _require_finite(value: float, field_name: str) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise DomainValidationError(f"{field_name} must be a finite number")


class AudienceEventKind(str, Enum):
    CHAT = "chat"
    GIFT = "gift"
    VIEWERS = "viewers"
    STICKER = "sticker"
    SYSTEM = "system"


@dataclass(frozen=True, slots=True)
class AudienceEvent:
    event_id: str
    at_ms: int
    kind: AudienceEventKind
    author: str | None = None
    text: str | None = None
    gift_name: str | None = None
    gift_units: int = 0
    gift_value: float | None = None
    confidence: float = 1.0

    def __post_init__(self) -> None:
        _require_id(self.event_id, "event_id")
        if not isinstance(self.at_ms, int) or isinstance(self.at_ms, bool) or self.at_ms < 0:
            raise DomainValidationError("audience event at_ms must be a non-negative integer")
        if not isinstance(self.kind, AudienceEventKind):
            raise DomainValidationError("audience event kind is invalid")
        if (
            not isinstance(self.gift_units, int)
            or isinstance(self.gift_units, bool)
            or self.gift_units < 0
        ):
            raise DomainValidationError("gift_units must be a non-negative integer")
        if self.gift_value is not None:
            _require_finite(self.gift_value, "gift_value")
            if self.gift_value < 0:
                raise DomainValidationError("gift_value cannot be negative")
        _require_finite(self.confidence, "confidence")
        if not 0.0 <= self.confidence <= 1.0:
            raise DomainValidationError("confidence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class ChatLogReadResult:
    locator: str
    format: str
    content_sha256: str
    record_count: int
    events: tuple[AudienceEvent, ...]
    alignment_method: str = "embedded-relative-timestamp"
    alignment_offset_ms: int = 0
    time_origin: str | None = None
    warnings: tuple[str, ...] = ()
