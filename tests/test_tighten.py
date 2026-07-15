from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.planning.models import ClipSegment
from backend.planning.tighten import tighten_ranges


def _seg(a, b):
    return TranscriptSegment(start=a, end=b, speaker="主播", text="x")


def _chat(ms):
    return AudienceEvent(event_id=f"c{ms}", at_ms=ms, kind=AudienceEventKind.CHAT)


def test_contiguous_transcript_is_noop():
    # 兩句相接、無大空檔 → 不切，維持整段
    tr = AnnotatedTranscript(segments=[_seg(10.0, 14.0), _seg(14.0, 18.0)])
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    assert groups == [[(10.0, 18.0)]]


def test_quiet_gap_is_cut():
    # 兩句之間 3 秒空檔、聊天室也冷 → 切成兩塊、丟掉中間留白
    tr = AnnotatedTranscript(segments=[_seg(10.0, 13.0), _seg(16.0, 18.0)])
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    assert len(groups[0]) == 2  # 切開
    (a0, b0), (a1, b1) = groups[0]
    assert b0 < a1  # 中間那段留白被丟掉


def test_active_chat_gap_is_kept():
    # 同樣 3 秒空檔，但空檔內聊天爆量 → 保留（主播在互動）
    tr = AnnotatedTranscript(segments=[_seg(10.0, 13.0), _seg(16.0, 18.0)])
    events = [_chat(ms) for ms in range(13000, 16000, 100)]  # 空檔內 30 則
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, events, 100.0)
    assert len(groups[0]) == 1  # 沒切，留白保留


def test_range_without_transcript_is_kept_as_is():
    tr = AnnotatedTranscript(segments=[_seg(0.0, 2.0)])  # 不涵蓋 [10,18]
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    assert groups == [[(10.0, 18.0)]]


def test_pieces_stay_within_segment_bounds():
    tr = AnnotatedTranscript(segments=[_seg(9.0, 13.0), _seg(16.0, 19.0)])  # 超出 [10,18]
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], tr, [], 100.0)
    for a, b in groups[0]:
        assert 10.0 <= a < b <= 18.0  # padding 夾在段落內
