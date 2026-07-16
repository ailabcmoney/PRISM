"""素材目錄的對外型別。

欄位對齊 web/src/types/index.ts 的 StickerAsset / VfxAsset / FilterAsset /
TextTemplate，另外加上前端 docs/plans/backend-requests.md 要求的 thumbnailUrl。
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TextTemplate(_Model):
    id: str
    name: str
    family: str
    color_tag: str  # 暖色 / 冷色 / 螢光 / 黑白
    thumbnail_url: str
    font_color: str
    stroke_color: str
    stroke_width: int
    shadow_color: str | None = None


class FilterAsset(_Model):
    id: str
    family: str
    name: str
    vf: str  # ffmpeg 濾鏡字串（後端 render 用）
    css_filter: str  # 前端即時預覽的近似
    tint: str  # 前端 AssetThumb 的背景；有縮圖後不需要，留空
    thumbnail_url: str
    needs_overlay: bool  # true = 含 crop/scale，render 時要走 split+overlay


class StickerAsset(_Model):
    id: str
    name: str
    category: str
    image_url: str
    thumbnail_url: str
    source: str  # 授權來源，必須保留


class VfxAsset(_Model):
    id: str
    name: str
    category: str
    thumbnail_url: str
    needs_overlay: bool


class Catalogs(_Model):
    text_templates: list[TextTemplate]
    filters: list[FilterAsset]
    stickers: list[StickerAsset]
    vfx: list[VfxAsset]
