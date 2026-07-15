"""render 端點 e2e：POST /api/clips/{id}/render → job → GET /api/clips/{id}/video。

session.video_path 指向上傳的 tiny.mp4，render 真的跑一次 ffmpeg。clip 用落在
tiny.mp4（1s）範圍內的單段，確保有畫面 —— 真實 clip 的段落選 process 已在別處測。
"""
from backend.domain.clip import Clip, TextItem, TextStyle, Track, VideoSegment


def _seed_clip(api, create_session):
    client, repo, worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    clip = Clip(
        id="clip-render-1", session_id=sid, title="測試",
        segments=[VideoSegment(id="s0", src_start=0.1, src_end=0.9)],
        tracks=[Track(id="text", kind="text", items=[
            TextItem(id="sub", kind="text", start=0.0, end=0.7, text="哈囉",
                     x=50.0, y=85.0, style=TextStyle(template_id=None))])],
    )
    repo.save_clip(clip.id, sid, clip.model_dump_json(by_alias=True))
    return client, repo, worker, sid, clip.id


def test_render_before_run_video_is_404(api, create_session):
    client, repo, worker, sid, clip_id = _seed_clip(api, create_session)
    assert client.get(f"/api/clips/{clip_id}/video").status_code == 404


def test_render_job_produces_video(api, create_session):
    client, repo, worker, sid, clip_id = _seed_clip(api, create_session)

    job_id = client.post(f"/api/clips/{clip_id}/render").json()["jobId"]
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "queued"
    worker.run_next()  # 真的跑一次 ffmpeg
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done", job

    resp = client.get(f"/api/clips/{clip_id}/video")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "video/mp4"


def test_render_job_also_makes_poster(api, create_session):
    client, repo, worker, sid, clip_id = _seed_clip(api, create_session)
    client.post(f"/api/clips/{clip_id}/render")
    worker.run_next()  # 真的跑一次 ffmpeg render + 抽幀
    assert client.app.state.storage.exists(f"posters/{clip_id}.jpg")


def test_render_unknown_clip_is_404(api, create_session):
    client, *_ = api
    assert client.post("/api/clips/nope/render").status_code == 404


def test_render_writes_hash_key_and_dedupes(api, create_session, monkeypatch):
    client, repo, worker, sid, clip_id = _seed_clip(api, create_session)
    calls = []
    import backend.jobs.render as render_mod
    real = render_mod.compile_clip
    monkeypatch.setattr(render_mod, "compile_clip", lambda *a, **k: calls.append(1) or real(*a, **k))

    from backend.render.cliphash import clip_hash, render_key
    client.post(f"/api/clips/{clip_id}/render")
    worker.run_next()
    digest = clip_hash(repo.get_clip(clip_id))
    storage = client.app.state.storage
    assert storage.exists(render_key(clip_id, digest))   # hash key
    assert storage.exists(f"renders/{clip_id}.mp4")       # 平面 key 續寫
    assert len(calls) == 1

    client.post(f"/api/clips/{clip_id}/render")           # 內容沒變 → 去重
    worker.run_next()
    assert len(calls) == 1                                # compile 沒有第二次
