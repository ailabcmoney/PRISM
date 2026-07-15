import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.planning.validate import parse_style_plan, snap_to_sentences
from backend.signals.models import CandidateWindow, SignalEvidence

TRANSCRIPT = AnnotatedTranscript(
    segments=[
        TranscriptSegment(start=0.0, end=5.0, speaker="主播", text="大家好今天要來聊一件事"),
        TranscriptSegment(start=5.0, end=12.0, speaker="主播", text="其實我昨天遇到超扯的狀況"),
        TranscriptSegment(start=12.0, end=22.0, speaker="主播", text="我走在路上結果被搭訕了"),
        TranscriptSegment(start=22.0, end=35.0, speaker="主播", text="然後對方居然是我國小同學"),
        TranscriptSegment(start=35.0, end=48.0, speaker="主播", text="真的太巧了我當場笑出來"),
    ]
)
WINDOW = CandidateWindow(
    start=0, end=48, score=5.0, evidence=[SignalEvidence(signal="chat_velocity", detail="")]
)
ASSETS = {"laugh_tears", "heart", "vfx-bloom", "vfx-shake"}


def _plan(**over) -> dict:
    base = {
        "usable": True,
        "segments": [{"start": 5.0, "end": 40.0}],
        "clip_type": "retention",
        "style": "funny",
        "title": "被國小同學搭訕",
        "hashtags": ["#扯", "#巧合"],
        "reason": "完整的事件弧",
        "highlight_words": ["超扯", "笑出來"],
        "overlay_cues": [{"t": 2.0, "kind": "sticker", "asset": "laugh_tears", "duration": 2.0}],
    }
    base.update(over)
    return base


def test_unusable_plan_is_rejected():
    assert parse_style_plan(_plan(usable=False), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS) is None


def test_segments_snap_to_sentence_boundaries():
    """切點落在句中 → 往外擴到句界。開頭不可從話講到一半開始。"""
    plan = parse_style_plan(
        _plan(segments=[{"start": 7.0, "end": 30.0}]),  # 7.0 在句中（5-12）
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert plan is not None
    assert plan.segments[0].start == 5.0  # 退到句首
    assert plan.segments[0].end >= 35.0  # 補到句尾 + TAIL_PAD


def test_too_short_plan_is_rejected():
    """總長 < MIN_LEN(15s) → 不成片。"""
    assert (
        parse_style_plan(
            _plan(segments=[{"start": 0.0, "end": 5.0}]), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS
        )
        is None
    )


def test_illegal_asset_id_is_dropped():
    """LLM 幻覺出不存在的素材 → 靜默丟掉，不讓它進 render。"""
    plan = parse_style_plan(
        _plan(
            overlay_cues=[
                {"t": 2.0, "kind": "sticker", "asset": "laugh_tears", "duration": 2.0},
                {"t": 3.0, "kind": "sticker", "asset": "st-does-not-exist", "duration": 2.0},
            ]
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert [c.asset for c in plan.overlay_cues] == ["laugh_tears"]


def test_cue_outside_the_finished_timeline_is_dropped():
    """overlay_cue 的 t 是成品時間。超出成品總長的丟掉。"""
    plan = parse_style_plan(
        _plan(
            segments=[{"start": 5.0, "end": 40.0}],  # 成品約 35s
            overlay_cues=[{"t": 999.0, "kind": "sticker", "asset": "heart", "duration": 2.0}],
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert plan.overlay_cues == []


def test_invalid_style_falls_back_to_theme():
    plan = parse_style_plan(_plan(style="nonsense"), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS)
    assert plan.style == "theme"


def test_highlight_words_capped_at_eight():
    plan = parse_style_plan(
        _plan(highlight_words=[f"詞{i}" for i in range(20)]),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert len(plan.highlight_words) == 8


def test_no_bgm_field_on_the_plan():
    """本版不做 BGM。ClipPlan 不該有 bgm 欄位，即使 LLM 吐了也不解析。"""
    plan = parse_style_plan(
        _plan(bgm="bgm-happy-01"), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS
    )
    assert not hasattr(plan, "bgm")


def test_total_len_property():
    plan = parse_style_plan(_plan(segments=[{"start": 5.0, "end": 40.0}]), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS)
    assert plan.total_len == pytest.approx(sum(s.end - s.start for s in plan.segments))


def test_singing_window_hard_clamps_the_segments():
    """LLM 可能把「唱完歌回頭講話」剪進去。程式層硬夾在實際唱歌區間內。"""
    sing_window = CandidateWindow(
        start=0,
        end=48,
        score=8.0,
        evidence=[
            SignalEvidence(signal="singing", detail="", window_start=5.0, window_end=35.0)
        ],
    )
    plan = parse_style_plan(
        _plan(segments=[{"start": 5.0, "end": 48.0}]),  # LLM 想剪到 48
        TRANSCRIPT,
        48.0,
        "c1",
        sing_window,
        ASSETS,
    )
    assert plan is not None
    assert plan.segments[-1].end <= 35.0  # 被夾回唱歌區間


def test_snap_to_sentences_is_pure():
    start, end = snap_to_sentences(TRANSCRIPT, 7.0, 30.0)
    assert start == 5.0  # 退到句首（5-12）
    assert end == 35.0  # 補到句尾（22-35）


def test_fancy_cue_rejects_unknown_family():
    from pydantic import ValidationError

    from backend.planning.models import FancyCue

    with pytest.raises(ValidationError):
        FancyCue(t=1.0, text="暴衝", family="nonsense")


def test_fancy_cue_defaults_duration():
    from backend.planning.models import FancyCue

    fc = FancyCue(t=1.0, text="暴衝", family="baochong")
    assert fc.duration == 1.8


def test_clip_plan_defaults_fancy_cues_empty():
    plan = parse_style_plan(_plan(), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS)
    assert plan.fancy_cues == []


def test_fancy_cues_are_parsed_and_kept():
    plan = parse_style_plan(
        _plan(
            fancy_cues=[
                {"t": 2.0, "text": "暴衝", "family": "baochong"},
                {"t": 5.0, "text": "笑死", "family": "baofxiao"},
            ]
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert [(f.text, f.family) for f in plan.fancy_cues] == [
        ("暴衝", "baochong"),
        ("笑死", "baofxiao"),
    ]


def test_fancy_cue_with_bad_family_is_dropped():
    plan = parse_style_plan(
        _plan(
            fancy_cues=[
                {"t": 2.0, "text": "暴衝", "family": "baochong"},
                {"t": 3.0, "text": "亂填", "family": "not-a-family"},
            ]
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert [f.family for f in plan.fancy_cues] == ["baochong"]


def test_fancy_cue_outside_the_finished_timeline_is_dropped():
    plan = parse_style_plan(
        _plan(
            segments=[{"start": 5.0, "end": 40.0}],
            fancy_cues=[{"t": 999.0, "text": "暴衝", "family": "baochong"}],
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert plan.fancy_cues == []


def test_fancy_cue_with_empty_text_is_dropped():
    plan = parse_style_plan(
        _plan(fancy_cues=[{"t": 2.0, "text": "   ", "family": "baochong"}]),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert plan.fancy_cues == []


def test_fancy_cues_capped_at_six():
    plan = parse_style_plan(
        _plan(
            fancy_cues=[
                {"t": float(i), "text": f"詞{i}", "family": "baofxiao"} for i in range(10)
            ]
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert len(plan.fancy_cues) == 6
