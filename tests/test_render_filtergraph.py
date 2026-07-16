from pathlib import Path

from backend.domain.clip import (
    Clip, FilterItem, StickerItem, TextItem, TextStyle, Track, VfxItem, VideoSegment,
)
from backend.render.filtergraph import FancyTitleInput, StickerInput, build_style_filtergraph


def _clip(tracks):
    return Clip(id="c", session_id="s", title="t",
                segments=[VideoSegment(id="v", src_start=0.0, src_end=10.0)], tracks=tracks)


def _fc(clip, canvas=(1080, 1920), ass=None, stickers=(), fancy=()):
    return build_style_filtergraph(clip, canvas, ass, list(stickers), list(fancy), Path("assets/fonts"))


def _title(start=0.5, end=3.5, x=50.0, y=15.0, scale=100.0):
    return TextItem(id="t", kind="text", start=start, end=end, text="標題",
                    x=x, y=y, style=TextStyle(template_id="biaoti-01-namecard", scale=scale))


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
    assert "scale=170:-1" in fc  # 170px design-space width at scale 100 → matches PreviewStage


def test_sticker_width_tracks_scale():
    item = StickerItem(id="st", kind="sticker", start=1.0, end=3.0, asset_id="laugh_tears",
                       x=50.0, y=40.0, scale=50.0)
    clip = _clip([Track(id="st", kind="sticker", items=[item])])
    fc, *_ = _fc(clip, stickers=[StickerInput(item=item, path=Path("laugh.png"))])
    assert "scale=85:-1" in fc  # 170 * 50/100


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


def test_fancy_title_overlays_as_alpha_input():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fi = FancyTitleInput(item=_title(), path=Path("fx.mov"))
    fc, v, a, warns = _fc(clip, fancy=[fi])
    assert "eof_action=pass" in fc                     # 花字放完底片通過
    assert "setpts=PTS+0.5/TB" in fc                   # 動畫對齊 start
    assert "enable='between(t,0.5,3.5)'" in fc


def test_fancy_title_input_index_follows_stickers():
    """一個 sticker（idx 1）+ 一個花字 → 花字用 idx 2。"""
    item = StickerItem(id="s", kind="sticker", start=0.1, end=0.3, asset_id="laugh_tears",
                       x=50.0, y=40.0, scale=100.0)
    clip = _clip([
        Track(id="st", kind="sticker", items=[item]),
        Track(id="f", kind="filter", items=[]),
    ])
    si = StickerInput(item=item, path=Path("s.png"))
    fi = FancyTitleInput(item=_title(), path=Path("fx.mov"))
    fc, *_ = _fc(clip, stickers=[si], fancy=[fi])
    assert "[2:v]scale=" in fc                          # 花字接在 sticker（idx 1）之後


def test_fancy_title_is_layered_above_subtitles():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fi = FancyTitleInput(item=_title(), path=Path("fx.mov"))
    fc, *_ = _fc(clip, ass=Path("/tmp/x.ass"), fancy=[fi])
    assert fc.index("subtitles=") < fc.index("eof_action=pass")  # 字幕先、花字疊其上
