"""所有檔案系統路徑的唯一來源。

Clark 與 Anri 都用 cwd-relative 的 Path("assets/...")，換個工作目錄就炸。
這裡把路徑集中成可注入的設定，其他模組一律從這裡取。
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PRISM_", env_file=".env", extra="ignore")

    assets_dir: Path = _REPO_ROOT / "assets"
    data_dir: Path = _REPO_ROOT / ".local" / "data"
    # PRISM_DATABASE_URL — Postgres DSN. Default targets a local/tunnelled Postgres;
    # prod sets this to the Lightsail managed DB endpoint via the instance .env.
    database_url: str = "postgresql://prism:prism@localhost:5432/prism"
    # PRISM_BLOB_BUCKET — S3 bucket for durable blobs. Empty → LocalStorage (tests/offline).
    blob_bucket: str = ""
    blob_region: str = "us-east-1"
    # dcut AI 風格模板目錄。跟其他 assets 不同：它是 43KB 的策展文字設定，進 git
    # 隨 `COPY backend` 進 image（assets/ 是 untracked + 主機 bind-mount，塞這裡會漏部署）。
    template_catalog_path: Path = _REPO_ROOT / "backend" / "catalog" / "template_catalog.json"
    # PRISM_WORKERS — 同時跑的 job worker thread 數。6 = 兩組「三切角」或多人同時用；
    # 實測 48h CPU 平均 4.3%、峰值 74.5%（16 vCPU/32GB），機器大量閒置。ffmpeg 不設
    # 執行緒上限：單支 render 延遲（播放鍵體驗）優先，碰撞時交給 kernel 分時。
    workers: int = 6

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def transcripts_dir(self) -> Path:
        return self.data_dir / "transcripts"

    @property
    def renders_dir(self) -> Path:
        return self.data_dir / "renders"

    @property
    def fancy_cache_dir(self) -> Path:
        return self.data_dir / "fx-cache"

    @property
    def fx_catalog_path(self) -> Path:
        return self.assets_dir / "fx_catalog.json"

    @property
    def filter_catalog_path(self) -> Path:
        return self.assets_dir / "filter_catalog.json"

    @property
    def stickers_dir(self) -> Path:
        return self.assets_dir / "stickers"

    @property
    def fx_templates_dir(self) -> Path:
        return self.assets_dir / "fx"

    @property
    def thumbs_dir(self) -> Path:
        return self.assets_dir / "thumbs"


@lru_cache
def get_settings() -> Settings:
    return Settings()
