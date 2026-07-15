"""花字 collision-aware 擺位：每個漂浮花字看畫面挑格，避開字幕/標題/同時段其他花字/人臉。

複用貼圖 placement 的抽幀 + 九宮格 LLM + ZONE_XY（中上=標題、正下=字幕 兩格由 prompt
保留）；只調 tr-fancy 軌的花字。_fancy_items 給的是 deterministic 飄移位置（可能壓到臉），
這裡用畫面判斷覆蓋成避臉的格。任何一步失敗 → 保留原位，不擋出片。
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from backend.domain.clip import Clip, TextItem
from backend.domain.timeline import build_spans, program_to_source
from backend.planning.placement import STICKER_ZONES, ZONE_XY, PlaceLLM, _extract_frame


def _fancy_items(clip: Clip) -> list[TextItem]:
    tr = next((t for t in clip.tracks if t.id == "tr-fancy"), None)
    return list(tr.items) if tr else []


def _overlaps(a: TextItem, b: TextItem) -> bool:
    return a.start < b.end and b.start < a.end


def _farthest_safe(avail: set[str]) -> str:
    """降級：可用格挑一個（偏好角落，離人臉常在的中央遠）。"""
    for z in ("右下", "左下", "右上", "左上", "右中", "左中", "正中"):
        if z in avail:
            return z
    return "正中"


def place_fancy_texts(clip: Clip, video: Path, place: PlaceLLM) -> list[str]:
    """就地調整 tr-fancy 花字 x/y，避開字幕/標題/同時段其他花字/人臉。回 warnings。"""
    fancies = sorted(_fancy_items(clip), key=lambda i: i.start)
    if not fancies:
        return []
    spans = build_spans(clip.segments)
    warnings: list[str] = []
    placed: list[tuple[TextItem, str]] = []

    with tempfile.TemporaryDirectory() as td:
        for it in fancies:
            occupied = {z for other, z in placed if _overlaps(it, other)}
            avail = STICKER_ZONES - occupied or STICKER_ZONES  # 全被佔（罕見）→ 放寬，至少避臉

            desc = f"{it.text}（爆點花字，畫面中央蹦出的大字）"
            if occupied:
                desc += "，避開這幾格（同時段已有其他花字）：" + "、".join(sorted(occupied))

            src_t = program_to_source(spans, it.start)
            frame = (
                _extract_frame(video, src_t, Path(td) / f"{it.id}.jpg")
                if src_t is not None
                else None
            )
            zone = None
            if frame is not None:
                try:
                    z = place(frame.read_bytes(), desc).strip()
                    if z in avail:
                        zone = z
                except Exception as exc:  # noqa: BLE001 — LLM 失敗不擋出片
                    warnings.append(f"花字「{it.text}」版位判斷失敗（{type(exc).__name__}）")
            if zone is None:
                zone = _farthest_safe(avail)
                warnings.append(f"花字「{it.text}」用降級安全格 {zone}")
            it.x, it.y = ZONE_XY[zone]
            placed.append((it, zone))
    return warnings
