"""angle job e2e（FakeLLM 全鏈）：append 不清舊片、模板包裝生效、撐不出片走 warning。"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import backend.jobs.angle as angle_mod
from backend.asr.cache import save_session_transcript
from backend.asr.models import AnnotatedTranscript
from backend.catalog.ai_templates import get_ai_template
from backend.config import Settings
from backend.jobs.angle import make_angle_handler
from backend.llm.client import FakeLLM
from backend.store.blobs import LocalStorage
from backend.store.repo import Repo, SessionRow

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"

ANGLE_PAYLOAD = {"id": "angle-abc123", "name": "名場面", "brief": "挑最高光的事件",
                 "style": "hype", "template_id": "highlight-burn"}


@pytest.fixture
def ctx(tmp_path: Path, pool, monkeypatch):
    """session + 逐字稿 + 一支既有 clip；ffmpeg 類全部假掉。"""
    settings = Settings(data_dir=tmp_path)
    storage = LocalStorage(tmp_path / "blobs")
    repo = Repo(pool)
    repo.upsert_streamer("st1", "主播")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"fake-video")
    storage.put("sessions/sess1/source.mp4", video)
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    save_session_transcript(storage, "sess1", transcript)
    repo.create_session(SessionRow(id="sess1", streamer_id="st1", title="測試",
                                   duration_sec=transcript.segments[-1].end,
                                   comment_count=0, gift_count=0, highlight_count=1,
                                   video_path="sessions/sess1/source.mp4", log_path=None,
                                   created_at="2026-01-01T00:00:00Z"))
    repo.save_clip("old1", "sess1", json.dumps(
        {"id": "old1", "sessionId": "sess1", "title": "既有片", "coverAt": None, "tags": [],
         "reason": "", "segments": [{"id": "seg0", "srcStart": 0.0, "srcEnd": 10.0,
                                     "transitionOut": None, "score": 0.0, "signalLabel": "",
                                     "trigUser": "", "trigText": ""}], "tracks": []},
        ensure_ascii=False))

    monkeypatch.setattr(angle_mod, "detect_silences", lambda video: [])

    def _fake_compile(clip, source, out, workdir):
        Path(out).write_bytes(b"mp4")
        return SimpleNamespace(warnings=[])

    monkeypatch.setattr(angle_mod, "compile_clip", _fake_compile)
    monkeypatch.setattr(angle_mod, "make_poster", lambda *a, **k: None)
    return settings, storage, repo, transcript


def _director_reply(transcript):
    lo, hi = transcript.segments[20], transcript.segments[30]
    return {"usable": True, "segments": [{"start": lo.start, "end": hi.end}],
            "clip_type": "retention", "style": "hype", "title": "導演標題",
            "hashtags": ["#t"], "reason": "r", "highlight_words": [], "overlay_cues": []}


def test_angle_job_appends_new_clip(ctx):
    settings, storage, repo, transcript = ctx
    llm = FakeLLM([
        _director_reply(transcript),                  # plan_angle
        {"passed": True, "issues": [], "notes": ""},  # Reviewer
        {"title": "風格化標題"},                       # Stylist
    ])
    handler = make_angle_handler(repo, settings, storage, llm=llm)
    repo.create_angle_job("aj1", "sess1", ANGLE_PAYLOAD)
    job = repo.claim_next_job()

    warnings = handler(job)

    clips = repo.get_clips("sess1")
    assert len(clips) == 2  # append，舊片還在
    assert any(c["id"] == "old1" for c in clips)
    new = next(c for c in clips if c["id"] != "old1")
    assert new["id"].startswith("sess1-angle-")
    assert new["title"] == "風格化標題"
    tpl = get_ai_template("highlight-burn")
    flt = next(t for t in new["tracks"] if t["id"] == "tr-filter")
    assert flt["items"][0]["filterId"] == tpl.look_filter  # 模板包裝生效
    assert new["segments"][0]["signalLabel"] == "名場面"
    assert repo.get_session("sess1").highlight_count == 2
    assert storage.exists(f"renders/{new['id']}.mp4")
    assert isinstance(warnings, list)


def test_angle_job_unusable_plan_reports_warning(ctx):
    settings, storage, repo, _transcript = ctx
    handler = make_angle_handler(repo, settings, storage, llm=FakeLLM([{"usable": False}]))
    repo.create_angle_job("aj2", "sess1", ANGLE_PAYLOAD)
    job = repo.claim_next_job()

    warnings = handler(job)

    assert any("未產出新片" in w for w in warnings)
    assert len(repo.get_clips("sess1")) == 1  # 沒有新片
