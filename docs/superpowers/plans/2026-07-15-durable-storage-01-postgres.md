# Plan 1 — Metadata → Lightsail Managed Postgres (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the backend's metadata store (streamers / sessions / clips / jobs) from a
local SQLite file to Lightsail Managed PostgreSQL, keeping every `Repo` method's public
behaviour identical.

**Architecture:** The DB access layer is already isolated in `backend/store/db.py`
(connection + schema) and `backend/store/repo.py` (all CRUD). We swap `sqlite3` for
`psycopg` (v3) backed by a `psycopg_pool.ConnectionPool` opened once at app startup.
Routes and job handlers call `Repo` methods only, so they do not change. The Lightsail
Postgres instance is a separate Terraform resource, decoupled from the compute instance.

**Tech Stack:** Python 3.12, FastAPI, psycopg 3 + psycopg_pool, PostgreSQL 16
(Lightsail Managed Database), Terraform (aws + random providers), testcontainers for tests.

**Spec:** `docs/superpowers/specs/2026-07-15-durable-storage-migration-design.md`
(this is Plan 1 of 3; Plan 2 = S3 blobs, Plan 3 = one-time data migration).

## Global Constraints

- Python floor `>=3.12,<3.13`; do not raise it.
- DB access is **Postgres-only** — no SQLite fallback. Tests run against an ephemeral
  Postgres via testcontainers, which **requires Docker to be running locally / in CI**.
- **Colima workaround (added during execution):** on macOS + Colima, testcontainers' Ryuk
  reaper cannot bind-mount the Colima docker socket. `tests/conftest.py` sets
  `os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")` at import time; fixtures
  stop their containers via `with` blocks, so Ryuk is unnecessary and this is a no-op on
  CI's standard Docker.
- `Repo.__init__` takes a `psycopg_pool.ConnectionPool`, not a path. Public method names,
  parameters, and return types are unchanged from the SQLite version.
- Schema types: JSON columns (`streamers.skills`, `clips.data`, `jobs.warnings`) → `jsonb`;
  `streamers.rookie` → `boolean`; `duration_sec` / `progress` → `double precision`.
  **Timestamps stay ISO-8601 `text`** (`created_at` / `updated_at`) — ISO strings sort
  chronologically, `SessionRow.created_at: str` and all callers stay unchanged, and no
  datetime adaptation is needed. (Deliberate deviation from the spec's "timestamptz" for
  zero-churn correctness; noted in the spec's trade-offs.)
- SQL parameter placeholders are `%s` (psycopg), not `?`.
- Do **not** `git push` this branch — its name matches the `worktree-feat*` deploy trigger
  in `.github/workflows/deploy.yml`. Commits are local until we explicitly deploy.
- `psycopg[binary]` ships a self-contained libpq wheel — no system package or Dockerfile
  change needed.
- **Vendored assets (worktree gotcha):** `assets/` is gitignored / vendored out-of-git, so a
  fresh worktree lacks it and the process-job tests fail with `assets/index.json` not found —
  unrelated to this migration. Provision it once per worktree:
  `cp -R <main-checkout>/assets/. assets/` (gitignored, never committed).

---

### Task 1: Add Postgres dependencies + verify the test toolchain

**Files:**
- Modify: `pyproject.toml`
- Test: `tests/test_pg_smoke.py` (create; temporary toolchain check)

**Interfaces:**
- Produces: the `psycopg`, `psycopg_pool`, and `testcontainers` packages are importable;
  Docker-backed ephemeral Postgres works in this environment.

- [ ] **Step 1: Add the dependencies**

In `pyproject.toml`, add `psycopg[binary,pool]` to `[project].dependencies` and
`testcontainers[postgres]` to the `dev` group:

```toml
dependencies = [
  "fastapi>=0.128,<1",
  "faster-whisper>=1.2.1",
  "openai>=2.45.0",
  "psycopg[binary,pool]>=3.2,<4",
  "pydantic>=2.12,<3",
  "pydantic-settings>=2.12,<3",
  "python-dotenv>=1.2.2",
  "python-multipart>=0.0.32",
  "uvicorn>=0.35,<1",
]

[dependency-groups]
dev = [
  "httpx>=0.28,<1",
  "pytest>=8.4,<9",
  "testcontainers[postgres]>=4.8,<5",
]
```

- [ ] **Step 2: Sync the environment**

Run: `uv sync`
Expected: resolves and installs `psycopg`, `psycopg-binary`, `psycopg-pool`,
`testcontainers` with no error.

- [ ] **Step 3: Write the toolchain smoke test**

Create `tests/test_pg_smoke.py`:

```python
"""Toolchain check: docker + testcontainers + psycopg can talk to Postgres.
Deleted once the real store tests exercise the same path."""

from testcontainers.postgres import PostgresContainer

import psycopg


def test_testcontainers_postgres_roundtrip():
    with PostgresContainer("postgres:16-alpine") as pg:
        with psycopg.connect(pg.get_connection_url(driver=None)) as conn:
            got = conn.execute("SELECT 1").fetchone()
    assert got == (1,)
```

- [ ] **Step 4: Run the smoke test**

Run: `uv run pytest tests/test_pg_smoke.py -v`
Expected: PASS (pulls the `postgres:16-alpine` image on first run — may take ~30s).
If it errors with a Docker connection failure, Docker is not running — start it and re-run.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml uv.lock tests/test_pg_smoke.py
git commit -m "build: add psycopg + testcontainers for the Postgres migration"
```

---

### Task 2: Migrate the store layer (db.py + repo.py) and its tests to Postgres

**Files:**
- Rewrite: `backend/store/db.py`
- Rewrite: `backend/store/repo.py`
- Modify: `tests/conftest.py` (add shared `postgres_url` / `pool` / `repo` fixtures)
- Rewrite: `tests/test_store_repo.py`
- Modify: `tests/test_job_worker.py` (fixture only)
- Modify: `tests/test_process_job.py` (fixture only)
- Delete: `tests/test_pg_smoke.py` (superseded)

**Interfaces:**
- Consumes: `psycopg_pool.ConnectionPool`, `psycopg.rows.dict_row`,
  `psycopg.types.json.Jsonb`.
- Produces:
  - `backend.store.db.make_pool(database_url: str) -> ConnectionPool`
  - `backend.store.db.init_schema(pool: ConnectionPool) -> None`
  - `backend.store.repo.Repo(pool: ConnectionPool)` with the **same** methods as before:
    `upsert_streamer`, `list_streamers`, `create_session`, `get_session`,
    `list_sessions`, `set_session_duration`, `set_session_counts`, `save_clip`,
    `get_clips`, `update_clip`, `clip_session`, `get_clip`, `clear_clips`, `create_job`,
    `create_render_job`, `get_job`, `claim_next_job`, `set_job_progress`, `finish_job`,
    `fail_job`, `reset_running_jobs`. `SessionRow` dataclass unchanged.
  - The `connect()` function and the `db_path` argument are **removed**.

This is one task because `repo.py` imports `connect` from `db.py`; they must migrate
together to keep the test suite green at the commit boundary.

- [ ] **Step 1: Add shared Postgres fixtures to `tests/conftest.py`**

Add these fixtures (keep the existing `client`, `api`, `create_session` fixtures; `api`
is updated in Task 3). Insert after the imports:

```python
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
        conn.execute("TRUNCATE streamers, sessions, clips, jobs CASCADE")
    yield p
    p.close()


@pytest.fixture
def repo(pool):
    from backend.store.repo import Repo

    return Repo(pool)
```

- [ ] **Step 2: Rewrite `backend/store/db.py`**

Replace the entire file with:

```python
"""Postgres 連線池與 schema。

連線由 psycopg_pool.ConnectionPool 管理，request thread 與 worker thread 共用同一個
pool（thread-safe）。schema 用 idiomatic Postgres 型別：JSON 欄位 jsonb、rookie boolean；
時間戳沿用 ISO-8601 text（可字典序排序、零轉換、SessionRow 不動）。
"""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

_SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS streamers (
        id TEXT PRIMARY KEY, name TEXT NOT NULL,
        contract TEXT NOT NULL DEFAULT '非簽約', rookie BOOLEAN NOT NULL DEFAULT FALSE,
        skills JSONB NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY, streamer_id TEXT NOT NULL REFERENCES streamers(id),
        title TEXT NOT NULL, duration_sec DOUBLE PRECISION NOT NULL,
        comment_count INTEGER NOT NULL DEFAULT 0, gift_count INTEGER NOT NULL DEFAULT 0,
        highlight_count INTEGER NOT NULL DEFAULT 0,
        video_path TEXT NOT NULL, log_path TEXT, created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS clips (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
        data JSONB NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
        kind TEXT NOT NULL, status TEXT NOT NULL, clip_id TEXT,
        progress DOUBLE PRECISION NOT NULL DEFAULT 0.0, detail TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '', warnings JSONB NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_streamer ON sessions(streamer_id)",
    "CREATE INDEX IF NOT EXISTS idx_clips_session ON clips(session_id)",
]


def make_pool(database_url: str) -> ConnectionPool:
    """Open a connection pool. dict_row makes rows subscriptable by column name,
    matching the old sqlite3.Row access pattern used throughout repo.py."""
    return ConnectionPool(
        database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        open=True,
    )


def init_schema(pool: ConnectionPool) -> None:
    with pool.connection() as conn:
        for stmt in _SCHEMA_STATEMENTS:
            conn.execute(stmt)
```

- [ ] **Step 3: Rewrite `backend/store/repo.py`**

Replace the entire file with (note: `%s` placeholders; `Jsonb(...)` on writes to jsonb
columns; jsonb reads come back already parsed to `dict`/`list`; `rookie` reads back as
`bool`; `claim_next_job` uses `FOR UPDATE SKIP LOCKED`; `with self.pool.connection()`
commits on block exit):

```python
"""所有 CRUD 集中在一個 Repo。連線由 psycopg_pool 管理：每個方法從 pool 借一條連線，
交易區塊（with self.pool.connection()）結束時自動 commit、出錯自動 rollback。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json

from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from backend.store.models import Job, Session, Streamer


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SessionRow:
    id: str
    streamer_id: str
    title: str
    duration_sec: float
    comment_count: int
    gift_count: int
    highlight_count: int
    video_path: str
    log_path: str | None
    created_at: str


class Repo:
    def __init__(self, pool: ConnectionPool) -> None:
        self.pool = pool

    # ── streamers ────────────────────────────────────────────
    def upsert_streamer(
        self,
        id: str,
        name: str,
        *,
        contract: str = "非簽約",
        rookie: bool = False,
        skills: list[str] | None = None,
    ) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO streamers (id, name, contract, rookie, skills, created_at)"
                " VALUES (%s,%s,%s,%s,%s,%s)"
                " ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name",
                (id, name, contract, rookie, Jsonb(skills or []), _now()),
            )

    def list_streamers(self) -> list[Streamer]:
        with self.pool.connection() as conn:
            rows = conn.execute("SELECT * FROM streamers ORDER BY created_at").fetchall()
        return [
            Streamer(
                id=r["id"],
                name=r["name"],
                contract=r["contract"],
                rookie=r["rookie"],
                skills=r["skills"],
            )
            for r in rows
        ]

    # ── sessions ─────────────────────────────────────────────
    def create_session(self, s: SessionRow) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO sessions (id, streamer_id, title, duration_sec, comment_count,"
                " gift_count, highlight_count, video_path, log_path, created_at)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    s.id,
                    s.streamer_id,
                    s.title,
                    s.duration_sec,
                    s.comment_count,
                    s.gift_count,
                    s.highlight_count,
                    s.video_path,
                    s.log_path,
                    s.created_at,
                ),
            )

    def get_session(self, id: str) -> SessionRow | None:
        with self.pool.connection() as conn:
            r = conn.execute("SELECT * FROM sessions WHERE id=%s", (id,)).fetchone()
        if r is None:
            return None
        return SessionRow(
            id=r["id"],
            streamer_id=r["streamer_id"],
            title=r["title"],
            duration_sec=r["duration_sec"],
            comment_count=r["comment_count"],
            gift_count=r["gift_count"],
            highlight_count=r["highlight_count"],
            video_path=r["video_path"],
            log_path=r["log_path"],
            created_at=r["created_at"],
        )

    def list_sessions(self, streamer_id: str) -> list[Session]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM sessions WHERE streamer_id=%s ORDER BY created_at DESC",
                (streamer_id,),
            ).fetchall()
        return [
            Session(
                id=r["id"],
                streamer_id=r["streamer_id"],
                title=r["title"],
                duration_sec=r["duration_sec"],
                comment_count=r["comment_count"],
                gift_count=r["gift_count"],
                highlight_count=r["highlight_count"],
            )
            for r in rows
        ]

    def set_session_duration(self, id: str, duration_sec: float) -> None:
        with self.pool.connection() as conn:
            conn.execute("UPDATE sessions SET duration_sec=%s WHERE id=%s", (duration_sec, id))

    def set_session_counts(
        self,
        id: str,
        *,
        highlight_count: int | None = None,
        comment_count: int | None = None,
    ) -> None:
        sets, vals = [], []
        if highlight_count is not None:
            sets.append("highlight_count=%s")
            vals.append(highlight_count)
        if comment_count is not None:
            sets.append("comment_count=%s")
            vals.append(comment_count)
        if not sets:
            return
        vals.append(id)
        with self.pool.connection() as conn:
            conn.execute(f"UPDATE sessions SET {', '.join(sets)} WHERE id=%s", vals)

    # ── clips ────────────────────────────────────────────────
    def save_clip(self, id: str, session_id: str, data_json: str) -> None:
        now = _now()
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO clips (id, session_id, data, created_at, updated_at)"
                " VALUES (%s,%s,%s,%s,%s)"
                " ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data,"
                " updated_at = EXCLUDED.updated_at",
                (id, session_id, Jsonb(json.loads(data_json)), now, now),
            )

    def get_clips(self, session_id: str) -> list[dict]:
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT data FROM clips WHERE session_id=%s ORDER BY created_at", (session_id,)
            ).fetchall()
        return [r["data"] for r in rows]

    def update_clip(self, id: str, data_json: str) -> bool:
        with self.pool.connection() as conn:
            cur = conn.execute(
                "UPDATE clips SET data=%s, updated_at=%s WHERE id=%s",
                (Jsonb(json.loads(data_json)), _now(), id),
            )
            return cur.rowcount > 0

    def clip_session(self, id: str) -> str | None:
        with self.pool.connection() as conn:
            r = conn.execute("SELECT session_id FROM clips WHERE id=%s", (id,)).fetchone()
        return r["session_id"] if r else None

    def get_clip(self, clip_id: str) -> dict | None:
        with self.pool.connection() as conn:
            r = conn.execute("SELECT data FROM clips WHERE id=%s", (clip_id,)).fetchone()
        return r["data"] if r else None

    def clear_clips(self, session_id: str) -> None:
        """重跑 process job 前清掉舊 clip，避免重複堆疊。"""
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM clips WHERE session_id=%s", (session_id,))

    # ── jobs ─────────────────────────────────────────────────
    def create_job(self, id: str, session_id: str, kind: str) -> None:
        now = _now()
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO jobs (id, session_id, kind, status, created_at, updated_at)"
                " VALUES (%s,%s,%s,'queued',%s,%s)",
                (id, session_id, kind, now, now),
            )

    def create_render_job(self, id: str, session_id: str, clip_id: str) -> None:
        now = _now()
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO jobs (id, session_id, clip_id, kind, status, created_at, updated_at)"
                " VALUES (%s,%s,%s,'render','queued',%s,%s)",
                (id, session_id, clip_id, now, now),
            )

    def _job(self, r) -> Job:
        return Job(
            id=r["id"],
            session_id=r["session_id"],
            kind=r["kind"],
            status=r["status"],
            clip_id=r["clip_id"],
            progress=r["progress"],
            detail=r["detail"],
            error=r["error"],
            warnings=r["warnings"],
        )

    def get_job(self, id: str) -> Job | None:
        with self.pool.connection() as conn:
            r = conn.execute("SELECT * FROM jobs WHERE id=%s", (id,)).fetchone()
        return self._job(r) if r else None

    def claim_next_job(self) -> Job | None:
        """把最舊的 queued job 原子地標成 running 並回傳。FOR UPDATE SKIP LOCKED 讓多個
        worker（理論上只有一個）不會搶到同一支，也不會互相阻塞。"""
        with self.pool.connection() as conn:
            r = conn.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at"
                " FOR UPDATE SKIP LOCKED LIMIT 1"
            ).fetchone()
            if r is None:
                return None
            conn.execute(
                "UPDATE jobs SET status='running', updated_at=%s WHERE id=%s", (_now(), r["id"])
            )
            claimed_id = r["id"]
        return self.get_job(claimed_id)

    def set_job_progress(self, id: str, progress: float, detail: str = "") -> None:
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE jobs SET progress=%s, detail=%s, updated_at=%s WHERE id=%s",
                (round(progress, 3), detail, _now(), id),
            )

    def finish_job(self, id: str, *, warnings: list[str] | None = None) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE jobs SET status='done', progress=1.0, warnings=%s, updated_at=%s"
                " WHERE id=%s",
                (Jsonb(warnings or []), _now(), id),
            )

    def fail_job(self, id: str, error: str) -> None:
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE jobs SET status='error', error=%s, updated_at=%s WHERE id=%s",
                (error[:2000], _now(), id),
            )

    def reset_running_jobs(self) -> int:
        """啟動復原：上次被砍在 running 的 job 重設回 queued。"""
        with self.pool.connection() as conn:
            cur = conn.execute(
                "UPDATE jobs SET status='queued', updated_at=%s WHERE status='running'", (_now(),)
            )
            return cur.rowcount
```

- [ ] **Step 4: Rewrite `tests/test_store_repo.py`**

Replace the entire file. The CRUD tests keep their behavioural assertions (this is the
migration safety net) but take the shared `repo` fixture; the three schema tests are
rewritten for Postgres:

```python
from datetime import datetime, timezone

import psycopg
import pytest

from backend.store.models import Session as SessionModel
from backend.store.repo import Repo, SessionRow


def test_schema_creates_all_tables(pool):
    with pool.connection() as conn:
        names = {
            r["table_name"]
            for r in conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
            ).fetchall()
        }
    assert {"streamers", "sessions", "clips", "jobs"} <= names


def test_foreign_keys_are_enforced(pool):
    # sessions.streamer_id 指向不存在的 streamer → 應被外鍵擋下
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        with pool.connection() as conn:
            conn.execute(
                "INSERT INTO sessions (id, streamer_id, title, duration_sec, video_path, created_at)"
                " VALUES ('s1','nope','t',1.0,'/x','2026-01-01T00:00:00Z')"
            )


def test_init_schema_is_idempotent(pool):
    from backend.store.db import init_schema

    init_schema(pool)  # 再跑一次不該爆
    init_schema(pool)


# ── Repo CRUD ─────────────────────────────────────────────────


def _now() -> str:
    return datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()


def _session_row(sid="sess1", streamer="3654414") -> SessionRow:
    return SessionRow(
        id=sid,
        streamer_id=streamer,
        title="測試直播",
        duration_sec=480.0,
        comment_count=109,
        gift_count=0,
        highlight_count=0,
        video_path="/data/sessions/sess1/video.mp4",
        log_path=None,
        created_at=_now(),
    )


def test_streamer_upsert_and_list(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.upsert_streamer("3654414", "村莊妮改名")  # 同 id 再 upsert 不重複
    streamers = repo.list_streamers()
    assert len(streamers) == 1
    assert streamers[0].id == "3654414"
    assert streamers[0].contract == "非簽約"  # 預設


def test_session_round_trip(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    got = repo.get_session("sess1")
    assert got is not None
    assert got.duration_sec == 480.0
    sessions = repo.list_sessions("3654414")
    assert [s.id for s in sessions] == ["sess1"]
    assert isinstance(sessions[0], SessionModel)
    assert sessions[0].comment_count == 109


def test_clip_save_get_update(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.save_clip("c1", "sess1", '{"title":"原標題"}')
    assert repo.get_clips("sess1") == [{"title": "原標題"}]
    assert repo.update_clip("c1", '{"title":"改過的"}') is True
    assert repo.get_clips("sess1") == [{"title": "改過的"}]
    assert repo.clip_session("c1") == "sess1"
    assert repo.update_clip("nope", "{}") is False


def test_clear_clips(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.save_clip("c1", "sess1", "{}")
    repo.clear_clips("sess1")
    assert repo.get_clips("sess1") == []


def test_job_claim_is_atomic_fifo(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.create_job("j2", "sess1", "process")
    first = repo.claim_next_job()
    assert first.id == "j1" and first.status == "running"
    second = repo.claim_next_job()
    assert second.id == "j2"
    assert repo.claim_next_job() is None  # 沒有 queued 了


def test_job_progress_and_finish(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()
    repo.set_job_progress("j1", 0.5, "轉錄中")
    assert repo.get_job("j1").progress == 0.5
    repo.finish_job("j1", warnings=["花字模板與重點字不相容，已忽略 spans"])
    done = repo.get_job("j1")
    assert done.status == "done"
    assert done.warnings == ["花字模板與重點字不相容，已忽略 spans"]


def test_fail_job(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()
    repo.fail_job("j1", "ASR 掛了")
    assert repo.get_job("j1").status == "error"
    assert "ASR 掛了" in repo.get_job("j1").error


def test_reset_running_jobs_on_restart(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()  # → running
    assert repo.reset_running_jobs() == 1  # 模擬重啟復原
    assert repo.get_job("j1").status == "queued"


def test_set_session_counts(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.set_session_counts("sess1", highlight_count=3)
    assert repo.get_session("sess1").highlight_count == 3
```

- [ ] **Step 5: Update the `repo` fixture in `tests/test_job_worker.py`**

Replace the imports and the `repo` fixture (lines 1–30) with the version below; the test
bodies stay unchanged. The local `repo` fixture depends on the shared `pool` fixture and
shadows the conftest `repo` for this module:

```python
import pytest

from backend.jobs.worker import JobWorker
from backend.store.repo import Repo, SessionRow


@pytest.fixture
def repo(pool) -> Repo:
    r = Repo(pool)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(
        SessionRow(
            id="sess1",
            streamer_id="3654414",
            title="t",
            duration_sec=1.0,
            comment_count=0,
            gift_count=0,
            highlight_count=0,
            video_path="/x",
            log_path=None,
            created_at="2026-01-01T00:00:00Z",
        )
    )
    return r
```

- [ ] **Step 6: Update the `ctx` fixture in `tests/test_process_job.py`**

Change only the imports and the `ctx` fixture so the DB comes from the `pool` fixture while
files still use a tmp `data_dir`. Replace lines 10–11 imports and the `ctx` fixture
(lines 23–47):

Remove `from backend.store.db import init_schema` (line 10). Keep the `Repo, SessionRow`
import. Replace the `ctx` fixture with:

```python
@pytest.fixture
def ctx(tmp_path: Path, pool):
    settings = Settings(data_dir=tmp_path)
    repo = Repo(pool)
    repo.upsert_streamer("3654414", "村莊妮")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"fake-video")
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    save_transcript(settings.transcripts_dir, video, transcript)  # 預先塞快取
    repo.create_session(
        SessionRow(
            id="sess1",
            streamer_id="3654414",
            title="測試",
            duration_sec=transcript.segments[-1].end,
            comment_count=0,
            gift_count=0,
            highlight_count=0,
            video_path=str(video),
            log_path=None,
            created_at="2026-01-01T00:00:00Z",
        )
    )
    return settings, repo, transcript
```

- [ ] **Step 7: Delete the superseded smoke test**

Run: `git rm tests/test_pg_smoke.py`

- [ ] **Step 8: Run the store + worker + process test suites**

Run: `uv run pytest tests/test_store_repo.py tests/test_job_worker.py tests/test_process_job.py -v`
Expected: all PASS. (`test_job_claim_is_atomic_fifo` proves `FOR UPDATE SKIP LOCKED`
FIFO ordering; `test_job_progress_and_finish` proves jsonb `warnings` round-trips as a list.)

- [ ] **Step 9: Commit**

```bash
git add backend/store/db.py backend/store/repo.py tests/conftest.py \
        tests/test_store_repo.py tests/test_job_worker.py tests/test_process_job.py
git commit -m "feat(store): migrate the metadata store from SQLite to Postgres (psycopg + pool)"
```

---

### Task 3: Wire the connection pool into the app + fix the HTTP fixture

**Files:**
- Modify: `backend/config.py`
- Modify: `backend/api/app.py`
- Modify: `tests/conftest.py` (`api` fixture)

**Interfaces:**
- Consumes: `backend.store.db.make_pool`, `backend.store.db.init_schema`,
  `backend.store.repo.Repo` (from Task 2).
- Produces: `Settings.database_url: str` (env `PRISM_DATABASE_URL`); the FastAPI app opens
  one pool at startup, applies the schema, exposes `app.state.repo`, and closes the pool at
  shutdown. `Settings.db_path` is removed.

- [ ] **Step 1: Update `backend/config.py`**

Remove the `db_path` property (lines 21–23) and add a `database_url` field. The `Path`
import stays (other paths use it). After the `data_dir` line, the class head becomes:

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PRISM_", env_file=".env", extra="ignore")

    assets_dir: Path = _REPO_ROOT / "assets"
    data_dir: Path = _REPO_ROOT / ".local" / "data"
    # PRISM_DATABASE_URL — Postgres DSN. Default targets a local/tunnelled Postgres;
    # prod sets this to the Lightsail managed DB endpoint via the instance .env.
    database_url: str = "postgresql://prism:prism@localhost:5432/prism"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"
```

(Delete the old `db_path` property entirely — the `sessions_dir` property now follows
`database_url` directly.)

- [ ] **Step 2: Update the lifespan in `backend/api/app.py`**

Change the imports and `_lifespan` to build, apply schema to, and close the pool. Replace
the import on line 12–13 and the `_lifespan` function (lines 16–31):

```python
from backend.store.db import init_schema, make_pool
from backend.store.repo import Repo


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    pool = make_pool(settings.database_url)
    init_schema(pool)
    repo = Repo(pool)
    worker = JobWorker(repo, {
        "process": make_process_handler(repo, settings),
        "render": make_render_handler(repo, settings),
    })
    app.state.repo = repo
    app.state.worker = worker
    worker.start()  # 內含 recover()：把上次被砍在 running 的 job 重排
    try:
        yield
    finally:
        worker.stop()
        pool.close()
```

- [ ] **Step 3: Update the `api` fixture in `tests/conftest.py`**

The fixture must point the app at the testcontainers Postgres (via `PRISM_DATABASE_URL`)
and keep files in a tmp `data_dir`. Depending on `pool` guarantees the schema exists and
tables are truncated first. Replace the `api` fixture body:

```python
@pytest.fixture
def api(pool, postgres_url, tmp_path, monkeypatch):
    """Phase 2b HTTP 測試：乾淨的 tmp data_dir + testcontainers Postgres。

    進 with 觸發 lifespan（起 worker、開 pool、init schema）；隨即 stop() 掉 thread，
    改由測試手動 run_next()。回傳 (client, repo, worker)。
    """
    monkeypatch.setenv("PRISM_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("PRISM_DATABASE_URL", postgres_url)
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        client.app.state.worker.stop()
        yield client, client.app.state.repo, client.app.state.worker
    get_settings.cache_clear()
```

- [ ] **Step 4: Run the full test suite**

Run: `uv run pytest -v`
Expected: all collected tests PASS (the `-m 'not gateway and not hyperframes'` default from
`pyproject.toml` still applies). This includes the HTTP session-create tests that exercise
the app lifespan against Postgres.

- [ ] **Step 5: Commit**

```bash
git add backend/config.py backend/api/app.py tests/conftest.py
git commit -m "feat(api): open the Postgres pool in the app lifespan; drop db_path"
```

---

### Task 4: Terraform — Lightsail Managed Postgres + outputs

**Files:**
- Create: `infra/app/database.tf`
- Modify: `infra/app/versions.tf` (add the `random` provider)
- Modify: `infra/app/outputs.tf` (add DB endpoint / user / password)

**Interfaces:**
- Produces: `aws_lightsail_database.prism` (private Postgres) and the Terraform outputs
  `db_endpoint`, `db_master_username`, `db_password` consumed by `deploy.yml` in Task 5.

- [ ] **Step 1: Add the `random` provider to `infra/app/versions.tf`**

Add it to `required_providers`:

```hcl
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.70" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
```

- [ ] **Step 2: Create `infra/app/database.tf`**

```hcl
# Lightsail Managed PostgreSQL. Private (publicly_accessible = false): reachable from the
# prism-backend instance over the same-region Lightsail VPC, and from developer laptops via
# an SSH tunnel through that instance. Its lifecycle is independent of the compute instance,
# so replacing the instance never touches this data.
resource "random_password" "db" {
  length  = 24
  special = false # keep the DSN URL-safe (no characters needing percent-encoding)
}

resource "aws_lightsail_database" "prism" {
  relational_database_name = "prism-db"
  availability_zone        = var.az
  blueprint_id             = "postgres_16"
  bundle_id                = "micro_2_0"
  master_database_name     = "prism"
  master_username          = "prism"
  master_password          = random_password.db.result
  publicly_accessible      = false
  skip_final_snapshot      = true
}
```

- [ ] **Step 3: Add DB outputs to `infra/app/outputs.tf`**

Append:

```hcl
output "db_endpoint" {
  value = aws_lightsail_database.prism.master_endpoint_address
}
output "db_master_username" {
  value = aws_lightsail_database.prism.master_username
}
output "db_password" {
  value     = random_password.db.result
  sensitive = true
}
```

- [ ] **Step 4: Validate the Terraform**

Run:
```bash
cd infra/app
terraform init -backend=false
terraform validate
```
Expected: `Success! The configuration is valid.` (`-backend=false` skips the S3 backend so
validate runs offline without touching remote state.)

- [ ] **Step 5: Commit**

```bash
cd ../..
git add infra/app/database.tf infra/app/versions.tf infra/app/outputs.tf
git commit -m "infra(db): add Lightsail Managed Postgres (private) + outputs"
```

---

### Task 5: Deploy wiring — write `PRISM_DATABASE_URL` to the instance `.env`

**Files:**
- Modify: `.github/workflows/deploy.yml`

**Interfaces:**
- Consumes: the `db_endpoint`, `db_master_username`, `db_password` outputs from Task 4.
- Produces: the deployed instance `.env` contains a `PRISM_DATABASE_URL` pointing at the
  Lightsail managed DB.

- [ ] **Step 1: Capture the DB outputs**

In the "Capture Terraform outputs" step (`id: tf`), add the endpoint and username to
`$GITHUB_OUTPUT` and write the password to a temp file next to the existing secrets:

```bash
{
  echo "ip=$(terraform output -raw instance_ip)"
  echo "site=$(terraform output -raw site_bucket)"
  echo "cf=$(terraform output -raw cloudfront_domain)"
  echo "akid=$(terraform output -raw s3_reader_access_key_id)"
  echo "logs_akid=$(terraform output -raw logs_writer_access_key_id)"
  echo "db_ep=$(terraform output -raw db_endpoint)"
  echo "db_user=$(terraform output -raw db_master_username)"
} >> "$GITHUB_OUTPUT"
terraform output -raw lightsail_private_key > /tmp/ssh_key
terraform output -raw s3_reader_secret      > /tmp/s3secret
terraform output -raw logs_writer_secret    > /tmp/logs_secret
terraform output -raw db_password           > /tmp/db_password
chmod 600 /tmp/ssh_key
```

- [ ] **Step 2: Add the DB endpoint/user to the ship step env and the `.env`**

In the "Ship backend to the instance" step, add `DB_EP` and `DB_USER` to its `env:` block:

```yaml
        env:
          IP: ${{ steps.tf.outputs.ip }}
          AKID: ${{ steps.tf.outputs.akid }}
          CF: ${{ steps.tf.outputs.cf }}
          DB_EP: ${{ steps.tf.outputs.db_ep }}
          DB_USER: ${{ steps.tf.outputs.db_user }}
          OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
```

Then add the `PRISM_DATABASE_URL` line to the `/tmp/prism.env` heredoc (the password is
read from the temp file written in Step 1):

```bash
          cat > /tmp/prism.env <<EOF
          PRISM_DATA_DIR=/data
          PRISM_DATABASE_URL=postgresql://${DB_USER}:$(cat /tmp/db_password)@${DB_EP}:5432/prism
          OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
          OPENAI_API_KEY=${OPENAI_API_KEY}
          OPENAI_MODEL=gpt-5.4
          AWS_ACCESS_KEY_ID=${AKID}
          AWS_SECRET_ACCESS_KEY=$(cat /tmp/s3secret)
          AWS_DEFAULT_REGION=us-east-1
          EOF
```

- [ ] **Step 3: Verify the workflow YAML parses**

Run: `python -c "import yaml,sys; yaml.safe_load(open('.github/workflows/deploy.yml')); print('yaml ok')"`
Expected: `yaml ok`. (No runtime test — this is deploy config; a real end-to-end check
happens only when we deploy, which is out of scope for this plan.)

- [ ] **Step 4: Commit**

```bash
git add .github/workflows/deploy.yml
git commit -m "ci(deploy): pass PRISM_DATABASE_URL (Lightsail Postgres) to the instance"
```

---

## Self-Review

**Spec coverage (Plan 1 slice):**
- Managed DB platform (Lightsail Postgres, private) → Task 4. ✅
- `db.py` psycopg + pool, idiomatic types, `FOR UPDATE SKIP LOCKED` → Task 2. ✅
- `repo.py` pool-based, `%s`, unchanged signatures → Task 2. ✅
- `config.py` `database_url`, drop `db_path`, keep `data_dir` → Task 3. ✅
- app lifespan opens/closes the pool → Task 3. ✅
- Postgres-only tests via testcontainers → Tasks 1–3. ✅
- Deploy writes `PRISM_DATABASE_URL` → Task 5. ✅
- Deferred to later plans: S3 bucket + IAM + `PRISM_BLOB_BUCKET` (Plan 2); dev tunnel
  script (Plan 2); one-time SQLite→PG + file→S3 migration (Plan 3). Not gaps — scoped out.

**Placeholder scan:** no TBD/TODO; every code step shows complete file contents or an exact
replacement block. ✅

**Type consistency:** `make_pool(str) -> ConnectionPool` and `Repo(pool)` are used
consistently in `db.py`, `app.py`, and every fixture; `init_schema(pool)` takes a pool
everywhere (conftest, app, idempotency test); `SessionRow` fields unchanged; jsonb columns
always written via `Jsonb(...)` and read as parsed Python objects. ✅

**Note on scope:** `backend/jobs/worker.py` has a docstring line calling the store "SQLite";
it is cosmetic and left untouched to keep the diff focused (no behavioural impact).
