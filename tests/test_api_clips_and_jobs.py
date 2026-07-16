from pathlib import Path

from backend.asr.cache import save_transcript
from backend.asr.models import AnnotatedTranscript
from backend.config import get_settings
from backend.jobs.process import make_process_handler
from backend.llm.client import FakeLLM

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


def _seed_and_process(api, create_session):
    """建 session、預塞逐字稿快取、用 FakeLLM 同步跑完 process job。

    回傳 (client, repo, session_id, job_id)。
    """
    client, repo, worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    session = repo.get_session(sid)

    settings = get_settings()
    storage = client.app.state.storage
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    with storage.materialize(session.video_path) as video:
        save_transcript(storage, video, transcript)
    # tiny.mp4 只有 1s，但注入的是 480s 的逐字稿。正式環境影片與逐字稿本就一致；
    # 測試裡把 session 長度對齊逐字稿，pipeline 的切點夾界才不會把段落夾成空。
    repo.set_session_duration(sid, transcript.segments[-1].end)

    lo = transcript.segments[20]
    llm = FakeLLM(
        [
            {
                "segments": [
                    {
                        "start": lo.start,
                        "end": transcript.segments[30].end,
                        "topic": "t",
                        "score": 8,
                        "reason": "r",
                    }
                ]
            },
            {"singing": []},
            {
                "usable": True,
                "segments": [{"start": lo.start, "end": transcript.segments[30].end}],
                "clip_type": "retention",
                "style": "funny",
                "title": "測試標題",
                "hashtags": ["#t"],
                "reason": "r",
                "highlight_words": [lo.text[:2]],
                "overlay_cues": [],
            },
            {"passed": True, "issues": [], "notes": ""},
        ]
    )
    # 換掉 worker 的 handler 成注入 FakeLLM 的版本，手動 drain
    worker.handlers = {"process": make_process_handler(repo, settings, storage, llm=llm)}
    job_id = client.post(f"/api/sessions/{sid}/process").json()["jobId"]
    assert worker.run_next() is True
    return client, repo, sid, job_id


def test_process_then_poll_job_done(api, create_session):
    client, repo, sid, job_id = _seed_and_process(api, create_session)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done"
    assert job["progress"] == 1.0


def test_get_clips_after_process(api, create_session):
    client, repo, sid, job_id = _seed_and_process(api, create_session)
    clips = client.get(f"/api/sessions/{sid}/clips").json()
    assert len(clips) == 1
    assert clips[0]["title"] == "測試標題"
    assert clips[0]["segments"][0]["srcStart"] >= 0  # camelCase、來源時間


def test_put_clip_saves_edit(api, create_session):
    client, repo, sid, job_id = _seed_and_process(api, create_session)
    clip = client.get(f"/api/sessions/{sid}/clips").json()[0]
    clip["title"] = "改過的標題"
    resp = client.put(f"/api/clips/{clip['id']}", json=clip)
    assert resp.status_code == 200
    assert client.get(f"/api/sessions/{sid}/clips").json()[0]["title"] == "改過的標題"


def test_put_clip_rejects_broken_invariant(api, create_session):
    client, repo, sid, job_id = _seed_and_process(api, create_session)
    clip = client.get(f"/api/sessions/{sid}/clips").json()[0]
    clip["segments"][0]["srcEnd"] = clip["segments"][0]["srcStart"]  # 破壞 srcEnd>srcStart
    resp = client.put(f"/api/clips/{clip['id']}", json=clip)
    assert resp.status_code == 422  # domain 驗證擋下


def test_source_supports_range(api, create_session):
    client, repo, sid, job_id = _seed_and_process(api, create_session)
    resp = client.get(f"/api/sessions/{sid}/source", headers={"Range": "bytes=0-99"})
    assert resp.status_code == 206
    assert resp.headers["content-range"].startswith("bytes 0-99/")


def test_get_job_404(api, create_session):
    client, *_ = api
    assert client.get("/api/jobs/nope").status_code == 404


def test_clip_poster_serves_jpeg(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    repo.save_clip("c1", sid, '{"id":"c1"}')  # clip_session("c1") → sid
    jpg = tmp_path / "p.jpg"
    jpg.write_bytes(b"\xff\xd8\xff\xd9")
    client.app.state.storage.put("posters/c1.jpg", jpg)
    r = client.get("/api/clips/c1/poster")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == b"\xff\xd8\xff\xd9"


def test_clip_poster_404_unknown_clip(api):
    client, *_ = api
    assert client.get("/api/clips/nope/poster").status_code == 404


def test_video_prefers_hash_key(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    repo.save_clip("c1", sid, '{"id":"c1"}')
    from backend.render.cliphash import clip_hash, render_key
    digest = clip_hash(repo.get_clip("c1"))
    old = tmp_path / "old.mp4"; old.write_bytes(b"OLD")
    new = tmp_path / "new.mp4"; new.write_bytes(b"NEW")
    storage = client.app.state.storage
    storage.put("renders/c1.mp4", old)
    storage.put(render_key("c1", digest), new)
    r = client.get("/api/clips/c1/video")
    assert r.status_code == 200 and r.content == b"NEW"   # hash 版優先


def test_video_falls_back_to_flat_key(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    repo.save_clip("c1", sid, '{"id":"c1"}')
    old = tmp_path / "old.mp4"; old.write_bytes(b"OLD")
    client.app.state.storage.put("renders/c1.mp4", old)
    r = client.get("/api/clips/c1/video")
    assert r.status_code == 200 and r.content == b"OLD"


def test_clip_poster_redirects_to_cdn_path_on_s3(api, create_session, tmp_path, monkeypatch):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    repo.save_clip("c1", sid, '{"id":"c1"}')
    jpg = tmp_path / "p.jpg"
    jpg.write_bytes(b"\xff\xd8\xff\xd9")
    client.app.state.storage.put("posters/c1.jpg", jpg)
    monkeypatch.setattr(
        client.app.state.storage, "presigned_url", lambda key, expires=3600: f"https://s3/{key}"
    )
    r = client.get("/api/clips/c1/poster", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == "/posters/c1.jpg"
