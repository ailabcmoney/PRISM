"""冪等與選擇性清除：重打 /process、連按 /render 不疊 job；重跑不毀使用者資產。"""

from backend.store.repo import Repo, SessionRow


def _seed_session(repo: Repo, sid: str = "s1") -> None:
    repo.upsert_streamer("st1", "測試")
    repo.create_session(SessionRow(
        id=sid, streamer_id="st1", title="t", duration_sec=1.0,
        comment_count=0, gift_count=0, highlight_count=0,
        video_path="/x", log_path=None, created_at="2026-01-01T00:00:00Z",
    ))


def test_clear_generated_clips_preserves_angle_and_edited(pool):
    repo = Repo(pool)
    _seed_session(repo)
    repo.save_clip("s1-clip0", "s1", "{}")            # process 原生 → 該清
    repo.save_clip("s1-angle-abc123", "s1", "{}")     # 切角片 → 保留
    repo.save_clip("s1-clip1", "s1", "{}")
    repo.update_clip("s1-clip1", "{}")                # 編輯過 → 保留
    assert repo.clear_generated_clips("s1") == 1
    assert repo.get_clip("s1-clip0") is None
    assert repo.get_clip("s1-angle-abc123") is not None
    assert repo.get_clip("s1-clip1") is not None


def test_active_job_and_active_render_job(pool):
    repo = Repo(pool)
    _seed_session(repo)
    repo.save_clip("s1-clip0", "s1", "{}")
    assert repo.active_job("s1", "process") is None
    repo.create_job("j1", "s1", "process")
    assert repo.active_job("s1", "process").id == "j1"
    assert repo.active_job("s1", "render") is None
    repo.create_render_job("j2", "s1", "s1-clip0")
    assert repo.active_render_job("s1-clip0").id == "j2"
    assert repo.active_render_job("s1-clipX") is None


def test_start_process_idempotent_while_active(api):
    client, repo, worker = api
    _seed_session(repo, "s-idem")
    r1 = client.post("/api/sessions/s-idem/process")
    r2 = client.post("/api/sessions/s-idem/process")
    assert r1.status_code == r2.status_code == 202
    assert r1.json()["jobId"] == r2.json()["jobId"]


def test_start_render_idempotent_per_clip(api):
    client, repo, worker = api
    _seed_session(repo, "s-r")
    repo.save_clip("s-r-clip0", "s-r", "{}")
    r1 = client.post("/api/clips/s-r-clip0/render")
    r2 = client.post("/api/clips/s-r-clip0/render")
    assert r1.json()["jobId"] == r2.json()["jobId"]
