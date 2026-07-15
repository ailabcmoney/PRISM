"""clip 的內容指紋。同內容（不論鍵序）→ 同 hash → 同成品 key：
去重判斷、CDN 快取鍵、與「改動即換 URL」三件事共用這一個機制。"""
from __future__ import annotations

import hashlib
import json


def clip_hash(data: dict) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def render_key(clip_id: str, digest: str) -> str:
    return f"renders/{clip_id}/{digest}.mp4"
