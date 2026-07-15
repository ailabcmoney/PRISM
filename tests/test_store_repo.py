from datetime import datetime, timezone

import psycopg
import pytest

from backend.store.models import Session as SessionModel
from backend.store.repo import SessionRow


def test_schema_creates_all_tables(pool):
    with pool.connection() as conn:
        names = {
            r["table_name"]
            for r in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
            ).fetchall()
        }
    assert {"streamers", "sessions", "session_streamers", "clips", "jobs"} <= names


def test_foreign_keys_are_enforced(pool):
    # sessions.streamer_id 指向不存在的 streamer → 應被外鍵擋下
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO sessions (id, streamer_id, title, duration_sec, video_path, created_at)"
                " VALUES ('s1','nope','t',1.0,'/x','2026-01-01T00:00:00Z')"
            )


def test_init_schema_is_idempotent(pool):
    from backend.store.db import init_schema

    init_schema(pool)  # 再跑一次不該爆
    init_schema(pool)


# ── Repo CRUD ─────────────────────────────────────────────────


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


def test_streamer_upsert_and_list(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.upsert_streamer("3654414", "村莊妮改名")  # 同 id 再 upsert 不重複
    streamers = repo.list_streamers()
    assert len(streamers) == 1
    assert streamers[0].id == "3654414"
    assert streamers[0].contract == "非簽約"  # 預設


def test_session_round_trip(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    got = repo.get_session("sess1")
    assert got is not None
    assert got.duration_sec == 480.0
    sessions = repo.list_sessions("3654414")
    assert [s.id for s in sessions] == ["sess1"]
    assert isinstance(sessions[0], SessionModel)
    assert sessions[0].comment_count == 109


def test_session_streamers_link_and_list(repo):
    """一場關聯多位主播（黃韋綸 host + 緯謙 guest）。"""
    repo.upsert_streamer("1200115", "黃韋綸")
    repo.upsert_streamer("7000057", "緯謙")
    repo.create_session(_session_row(streamer="1200115"))  # 主要主持
    repo.link_session_streamer("sess1", "1200115", "host")
    repo.link_session_streamer("sess1", "7000057", "guest")
    assert repo.list_session_streamers("sess1") == [
        ("1200115", "黃韋綸", "host"),
        ("7000057", "緯謙", "guest"),
    ]


def test_list_sessions_includes_co_host_sessions(repo):
    """共演（在 session_streamers 但非主要主持）也要看得到那場，否則卡司點進去是空的。"""
    repo.upsert_streamer("1200115", "黃韋綸")
    repo.upsert_streamer("7000057", "緯謙")
    repo.create_session(_session_row(streamer="1200115"))  # 黃韋綸 主要主持
    repo.link_session_streamer("sess1", "1200115", "host")
    repo.link_session_streamer("sess1", "7000057", "guest")  # 緯謙 共演
    assert [s.id for s in repo.list_sessions("7000057")] == ["sess1"]  # 共演看得到
    assert [s.id for s in repo.list_sessions("1200115")] == ["sess1"]  # 主持照舊、不重複


def test_link_session_streamer_is_idempotent(repo):
    repo.upsert_streamer("1200115", "黃韋綸")
    repo.create_session(_session_row(streamer="1200115"))
    repo.link_session_streamer("sess1", "1200115", "host")
    repo.link_session_streamer("sess1", "1200115", "guest")  # 同對再 link → 更新 role
    assert repo.list_session_streamers("sess1") == [("1200115", "黃韋綸", "guest")]


def test_link_session_streamer_enforces_fk(repo):
    repo.upsert_streamer("1200115", "黃韋綸")
    repo.create_session(_session_row(streamer="1200115"))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        repo.link_session_streamer("sess1", "nope", "host")  # 不存在的 streamer


def test_clip_save_get_update(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.save_clip("c1", "sess1", '{"title":"原標題"}')
    assert repo.get_clips("sess1") == [{"title": "原標題"}]
    assert repo.update_clip("c1", '{"title":"改過的"}') is True
    assert repo.get_clips("sess1") == [{"title": "改過的"}]
    assert repo.clip_session("c1") == "sess1"
    assert repo.update_clip("nope", "{}") is False


def test_clear_clips(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.save_clip("c1", "sess1", "{}")
    repo.clear_clips("sess1")
    assert repo.get_clips("sess1") == []


def test_job_claim_is_atomic_fifo(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.create_job("j2", "sess1", "process")
    first = repo.claim_next_job()
    assert first.id == "j1" and first.status == "running"
    second = repo.claim_next_job()
    assert second.id == "j2"
    assert repo.claim_next_job() is None  # 沒有 queued 了


def test_job_progress_and_finish(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()
    repo.set_job_progress("j1", 0.5, "轉錄中")
    assert repo.get_job("j1").progress == 0.5
    repo.finish_job("j1", warnings=["花字模板與重點字不相容，已忽略 spans"])
    done = repo.get_job("j1")
    assert done.status == "done"
    assert done.warnings == ["花字模板與重點字不相容，已忽略 spans"]


def test_fail_job(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()
    repo.fail_job("j1", "ASR 掛了")
    assert repo.get_job("j1").status == "error"
    assert "ASR 掛了" in repo.get_job("j1").error


def test_reset_running_jobs_on_restart(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()  # → running
    assert repo.reset_running_jobs() == 1  # 模擬重啟復原
    assert repo.get_job("j1").status == "queued"


def test_set_session_counts(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.set_session_counts("sess1", highlight_count=3)
    assert repo.get_session("sess1").highlight_count == 3


def test_upsert_streamer_meta_sets_and_upload_does_not_clobber(repo):
    repo.upsert_streamer_meta("3654414", "簽約", True, ["雜談", "唱歌"], name="村莊妮")
    s = repo.list_streamers()[0]
    assert s.contract == "簽約" and s.rookie is True and s.skills == ["雜談", "唱歌"]
    # 之後上片（只帶 id+name）不該把 metadata 洗回預設
    repo.upsert_streamer("3654414", "村莊妮改名")
    s = repo.list_streamers()[0]
    assert s.name == "村莊妮改名"
    assert s.contract == "簽約" and s.rookie is True and s.skills == ["雜談", "唱歌"]


def test_angle_job_roundtrips_payload(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    payload = {"id": "angle-abc123", "name": "名場面", "brief": "b", "style": "hype",
               "template_id": "highlight-burn"}
    repo.create_angle_job("aj1", "sess1", payload)

    job = repo.claim_next_job()
    assert job.kind == "angle"
    assert job.payload == payload


def test_active_angle_jobs_lists_queued_and_running_only(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    payload = {"id": "angle-a", "name": "名場面", "brief": "b", "style": "hype",
               "template_id": "highlight-burn"}
    repo.create_angle_job("aj1", "sess1", payload)
    repo.create_angle_job("aj2", "sess1", {**payload, "id": "angle-b", "name": "玩梗"})
    repo.create_angle_job("aj3", "sess1", {**payload, "id": "angle-c", "name": "已完成"})
    repo.claim_next_job()          # aj1 → running
    claimed = repo.claim_next_job()  # aj2 → running
    repo.finish_job("aj3", warnings=[])  # 完成的不該出現
    assert claimed is not None

    active = repo.active_angle_jobs("sess1")
    assert [j.id for j in active] == ["aj1", "aj2"]
    assert active[0].payload["name"] == "名場面"
    assert {j.status for j in active} <= {"queued", "running"}


def test_clip_copy_roundtrip(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.save_clip("c1", "sess1", '{"id": "c1"}')
    assert repo.get_clip_copy("c1") is None       # 沒生成過
    repo.set_clip_copy("c1", "三行文案")
    assert repo.get_clip_copy("c1") == "三行文案"
    repo.save_clip("c1", "sess1", '{"id": "c1", "v": 2}')  # editor autosave 不得清掉文案
    assert repo.get_clip_copy("c1") == "三行文案"
    repo.set_clip_copy("c1", None)                # 清空
    assert repo.get_clip_copy("c1") is None
    assert repo.get_clip_copy("ghost") is None    # 不存在也回 None（404 由 route 把關）
