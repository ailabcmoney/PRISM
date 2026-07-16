"""Clark 的 100 支花字模板 → TextTemplate。

Clark 的 fx_catalog.json 沒有前端要的 colorTag（暖色/冷色/螢光/黑白）。
這裡從每個家族的視覺識別色映射出來 —— 依據是 dcut/fxtext.py 的
FAMILY_FX_STYLE（fontcolor / bordercolor / shadowcolor）。

一個家族一個 colorTag：同家族的 10 支只有 motion 不同，配色是一致的。
"""

from __future__ import annotations

import json
from functools import lru_cache

from backend.catalog.models import TextTemplate
from backend.config import get_settings

# 依 dcut/fxtext.py FAMILY_FX_STYLE 的 fontcolor 判定。
FAMILY_COLOR_TAG: dict[str, str] = {
    "baofxiao": "暖色",  # 0xFFE14D 亮黃
    "baochong": "螢光",  # 0xFFD76A 金黃，高飽和連擊數字
    "biaoti": "黑白",  # 0xFFFFFF 白字黑邊
    "chaofeng": "冷色",  # 0x7BE8FF 青
    "ganga": "黑白",  # 0xC3C9D6 灰
    "jingxia": "暖色",  # 0xFF5252 紅
    "jinju": "黑白",  # 0xF4E2B8 米白，低飽和
    "ktv": "螢光",  # 白字 + 0xFF2BD0 桃紅邊 + 0x22E0FF 青影，霓虹
    "retie": "暖色",  # 0xFF7A2F 橙
    "xuannian": "冷色",  # 0xEAF2FF 冷白
}

# Per-family renderable style for the frontend preview, calibrated from each family's real
# fx CSS (assets/fx/<family>-01/index.html): main text color, ink stroke, and (some families)
# a colored drop shadow. strokeWidth is tuned for the 1080-space preview font, not the raw fx px.
FAMILY_STYLE: dict[str, dict] = {
    "baofxiao": {"font_color": "#ffd400", "stroke_color": "#111111", "stroke_width": 6, "shadow_color": "#ff3b30"},
    "baochong": {"font_color": "#ffd23f", "stroke_color": "#1a0d00", "stroke_width": 6, "shadow_color": "#ff2d1a"},
    "biaoti": {"font_color": "#3fe6ff", "stroke_color": "#0c0a20", "stroke_width": 5, "shadow_color": "#ff3d8b"},
    "chaofeng": {"font_color": "#ffe14d", "stroke_color": "#2b2620", "stroke_width": 3, "shadow_color": None},
    "ganga": {"font_color": "#c7ced6", "stroke_color": "#232a33", "stroke_width": 3, "shadow_color": None},
    "jingxia": {"font_color": "#ff2318", "stroke_color": "#0a0a0a", "stroke_width": 6, "shadow_color": None},
    "jinju": {"font_color": "#ffc83d", "stroke_color": "#0a0a0a", "stroke_width": 2, "shadow_color": None},
    "ktv": {"font_color": "#00e0ff", "stroke_color": "#071426", "stroke_width": 6, "shadow_color": None},
    "retie": {"font_color": "#ffffff", "stroke_color": "#140a04", "stroke_width": 6, "shadow_color": "#ff2d0f"},
    "xuannian": {"font_color": "#ffcf3f", "stroke_color": "#06090f", "stroke_width": 6, "shadow_color": None},
}


@lru_cache
def load_templates() -> tuple[TextTemplate, ...]:
    settings = get_settings()
    raw = json.loads(settings.fx_catalog_path.read_text(encoding="utf-8"))

    out: list[TextTemplate] = []
    for item in raw["effects"]:
        family = item["family"]
        if family not in FAMILY_COLOR_TAG:
            raise ValueError(
                f"花字模板 {item['id']} 的家族 {family!r} 沒有對應的 colorTag。"
                f"新增家族時必須同步更新 FAMILY_COLOR_TAG。"
            )
        out.append(
            TextTemplate(
                id=item["id"],
                name=item["name"],
                family=family,
                color_tag=FAMILY_COLOR_TAG[family],
                thumbnail_url=f"/api/assets/thumbs/templates/{item['id']}.gif",
                font_color=FAMILY_STYLE[family]["font_color"],
                stroke_color=FAMILY_STYLE[family]["stroke_color"],
                stroke_width=FAMILY_STYLE[family]["stroke_width"],
                shadow_color=FAMILY_STYLE[family]["shadow_color"],
            )
        )
    return tuple(out)
