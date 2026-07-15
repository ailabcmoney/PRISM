from pathlib import Path

from backend.domain.clip import Clip, TextItem, TextStyle, Track, VideoSegment
from backend.planning.fancy_placement import place_fancy_texts
from backend.planning.placement import STICKER_ZONES, ZONE_XY

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def _fancy(id_, start, end, text="笑死"):
    return TextItem(
        id=id_, kind="text", start=start, end=end, text=text,
        x=50.0, y=40.0, style=TextStyle(template_id="baofxiao-01-slam"), spans=[],
    )


def _clip(fancies):
    return Clip(
        id="c", session_id="s", title="t",
        segments=[VideoSegment(id="v", src_start=0.0, src_end=1.0)],
        tracks=[Track(id="tr-fancy", kind="text", items=fancies)],
    )


def test_places_fancy_to_zone():
    clip = _clip([_fancy("fan0", 0.2, 0.5)])
    warns = place_fancy_texts(clip, TINY, place=lambda jpg, desc: "右下")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) == ZONE_XY["右下"]
    assert warns == []


def test_overlapping_fancies_get_different_zones():
    """同時段兩個花字不能疊在同一格 —— 第二個要避開第一個佔的格。"""
    clip = _clip([_fancy("fan0", 0.2, 0.6, "暴衝"), _fancy("fan1", 0.3, 0.7, "笑死")])
    place_fancy_texts(clip, TINY, place=lambda jpg, desc: "右下")  # placer 每次都想放右下
    a, b = clip.tracks[0].items
    assert (a.x, a.y) == ZONE_XY["右下"]  # 第一個拿到右下
    assert (b.x, b.y) != ZONE_XY["右下"]  # 第二個被迫換格
    assert (b.x, b.y) in {ZONE_XY[z] for z in STICKER_ZONES}


def test_invalid_zone_downgrades_to_safe():
    clip = _clip([_fancy("fan0", 0.2, 0.5)])
    warns = place_fancy_texts(clip, TINY, place=lambda jpg, desc: "外太空")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) in {ZONE_XY[z] for z in STICKER_ZONES}  # 落在合法安全格
    assert any("降級" in w for w in warns)


def test_no_fancy_track_is_noop():
    clip = Clip(
        id="c", session_id="s", title="t",
        segments=[VideoSegment(id="v", src_start=0.0, src_end=1.0)],
        tracks=[Track(id="tr-filter", kind="filter", items=[])],
    )
    assert place_fancy_texts(clip, TINY, place=lambda jpg, desc: "右下") == []
