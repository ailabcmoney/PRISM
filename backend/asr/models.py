"""逐字稿的資料型別。

時間是秒（float），與 domain 一致。speaker 目前恆為「主播」——
diarization 是 Anri 的 stub，本版不做多人分離。
"""

from __future__ import annotations

from pydantic import BaseModel


class TranscriptSegment(BaseModel):
    start: float
    end: float
    speaker: str
    text: str


class AnnotatedTranscript(BaseModel):
    segments: list[TranscriptSegment]

    def excerpt(self, start: float, end: float) -> str:
        """取 [start, end] 區間的帶時間戳逐字稿，供 LLM prompt 使用。"""
        return "\n".join(
            f"[{s.start:.1f}-{s.end:.1f}] {s.speaker}: {s.text}"
            for s in self.segments
            if s.end >= start and s.start <= end
        )
