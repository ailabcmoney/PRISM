"""dcut AI 風格模板目錄：載入 assets/template_catalog.json，對照 filter/fx 目錄驗證與降級。

face 運鏡與字型欄位本版一律忽略（PRISM 渲染器無人臉追蹤、assets 只有 jf-openhuninn）。
"""
from __future__ import annotations

from functools import lru_cache
import json
import re

from pydantic import BaseModel

from backend.catalog.filters import load_filters
from backend.catalog.templates import load_templates
from backend.config import get_settings


class CaptionSpec(BaseModel):
    fx_family: str
    fx_id: str
    fill: str
    stroke: str | None = None
    position: str
    size: str


class AiTemplate(BaseModel):
    id: str
    name: str
    tagline: str
    angles: list[str]
    look_filter: str
    look_rhythm: str | None
    caption: CaptionSpec
    copy_tone: str
    pacing: str


_TONE_RE = re.compile(r"【文案語氣】(.+?)(?:【|$)", re.S)


def _copy_tone(prompt: str, tagline: str) -> str:
    m = _TONE_RE.search(prompt)
    return m.group(1).strip() if m else tagline


@lru_cache
def load_ai_templates() -> tuple[AiTemplate, ...]:
    raw = json.loads(get_settings().template_catalog_path.read_text(encoding="utf-8"))
    filter_ids = {f.id for f in load_filters()}
    fx_ids = {t.id for t in load_templates()}
    family_first: dict[str, str] = {}
    for t in load_templates():
        family_first.setdefault(t.family, t.id)

    out: list[AiTemplate] = []
    for item in raw["templates"]:
        look = item["look"]
        flt = look["filter"]
        if flt not in filter_ids:  # 主濾鏡缺 → filter_alt 第一個存在的（實測 30 支全命中，純防禦）
            flt = next((f for f in look.get("filter_alt", []) if f in filter_ids), flt)
        rhythm = next((r for r in look.get("rhythm", []) if r in filter_ids), None)
        cap = item["caption"]
        fx_id = cap["fx_id"] if cap["fx_id"] in fx_ids else family_first.get(cap["fx_family"], cap["fx_id"])
        out.append(
            AiTemplate(
                id=item["id"],
                name=item["name"],
                tagline=item.get("tagline", ""),
                angles=item.get("angles", []),
                look_filter=flt,
                look_rhythm=rhythm,
                caption=CaptionSpec(
                    fx_family=cap["fx_family"],
                    fx_id=fx_id,
                    fill=cap.get("fill", "#ffffff"),
                    stroke=cap.get("stroke"),
                    position=cap.get("position", "lower-center"),
                    size=cap.get("size", "M"),
                ),
                copy_tone=_copy_tone(item.get("prompt", ""), item.get("tagline", "")),
                pacing=item.get("pacing", ""),
            )
        )
    return tuple(out)


def get_ai_template(template_id: str) -> AiTemplate | None:
    return next((t for t in load_ai_templates() if t.id == template_id), None)
