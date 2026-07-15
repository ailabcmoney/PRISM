"""render job：clip → mp4。來源影片從 Storage materialize 下來給 ffmpeg。

= Phase 3a 的 compile_clip，外加：讀 clip 與其來源影片、進度回報、warnings 落 job。
本任務只改「讀來源」；render 產物仍寫本機 renders_dir（Task 3 才搬 S3）。
"""
from __future__ import annotations

from pathlib import Path

from backend.config import Settings
from backend.domain.clip import Clip
from backend.jobs.worker import JobHandler
from backend.render.compiler import compile_clip
from backend.store.blobs import Storage
from backend.store.models import Job
from backend.store.repo import Repo


def make_render_handler(repo: Repo, settings: Settings, storage: Storage) -> JobHandler:
    def handle(job: Job) -> list[str]:
        if not job.clip_id:
            raise ValueError("render job 沒有 clip_id")
        data = repo.get_clip(job.clip_id)
        if data is None:
            raise ValueError(f"clip 不存在：{job.clip_id}")
        clip = Clip.model_validate(data)
        session = repo.get_session(clip.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{clip.session_id}")

        repo.set_job_progress(job.id, 0.1, "切段拼接")
        out = settings.renders_dir / f"{clip.id}.mp4"
        with storage.materialize(session.video_path) as source:
            result = compile_clip(clip, Path(source), out, settings.renders_dir / f"work-{clip.id}")
        repo.set_job_progress(job.id, 0.95, "完成")
        return result.warnings

    return handle
