"""HTTP 端到端：建 session（真的 multipart 上傳）→ process → 輪詢 → 取 clip → 編輯 → 存回。

不打 LLM gateway（注入 FakeLLM）、不跑 ASR（預塞逐字稿快取）。驗的是整條 HTTP
鏈與資料在 DB 裡的 round-trip。
"""

from pathlib import Path

from backend.asr.cache import save_transcript
from backend.asr.models import AnnotatedTranscript
from backend.config import get_settings
from backend.jobs.process import make_process_handler
from backend.llm.client import FakeLLM

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


def test_full_http_lifecycle(api, create_session):
    client, repo, worker = api

    # 1. 直播服務把檔案送進來
    sid = create_session(client, with_log=False).json()["sessionId"]

    # 2. 預塞逐字稿快取（正式環境這步是 ASR，這裡跳過 30-60 分鐘）
    settings = get_settings()
    storage = client.app.state.storage
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    session = repo.get_session(sid)
    with storage.materialize(session.video_path) as video:
        save_transcript(storage, video, transcript)
    # tiny.mp4 是 1s；正式環境影片與逐字稿一致，測試裡把長度對齊
    repo.set_session_duration(sid, transcript.segments[-1].end)

    # 3. 排 process job（handler 注入 FakeLLM）
    lo = transcript.segments[20]
    worker.handlers = {
        "process": make_process_handler(
            repo,
            settings,
            storage,
            llm=FakeLLM(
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
                        "title": "南北粽大戰",
                        "hashtags": ["#粽"],
                        "reason": "r",
                        "highlight_words": [lo.text[:2]],
                        "overlay_cues": [],
                    },
                    {"passed": True, "issues": [], "notes": ""},
                ]
            ),
        )
    }
    job_id = client.post(f"/api/sessions/{sid}/process").json()["jobId"]

    # 4. 輪詢前是 queued
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "queued"
    worker.run_next()  # 正式環境是背景 thread 跑；測試手動 drain
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "done"

    # 5. session 的 highlightCount 反映產出數
    sessions = client.get("/api/streamers/3654414/sessions").json()
    assert sessions[0]["highlightCount"] == 1

    # 6. 取 clip、確認是合法多軌 Clip
    clips = client.get(f"/api/sessions/{sid}/clips").json()
    assert len(clips) == 1
    clip = clips[0]
    assert clip["title"] == "南北粽大戰"
    assert [t["kind"] for t in clip["tracks"]] == [
        "text", "text", "text", "sticker", "vfx", "filter",
    ]

    # 7. 前端編輯後存回，再取確認持久化
    clip["title"] = "南北粽大戰（編輯版）"
    assert client.put(f"/api/clips/{clip['id']}", json=clip).status_code == 200
    assert client.get(f"/api/sessions/{sid}/clips").json()[0]["title"] == "南北粽大戰（編輯版）"
