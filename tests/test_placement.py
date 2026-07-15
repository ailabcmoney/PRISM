from pathlib import Path

import pytest

from backend.domain.clip import Clip, StickerItem, Track, VideoSegment
from backend.planning.placement import ZONE_XY, place_stickers

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def _clip_with_sticker(start=0.2):
    return Clip(
        id="c", session_id="s", title="t",
        segments=[VideoSegment(id="v", src_start=0.0, src_end=1.0)],
        tracks=[Track(id="stk", kind="sticker", items=[
            StickerItem(id="s0", kind="sticker", start=start, end=start + 0.3,
                        asset_id="laugh_tears", x=50.0, y=40.0, scale=100.0)])],
    )


def test_places_sticker_to_zone():
    clip = _clip_with_sticker()
    warns = place_stickers(clip, TINY, place=lambda jpg, desc: "右下")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) == ZONE_XY["右下"]
    assert warns == []


def test_invalid_zone_keeps_position():
    clip = _clip_with_sticker()
    warns = place_stickers(clip, TINY, place=lambda jpg, desc: "外太空")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) == (50.0, 40.0)  # 維持原位
    assert any("無效" in w for w in warns)


def test_out_of_range_time_keeps_position():
    clip = _clip_with_sticker(start=5.0)  # 成品只有 1s，5.0 超出範圍
    warns = place_stickers(clip, TINY, place=lambda jpg, desc: "右下")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) == (50.0, 40.0)
    assert any("超出範圍" in w for w in warns)


def test_no_sticker_track_is_noop():
    clip = Clip(id="c", session_id="s", title="t",
                segments=[VideoSegment(id="v", src_start=0.0, src_end=1.0)],
                tracks=[Track(id="f", kind="filter", items=[])])
    assert place_stickers(clip, TINY, place=lambda jpg, desc: "右下") == []


@pytest.mark.gateway
def test_gateway_placer_assigns_valid_zone():
    from backend.planning.placement import make_gateway_placer

    clip = _clip_with_sticker()
    place_stickers(clip, TINY, make_gateway_placer())
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) in ZONE_XY.values()
