from pathlib import Path

import pytest

from backend.domain.clip import (
    Clip, FilterItem, StickerItem, TextItem, TextStyle, TextSpan, Track, VfxItem, VideoSegment,
)
from backend.render.compiler import compile_clip
from backend.render.probe import probe_dimensions, probe_duration

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def _rich_clip():
    # tiny.mp4 是 1s；用兩小段（各 0.4s）湊出成品，掛上四軌各一個 item
    segs = [VideoSegment(id="s0", src_start=0.1, src_end=0.5, transition_out="淡入淡出"),
            VideoSegment(id="s1", src_start=0.5, src_end=0.9)]
    return Clip(id="c1", session_id="sess1", title="測試",
                segments=segs,
                tracks=[
                    Track(id="text", kind="text", items=[
                        TextItem(id="sub", kind="text", start=0.0, end=0.7, text="哈囉超扯",
                                 x=50.0, y=85.0, style=TextStyle(template_id=None),
                                 spans=[TextSpan(start=2, length=2, color="#ffd93d")])]),
                    Track(id="stk", kind="sticker", items=[
                        StickerItem(id="s", kind="sticker", start=0.1, end=0.6,
                                    asset_id="laugh_tears", x=50.0, y=40.0, scale=100.0)]),
                    Track(id="vfx", kind="vfx", items=[
                        VfxItem(id="v", kind="vfx", start=0.2, end=0.5,
                                effect_id="vfx-flash", intensity=100.0)]),
                    Track(id="flt", kind="filter", items=[
                        FilterItem(id="f", kind="filter", start=0.0, end=0.8,
                                   filter_id="color-01-vivid")]),
                ])


def test_compile_produces_a_portrait_mp4(tmp_path):
    out = tmp_path / "out.mp4"
    result = compile_clip(_rich_clip(), TINY, out, tmp_path / "work")
    assert result.output_path.exists()
    assert probe_dimensions(out) == (1080, 1920)
    # 成品時長 ≈ programDuration（0.4 + 0.4 = 0.8）
    assert probe_duration(out) == pytest.approx(0.8, abs=0.2)


def test_unknown_asset_ids_degrade_but_still_render(tmp_path):
    clip = _rich_clip()
    clip.tracks[3].items[0] = FilterItem(id="f", kind="filter", start=0.0, end=0.8,
                                         filter_id="color-does-not-exist")
    out = tmp_path / "out.mp4"
    result = compile_clip(clip, TINY, out, tmp_path / "work")
    assert out.exists()  # 仍出片
    assert any("color-does-not-exist" in w for w in result.warnings)
