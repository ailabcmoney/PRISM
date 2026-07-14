"""Clark 的 100 支濾鏡 → 對外的 58 支 FilterAsset。

分類依據（實測 ffmpeg -filters 的 T flag）：

  direct  (48) 純調色，filter 支援 timeline enable= → 可直接當時間塊
  overlay (10) 含 crop/scale（不支援 timeline）→ 需 split+overlay 繞道
  retime  (12) 會改變時長 → 違反 program_duration 硬不變量，不提供
  face    (30) vf 帶人臉座標佔位符，沒有人臉偵測填不出來 → 不提供

注意 tblend / tmix / lagfun 是 frame blending：不改變時長、且支援 timeline，
屬於 direct（鬼影殘留、亮部殘影、拖影軌跡、時間回聲這四支）。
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

_FILTER_NAME = re.compile(r"(?:^|,)\s*([a-z0-9_]+)\s*(?:=|$|,)")

FilterClass = Literal["direct", "overlay", "retime", "face"]


def _filters_used(vf: str) -> set[str]:
    return {m.group(1) for m in _FILTER_NAME.finditer(vf or "")}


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
        out.append(
            FilterAsset(
                id=item["id"],
                family=item["family"],
                name=item["name"],
                vf=item["vf"],
                css_filter=vf_to_css(item["vf"]),
                tint="",  # 前端改用 thumbnailUrl 顯示真圖
                thumbnail_url=f"/assets/thumbs/filters/{item['id']}.jpg",
                needs_overlay=(cls == "overlay"),
            )
        )
    return tuple(out)
