import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.domain.clip import VideoSegment
from backend.planning.subtitles import derive_subtitle_items, find_spans

TRANSCRIPT = AnnotatedTranscript(
    segments=[
        TranscriptSegment(start=0.0, end=5.0, speaker="主播", text="開場白不會被剪進去"),
        TranscriptSegment(start=10.0, end=14.0, speaker="主播", text="這句超扯的"),
        TranscriptSegment(start=14.0, end=18.0, speaker="主播", text="我當場笑出來"),
        TranscriptSegment(start=50.0, end=54.0, speaker="主播", text="後面這段也有被剪"),
        TranscriptSegment(start=90.0, end=95.0, speaker="主播", text="這句在剪掉的區間"),
    ]
)

# 兩段：來源 10-18（成品 0-8）與來源 50-54（成品 8-12）
SEGMENTS = [
    VideoSegment(id="s1", src_start=10.0, src_end=18.0),
    VideoSegment(id="s2", src_start=50.0, src_end=54.0),
]


def test_find_spans_locates_highlight_words():
    spans = find_spans("這句超扯的", ["超扯"])
    assert len(spans) == 1
    assert spans[0].start == 2
    assert spans[0].length == 2


def test_find_spans_ignores_words_not_present():
    assert find_spans("這句超扯的", ["不存在"]) == []


def test_find_spans_handles_multiple_words():
    spans = find_spans("超扯而且很好笑", ["超扯", "好笑"])
    assert [(s.start, s.length) for s in spans] == [(0, 2), (5, 2)]


def test_find_spans_does_not_overlap():
    """長詞優先，已標記的區段不重複標 —— 否則會產生巢狀的顏色標記。"""
    spans = find_spans("笑死我了", ["笑死", "笑"])
    assert len(spans) == 1
    assert spans[0].length == 2  # 只有「笑死」，不會再標一次「笑」


def test_subtitles_only_cover_the_kept_segments():
    """沒被剪進去的逐字稿不該出現字幕。"""
    items = derive_subtitle_items(TRANSCRIPT, SEGMENTS, [])
    texts = [i.text for i in items]
    assert "開場白不會被剪進去" not in texts
    assert "這句在剪掉的區間" not in texts
    assert texts == ["這句超扯的", "我當場笑出來", "後面這段也有被剪"]


def test_subtitles_are_on_the_finished_timeline():
    """字幕的 start/end 是成品時間，不是來源時間。"""
    items = derive_subtitle_items(TRANSCRIPT, SEGMENTS, [])
    # 來源 10-14 → 成品 0-4
    assert items[0].start == pytest.approx(0.0)
    assert items[0].end == pytest.approx(4.0)
    # 來源 14-18 → 成品 4-8
    assert items[1].start == pytest.approx(4.0)
    # 來源 50-54 → 成品 8-12（第二段接在第一段後面）
    assert items[2].start == pytest.approx(8.0)
    assert items[2].end == pytest.approx(12.0)


def test_subtitles_carry_highlight_spans():
    items = derive_subtitle_items(TRANSCRIPT, SEGMENTS, ["超扯"])
    assert items[0].spans[0].length == 2
    assert items[1].spans == []  # 這句沒有重點詞


def test_subtitles_are_plain_text_not_fancy_templates():
    """字幕是純文字（templateId=None），花字模板只用在標題。

    有模板時 spans 會失效（設計 §8.2），所以字幕不能用模板 —— 否則重點字就沒了。
    """
    for item in derive_subtitle_items(TRANSCRIPT, SEGMENTS, ["超扯"]):
        assert item.style.template_id is None
