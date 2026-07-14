import pytest

from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.signals.merge import merge_windows
from backend.signals.models import CandidateWindow, SignalEvidence, SingingAnalysis
from backend.signals.reaction import (
    chat_reaction_strength,
    detect_reaction_windows,
    detect_singing_windows,
)


def _chat(at_s: float, text: str = "hi", i: int = 0) -> AudienceEvent:
    return AudienceEvent(
        event_id=f"e{at_s}-{i}",
        at_ms=int(at_s * 1000),
        kind=AudienceEventKind.CHAT,
        text=text,
        author="u",
    )


def test_no_peak_in_uniform_traffic():
    """均勻的聊天流量不該產生任何峰值 —— 這正是 Anri 的假 log 過不了門檻的原因。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    assert detect_reaction_windows(events, 600.0) == []


def test_chat_burst_is_detected():
    """基線 1 則/bucket，某個 bucket 塞 8 則 → 8 倍基線且 >= MIN_PEAK_EVENTS。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, i=100 + j) for j in range(8)]  # bucket 30

    windows = detect_reaction_windows(events, 600.0)

    assert len(windows) == 1
    w = windows[0]
    assert w.start == pytest.approx(275.0)  # 300 - PRE_ROLL(25)
    assert w.end == pytest.approx(320.0)  # 300 + BUCKET(10) + POST_ROLL(10)
    assert w.evidence[0].signal == "chat_velocity"


def test_sparse_burst_below_absolute_floor_is_ignored():
    """3 則就算是基線的 3 倍，也不算峰值 —— MIN_PEAK_EVENTS=5 擋掉零星活動。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, i=100 + j) for j in range(3)]
    assert detect_reaction_windows(events, 600.0) == []


def test_no_gift_signal_exists():
    """gift_burst 已移除 —— 真實 log 完全沒有禮物事件（設計 §6.2.2）。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, i=100 + j) for j in range(8)]
    for w in detect_reaction_windows(events, 600.0):
        for e in w.evidence:
            assert e.signal != "gift_burst"


def test_laugh_keywords_produce_their_own_signal():
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(105.0, text="哈哈", i=90), _chat(205.0, text="笑死", i=91)]  # 零星笑聲
    events += [_chat(305.0 + j * 0.5, text="笑死", i=100 + j) for j in range(6)]  # 爆笑

    windows = detect_reaction_windows(events, 600.0)

    signals = {e.signal for w in windows for e in w.evidence}
    assert "keyword_density" in signals


def test_a_single_burst_cannot_establish_a_baseline():
    """某一路訊號只在一個 bucket 有值時不成峰 —— 一個點算不出基線。

    這是 Anri 的 `len(nonzero) < 3 → return []` 守門。真實資料裡笑聲關鍵字非常稀疏
    （設計 §6.2.2），這條守門正是它幾乎不出訊號的原因。
    """
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]
    events += [_chat(305.0 + j * 0.5, text="笑死", i=100 + j) for j in range(6)]

    signals = {e.signal for w in detect_reaction_windows(events, 600.0) for e in w.evidence}
    assert signals == {"chat_velocity"}  # 笑聲那一路沉默


def test_merge_windows_adds_resonance_bonus():
    """兩路訊號重疊 → 分數取高者 +1（多訊號共振）。"""
    a = CandidateWindow(
        start=0, end=30, score=5.0, evidence=[SignalEvidence(signal="chat_velocity", detail="")]
    )
    b = CandidateWindow(
        start=20, end=50, score=3.0, evidence=[SignalEvidence(signal="keyword_density", detail="")]
    )

    merged = merge_windows([a, b])

    assert len(merged) == 1
    assert merged[0].start == 0 and merged[0].end == 50
    assert merged[0].score == 6.0  # max(5, 3) + 1
    assert len(merged[0].evidence) == 2  # evidence 原樣保留、串接


def test_merge_keeps_disjoint_windows_apart():
    a = CandidateWindow(start=0, end=30, score=5.0, evidence=[])
    b = CandidateWindow(start=100, end=130, score=3.0, evidence=[])
    assert len(merge_windows([a, b])) == 2


def test_chat_reaction_strength():
    """區間內的聊天密度 / 全場密度，3 倍基線為滿分。"""
    events = [_chat(t, i=i) for i, t in enumerate(range(0, 600, 10))]  # 全場 0.1 則/秒
    assert chat_reaction_strength(events, 600.0, 0.0, 100.0) == pytest.approx(0.33, abs=0.05)
    assert chat_reaction_strength([], 600.0, 0.0, 100.0) == 0.0


def test_singing_windows_carry_their_unmerged_bounds():
    """evidence 的 window_start/end 是 singing_bounds() 硬夾界的依據。

    merge_windows 會把視窗聯集擴張，但 evidence 物件原樣保留 —— 所以合併後
    仍能還原「實際唱到哪」。這兩個欄位沒填的話，硬夾界就失效了。
    """
    sings = [SingingAnalysis(start=30.0, end=90.0, song="演員", catchy_score=0.8)]

    windows = detect_singing_windows(sings)

    assert len(windows) == 1
    w = windows[0]
    assert w.score == 9.0  # 5 + 0.8 * 5
    assert w.evidence[0].signal == "singing"
    assert w.evidence[0].window_start == 30.0
    assert w.evidence[0].window_end == 90.0
