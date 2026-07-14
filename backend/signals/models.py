from __future__ import annotations

from pydantic import BaseModel


class SignalEvidence(BaseModel):
    signal: str  # chat_velocity / keyword_density / content_llm / singing
    detail: str
    ratio: float | None = None
    # 該訊號自身研判出的原始區間（未經 merge_windows 聯集擴張）。
    # merge 時 evidence 物件原樣保留，所以合併後仍能還原「唱歌實際唱到哪」。
    window_start: float | None = None
    window_end: float | None = None


class CandidateWindow(BaseModel):
    start: float
    end: float
    score: float
    evidence: list[SignalEvidence]


class SingingAnalysis(BaseModel):
    """唱歌區間（LLM 讀逐字稿判斷；無音訊層分析）。

    Anri 曾實作音訊分析（YIN 基頻）並實測失敗作廢：語音與非語音的分離度最高
    只有 4.3%，且週期性在原理上分不出「有人在唱歌」與「有背景音樂在播」。
    不要再走那條路。
    """

    start: float
    end: float
    song: str | None = None
    artist: str | None = None
    confidence: float = 0.0
    song_confidence: float = 0.0
    section: str | None = None
    catchy_score: float = 0.0
    lyric_evidence: str = ""
    reason: str = ""
