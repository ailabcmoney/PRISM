from datetime import datetime, timezone
from pathlib import Path

import pytest

from backend.store.db import connect, init_schema
from backend.store.models import Session as SessionModel
from backend.store.repo import Repo, SessionRow


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    p = tmp_path / "test.db"
    init_schema(p)
    return p


def test_schema_creates_all_tables(db_path: Path):
    conn = connect(db_path)
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"streamers", "sessions", "clips", "jobs"} <= names


def test_foreign_keys_are_enforced(db_path: Path):
    conn = connect(db_path)
    # sessions.streamer_id 指向不存在的 streamer → 應被外鍵擋下
    with pytest.raises(Exception):
        conn.execute(
            "INSERT INTO sessions (id, streamer_id, title, duration_sec, video_path, created_at)"
            " VALUES ('s1','nope','t',1.0,'/x', '2026-01-01T00:00:00Z')"
        )
        conn.commit()


def test_init_schema_is_idempotent(db_path: Path):
    init_schema(db_path)  # 再跑一次不該爆
    init_schema(db_path)


# ── Task 2: Repo CRUD ─────────────────────────────────────────


def _repo(db_path: Path) -> Repo:
    return Repo(db_path)


def _now() -> str:
    return datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()


def _session_row(sid="sess1", streamer="3654414") -> SessionRow:
    return SessionRow(
        id=sid,
        streamer_id=streamer,
        title="測試直播",
        duration_sec=480.0,
        comment_count=109,
        gift_count=0,
        highlight_count=0,
        video_path="/data/sessions/sess1/video.mp4",
        log_path=None,
        created_at=_now(),
    )


def test_streamer_upsert_and_list(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.upsert_streamer("3654414", "村莊妮改名")  # 同 id 再 upsert 不重複
    streamers = r.list_streamers()
    assert len(streamers) == 1
    assert streamers[0].id == "3654414"
    assert streamers[0].contract == "非簽約"  # 預設


def test_session_round_trip(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    got = r.get_session("sess1")
    assert got is not None
    assert got.duration_sec == 480.0
    sessions = r.list_sessions("3654414")
    assert [s.id for s in sessions] == ["sess1"]
    assert isinstance(sessions[0], SessionModel)
    assert sessions[0].comment_count == 109


def test_clip_save_get_update(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.save_clip("c1", "sess1", '{"title":"原標題"}')
    assert r.get_clips("sess1") == [{"title": "原標題"}]
    assert r.update_clip("c1", '{"title":"改過的"}') is True
    assert r.get_clips("sess1") == [{"title": "改過的"}]
    assert r.clip_session("c1") == "sess1"
    assert r.update_clip("nope", "{}") is False


def test_clear_clips(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.save_clip("c1", "sess1", "{}")
    r.clear_clips("sess1")
    assert r.get_clips("sess1") == []


def test_job_claim_is_atomic_fifo(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.create_job("j1", "sess1", "process")
    r.create_job("j2", "sess1", "process")
    first = r.claim_next_job()
    assert first.id == "j1" and first.status == "running"
    second = r.claim_next_job()
    assert second.id == "j2"
    assert r.claim_next_job() is None  # 沒有 queued 了


def test_job_progress_and_finish(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.create_job("j1", "sess1", "process")
    r.claim_next_job()
    r.set_job_progress("j1", 0.5, "轉錄中")
    assert r.get_job("j1").progress == 0.5
    r.finish_job("j1", warnings=["花字模板與重點字不相容，已忽略 spans"])
    done = r.get_job("j1")
    assert done.status == "done"
    assert done.warnings == ["花字模板與重點字不相容，已忽略 spans"]


def test_fail_job(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.create_job("j1", "sess1", "process")
    r.claim_next_job()
    r.fail_job("j1", "ASR 掛了")
    assert r.get_job("j1").status == "error"
    assert "ASR 掛了" in r.get_job("j1").error


def test_reset_running_jobs_on_restart(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.create_job("j1", "sess1", "process")
    r.claim_next_job()  # → running
    assert r.reset_running_jobs() == 1  # 模擬重啟復原
    assert r.get_job("j1").status == "queued"


def test_set_session_counts(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.set_session_counts("sess1", highlight_count=3)
    assert r.get_session("sess1").highlight_count == 3
