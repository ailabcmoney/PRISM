"""來源時間 ↔ 成品時間的換算。

前端的 VideoSegment 用來源時間（原片秒數），所有 TrackItem 用成品時間
（剪接拼起來之後的秒數）。後端是這個換算的唯一真相來源。

硬不變量：program_duration = Σ(srcEnd - srcStart)。
轉場只在段落邊界內做（fade out/in），不消耗時間；xfade 型轉場會吃掉
重疊時間、破壞這條不變量，因此不允許。

所有區間都是半開的 [start, end)。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


class HasSrcRange(Protocol):
    src_start: float
    src_end: float


@dataclass(frozen=True, slots=True)
class SegmentSpan:
    """一個 segment 同時在來源與成品兩個座標系上的位置。"""

    src_start: float
    src_end: float
    prog_start: float
    prog_end: float


def program_duration(segments: Sequence[HasSrcRange]) -> float:
    return float(sum(s.src_end - s.src_start for s in segments))


def build_spans(segments: Sequence[HasSrcRange]) -> list[SegmentSpan]:
    """把 segments 依序首尾相接地攤在成品時間軸上。"""
    spans: list[SegmentSpan] = []
    cursor = 0.0
    for s in segments:
        duration = s.src_end - s.src_start
        spans.append(
            SegmentSpan(
                src_start=s.src_start,
                src_end=s.src_end,
                prog_start=cursor,
                prog_end=cursor + duration,
            )
        )
        cursor += duration
    return spans


def program_to_source(spans: Sequence[SegmentSpan], t: float) -> float | None:
    """成品時間 → 來源時間。落在時間軸之外回 None。"""
    for span in spans:
        if span.prog_start <= t < span.prog_end:
            return span.src_start + (t - span.prog_start)
    return None


def source_to_program(spans: Sequence[SegmentSpan], t: float) -> float | None:
    """來源時間 → 成品時間。沒有任何 segment 涵蓋這個時間點時回 None。

    同一個來源時間可能被多個 segment 使用（同一段被剪進去兩次），
    這時回傳第一個涵蓋它的 segment。
    """
    for span in spans:
        if span.src_start <= t < span.src_end:
            return span.prog_start + (t - span.src_start)
    return None
