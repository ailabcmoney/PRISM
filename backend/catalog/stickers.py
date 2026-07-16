"""Anri 的 12 支 OpenMoji 貼圖 → StickerAsset。

前端 mock 的 id（st-heart、st-gift…）作廢 —— 那些是切版時編的，
沒有對應的素材檔。catalog 由後端提供，前端拿到什麼 id 就用什麼 id。

貼圖 PNG 是 618x618，本身就夠小，直接當縮圖用，不另外產。

分類（category）對應前端貼圖分頁的分組。Anri 的 tags 是給 LLM 挑素材用的
（funny / touching / hype / music / theme），語意不同，這裡另外標。
"""

from __future__ import annotations

import json
from functools import lru_cache

from backend.catalog.models import StickerAsset
from backend.config import get_settings

# 依貼圖語意分到前端貼圖分頁的分組。
STICKER_CATEGORY: dict[str, str] = {
    "laugh_tears": "情緒",
    "heart": "情緒",
    "sob": "情緒",
    "scream": "情緒",
    "star_struck": "情緒",
    "thinking": "情緒",
    "rocket": "打賞",
    "party": "打賞",
    "clap": "打賞",
    "fire": "氣氛",
    "sparkles": "氣氛",
    "muscle": "氣氛",
    "heart_eyes": "情緒",
    "thumbs_up": "情緒",
    "gift": "打賞",
    "gem": "打賞",
    "crown": "打賞",
    "money": "打賞",
    "hundred": "氣氛",
    "star": "氣氛",
    "point_right": "指引",
    "point_down": "指引",
    "exclamation": "指引",
    "question": "指引",
}


@lru_cache
def load_stickers() -> tuple[StickerAsset, ...]:
    settings = get_settings()
    index = json.loads((settings.assets_dir / "index.json").read_text(encoding="utf-8"))

    out: list[StickerAsset] = []
    for a in index["assets"]:
        if a["kind"] != "sticker":
            continue
        url = f"/api/assets/{a['file']}"
        out.append(
            StickerAsset(
                id=a["id"],
                name=a["desc"],
                category=STICKER_CATEGORY.get(a["id"], "氣氛"),
                image_url=url,
                thumbnail_url=url,  # PNG 本身即縮圖
                source=a["source"],
            )
        )
    return tuple(out)
