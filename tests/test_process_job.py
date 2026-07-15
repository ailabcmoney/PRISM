from pathlib import Path

import pytest

from backend.asr.cache import save_transcript
from backend.asr.models import AnnotatedTranscript
from backend.config import Settings
from backend.jobs.process import make_process_handler
from backend.llm.client import FakeLLM
from backend.store.blobs import LocalStorage
from backend.store.repo import Repo, SessionRow

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


class _ExplodingASR:
    """如果被呼叫就代表快取沒命中 —— process job 不該在有快取時還去轉錄。"""

    def transcribe(self, video, on_progress=None):
        raise AssertionError("ASR 不該被呼叫（快取應命中）")


@pytest.fixture
def ctx(tmp_path: Path, pool):
    settings = Settings(data_dir=tmp_path)
    storage = LocalStorage(tmp_path / "blobs")
    repo = Repo(pool)
    repo.upsert_streamer("3654414", "村莊妮")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"fake-video")
    video_key = "sessions/sess1/source.mp4"
    storage.put(video_key, video)
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    with storage.materialize(video_key) as v:
        save_transcript(storage, v, transcript)  # 預先塞快取
    repo.create_session(
        SessionRow(
            id="sess1",
            streamer_id="3654414",
            title="測試",
            duration_sec=transcript.segments[-1].end,
            comment_count=0,
            gift_count=0,
            highlight_count=0,
            video_path=video_key,
            log_path=None,
            created_at="2026-01-01T00:00:00Z",
        )
    )
    return settings, storage, repo, transcript


def _director_reply(transcript):
    lo, hi = transcript.segments[20], transcript.segments[30]
    return {
        "usable": True,
        "segments": [{"start": lo.start, "end": hi.end}],
        "clip_type": "retention",
        "style": "funny",
        "title": "測試標題",
        "hashtags": ["#t"],
        "reason": "r",
        "highlight_words": [lo.text[:2]],
        "overlay_cues": [],
    }


def _analyst_and_scout(transcript):
    lo = transcript.segments[20]
    return [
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
    ]


def test_process_job_uses_cache_and_stores_clips(ctx):
    settings, storage, repo, transcript = ctx
    llm = FakeLLM(
        [
            *_analyst_and_scout(transcript),
            _director_reply(transcript),
            {"passed": True, "issues": [], "notes": ""},
        ]
    )
    handler = make_process_handler(repo, settings, storage, llm=llm, asr=_ExplodingASR())
    repo.create_job("j1", "sess1", "process")
    claimed = repo.claim_next_job()

    warnings = handler(claimed)

    assert isinstance(warnings, list)
    clips = repo.get_clips("sess1")
    assert len(clips) == 1
    assert clips[0]["title"] == "測試標題"
    # highlight_count 應被更新成產出的 clip 數
    assert repo.get_session("sess1").highlight_count == 1


def test_process_job_reruns_cleanly(ctx):
    """重跑同一個 session 不該堆疊 clip。"""
    settings, storage, repo, transcript = ctx

    def replies():
        return [
            *_analyst_and_scout(transcript),
            _director_reply(transcript),
            {"passed": True, "issues": [], "notes": ""},
        ]

    for i in range(2):  # 每輪不同 job id，避免撞主鍵
        handler = make_process_handler(
            repo, settings, storage, llm=FakeLLM(replies()), asr=_ExplodingASR()
        )
        repo.create_job(f"j{i}", "sess1", "process")
        handler(repo.claim_next_job())
    assert len(repo.get_clips("sess1")) == 1  # 不是 2（process 重跑先 clear_clips）


@pytest.mark.skip(reason="12 emoji 貼圖已捨棄，Director 白名單不再含貼圖、產不出貼圖 cue；"
                         "placement 邏輯仍由 tests/test_placement.py 直接覆蓋。日後補新貼圖再啟用。")
def test_process_wires_sticker_placement(ctx):
    """placement 有接進 process job：貼圖會被送進 place_stickers。
    假 video → 抽幀失敗 → 降級保留原位 + warning（同時驗接線與降級）。"""
    settings, storage, repo, transcript = ctx
    director = _director_reply(transcript)
    director["overlay_cues"] = [
        {"t": 0.1, "kind": "sticker", "asset": "laugh_tears", "duration": 0.5}
    ]
    llm = FakeLLM([
        *_analyst_and_scout(transcript),
        director,
        {"passed": True, "issues": [], "notes": ""},
    ])
    handler = make_process_handler(
        repo, settings, storage, llm=llm, asr=_ExplodingASR(),
        place_llm=lambda jpg, desc: "右下",
    )
    repo.create_job("j1", "sess1", "process")

    warnings = handler(repo.claim_next_job())

    # 假 video 抽幀失敗 → placement 降級（證明 place_stickers 有被呼叫到這支貼圖）
    assert any("抽幀失敗" in w for w in warnings)
    # 出片不受影響、貼圖降級保留原位 (50, 40)
    clips = repo.get_clips("sess1")
    assert len(clips) == 1
    stickers = [it for tr in clips[0]["tracks"] if tr["kind"] == "sticker" for it in tr["items"]]
    assert stickers and (stickers[0]["x"], stickers[0]["y"]) == (50.0, 40.0)


def test_process_saves_session_scoped_transcript(ctx):
    settings, storage, repo, transcript = ctx
    llm = FakeLLM(
        [
            *_analyst_and_scout(transcript),
            _director_reply(transcript),
            {"passed": True, "issues": [], "notes": ""},
        ]
    )
    handler = make_process_handler(repo, settings, storage, llm=llm, asr=_ExplodingASR())
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())
    assert storage.exists("sessions/sess1/transcript.json")


def _process_replies(transcript):
    return [
        *_analyst_and_scout(transcript),
        _director_reply(transcript),
        {"passed": True, "issues": [], "notes": ""},
    ]


def test_process_renders_a_preview_per_clip(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx
    rendered: list[str] = []

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        rendered.append(clip.id)
        return type("R", (), {"warnings": []})()

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())

    cid = repo.get_clips("sess1")[0]["id"]
    assert cid in rendered
    assert storage.exists(f"renders/{cid}.mp4")


def test_process_preview_render_degrades_on_failure(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx

    def boom(clip, source, out, workdir):
        raise RuntimeError("ffmpeg 掛了")

    monkeypatch.setattr("backend.jobs.process.compile_clip", boom)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    warnings = handler(repo.claim_next_job())

    assert any("預覽 render 失敗" in w for w in warnings)
    clips = repo.get_clips("sess1")
    assert len(clips) == 1                                   # 出片不受影響
    assert not storage.exists(f"renders/{clips[0]['id']}.mp4")


def test_process_makes_session_and_clip_posters(ctx, monkeypatch):
    """process 有掛鉤抽縮圖：原檔一張、每支 clip 一張。用 recorder 驗接線
    （真實抽幀在 test_poster.py 覆蓋，這裡的假 video 不是合法 mp4）。"""
    settings, storage, repo, transcript = ctx
    keys: list[str] = []

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        return type("R", (), {"warnings": []})()

    def fake_make_poster(video, storage, key, seed, duration=None):
        keys.append(key)

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    monkeypatch.setattr("backend.jobs.process.make_poster", fake_make_poster)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())

    cid = repo.get_clips("sess1")[0]["id"]
    assert "posters/sess1.jpg" in keys      # 原檔縮圖
    assert f"posters/{cid}.jpg" in keys      # 備選縮圖


def test_process_poster_failure_does_not_block(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        return type("R", (), {"warnings": []})()

    def boom_poster(video, storage, key, seed, duration=None):
        raise RuntimeError("ffmpeg 掛了")

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    monkeypatch.setattr("backend.jobs.process.make_poster", boom_poster)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    warnings = handler(repo.claim_next_job())

    assert any("縮圖產生失敗" in w for w in warnings)  # 有記 warning
    assert len(repo.get_clips("sess1")) == 1           # 出片不受影響


def test_process_preview_writes_hash_key(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        return type("R", (), {"warnings": []})()

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    monkeypatch.setattr("backend.jobs.process.make_poster", lambda *a, **k: None)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())

    from backend.render.cliphash import clip_hash, render_key
    data = repo.get_clips("sess1")[0]
    assert storage.exists(render_key(data["id"], clip_hash(data)))
