"""去留白：把 Director 選的粗略區間，依逐字稿句子空檔切成多段緊湊有聲片段。

逐字稿用 vad_filter 轉錄，句子之間的空檔＝無聲段。但聊天室在動的沉默（主播看/回
聊天室）是有內容的沉默 → 用 chat_reaction_strength 判斷是否保留。deterministic。
"""
from __future__ import annotations

from collections.abc import Sequence

from backend.asr.models import AnnotatedTranscript
from backend.ingest.events import AudienceEvent
from backend.planning.models import ClipSegment
from backend.signals.reaction import chat_reaction_strength

SILENCE_GAP = 0.8   # 句子空檔 > 這個秒數才算「留白候選」
PAD = 0.15          # 每句前後留白，避免切到字頭字尾
CHAT_KEEP = 0.5     # 空檔內聊天熱度 ≥ 這個值 → 保留（有內容的沉默）


def tighten_ranges(
    segments: Sequence[ClipSegment],
    transcript: AnnotatedTranscript,
    events: Sequence[AudienceEvent],
    duration_sec: float,
) -> list[list[tuple[float, float]]]:
    """回傳依輸入段落分組的去留白區間。每組 = 該段落去留白後的多個 [start, end]。"""
    groups: list[list[tuple[float, float]]] = []
    for seg in segments:
        s, e = seg.start, seg.end
        spoken = [
            (max(s, t.start), min(e, t.end))
            for t in transcript.segments
            if t.end > s and t.start < e
        ]
        spoken = [(a, b) for a, b in spoken if b > a]
        if not spoken:
            groups.append([(s, e)])  # 沒逐字稿可依據 → 原樣保留
            continue
        spoken.sort()
        padded = [(max(s, a - PAD), min(e, b + PAD)) for a, b in spoken]

        merged: list[list[float]] = [list(padded[0])]
        for a, b in padded[1:]:
            gap = a - merged[-1][1]
            keep = gap <= SILENCE_GAP or (
                chat_reaction_strength(events, duration_sec, merged[-1][1], a) >= CHAT_KEEP
            )
            if keep:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        groups.append([(a, b) for a, b in merged])
    return groups
