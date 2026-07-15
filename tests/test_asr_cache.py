from pathlib import Path

from backend.asr.cache import load_cached_transcript, save_transcript, transcript_key
from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.store.blobs import LocalStorage


def test_cache_key_follows_content_not_name(tmp_path: Path):
    a = tmp_path / "a.mp4"
    a.write_bytes(b"video-bytes")
    b = tmp_path / "b.mp4"
    b.write_bytes(b"video-bytes")  # 同內容不同檔名
    assert transcript_key(a) == transcript_key(b)


def test_save_then_load_round_trip(tmp_path: Path):
    store = LocalStorage(tmp_path / "blobs")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"xyz")
    t = AnnotatedTranscript(
        segments=[TranscriptSegment(start=0.0, end=1.0, speaker="主播", text="哈囉")]
    )
    save_transcript(store, video, t)
    loaded = load_cached_transcript(store, video)
    assert loaded is not None
    assert loaded.segments[0].text == "哈囉"


def test_miss_returns_none(tmp_path: Path):
    store = LocalStorage(tmp_path / "blobs")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"xyz")
    assert load_cached_transcript(store, video) is None


def test_session_scoped_transcript_round_trip(tmp_path: Path):
    from backend.asr.cache import (
        load_session_transcript,
        save_session_transcript,
        session_transcript_key,
    )

    storage = LocalStorage(tmp_path / "blobs")
    t = AnnotatedTranscript(
        segments=[TranscriptSegment(start=1.0, end=2.0, speaker="主播", text="嗨")]
    )
    assert load_session_transcript(storage, "sess1") is None
    save_session_transcript(storage, "sess1", t)
    assert storage.exists(session_transcript_key("sess1"))
    got = load_session_transcript(storage, "sess1")
    assert got is not None and got.segments[0].text == "嗨"
