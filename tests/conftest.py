import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.config import get_settings

# testcontainers on Colima (macOS): Ryuk (the reaper container) can't bind-mount the Colima
# docker socket ("operation not supported"). Our fixtures stop containers via their `with`
# blocks, so Ryuk is only a crash-safety net — disable it so the suite runs on Colima and
# stays a harmless no-op on CI's standard Docker. setdefault lets an operator override it.
os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")

_FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="session")
def postgres_url():
    """One ephemeral Postgres for the whole test session."""
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine") as pg:
        yield pg.get_connection_url(driver=None)


@pytest.fixture
def pool(postgres_url):
    """A fresh pool with schema applied and all tables truncated for each test."""
    from backend.store.db import init_schema, make_pool

    p = make_pool(postgres_url)
    init_schema(p)
    with p.connection() as conn:
        conn.execute("TRUNCATE streamers, sessions, session_streamers, clips, jobs CASCADE")
    yield p
    p.close()


@pytest.fixture
def repo(pool):
    from backend.store.repo import Repo

    return Repo(pool)


@pytest.fixture
def client() -> TestClient:
    """給 catalogs 測試用。不進 with，所以 lifespan（worker + db）不會被觸發，
    不會污染真實 data_dir。"""
    return TestClient(create_app())


@pytest.fixture
def api(pool, postgres_url, tmp_path, monkeypatch):
    """給 Phase 2b 的 HTTP 測試用：乾淨的 tmp data_dir + testcontainers Postgres。

    進 with 觸發 lifespan（起 worker、開 pool、init schema）；隨即 stop() 掉 thread，
    改由測試手動 run_next()，不跟背景 thread 的時序賽跑。回傳 (client, repo, worker)。
    依賴 pool fixture 先建好 schema 並清空資料表。
    """
    monkeypatch.setenv("PRISM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PRISM_DATABASE_URL", postgres_url)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        client.app.state.worker.stop()
        yield client, client.app.state.repo, client.app.state.worker
    get_settings.cache_clear()


@pytest.fixture
def create_session():
    """機器對機器 multipart 建 session 的測試 helper。回傳 (client, with_log=True) -> response。"""

    def _create(client, with_log=True):
        files = {"video": ("tiny.mp4", (_FIX / "tiny.mp4").read_bytes(), "video/mp4")}
        if with_log:
            files["log"] = ("log.csv", (_FIX / "tiny_log.csv").read_bytes(), "text/csv")
        data = {"streamerId": "3654414", "streamerName": "村莊妮", "title": "測試直播"}
        return client.post("/api/sessions", files=files, data=data)

    return _create
