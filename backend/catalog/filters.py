"""Clark 的 100 支濾鏡 → 對外的 58 支 FilterAsset。

分類依據（實測 ffmpeg -filters 的 T flag）：

  direct  (48) 純調色，filter 支援 timeline enable= → 可直接當時間塊
  overlay (10) 含 crop/scale（不支援 timeline）→ 需 split+overlay 繞道
  retime  (12) 會改變時長 → 違反 program_duration 硬不變量，不提供
  face    (30) vf 帶人臉座標佔位符，沒有人臉偵測填不出來 → 不提供

注意 tblend / tmix / lagfun 是 frame blending：不改變時長、且支援 timeline，
屬於 direct（鬼影殘留、亮部殘影、拖影軌跡、時間回聲這四支）。

畫布轉正：Clark 的 rhythm 濾鏡寫死 1920:1080（他的來源是橫式側錄畫面）。
我們的來源是 1080x1920 直式，載入時一律轉正 —— 否則 crop=1920:1080 會超界報錯，
而 scale=1920:1080 更糟：不報錯，直接把畫面靜默壓成橫式。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Literal

from backend.catalog.models import FilterAsset
from backend.catalog.vf_to_css import vf_to_css
from backend.config import get_settings

# 真正會改變時長的 filter。tblend/tmix/lagfun 不在此列。
CHANGES_DURATION = {"setpts", "reverse", "minterpolate", "select", "tpad"}
# 不支援 timeline enable= 的 filter。
NO_TIMELINE = {"crop", "scale"}

# Clark 的橫式畫布 → 我們的直式畫布。
LANDSCAPE_CANVAS = "1920:1080"
PORTRAIT_CANVAS = "1080:1920"

_FILTER_NAME = re.compile(r"(?:^|,)\s*([a-z0-9_]+)\s*(?:=|$|,)")

FilterClass = Literal["direct", "overlay", "retime", "face"]


def _filters_used(vf: str) -> set[str]:
    return {m.group(1) for m in _FILTER_NAME.finditer(vf or "")}


def to_portrait(vf: str) -> str:
    """把 vf 裡寫死的橫式畫布尺寸轉成直式。"""
    return vf.replace(LANDSCAPE_CANVAS, PORTRAIT_CANVAS)


def classify_filter(raw: dict) -> FilterClass:
    used = _filters_used(raw.get("vf") or "")
    if raw.get("needs_face"):
        return "face"
    if raw.get("retime") or (used & CHANGES_DURATION):
        return "retime"
    if used & NO_TIMELINE:
        return "overlay"
    return "direct"


@lru_cache
def load_filters() -> tuple[FilterAsset, ...]:
    settings = get_settings()
    raw = json.loads(settings.filter_catalog_path.read_text(encoding="utf-8"))

    out: list[FilterAsset] = []
    for item in raw["filters"]:
        cls = classify_filter(item)
        if cls in ("retime", "face"):
            continue
        vf = to_portrait(item["vf"])
        out.append(
            FilterAsset(
                id=item["id"],
                family=item["family"],
                name=item["name"],
                vf=vf,
                css_filter=vf_to_css(vf),
                tint="",  # 前端改用 thumbnailUrl 顯示真圖
                thumbnail_url=f"/api/assets/thumbs/filters/{item['id']}.jpg",
                needs_overlay=(cls == "overlay"),
            )
        )
    return tuple(out)
