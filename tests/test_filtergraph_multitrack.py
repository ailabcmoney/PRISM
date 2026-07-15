"""同 kind 多軌：第二條 filter 軌（tr-rhythm）的濾鏡必須進 filtergraph。"""
from pathlib import Path

from backend.render.assets import resolve_filter
from backend.domain.clip import Clip, FilterItem, Track, VideoSegment
from backend.render.filtergraph import build_style_filtergraph


def _clip_with_two_filter_tracks() -> Clip:
    return Clip(
        id="c1",
        session_id="s1",
        title="t",
        segments=[VideoSegment(id="seg0", src_start=0.0, src_end=10.0)],
        tracks=[
            Track(id="tr-filter", kind="filter", items=[
                FilterItem(id="flt0", kind="filter", start=0.0, end=10.0, filter_id="color-01-vivid"),
            ]),
            Track(id="tr-rhythm", kind="filter", items=[
                FilterItem(id="rhy0", kind="filter", start=0.0, end=10.0, filter_id="rhythm-15-pulse-zoom"),
            ]),
        ],
    )


def test_second_filter_track_reaches_filtergraph(tmp_path: Path):
    fc, _v, _a, warnings = build_style_filtergraph(
        _clip_with_two_filter_tracks(), (1080, 1920), None, [], [], tmp_path
    )
    color_vf, _ = resolve_filter("color-01-vivid")
    rhythm_vf, _ = resolve_filter("rhythm-15-pulse-zoom")
    assert color_vf in fc
    assert rhythm_vf in fc
    assert not warnings
