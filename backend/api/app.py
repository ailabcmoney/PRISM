from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import ai_templates, catalogs, clips, jobs, sessions, streamers
from backend.config import get_settings
from backend.jobs.angle import make_angle_handler
from backend.jobs.process import make_process_handler
from backend.jobs.render import make_render_handler
from backend.jobs.worker import JobWorker
from backend.obs import metrics
from backend.planning.placement import make_gateway_placer
from backend.store.blobs import make_storage
from backend.store.db import init_schema, make_pool
from backend.store.repo import Repo


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    pool = make_pool(settings.database_url)
    init_schema(pool)
    repo = Repo(pool)
    storage = make_storage(settings)
    placer = make_gateway_placer()
    worker = JobWorker(repo, {
        "process": make_process_handler(repo, settings, storage, place_llm=placer),
        "render": make_render_handler(repo, settings, storage),
        "angle": make_angle_handler(repo, settings, storage, place_llm=placer),
    }, workers=settings.workers)
    app.state.repo = repo
    app.state.storage = storage
    app.state.worker = worker
    worker.start()  # 內含 recover()：把上次被砍在 running 的 job 重排
    try:
        yield
    finally:
        worker.stop()
        pool.close()


def create_app() -> FastAPI:
    app = FastAPI(title="PRISM Backend", version="0.3.0", lifespan=_lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],  # vite dev server
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health(request: Request) -> dict:
        """健康檢查＋即時 queue 狀態。不開 CloudWatch 也能 curl 一眼看到背壓。
        repo/worker 掛在 lifespan 的 app.state——沒起 lifespan（單元測試）就只回基本欄位。"""
        body: dict = {"status": "ok", "workers": get_settings().workers}
        repo = getattr(request.app.state, "repo", None)
        worker = getattr(request.app.state, "worker", None)
        if repo is not None:
            stats = repo.queue_stats()
            body["queued"] = stats["queued"]
            body["running"] = stats["running"]
            body["oldestQueuedSec"] = round(metrics.age_sec(stats["oldest_queued_at"]), 1)
            body["stalledRunning"] = repo.stalled_running_count(900.0)
        if worker is not None:
            body["busyWorkers"] = worker.busy_count
            body["workerThreadsAlive"] = worker.alive_worker_threads()
        return body

    app.include_router(ai_templates.router)
    app.include_router(catalogs.router)
    app.include_router(streamers.router)
    app.include_router(sessions.router)
    app.include_router(clips.router)
    app.include_router(jobs.router)

    # 縮圖與貼圖要能被前端直接載到，否則剪輯台還是灰方塊。掛在 /api/assets（不是 /assets）：
    # prod 的 CloudFront 只把 /api/* 導到後端 LB，/assets/* 會落到 S3 靜態站（那裡只有 SPA
    # build 的 JS/CSS）。掛在 /api/assets 下，縮圖就跟著現成的 /api/* 路由到後端。
    settings = get_settings()
    settings.assets_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/api/assets", StaticFiles(directory=settings.assets_dir), name="assets")

    return app


app = create_app()
