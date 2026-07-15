"""render job：clip → mp4。來源影片從 Storage materialize 給 ffmpeg，成品 put 回 Storage。

= Phase 3a 的 compile_clip，外加：讀 clip 與其來源影片、進度回報、warnings 落 job。
"""
from __future__ import annotations

from pathlib import Path
import tempfile

from backend.config import Settings
from backend.domain.clip import Clip
from backend.jobs.worker import JobHandler
from backend.render.cliphash import clip_hash, render_key
from backend.render.compiler import compile_clip
from backend.render.poster import make_poster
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

        # 內容雜湊去重：同內容的成品已存在就不重跑（key 即快取鍵，見 cliphash.py）。
        digest = clip_hash(data)
        hkey = render_key(clip.id, digest)
        if storage.exists(hkey):
            repo.set_job_progress(job.id, 0.95, "快取命中，跳過 render")
            return []

        repo.set_job_progress(job.id, 0.1, "切段拼接")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / f"{clip.id}.mp4"
            with storage.materialize(session.video_path) as source:
                result = compile_clip(clip, Path(source), out, Path(td) / f"work-{clip.id}")
            storage.put(hkey, out, content_type="video/mp4")
            storage.put(f"renders/{clip.id}.mp4", out, content_type="video/mp4")
            try:
                make_poster(out, storage, f"posters/{clip.id}.jpg", seed=clip.id)
            except Exception as exc:  # noqa: BLE001 — 縮圖失敗不擋成品
                result.warnings.append(f"{clip.id} 縮圖產生失敗：{type(exc).__name__}: {exc}")
        repo.set_job_progress(job.id, 0.95, "完成")
        return result.warnings

    return handle
