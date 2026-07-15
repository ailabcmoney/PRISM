from pathlib import Path

from backend.domain.clip import (
    Clip, FilterItem, StickerItem, Track, VfxItem, VideoSegment,
)
from backend.render.filtergraph import StickerInput, build_style_filtergraph


def _clip(tracks):
    return Clip(id="c", session_id="s", title="t",
                segments=[VideoSegment(id="v", src_start=0.0, src_end=10.0)], tracks=tracks)


def _fc(clip, canvas=(1080, 1920), ass=None, stickers=()):
    return build_style_filtergraph(clip, canvas, ass, list(stickers), Path("assets/fonts"))


def test_portrait_source_passes_through_canvas():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fc, v, a, warns = _fc(clip)
    assert "gblur" not in fc  # 1080x1920 → 不需要模糊補邊
    assert "loudnorm=I=-16:TP=-1.5:LRA=11" in fc


def test_landscape_source_gets_fit_and_blur_pad():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fc, *_ = _fc(clip, canvas=(1920, 1080))
    assert "gblur=sigma=18" in fc  # fit + 模糊補邊


def test_full_clip_filter_is_chained_in_place():
    clip = _clip([Track(id="f", kind="filter",
                        items=[FilterItem(id="fl", kind="filter", start=0.0, end=10.0,
                                          filter_id="color-01-vivid")])])
    fc, *_ = _fc(clip)
    assert "eq=" in fc            # 濾鏡 vf 進了 chain
    assert "split" not in fc.split("loudnorm")[0]  # 全片濾鏡直接鏈，不 split


def test_unknown_filter_is_skipped_with_warning():
    clip = _clip([Track(id="f", kind="filter",
                        items=[FilterItem(id="fl", kind="filter", start=0.0, end=10.0,
                                          filter_id="color-nope")])])
    fc, v, a, warns = _fc(clip)
    assert any("color-nope" in w for w in warns)


def test_vfx_is_time_gated_via_split_overlay():
    clip = _clip([
        Track(id="x", kind="vfx", items=[VfxItem(id="vx", kind="vfx", start=2.0, end=4.0,
                                                 effect_id="vfx-shake", intensity=100.0)]),
        Track(id="f", kind="filter", items=[]),
    ])
    fc, *_ = _fc(clip)
    assert "split" in fc and "overlay" in fc
    assert "enable='between(t,2.0,4.0)'" in fc


def test_sticker_becomes_an_overlay_input():
    item = StickerItem(id="st", kind="sticker", start=1.0, end=3.0, asset_id="laugh_tears",
                       x=50.0, y=40.0, scale=100.0)
    clip = _clip([
        Track(id="st", kind="sticker", items=[item]),
        Track(id="f", kind="filter", items=[]),
    ])
    fc, v, a, warns = _fc(clip, stickers=[StickerInput(item=item, path=Path("laugh.png"))])
    assert "overlay=" in fc
    assert "eof_action=repeat" in fc
    assert "enable='between(t,1.0,3.0)'" in fc


def test_subtitles_are_burned_when_ass_present():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fc, *_ = _fc(clip, ass=Path("/tmp/x.ass"))
    assert "subtitles=" in fc and "fontsdir=" in fc


def test_layer_order_filter_below_text():
    """疊加順序：畫布 → filter → vfx → sticker → 字幕（設計 §5.2）。字幕在濾鏡之後。"""
    clip = _clip([
        Track(id="f", kind="filter", items=[FilterItem(id="fl", kind="filter", start=0.0, end=10.0,
                                                       filter_id="color-01-vivid")]),
    ])
    fc, *_ = _fc(clip, ass=Path("/tmp/x.ass"))
    assert fc.index("eq=") < fc.index("subtitles=")
