from pathlib import Path

from backend.asr.cache import load_cached_transcript, save_transcript, transcript_cache_path
from backend.asr.models import AnnotatedTranscript, TranscriptSegment


def test_cache_key_follows_content_not_name(tmp_path: Path):
    a = tmp_path / "a.mp4"
    a.write_bytes(b"video-bytes")
    b = tmp_path / "b.mp4"
    b.write_bytes(b"video-bytes")  # 同內容不同檔名
    assert transcript_cache_path(tmp_path, a).name == transcript_cache_path(tmp_path, b).name


def test_save_then_load_round_trip(tmp_path: Path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"xyz")
    t = AnnotatedTranscript(
        segments=[TranscriptSegment(start=0.0, end=1.0, speaker="主播", text="哈囉")]
    )
    save_transcript(tmp_path, video, t)
    loaded = load_cached_transcript(tmp_path, video)
    assert loaded is not None
    assert loaded.segments[0].text == "哈囉"


def test_miss_returns_none(tmp_path: Path):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"xyz")
    assert load_cached_transcript(tmp_path, video) is None
