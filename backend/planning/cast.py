"""卡司推斷：從逐字稿 + 留言交叉，推「這場有幾個人、各叫什麼」。

名字主要活在留言/送禮裡（觀眾稱呼、送禮對象），逐字稿給脈絡。這裡只放無副作用的
資料模型、留言摘要與 LLM 回應驗證；prompt 與 LLM 往返在 llm/agents/cast_scout.py。
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel

from backend.ingest.events import AudienceEvent, AudienceEventKind

_ROLES = ("host", "guest", "unknown")


class Person(BaseModel):
    name: str
    aliases: list[str] = []
    role: Literal["host", "guest", "unknown"] = "unknown"
    evidence: str = ""


class Cast(BaseModel):
    count: int
    people: list[Person] = []


FALLBACK_CAST = Cast(count=1, people=[Person(name="主播", role="host")])


def chat_digest(
    events: Sequence[AudienceEvent], top_n: int = 40, max_chars: int = 2500
) -> str:
    """留言熱門詞摘要：完全重複的訊息計次，取最高頻前 top_n 行（×次數 訊息）。

    重複最多的通常就是稱呼、迷因、送禮句——名字與梗都在裡面，又不用把整場塞進 prompt。
    """
    texts = [
        e.text.strip()
        for e in events
        if e.kind == AudienceEventKind.CHAT and e.text and e.text.strip()
    ]
    if not texts:
        return "（無留言）"
    lines = [f"×{n} {msg}" for msg, n in Counter(texts).most_common(top_n)]
    return "\n".join(lines)[:max_chars]


def parse_cast(result: dict) -> Cast:
    """LLM 回應 → Cast；驗證/去重/降級。解析不出名字 → FALLBACK_CAST。"""
    raw = result.get("people")
    if not isinstance(raw, list) or not raw:
        return FALLBACK_CAST

    people: list[Person] = []
    seen: set[str] = set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        if not name or name in seen:
            continue
        seen.add(name)
        role = item.get("role")
        role = role if role in _ROLES else "unknown"
        aliases = [str(a).strip() for a in (item.get("aliases") or []) if str(a).strip()]
        people.append(
            Person(
                name=name[:30],
                aliases=aliases[:5],
                role=role,
                evidence=str(item.get("evidence", "")).strip()[:120],
            )
        )
    if not people:
        return FALLBACK_CAST

    raw_count = result.get("count")
    llm_count = int(raw_count) if isinstance(raw_count, (int, float)) else 0
    return Cast(count=max(llm_count, len(people)), people=people)
