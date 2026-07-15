"""切角兩段式 API：suggest（同步提案）與 generate（202 + angle job）。"""
from pathlib import Path

import backend.api.routes.sessions as sessions_routes
from backend.asr.cache import save_session_transcript
from backend.asr.models import AnnotatedTranscript
from backend.planning.angles import Angle

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"

ANGLE_JSON = {"id": "angle-abc123", "name": "名場面", "brief": "挑高光",
              "style": "hype", "templateId": "highlight-burn"}


def _session_with_transcript(api, create_session):
    client, repo, _worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    save_session_transcript(client.app.state.storage, sid, transcript)
    return client, repo, sid


def test_suggest_409_before_transcript(api, create_session):
    client, _repo, _worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    resp = client.post(f"/api/sessions/{sid}/angles/suggest", json={})
    assert resp.status_code == 409


def test_suggest_returns_angles(api, create_session, monkeypatch):
    client, _repo, sid = _session_with_transcript(api, create_session)

    class _FakeScout:
        def __init__(self, *a, **k): ...

        def suggest(self, transcript, duration_sec, existing_titles, hotspots, exclude):
            assert exclude == {"看過"}
            return [Angle(id="angle-x1", name="測試切角", brief="挑測試段",
                          style="hype", template_id="highlight-burn")]

    monkeypatch.setattr(sessions_routes, "AngleScout", _FakeScout)
    resp = client.post(f"/api/sessions/{sid}/angles/suggest", json={"exclude": ["看過"]})
    assert resp.status_code == 200
    a = resp.json()["angles"][0]
    assert a == {"id": "angle-x1", "name": "測試切角", "brief": "挑測試段",
                 "style": "hype", "templateId": "highlight-burn", "templateName": "高光・熱血燃"}


def test_generate_creates_angle_job(api, create_session):
    client, repo, sid = _session_with_transcript(api, create_session)
    resp = client.post(f"/api/sessions/{sid}/angles/generate", json={"angle": ANGLE_JSON})
    assert resp.status_code == 202
    job = repo.get_job(resp.json()["jobId"])
    assert job.kind == "angle"
    assert job.payload["name"] == "名場面" and job.payload["template_id"] == "highlight-burn"


def test_generate_validates(api, create_session):
    client, _repo, sid = _session_with_transcript(api, create_session)
    bad_style = {**ANGLE_JSON, "style": "dramatic"}
    assert client.post(f"/api/sessions/{sid}/angles/generate",
                       json={"angle": bad_style}).status_code == 422
    bad_tpl = {**ANGLE_JSON, "templateId": "nope"}
    assert client.post(f"/api/sessions/{sid}/angles/generate",
                       json={"angle": bad_tpl}).status_code == 422
    assert client.post("/api/sessions/ghost/angles/generate",
                       json={"angle": ANGLE_JSON}).status_code == 404


def test_active_angles_restores_metadata(api, create_session):
    client, repo, sid = _session_with_transcript(api, create_session)
    resp = client.post(f"/api/sessions/{sid}/angles/generate", json={"angle": ANGLE_JSON})
    job_id = resp.json()["jobId"]

    resp = client.get(f"/api/sessions/{sid}/angles/active")
    assert resp.status_code == 200
    jobs = resp.json()["jobs"]
    assert len(jobs) == 1
    j = jobs[0]
    assert j["jobId"] == job_id and j["status"] == "queued"
    assert j["angle"] == {"id": "angle-abc123", "name": "名場面", "brief": "挑高光",
                          "style": "hype", "templateId": "highlight-burn",
                          "templateName": "高光・熱血燃"}

    repo.finish_job(job_id, warnings=[])
    assert client.get(f"/api/sessions/{sid}/angles/active").json()["jobs"] == []


def test_active_angles_404_for_missing_session(api):
    client, _repo, _worker = api
    assert client.get("/api/sessions/ghost/angles/active").status_code == 404
