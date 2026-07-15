import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.planning.models import ClipPlan, ClipSegment, OverlayCue
from backend.planning.to_clip import STYLE_TO_FILTER, STYLE_TO_TEMPLATE, plan_to_clip
from backend.signals.models import CandidateWindow, SignalEvidence

TRANSCRIPT = AnnotatedTranscript(
    segments=[
        TranscriptSegment(start=10.0, end=14.0, speaker="主播", text="這句超扯的"),
        TranscriptSegment(start=14.0, end=18.0, speaker="主播", text="我當場笑出來"),
    ]
)

PLAN = ClipPlan(
    clip_id="clip1",
    segments=[ClipSegment(start=10.0, end=18.0)],
    clip_type="retention",
    style="funny",
    title="被國小同學搭訕",
    hashtags=["#扯"],
    reason="完整事件弧",
    highlight_words=["超扯"],
    overlay_cues=[
        OverlayCue(t=2.0, kind="sticker", asset="laugh_tears", duration=2.0),
        OverlayCue(t=5.0, kind="effect", asset="vfx-shake", duration=1.5),
    ],
    source_window=CandidateWindow(
        start=0,
        end=30,
        score=7.0,
        evidence=[SignalEvidence(signal="chat_velocity", detail="chat 8 則，基線的 8 倍")],
    ),
)


def _clip():
    return plan_to_clip(PLAN, TRANSCRIPT, clip_id="clip1", session_id="sess1")


def test_segments_carry_source_time_and_evidence():
    clip = _clip()
    assert len(clip.segments) == 1
    seg = clip.segments[0]
    assert seg.src_start == 10.0
    assert seg.src_end == 18.0
    assert seg.score == 7.0
    assert seg.signal_label  # 訊號標籤有填


def test_program_duration_invariant_holds():
    clip = _clip()
    assert clip.program_duration() == pytest.approx(8.0)


def test_four_tracks_are_produced():
    clip = _clip()
    assert [t.kind for t in clip.tracks] == ["text", "sticker", "vfx", "filter"]


def test_track_order_puts_text_on_top():
    """前端型別註解：tracks[0] 是螢幕最上層。文字必須蓋在最上面。"""
    assert _clip().tracks[0].kind == "text"


def test_title_uses_a_fancy_template():
    clip = _clip()
    text_items = clip.tracks[0].items
    title = text_items[0]
    assert title.text == "被國小同學搭訕"
    assert title.style.template_id == STYLE_TO_TEMPLATE["funny"]
    assert title.y < 30  # 標題在畫面上方


def test_subtitles_are_plain_text_with_highlight_spans():
    clip = _clip()
    subs = clip.tracks[0].items[1:]  # [0] 是標題
    assert [s.text for s in subs] == ["這句超扯的", "我當場笑出來"]
    assert subs[0].style.template_id is None
    assert subs[0].spans[0].length == 2  # 「超扯」
    assert subs[1].spans == []


def test_sticker_cue_becomes_a_sticker_item():
    clip = _clip()
    stickers = clip.tracks[1].items
    assert len(stickers) == 1
    assert stickers[0].asset_id == "laugh_tears"
    assert stickers[0].start == 2.0
    assert stickers[0].end == 4.0  # t + duration


def test_effect_cue_becomes_a_vfx_item():
    clip = _clip()
    vfx = clip.tracks[2].items
    assert len(vfx) == 1
    assert vfx[0].effect_id == "vfx-shake"
    assert vfx[0].start == 5.0
    assert vfx[0].end == 6.5


def test_style_maps_to_a_filter_covering_the_whole_clip():
    clip = _clip()
    filters = clip.tracks[3].items
    assert len(filters) == 1
    assert filters[0].filter_id == STYLE_TO_FILTER["funny"]
    assert filters[0].start == 0.0
    assert filters[0].end == pytest.approx(clip.program_duration())


def test_theme_style_adds_no_filter():
    """theme（知識、觀點）不套濾鏡 —— 自然的畫面比較可信。"""
    plan = PLAN.model_copy(update={"style": "theme"})
    clip = plan_to_clip(plan, TRANSCRIPT, clip_id="c", session_id="s")
    assert clip.tracks[3].items == []


def test_every_referenced_asset_exists_in_the_catalog():
    """產出的 Clip 引用的每一個 id 都必須在 catalog 裡，否則 render 時查不到。"""
    from backend.catalog.filters import load_filters
    from backend.catalog.templates import load_templates
    from backend.catalog.vfx import load_vfx

    template_ids = {t.id for t in load_templates()}
    filter_ids = {f.id for f in load_filters()}
    vfx_ids = {v.id for v in load_vfx()}

    assert set(STYLE_TO_TEMPLATE.values()) <= template_ids
    assert {f for f in STYLE_TO_FILTER.values() if f} <= filter_ids

    # 貼圖已捨棄（catalog 無貼圖）；plan_to_clip 仍支援貼圖 item，故不查 sticker 軌
    clip = _clip()
    for item in clip.tracks[2].items:
        assert item.effect_id in vfx_ids


def test_long_title_is_truncated_for_the_overlay():
    from backend.planning.to_clip import TITLE_MAX_CHARS

    plan = PLAN.model_copy(update={"title": "這是一個非常非常長會爆版的花字標題超過上限一大截"})
    clip = plan_to_clip(plan, TRANSCRIPT, clip_id="c", session_id="s")
    title_item = clip.tracks[0].items[0]  # 標題是 text 軌第一個
    assert len(title_item.text) <= TITLE_MAX_CHARS
    assert title_item.text.endswith("…")
    assert clip.title == plan.title  # clip.title（UI/檔名）保留完整


def test_de_silence_splits_on_quiet_gap():
    tr = AnnotatedTranscript(segments=[
        TranscriptSegment(start=10.0, end=13.0, speaker="主播", text="前半"),
        TranscriptSegment(start=16.0, end=18.0, speaker="主播", text="後半"),
    ])
    plan = PLAN.model_copy(update={"segments": [ClipSegment(start=10.0, end=18.0)]})
    clip = plan_to_clip(plan, tr, clip_id="c", session_id="s", events=[], duration_sec=100.0)
    assert len(clip.segments) == 2  # 中間 3 秒乾等被切掉
    assert clip.segments[0].transition_out is None  # 去留白用硬切
    assert clip.program_duration() < 8.0  # 成品比原區間短（留白沒了）
