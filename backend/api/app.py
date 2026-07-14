from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import catalogs
from backend.config import get_settings


def create_app() -> FastAPI:
    app = FastAPI(title="PRISM Backend", version="0.3.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173"],  # vite dev server
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(catalogs.router)

    # 縮圖與貼圖要能被前端直接載到，否則剪輯台還是灰方塊
    settings = get_settings()
    settings.assets_dir.mkdir(parents=True, exist_ok=True)
    app.mount("/assets", StaticFiles(directory=settings.assets_dir), name="assets")

    return app


app = create_app()
