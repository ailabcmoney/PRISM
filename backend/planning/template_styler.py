"""模板重包裝引擎：dcut 模板 → clip 的濾鏡/字幕樣式/標題花字。純函式、冪等。

只重包裝：segments / 貼圖 / 特效 / 漂浮花字 / highlight spans 一律不動——
那些是內容驅動的。標題「文字」的語氣重寫由 Stylist agent 負責（retitle 收尾）。
"""
from __future__ import annotations

import re

from backend.catalog.ai_templates import AiTemplate
from backend.catalog.filters import load_filters
from backend.domain.clip import Clip, FilterItem, Track
from backend.planning.to_clip import _fit_title

SIZE_TO_FONT = {"S": 44, "M": 52, "L": 64, "XL": 76}
STROKE_WIDTH = 3
TITLE_MAX = 20  # clip.title 的上限（headline 另經 _fit_title 截 14）

_HEX6 = re.compile(r"^#[0-9a-fA-F]{6}$")
_RGBA = re.compile(r"^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")


def _stroke_hex(stroke: str | None) -> str | None:
    """hex 直接用；rgba 捨 alpha 轉 hex；解析不出 → None（不套描邊）。"""
    if not stroke:
        return None
    s = stroke.strip()
    if _HEX6.match(s):
        return s.lower()
    m = _RGBA.match(s)
    if m:
        r, g, b = (min(255, int(x)) for x in m.groups())
        return f"#{r:02x}{g:02x}{b:02x}"
    return None


def _caption_y(position: str) -> float:
    """dcut position → 字幕中心 y（0..100）。值域見 spec §3.1。"""
    if "lower" in position:
        return 85.0
    if "upper" in position:
        return 25.0
    if "center" in position:
        return 55.0
    return 85.0


def apply_template(clip: Clip, template: AiTemplate) -> tuple[Clip, list[str]]:
    warnings: list[str] = []
    total = clip.program_duration()
    tracks = [t.model_copy(deep=True) for t in clip.tracks]

    # 1. 色調濾鏡：換第一條非 rhythm 的 filter 軌；沒有就建 tr-filter
    if template.look_filter in {f.id for f in load_filters()}:
        item = FilterItem(id="flt0", kind="filter", start=0.0, end=total, filter_id=template.look_filter)
        color = next((t for t in tracks if t.kind == "filter" and t.id != "tr-rhythm"), None)
        if color is None:
            tracks.append(Track(id="tr-filter", kind="filter", items=[item]))
        else:
            color.items = [item]
    else:
        warnings.append(f"模板濾鏡 {template.look_filter} 不在目錄，保留原濾鏡")

    # 2. 節奏濾鏡：獨立 tr-rhythm 軌（渲染端同 kind 多軌已串接，見 filtergraph._track）
    if template.look_rhythm:
        item = FilterItem(id="rhy0", kind="filter", start=0.0, end=total, filter_id=template.look_rhythm)
        rhythm = next((t for t in tracks if t.id == "tr-rhythm"), None)
        if rhythm is None:
            tracks.append(Track(id="tr-rhythm", kind="filter", items=[item]))
        else:
            rhythm.items = [item]

    # 3. 標題花字模板（軌或 item 不存在 → 跳過，不補建）
    headline = next((t for t in tracks if t.id == "tr-headline"), None)
    if headline is not None and headline.items and headline.items[0].kind == "text":
        h = headline.items[0]
        h.style = h.style.model_copy(update={"template_id": template.caption.fx_id})

    # 4. 字幕純樣式：不動 template_id（套了花字模板 highlight spans 會失效）
    caption = next((t for t in tracks if t.id == "tr-caption"), None)
    if caption is not None:
        stroke = _stroke_hex(template.caption.stroke)
        y = _caption_y(template.caption.position)
        size = SIZE_TO_FONT.get(template.caption.size, 52)
        for it in caption.items:
            if it.kind != "text":
                continue
            it.y = y
            it.style = it.style.model_copy(update={
                "color": template.caption.fill,
                "stroke_color": stroke if stroke else it.style.stroke_color,
                "stroke_width": STROKE_WIDTH if stroke else 0,
                "font_size": size,
            })

    return clip.model_copy(update={"tracks": tracks}), warnings


def retitle(clip: Clip, title: str) -> Clip:
    """換 clip.title 並同步 tr-headline 標題文字（_fit_title 截 14 字）。"""
    tracks = []
    for t in clip.tracks:
        if t.id == "tr-headline" and t.items and t.items[0].kind == "text":
            first = t.items[0].model_copy(update={"text": _fit_title(title)})
            tracks.append(t.model_copy(update={"items": [first, *t.items[1:]]}))
        else:
            tracks.append(t)
    return clip.model_copy(update={"title": title[:TITLE_MAX], "tracks": tracks})
