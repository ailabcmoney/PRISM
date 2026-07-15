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
            )
        )
    return tuple(out)
