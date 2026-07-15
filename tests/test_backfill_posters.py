from pathlib import Path

from backend.store.blobs import LocalStorage
from backend.store.repo import SessionRow
from scripts.backfill_posters import backfill

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def _session(repo, sid="s1", streamer="3654414"):
    repo.upsert_streamer(streamer, "村莊妮")
    repo.create_session(SessionRow(
        id=sid, streamer_id=streamer, title="t", duration_sec=1.0,
        comment_count=0, gift_count=0, highlight_count=0,
        video_path=f"sessions/{sid}/source.mp4", log_path=None,
        created_at="2026-01-01T00:00:00Z"))


def test_backfill_generates_missing_posters(repo, tmp_path):
    storage = LocalStorage(tmp_path / "blobs")
    _session(repo)
    storage.put("sessions/s1/source.mp4", TINY)   # 真實 mp4 當來源
    repo.save_clip("c1", "s1", '{"id":"c1"}')
    storage.put("renders/c1.mp4", TINY)           # 真實 mp4 當成品

    backfill(repo, storage)

    assert storage.exists("posters/s1.jpg")
    assert storage.exists("posters/c1.jpg")


def test_backfill_skips_clip_without_render(repo, tmp_path):
    storage = LocalStorage(tmp_path / "blobs")
    _session(repo)
    storage.put("sessions/s1/source.mp4", TINY)
    repo.save_clip("c1", "s1", '{"id":"c1"}')     # 沒有 renders/c1.mp4

    backfill(repo, storage)

    assert storage.exists("posters/s1.jpg")        # 原檔照抽
    assert not storage.exists("posters/c1.jpg")    # 無 render → 跳過
