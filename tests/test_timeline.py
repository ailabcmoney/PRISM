from dataclasses import dataclass

import pytest

from backend.domain.timeline import (
    build_spans,
    program_duration,
    program_to_source,
    source_to_program,
)


@dataclass(frozen=True)
class Seg:
    src_start: float
    src_end: float


SEGS = [Seg(10.0, 20.0), Seg(100.0, 105.0), Seg(50.0, 52.5)]
# 成品時間軸：[0,10) 來自 10-20；[10,15) 來自 100-105；[15,17.5) 來自 50-52.5


def test_program_duration_is_sum_of_segment_lengths():
    """硬不變量：成品總長 = Σ(srcEnd - srcStart)。轉場不得改變它。"""
    assert program_duration(SEGS) == pytest.approx(17.5)


def test_program_duration_of_empty_is_zero():
    assert program_duration([]) == 0.0


def test_build_spans_lays_segments_end_to_end():
    spans = build_spans(SEGS)
    assert [(s.prog_start, s.prog_end) for s in spans] == [
        (0.0, 10.0),
        (10.0, 15.0),
        (15.0, 17.5),
    ]
    assert spans[-1].prog_end == pytest.approx(program_duration(SEGS))


def test_program_to_source_maps_into_the_right_segment():
    spans = build_spans(SEGS)
    assert program_to_source(spans, 0.0) == pytest.approx(10.0)
    assert program_to_source(spans, 9.999) == pytest.approx(19.999)
    assert program_to_source(spans, 10.0) == pytest.approx(100.0)  # 段落邊界屬於後段
    assert program_to_source(spans, 16.0) == pytest.approx(51.0)


def test_program_to_source_outside_the_timeline_is_none():
    spans = build_spans(SEGS)
    assert program_to_source(spans, -0.1) is None
    assert program_to_source(spans, 17.5) is None  # 半開區間，尾端不含


def test_source_to_program_is_the_inverse():
    spans = build_spans(SEGS)
    for t in (10.0, 15.5, 100.0, 104.9, 50.0, 52.4):
        p = source_to_program(spans, t)
        assert p is not None
        assert program_to_source(spans, p) == pytest.approx(t)


def test_source_time_not_used_by_any_segment_is_none():
    spans = build_spans(SEGS)
    assert source_to_program(spans, 30.0) is None  # 沒有段落涵蓋 30s
    assert source_to_program(spans, 20.0) is None  # 第一段的 end 是半開的
