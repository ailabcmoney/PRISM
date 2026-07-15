"""分析管線：影片 + log → 多軌 Clip[]。

    ASR ─┬─→ Analyst（內容型選段）─┐
         └─→ SongScout（唱歌偵測）─┤
    log ───→ 反應型訊號 ───────────┴─→ merge_windows → Director → Reviewer
                                                          ↓
                                                   parse_style_plan（規則驗證）
                                                          ↓
                                                   plan_to_clip（多軌 Clip）

反應型訊號實質只有 chat_velocity 一路可靠（設計 §6.2.2），
所以 Analyst 與 SongScout 是主力。
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
import traceback

from backend.asr.models import AnnotatedTranscript
from backend.asr.whisper import ASRProvider, FasterWhisperASR
from backend.domain.clip import Clip
from backend.ingest.chat_log import AutoDetectChatLogReader
from backend.ingest.events import AudienceEvent
from backend.llm.agents.analyst import Analyst
from backend.llm.agents.assets import asset_ids
from backend.llm.agents.director import Director
from backend.llm.agents.reviewer import Reviewer
from backend.llm.agents.song_scout import SongScout
from backend.llm.client import GatewayLLM, LLMProvider
from backend.planning.tighten import detect_silences
from backend.planning.to_clip import plan_to_clip
from backend.signals.merge import merge_windows
from backend.signals.models import CandidateWindow, SingingAnalysis
from backend.signals.reaction import (
    chat_reaction_strength,
    detect_reaction_windows,
    detect_singing_windows,
)


def _singing(
    llm: LLMProvider,
    transcript: AnnotatedTranscript,
    events: Sequence[AudienceEvent],
    duration_sec: float,
) -> list[SingingAnalysis]:
    """LLM 找唱歌區間。例外全程吞下 —— 唱歌是加分訊號，不該讓整條產線掛掉。

    兩件必須做的事（照抄 Anri 的 pipeline，他的註解說明了為什麼）：

    1. **catchy 分數融合**：有 log 時 0.6×LLM 判斷 + 0.4×聊天室反應強度。
    2. **重疊區間合併**：LLM 可能對同一段唱歌吐出多筆微幅不同的區間。不合併的話，
       detect_singing_windows 產出的重疊 window 會在 merge_windows 裡被當成
       「多路不同訊號共振」重複加成，**灌水候選分數**。
    """
    try:
        found = SongScout(llm).scout(transcript)
    except Exception:
        traceback.print_exc()
        return []

    out: list[SingingAnalysis] = []
    for s in found:
        try:
            reaction = chat_reaction_strength(events, duration_sec, s["start"], s["end"])
            catchy = 0.6 * s["catchy"] + 0.4 * reaction if events else s["catchy"]
            out.append(
                SingingAnalysis(
                    start=s["start"],
                    end=s["end"],
                    song=s["song"],
                    artist=s["artist"],
                    confidence=s["confidence"],
                    song_confidence=s["song_confidence"],
                    section=s["section"],
                    catchy_score=round(min(catchy, 1.0), 2),
                    lyric_evidence=s["lyric_evidence"],
                    reason=s["reason"],
                )
            )
        except Exception:
            traceback.print_exc()  # 單筆壞掉不影響同批其他筆
            continue

    out.sort(key=lambda s: s.start)
    merged: list[SingingAnalysis] = []
    for s in out:
        if merged and s.start <= merged[-1].end:
            prev = merged[-1]
            keep = (
                s
                if (s.confidence, s.end - s.start) > (prev.confidence, prev.end - prev.start)
                else prev
            )
            merged[-1] = keep.model_copy(
                update={
                    "start": min(prev.start, s.start),
                    "end": max(prev.end, s.end),
                    "catchy_score": max(prev.catchy_score, s.catchy_score),
                }
            )
        else:
            merged.append(s)
    return merged


def analyse(
    video: Path,
    log: Path | None,
    duration_sec: float,
    session_id: str,
    llm: LLMProvider | None = None,
    asr: ASRProvider | None = None,
    transcript: AnnotatedTranscript | None = None,
) -> list[Clip]:
    llm = llm or GatewayLLM()
    asr = asr or FasterWhisperASR()

    # 1. 逐字稿（可注入，避免重跑 30-60 分鐘的 ASR）
    if transcript is None:
        transcript = asr.transcribe(video)

    # 2. 候選視窗：反應型（log）+ 內容型（LLM）+ 唱歌（LLM）
    events: list[AudienceEvent] = []
    if log is not None:
        events = list(
            AutoDetectChatLogReader()
            .read(str(log), video_duration_ms=int(duration_sec * 1000))
            .events
        )

    windows: list[CandidateWindow] = []
    windows += detect_reaction_windows(events, duration_sec)
    windows += Analyst(llm).analyze(transcript)
    windows += detect_singing_windows(_singing(llm, transcript, events, duration_sec))
    windows = merge_windows(windows)

    # 3. 導演 → 審片 → 多軌 Clip
    plans = Director(llm).plan(transcript, windows, duration_sec, asset_ids())
    reviewer = Reviewer(llm)

    # 去留白要的真實靜音：整支影片跑一次 silencedetect（ffmpeg 失敗 → [] → 不去留白）
    silences = detect_silences(video)

    clips: list[Clip] = []
    for i, plan in enumerate(plans):
        verdict = reviewer.review(plan, transcript)
        if not verdict.passed:
            continue
        clips.append(
            plan_to_clip(
                plan,
                transcript,
                clip_id=f"{session_id}-clip{i}",
                session_id=session_id,
                silences=silences,
                events=events,
                duration_sec=duration_sec,
            )
        )
    return clips
