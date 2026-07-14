"""反應型訊號：chat 速度與笑聲關鍵字 —— 一律相對主播自身基線。

改寫自 Anri 的 backend/core/signals.py，兩處差異：

1. **移除 gift_burst**。實測兩支真實 Kibana log 完全沒有禮物事件（只匯出了
   chat worker 的 log），這一路沒有資料來源（設計 §6.2.2）。
2. 吃我們的 AudienceEvent（at_ms / kind / text），不是他的 NormalizedSession。

門檻（BUCKET_SEC / PEAK_RATIO / MIN_PEAK_EVENTS）實測在真實 log 上有效：
抓到 20 / 18 個峰值，MIN_PEAK_EVENTS=5 精確地把 69 個雜訊候選收斂成 20 個。
不要憑感覺改這些常數。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
import math
from statistics import median

from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.signals.merge import merge_windows
from backend.signals.models import CandidateWindow, SignalEvidence, SingingAnalysis

BUCKET_SEC = 10.0
PEAK_RATIO = 3.0
PRE_ROLL = 25.0  # 觀眾反應落後真實爆點，視窗往回推
POST_ROLL = 10.0
MIN_PEAK_EVENTS = 5  # 絕對量門檻：擋掉零星常態活動被 floor 過的基線誤判為爆點

LAUGH_KEYWORDS = ["哈哈", "笑死", "www", "草", "XD", "太扯", "誇張", "666"]


def _at_s(event: AudienceEvent) -> float:
    return event.at_ms / 1000.0


def _is_chat(event: AudienceEvent) -> bool:
    return event.kind is AudienceEventKind.CHAT


def _bucket_counts(
    events: Sequence[AudienceEvent],
    duration_sec: float,
    predicate: Callable[[AudienceEvent], bool],
) -> list[float]:
    n = max(1, math.ceil(duration_sec / BUCKET_SEC))
    counts = [0.0] * n
    for event in events:
        at = _at_s(event)
        if predicate(event) and 0 <= at <= duration_sec:
            counts[min(int(at // BUCKET_SEC), n - 1)] += 1.0
    return counts


def _peaks(
    counts: list[float],
    duration_sec: float,
    signal: str,
    describe: Callable[[float, float, float, float], str],
) -> list[CandidateWindow]:
    if len([c for c in counts if c > 0]) < 3:
        return []
    base = max(median(counts), 1.0)
    windows: list[CandidateWindow] = []
    for i, count in enumerate(counts):
        ratio = count / base
        if ratio >= PEAK_RATIO and count >= MIN_PEAK_EVENTS:
            t0 = i * BUCKET_SEC
            windows.append(
                CandidateWindow(
                    start=max(0.0, t0 - PRE_ROLL),
                    end=min(duration_sec, t0 + BUCKET_SEC + POST_ROLL),
                    score=round(ratio, 1),
                    evidence=[
                        SignalEvidence(
                            signal=signal,
                            ratio=round(ratio, 1),
                            detail=describe(t0, count, base, ratio),
                        )
                    ],
                )
            )
    return windows


def detect_reaction_windows(
    events: Sequence[AudienceEvent], duration_sec: float
) -> list[CandidateWindow]:
    chat = _bucket_counts(events, duration_sec, _is_chat)
    laugh = _bucket_counts(
        events,
        duration_sec,
        lambda e: _is_chat(e) and bool(e.text) and any(k in e.text for k in LAUGH_KEYWORDS),
    )

    windows: list[CandidateWindow] = []
    windows += _peaks(
        chat,
        duration_sec,
        "chat_velocity",
        lambda t, c, b, r: f"第 {int(t)}s 起 10 秒內 chat {int(c)} 則，為基線 {b:.1f} 的 {r:.1f} 倍",
    )
    windows += _peaks(
        laugh,
        duration_sec,
        "keyword_density",
        lambda t, c, b, r: (
            f"第 {int(t)}s 起 10 秒內笑聲留言 {int(c)} 則，為基線 {b:.1f} 的 {r:.1f} 倍"
        ),
    )
    return merge_windows(windows)


def chat_reaction_strength(
    events: Sequence[AudienceEvent], duration_sec: float, start: float, end: float
) -> float:
    """該區間的聊天反應強度（0–1）：區間內密度 / 全場密度，3 倍基線為滿分。"""
    chats = [e for e in events if _is_chat(e)]
    if not chats or duration_sec <= 0 or end <= start:
        return 0.0
    overall = len(chats) / duration_sec
    if overall <= 0:
        return 0.0
    inside = sum(1 for e in chats if start <= _at_s(e) <= end) / (end - start)
    return round(min(inside / overall / 3.0, 1.0), 2)


def detect_singing_windows(sings: Sequence[SingingAnalysis]) -> list[CandidateWindow]:
    """唱歌區間 → 候選視窗。分數 = 5 + catchy_score × 5（落在 5–10，與其他訊號同量級）。

    window_start / window_end 必須填 —— 那是 singing_bounds() 用來「硬夾界」的依據：
    LLM 可能把唱完歌回頭講話的部分也剪進去，程式層要能夾回實際唱歌的區間。
    merge_windows 合併時 evidence 物件原樣保留，所以這兩個欄位在合併後仍然可靠。
    """
    windows: list[CandidateWindow] = []
    for s in sings:
        song = f"《{s.song}》" if s.song else "（歌名未辨識）"
        section = f"，{s.section}" if s.section else ""
        detail = (
            f"第 {int(s.start)}s 起 {int(s.end - s.start)} 秒為唱歌段落{section}"
            f"：{song}；判斷依據：{s.lyric_evidence}"
        )
        windows.append(
            CandidateWindow(
                start=s.start,
                end=s.end,
                score=round(5.0 + s.catchy_score * 5.0, 1),
                evidence=[
                    SignalEvidence(
                        signal="singing",
                        detail=detail,
                        ratio=round(s.catchy_score, 2),
                        window_start=s.start,
                        window_end=s.end,
                    )
                ],
            )
        )
    return windows
