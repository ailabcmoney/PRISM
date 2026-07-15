from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from backend.signals.models import CandidateWindow


class ClipSegment(BaseModel):
    start: float  # 來源時間
    end: float


class OverlayCue(BaseModel):
    t: float  # 相對成品開頭的秒數（成品時間）
    kind: Literal["sticker", "effect"]
    asset: str
    duration: float = 2.0


class FancyCue(BaseModel):
    """漂浮花字：畫面中央蹦出的大字花招（跟字幕的 highlight 上色不同）。"""

    t: float  # 相對成品開頭的秒數（成品時間）
    text: str  # 2~6 字短爆點詞
    family: Literal[
        "baofxiao",
        "baochong",
        "biaoti",
        "chaofeng",
        "ganga",
        "jingxia",
        "jinju",
        "ktv",
        "retie",
        "xuannian",
    ]
    duration: float = 1.8


class ClipPlan(BaseModel):
    """Director 的導演腳本，經 parse_style_plan 驗證後的產物。

    沒有 bgm 欄位 —— 本版不做 BGM（設計 §13）。
    """

    clip_id: str
    segments: list[ClipSegment] = []
    clip_type: Literal["retention", "acquisition"]
    style: Literal["funny", "touching", "music", "theme", "hype"] = "theme"
    title: str
    hashtags: list[str]
    reason: str
    highlight_words: list[str] = []
    overlay_cues: list[OverlayCue] = []
    fancy_cues: list[FancyCue] = []
    source_window: CandidateWindow

    @property
    def total_len(self) -> float:
        """成品總長 = Σ(段落長度)。Reviewer 與排序都靠它。"""
        return round(sum(s.end - s.start for s in self.segments), 1)


class GateVerdict(BaseModel):
    """審片閘門的裁決。欄位以 Anri 的 Reviewer prompt 為準：
    回傳 {"passed": bool, "issues": [...], "notes": "..."}。
    """

    passed: bool
    issues: list[str] = []
    notes: str = ""
