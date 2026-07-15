"""Seed 一支可 demo 的 streamer + session + 精華片段。

用真實素材（.local/testdata/clip8min.mp4）+ 既有快取逐字稿 → 幾秒跑完 process。
demo 前跑一次：uv run python scripts/seed_demo.py
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.config import get_settings
from backend.jobs.process import make_process_handler
from backend.jobs.worker import JobWorker
from backend.jobs.render import make_render_handler
from backend.planning.placement import make_gateway_placer
from backend.store.db import init_schema
from backend.store.repo import Repo, SessionRow

VIDEO = Path(".local/testdata/clip8min.mp4")


def main() -> None:
    settings = get_settings()
    init_schema(settings.db_path)
    repo = Repo(settings.db_path)

    repo.upsert_streamer("3654414", "村莊妮")
    sid = uuid.uuid4().hex
    repo.create_session(
        SessionRow(
            id=sid, streamer_id="3654414", title="南北粽大戰 端午特別直播",
            duration_sec=480.0, comment_count=0, gift_count=0, highlight_count=0,
            video_path=str(VIDEO.resolve()), log_path=None,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    repo.create_job(uuid.uuid4().hex, sid, "process")

    worker = JobWorker(repo, {
        "process": make_process_handler(repo, settings, place_llm=make_gateway_placer()),
        "render": make_render_handler(repo, settings),
    })
    print(f"seeding session {sid} … 跑 process（有快取逐字稿約數秒）")
    worker.run_next()
    clips = repo.get_clips(sid)
    print(f"✅ done：session={sid}，產出 {len(clips)} 支精華片段")
    print("啟動： uv run uvicorn backend.api.app:app --port 8000   +   (cd web && npm run dev)")


if __name__ == "__main__":
    main()
