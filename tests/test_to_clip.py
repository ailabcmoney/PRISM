import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.planning.models import ClipPlan, ClipSegment, FancyCue, OverlayCue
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


def _track(clip, track_id):
    return next(t for t in clip.tracks if t.id == track_id)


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


def test_six_tracks_are_produced():
    clip = _clip()
    assert [t.id for t in clip.tracks] == [
        "tr-caption", "tr-headline", "tr-fancy", "tr-sticker", "tr-vfx", "tr-filter",
    ]
    assert [t.kind for t in clip.tracks] == [
        "text", "text", "text", "sticker", "vfx", "filter",
    ]


def test_track_order_puts_text_on_top():
    """前端型別註解：tracks[0] 是螢幕最上層。文字必須蓋在最上面。"""
    assert _clip().tracks[0].kind == "text"


def test_title_uses_a_fancy_template():
    title = _track(_clip(), "tr-headline").items[0]
    assert title.text == "被國小同學搭訕"
    assert title.style.template_id == STYLE_TO_TEMPLATE["funny"]
    assert title.y < 30  # 標題在畫面上方


def test_long_title_is_truncated_to_fit_the_template():
    """標題套花字模板不換行、字級固定，超過上限會爆版 → 截斷加「…」。
    但 Clip.title（前端清單用的片名）保留完整。"""
    long = "這是一個非常非常非常冗長會爆版的標題不可能放得下"
    plan = PLAN.model_copy(update={"title": long})
    clip = plan_to_clip(plan, TRANSCRIPT, clip_id="c", session_id="s")
    headline = _track(clip, "tr-headline").items[0].text
    assert len(headline) <= 14
    assert headline.endswith("…")
    assert clip.title == long  # 片名不截斷


def test_short_title_is_left_untouched():
    headline = _track(_clip(), "tr-headline").items[0].text
    assert headline == "被國小同學搭訕"  # 7 字，不動


def test_subtitles_are_plain_text_with_highlight_spans():
    subs = _track(_clip(), "tr-caption").items
    assert [s.text for s in subs] == ["這句超扯的", "我當場笑出來"]
    assert subs[0].style.template_id is None
    assert subs[0].spans[0].length == 2  # 「超扯」
    assert subs[1].spans == []


def test_sticker_cue_becomes_a_sticker_item():
    stickers = _track(_clip(), "tr-sticker").items
    assert len(stickers) == 1
    assert stickers[0].asset_id == "laugh_tears"
    assert stickers[0].start == 2.0
    assert stickers[0].end == 4.0  # t + duration


def test_effect_cue_becomes_a_vfx_item():
    vfx = _track(_clip(), "tr-vfx").items
    assert len(vfx) == 1
    assert vfx[0].effect_id == "vfx-shake"
    assert vfx[0].start == 5.0
    assert vfx[0].end == 6.5


def test_style_maps_to_a_filter_covering_the_whole_clip():
    clip = _clip()
    filters = _track(clip, "tr-filter").items
    assert len(filters) == 1
    assert filters[0].filter_id == STYLE_TO_FILTER["funny"]
    assert filters[0].start == 0.0
    assert filters[0].end == pytest.approx(clip.program_duration())


def test_theme_style_adds_no_filter():
    """theme（知識、觀點）不套濾鏡 —— 自然的畫面比較可信。"""
    plan = PLAN.model_copy(update={"style": "theme"})
    clip = plan_to_clip(plan, TRANSCRIPT, clip_id="c", session_id="s")
    assert _track(clip, "tr-filter").items == []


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
    for item in _track(clip, "tr-vfx").items:
        assert item.effect_id in vfx_ids


def _fancy_plan(cues):
    return PLAN.model_copy(update={"fancy_cues": cues})


def test_fancy_cues_become_a_fancy_track():
    clip = plan_to_clip(
        _fancy_plan(
            [
                FancyCue(t=1.0, text="暴衝", family="baochong"),
                FancyCue(t=4.0, text="笑死", family="baofxiao"),
            ]
        ),
        TRANSCRIPT,
        clip_id="clip1",
        session_id="sess1",
    )
    fancy = _track(clip, "tr-fancy").items
    assert [f.id for f in fancy] == ["fan0", "fan1"]
    assert [f.text for f in fancy] == ["暴衝", "笑死"]
    # 家族 → 代表模板（家族第一支）
    assert fancy[0].style.template_id == "baochong-01-count"
    assert fancy[1].style.template_id == "baofxiao-01-slam"
    # deterministic 位置，落在 0..100
    assert all(0.0 <= f.x <= 100.0 and 0.0 <= f.y <= 100.0 for f in fancy)
    assert fancy[0].start == 1.0
    assert fancy[0].end == pytest.approx(2.8)  # t + FANCY_DURATION(1.8)


def test_fancy_track_is_empty_when_no_cues():
    clip = _clip()  # PLAN 無 fancy_cues
    assert _track(clip, "tr-fancy").items == []


def test_fancy_cue_at_the_tail_is_skipped():
    """t 落在片尾致 end<=start（零長度）→ 跳過，避免 domain 驗證失敗。"""
    clip = plan_to_clip(
        _fancy_plan([FancyCue(t=8.0, text="尾", family="baofxiao")]),  # total=8.0
        TRANSCRIPT,
        clip_id="clip1",
        session_id="sess1",
    )
    assert _track(clip, "tr-fancy").items == []


def test_fancy_degrades_to_empty_when_template_missing(monkeypatch):
    """家族查無代表模板（目錄失敗）→ 跳過該花字，不弄壞 clip。"""
    monkeypatch.setattr("backend.planning.to_clip._family_template", lambda fam: None)
    clip = plan_to_clip(
        _fancy_plan([FancyCue(t=1.0, text="暴衝", family="baochong")]),
        TRANSCRIPT,
        clip_id="clip1",
        session_id="sess1",
    )
    assert _track(clip, "tr-fancy").items == []


def test_clip_carries_plan_reason_and_hashtags_as_tags():
    clip = _clip()
    assert clip.reason == "完整事件弧"   # 來自 PLAN.reason
    assert clip.tags == ["#扯"]          # 來自 PLAN.hashtags
