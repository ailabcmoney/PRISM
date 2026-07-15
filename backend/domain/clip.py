"""Canonical model：直接對齊 web/src/types/index.ts。

這是後端唯一的剪輯模型。舊 PRISM 的 EditableHighlightProject、Clark 的 EDL、
Anri 的 ClipPlan 全部收斂到它 —— 那三者都是這個多軌模型的特例。

座標系：
  VideoSegment.src_start/src_end  → 來源時間（原片秒數）
  所有 TrackItem.start/end        → 成品時間軸秒數
換算見 backend/domain/timeline.py。

JSON 一律 camelCase，因為前端型別是契約基準。
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

from backend.domain.timeline import program_duration


class _Model(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class VideoSegment(_Model):
    id: str
    src_start: float
    src_end: float
    transition_out: str | None = None
    score: float = 0.0
    signal_label: str = ""
    trig_user: str = ""
    trig_text: str = ""

    @model_validator(mode="after")
    def _check_range(self) -> VideoSegment:
        if self.src_end <= self.src_start:
            raise ValueError("srcEnd must be greater than srcStart")
        return self


class TextStyle(_Model):
    template_id: str | None = None  # 花字模板；None = 純文字
    font_family: str = "jf-openhuninn"
    font_size: int = 64
    color: str = "#ffffff"
    stroke_width: int = 0
    stroke_color: str = "#000000"
    shadow: bool = False
    align: Literal["left", "center", "right"] = "center"
    scale: float = Field(default=100.0, ge=40.0, le=150.0)
    bold: bool = False
    italic: bool = False
    strikethrough: bool = False
    background: str | None = None  # 文字後的色塊；None = 無


class TextSpanStyle(_Model):
    """重點字的字元級樣式覆寫，對齊前端 TextSpan.style（Partial<TextStyle>）。

    全部選填 —— None = 該欄不覆寫，沿用 item 層的 style。前端只保證覆寫字元級欄位
    （color / bold / italic / strikethrough / strokeWidth / strokeColor / background），
    但型別是 Partial<TextStyle>，故這裡把所有 TextStyle 欄位都收下、不 forbid 掉。
    """

    template_id: str | None = None
    font_family: str | None = None
    font_size: int | None = None
    color: str | None = None
    stroke_width: int | None = None
    stroke_color: str | None = None
    shadow: bool | None = None
    align: Literal["left", "center", "right"] | None = None
    scale: float | None = None
    bold: bool | None = None
    italic: bool | None = None
    strikethrough: bool | None = None
    background: str | None = None


class TextSpan(_Model):
    """重點字：對文字內容的字元範圍套一組樣式覆寫。"""

    start: int = Field(ge=0)
    length: int = Field(gt=0)
    style: TextSpanStyle


class _ItemBase(_Model):
    id: str
    start: float = Field(ge=0.0)
    end: float

    @model_validator(mode="after")
    def _check_range(self) -> _ItemBase:
        if self.end <= self.start:
            raise ValueError("end must be greater than start")
        return self


class TextItem(_ItemBase):
    kind: Literal["text"]
    text: str
    x: float = Field(ge=0.0, le=100.0)
    y: float = Field(ge=0.0, le=100.0)
    style: TextStyle
    spans: list[TextSpan] = Field(default_factory=list)


class StickerItem(_ItemBase):
    kind: Literal["sticker"]
    asset_id: str
    x: float = Field(ge=0.0, le=100.0)
    y: float = Field(ge=0.0, le=100.0)
    scale: float = Field(default=100.0, ge=40.0, le=150.0)


class VfxItem(_ItemBase):
    kind: Literal["vfx"]
    effect_id: str
    intensity: float = Field(default=100.0, ge=40.0, le=150.0)


class FilterItem(_ItemBase):
    kind: Literal["filter"]
    filter_id: str


TrackItem = Annotated[
    TextItem | StickerItem | VfxItem | FilterItem,
    Field(discriminator="kind"),
]


class Track(_Model):
    """tracks[0] 是螢幕最上層（前端型別註解：top-to-bottom as they stack on screen）。
    render compiler 疊圖時必須反向遍歷。
    """

    id: str
    kind: Literal["text", "sticker", "vfx", "filter"]
    hidden: bool = False
    locked: bool = False
    items: list[TrackItem] = Field(default_factory=list)


class Clip(_Model):
    id: str
    session_id: str
    title: str
    cover_at: float | None = None
    tags: list[str] = Field(default_factory=list)
    reason: str = ""
    segments: list[VideoSegment] = Field(default_factory=list)
    tracks: list[Track] = Field(default_factory=list)

    def program_duration(self) -> float:
        """成品總長。硬不變量：等於 Σ(srcEnd - srcStart)。"""
        return program_duration(self.segments)
