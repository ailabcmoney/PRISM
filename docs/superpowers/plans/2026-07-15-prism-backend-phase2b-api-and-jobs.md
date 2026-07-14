# PRISM 後端重做 Phase 2b：HTTP API + SQLite + 持久 job queue — 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 Phase 2a 的分析管線包成一個真的 HTTP 服務：直播服務把檔案送進來 → 建 session → 排一個持久 job → 背景轉出多軌 Clip → 前端輪詢 job、載入 Clip、存回編輯結果。跑得起來、重啟不掉 job。

**Architecture:** FastAPI + SQLite（WAL、每次操作開短連線，thread-safe）。一個**行程內的背景 worker thread** 排空 SQLite job queue，一次跑一支（ASR 吃 CPU）；啟動時把上次被砍在 `running` 的 job 重設回 `queued`（崩潰復原）。`process` job 的內容就是 Phase 2a 的 `analyse()`。ASR 逐字稿以影片內容雜湊做 sidecar 快取，重跑 job 不必重付 30–60 分鐘。不做 SSE，前端輪詢 `GET /api/jobs/{id}`。

**Tech Stack:** FastAPI、Starlette（`FileResponse` 原生支援 Range）、SQLite（標準庫 `sqlite3`）、Pydantic v2（camelCase alias）。

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-backend-rebuild-design.md`（§7 API 契約、§9 錯誤處理、§12 實作順序）
**前置：** Phase 2a（`docs/superpowers/plans/2026-07-15-prism-backend-phase2a-analysis-pipeline.md`）已完成 —— `backend.pipeline.analyse()` 可用。

## Global Constraints

- **上傳是機器對機器**：`POST /api/sessions` 的使用場景是直播結束後、直播服務把檔案送過來，不是使用者從瀏覽器上傳。當成後端服務呼叫的 API 設計，不需要上傳 UI／進度條／斷點續傳。**只做 multipart**，不做本機路徑 reference。開發測試用 8 分鐘小片段以 `curl -F` 打，不要拿 4GB 原檔測。
- **導覽採完整階層**：streamers → sessions → clips 三層都要 serve，前端整個導覽接得上。streamer id 從檔名（如 `3654414`）帶入，metadata（contract/rookie/skills）給合理預設。
- **job 必須持久**（設計 §9）：狀態存 SQLite；啟動時 `running` → `queued` 復原。job 失敗可重跑。
- **所有降級都是 machine-readable warning**，隨 Clip / job 回傳，不可靜默（設計 §9）。
- **契約 contract-first**（CONTRIBUTING.md）：改了 route/schema 後重新匯出 `contracts/openapi/prism-backend-v1.json` 並過契約測試。JSON 一律 camelCase。契約不得含 signed URL、憑證、本機絕對路徑。
- **本 Phase 不做 render 與 recut**（Phase 3 / 4）。`POST /api/clips/{id}/render`、`GET /api/clips/{id}/video`、`POST /api/clips/{id}/recut` 不在範圍。
- 時間單位一律秒（float）。

## File Structure

```
backend/
  store/
    __init__.py
    db.py            連線 + schema 初始化（sqlite3、WAL、每次操作開短連線）
    models.py        Streamer / Session / Job（Pydantic camelCase）+ JobStatus / JobKind
    repo.py          所有 CRUD（streamers / sessions / clips / jobs）集中在一個 Repo
  jobs/
    __init__.py
    worker.py        持久背景 worker（排空 queue + 啟動復原）；run_next() 可同步單測
    process.py       process job 的內容：ASR 快取 → analyse() → 存 clips → 更新 session
  asr/
    cache.py         逐字稿 sidecar 快取（key = 影片內容 sha256）
  api/
    deps.py          get_repo / get_worker 依賴注入
    routes/
      sessions.py    POST /api/sessions、POST .../process、GET .../source、GET .../clips
      clips.py       PUT /api/clips/{id}
      jobs.py        GET /api/jobs/{id}
      streamers.py   GET /api/streamers、GET /api/streamers/{id}/sessions
tests/
  test_store_repo.py
  test_job_worker.py
  test_process_job.py
  test_asr_cache.py
  test_api_sessions.py
  test_api_streamers.py
  test_api_clips_and_jobs.py
  test_contract_export.py   （擴充既有）
  test_api_e2e.py           ★ 整條 HTTP 端到端
  fixtures/
    tiny.mp4                極短影片（1-2s），multipart 測試用
    tiny_log.csv            對應的極短 log
```

## 資料模型（SQLite schema）

```sql
CREATE TABLE streamers (
    id          TEXT PRIMARY KEY,          -- 7 碼數字（浪 Live room id）
    name        TEXT NOT NULL,
    contract    TEXT NOT NULL DEFAULT '非簽約',
    rookie      INTEGER NOT NULL DEFAULT 0,
    skills      TEXT NOT NULL DEFAULT '[]', -- JSON array
    created_at  TEXT NOT NULL
);
CREATE TABLE sessions (
    id              TEXT PRIMARY KEY,
    streamer_id     TEXT NOT NULL REFERENCES streamers(id),
    title           TEXT NOT NULL,
    duration_sec    REAL NOT NULL,
    comment_count   INTEGER NOT NULL DEFAULT 0,
    gift_count      INTEGER NOT NULL DEFAULT 0,
    highlight_count INTEGER NOT NULL DEFAULT 0,
    video_path      TEXT NOT NULL,
    log_path        TEXT,
    created_at      TEXT NOT NULL
);
CREATE TABLE clips (
    id          TEXT PRIMARY KEY,
    session_id  TEXT NOT NULL REFERENCES sessions(id),
    data        TEXT NOT NULL,             -- Clip 的 camelCase JSON blob
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE jobs (
    id          TEXT PRIMARY KEY,
    session_id  TEXT NOT NULL REFERENCES sessions(id),
    kind        TEXT NOT NULL,             -- 'process'
    status      TEXT NOT NULL,             -- queued / running / done / error
    progress    REAL NOT NULL DEFAULT 0.0, -- 0..1
    detail      TEXT NOT NULL DEFAULT '',
    error       TEXT NOT NULL DEFAULT '',
    warnings    TEXT NOT NULL DEFAULT '[]',-- JSON array，machine-readable warning
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX idx_jobs_status ON jobs(status);
CREATE INDEX idx_sessions_streamer ON sessions(streamer_id);
CREATE INDEX idx_clips_session ON clips(session_id);
```

**時間戳一律存 ISO8601 字串**（`datetime.now(timezone.utc).isoformat()`）；SQLite 沒有原生時間型別，字串排序即時間排序。

---

### Task 1: SQLite 連線 + schema

**Files:**
- Create: `backend/store/__init__.py`、`backend/store/db.py`
- Create: `tests/test_store_repo.py`（本 task 只放 schema 測試，Task 2 續用）
- Modify: `backend/config.py`（加 `db_path` / `sessions_dir` / `transcripts_dir`）

**Interfaces:**
- Produces:
  - `connect(db_path: Path) -> sqlite3.Connection`：開連線、`PRAGMA foreign_keys=ON`、`journal_mode=WAL`、`row_factory=sqlite3.Row`
  - `init_schema(db_path: Path) -> None`：建表（`CREATE TABLE IF NOT EXISTS`）

- [ ] **Step 1: 擴充 config**

在 `backend/config.py` 的 `Settings` 加：

```python
    @property
    def db_path(self) -> Path:
        return self.data_dir / "prism.db"

    @property
    def sessions_dir(self) -> Path:
        return self.data_dir / "sessions"

    @property
    def transcripts_dir(self) -> Path:
        return self.data_dir / "transcripts"
```

- [ ] **Step 2: 寫失敗的測試**

```python
# tests/test_store_repo.py
from pathlib import Path

import pytest

from backend.store.db import connect, init_schema


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    p = tmp_path / "test.db"
    init_schema(p)
    return p


def test_schema_creates_all_tables(db_path: Path):
    conn = connect(db_path)
    names = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"streamers", "sessions", "clips", "jobs"} <= names


def test_foreign_keys_are_enforced(db_path: Path):
    conn = connect(db_path)
    # sessions.streamer_id 指向不存在的 streamer → 應被外鍵擋下
    with pytest.raises(Exception):
        conn.execute(
            "INSERT INTO sessions (id, streamer_id, title, duration_sec, video_path, created_at)"
            " VALUES ('s1','nope','t',1.0,'/x', '2026-01-01T00:00:00Z')"
        )
        conn.commit()


def test_init_schema_is_idempotent(db_path: Path):
    init_schema(db_path)  # 再跑一次不該爆
    init_schema(db_path)
```

- [ ] **Step 3: 跑測試確認失敗**

Run: `uv run pytest tests/test_store_repo.py -q`
Expected: FAIL — `ModuleNotFoundError: backend.store.db`

- [ ] **Step 4: 實作 db.py**

```python
# backend/store/db.py
"""SQLite 連線與 schema。

每次操作開一條短連線（見 repo.py）—— sqlite 在 WAL 模式下允許多讀單寫，
worker thread 與 request thread 各開各的連線最單純、不會踩 check_same_thread。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS streamers (
    id TEXT PRIMARY KEY, name TEXT NOT NULL,
    contract TEXT NOT NULL DEFAULT '非簽約', rookie INTEGER NOT NULL DEFAULT 0,
    skills TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, streamer_id TEXT NOT NULL REFERENCES streamers(id),
    title TEXT NOT NULL, duration_sec REAL NOT NULL,
    comment_count INTEGER NOT NULL DEFAULT 0, gift_count INTEGER NOT NULL DEFAULT 0,
    highlight_count INTEGER NOT NULL DEFAULT 0,
    video_path TEXT NOT NULL, log_path TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS clips (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
    data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
    kind TEXT NOT NULL, status TEXT NOT NULL,
    progress REAL NOT NULL DEFAULT 0.0, detail TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '', warnings TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE INDEX IF NOT EXISTS idx_sessions_streamer ON sessions(streamer_id);
CREATE INDEX IF NOT EXISTS idx_clips_session ON clips(session_id);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_schema(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = connect(db_path)
    try:
        conn.executescript(_SCHEMA)
        conn.commit()
    finally:
        conn.close()
```

- [ ] **Step 5: 跑測試確認通過**

Run: `uv run pytest tests/test_store_repo.py -q`
Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add backend/store/__init__.py backend/store/db.py backend/config.py tests/test_store_repo.py
git commit -m "feat(store): sqlite schema + connection

WAL + 外鍵；每次操作開短連線，worker 與 request thread 各開各的不踩 check_same_thread。"
```

---

### Task 2: Store 模型 + Repo CRUD

**Files:**
- Create: `backend/store/models.py`、`backend/store/repo.py`
- Modify: `tests/test_store_repo.py`

**Interfaces:**
- Produces:
  - `Streamer`（camelCase）：`id / name / contract / rookie / skills`
  - `Session`（camelCase）：`id / streamerId / title / durationSec / commentCount / giftCount / highlightCount`
  - `JobStatus = Literal["queued","running","done","error"]`、`JobKind = Literal["process"]`
  - `Job`（camelCase）：`id / sessionId / kind / status / progress / detail / error / warnings`
  - `Repo(db_path)`：
    - `upsert_streamer(id, name, **defaults) -> None`
    - `create_session(SessionRow) -> None` / `get_session(id) -> SessionRow | None`
    - `list_streamers() -> list[Streamer]` / `list_sessions(streamer_id) -> list[Session]`
    - `set_session_counts(id, *, highlight_count=None, comment_count=None) -> None`
    - `save_clip(id, session_id, data_json) -> None` / `get_clips(session_id) -> list[dict]` / `update_clip(id, data_json) -> bool` / `clip_session(id) -> str | None`
    - `create_job(id, session_id, kind) -> None` / `get_job(id) -> Job | None`
    - `claim_next_job() -> Job | None`（把最舊的 queued 原子地標成 running 並回傳）
    - `finish_job(id, *, warnings) -> None` / `fail_job(id, error) -> None` / `set_job_progress(id, progress, detail) -> None`
    - `reset_running_jobs() -> int`（啟動復原：running → queued，回覆原數）

**注意：`Session` 的 `giftCount` 恆為 0**（設計 §6.2.2 無禮物資料），保留欄位是為了對齊前端型別。

- [ ] **Step 1: 寫失敗的測試（接在 Task 1 的檔案後）**

```python
# tests/test_store_repo.py（追加）
from datetime import datetime, timezone

from backend.store.models import Session as SessionModel
from backend.store.repo import Repo, SessionRow


def _repo(db_path: Path) -> Repo:
    return Repo(db_path)


def _now() -> str:
    return datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat()


def _session_row(sid="sess1", streamer="3654414") -> SessionRow:
    return SessionRow(
        id=sid, streamer_id=streamer, title="測試直播", duration_sec=480.0,
        comment_count=109, gift_count=0, highlight_count=0,
        video_path="/data/sessions/sess1/video.mp4", log_path=None, created_at=_now(),
    )


def test_streamer_upsert_and_list(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.upsert_streamer("3654414", "村莊妮改名")  # 同 id 再 upsert 不重複
    streamers = r.list_streamers()
    assert len(streamers) == 1
    assert streamers[0].id == "3654414"
    assert streamers[0].contract == "非簽約"  # 預設


def test_session_round_trip(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    got = r.get_session("sess1")
    assert got is not None
    assert got.duration_sec == 480.0
    sessions = r.list_sessions("3654414")
    assert [s.id for s in sessions] == ["sess1"]
    assert isinstance(sessions[0], SessionModel)
    assert sessions[0].comment_count == 109


def test_clip_save_get_update(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.save_clip("c1", "sess1", '{"title":"原標題"}')
    assert r.get_clips("sess1") == [{"title": "原標題"}]
    assert r.update_clip("c1", '{"title":"改過的"}') is True
    assert r.get_clips("sess1") == [{"title": "改過的"}]
    assert r.clip_session("c1") == "sess1"
    assert r.update_clip("nope", "{}") is False


def test_job_claim_is_atomic_fifo(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.create_job("j1", "sess1", "process")
    r.create_job("j2", "sess1", "process")
    first = r.claim_next_job()
    assert first.id == "j1" and first.status == "running"
    second = r.claim_next_job()
    assert second.id == "j2"
    assert r.claim_next_job() is None  # 沒有 queued 了


def test_job_progress_and_finish(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.create_job("j1", "sess1", "process")
    r.claim_next_job()
    r.set_job_progress("j1", 0.5, "轉錄中")
    assert r.get_job("j1").progress == 0.5
    r.finish_job("j1", warnings=["花字模板與重點字不相容，已忽略 spans"])
    done = r.get_job("j1")
    assert done.status == "done"
    assert done.warnings == ["花字模板與重點字不相容，已忽略 spans"]


def test_reset_running_jobs_on_restart(db_path):
    r = _repo(db_path)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(_session_row())
    r.create_job("j1", "sess1", "process")
    r.claim_next_job()  # → running
    assert r.reset_running_jobs() == 1  # 模擬重啟復原
    assert r.get_job("j1").status == "queued"
```

- [ ] **Step 2: 跑測試確認失敗** → `ModuleNotFoundError`

- [ ] **Step 3: 實作 models.py**

```python
# backend/store/models.py
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

JobStatus = Literal["queued", "running", "done", "error"]
JobKind = Literal["process"]


class _Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class Streamer(_Model):
    id: str
    name: str
    contract: str = "非簽約"
    rookie: bool = False
    skills: list[str] = []


class Session(_Model):
    id: str
    streamer_id: str
    title: str
    duration_sec: float
    comment_count: int = 0
    gift_count: int = 0  # 恆 0：無禮物資料（設計 §6.2.2）
    highlight_count: int = 0


class Job(_Model):
    id: str
    session_id: str
    kind: JobKind
    status: JobStatus
    progress: float = 0.0
    detail: str = ""
    error: str = ""
    warnings: list[str] = []
```

- [ ] **Step 4: 實作 repo.py**

```python
# backend/store/repo.py
"""所有 CRUD 集中在一個 Repo。每個方法開一條短連線 —— thread-safe 最單純的做法。"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from backend.store.db import connect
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
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    # ── streamers ────────────────────────────────────────────
    def upsert_streamer(self, id: str, name: str, *, contract: str = "非簽約",
                        rookie: bool = False, skills: list[str] | None = None) -> None:
        conn = connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO streamers (id, name, contract, rookie, skills, created_at)"
                " VALUES (?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET name=excluded.name",
                (id, name, contract, int(rookie), json.dumps(skills or [], ensure_ascii=False), _now()),
            )
            conn.commit()
        finally:
            conn.close()

    def list_streamers(self) -> list[Streamer]:
        conn = connect(self.db_path)
        try:
            rows = conn.execute("SELECT * FROM streamers ORDER BY created_at").fetchall()
        finally:
            conn.close()
        return [
            Streamer(id=r["id"], name=r["name"], contract=r["contract"],
                     rookie=bool(r["rookie"]), skills=json.loads(r["skills"]))
            for r in rows
        ]

    # ── sessions ─────────────────────────────────────────────
    def create_session(self, s: SessionRow) -> None:
        conn = connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO sessions (id, streamer_id, title, duration_sec, comment_count,"
                " gift_count, highlight_count, video_path, log_path, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?)",
                (s.id, s.streamer_id, s.title, s.duration_sec, s.comment_count,
                 s.gift_count, s.highlight_count, s.video_path, s.log_path, s.created_at),
            )
            conn.commit()
        finally:
            conn.close()

    def get_session(self, id: str) -> SessionRow | None:
        conn = connect(self.db_path)
        try:
            r = conn.execute("SELECT * FROM sessions WHERE id=?", (id,)).fetchone()
        finally:
            conn.close()
        if r is None:
            return None
        return SessionRow(
            id=r["id"], streamer_id=r["streamer_id"], title=r["title"],
            duration_sec=r["duration_sec"], comment_count=r["comment_count"],
            gift_count=r["gift_count"], highlight_count=r["highlight_count"],
            video_path=r["video_path"], log_path=r["log_path"], created_at=r["created_at"],
        )

    def list_sessions(self, streamer_id: str) -> list[Session]:
        conn = connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM sessions WHERE streamer_id=? ORDER BY created_at DESC",
                (streamer_id,),
            ).fetchall()
        finally:
            conn.close()
        return [
            Session(id=r["id"], streamer_id=r["streamer_id"], title=r["title"],
                    duration_sec=r["duration_sec"], comment_count=r["comment_count"],
                    gift_count=r["gift_count"], highlight_count=r["highlight_count"])
            for r in rows
        ]

    def set_session_counts(self, id: str, *, highlight_count: int | None = None,
                           comment_count: int | None = None) -> None:
        sets, vals = [], []
        if highlight_count is not None:
            sets.append("highlight_count=?"); vals.append(highlight_count)
        if comment_count is not None:
            sets.append("comment_count=?"); vals.append(comment_count)
        if not sets:
            return
        vals.append(id)
        conn = connect(self.db_path)
        try:
            conn.execute(f"UPDATE sessions SET {', '.join(sets)} WHERE id=?", vals)
            conn.commit()
        finally:
            conn.close()

    # ── clips ────────────────────────────────────────────────
    def save_clip(self, id: str, session_id: str, data_json: str) -> None:
        now = _now()
        conn = connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO clips (id, session_id, data, created_at, updated_at)"
                " VALUES (?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
                (id, session_id, data_json, now, now),
            )
            conn.commit()
        finally:
            conn.close()

    def get_clips(self, session_id: str) -> list[dict]:
        conn = connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT data FROM clips WHERE session_id=? ORDER BY created_at", (session_id,)
            ).fetchall()
        finally:
            conn.close()
        return [json.loads(r["data"]) for r in rows]

    def update_clip(self, id: str, data_json: str) -> bool:
        conn = connect(self.db_path)
        try:
            cur = conn.execute(
                "UPDATE clips SET data=?, updated_at=? WHERE id=?", (data_json, _now(), id)
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def clip_session(self, id: str) -> str | None:
        conn = connect(self.db_path)
        try:
            r = conn.execute("SELECT session_id FROM clips WHERE id=?", (id,)).fetchone()
        finally:
            conn.close()
        return r["session_id"] if r else None

    def clear_clips(self, session_id: str) -> None:
        """重跑 process job 前清掉舊 clip，避免重複堆疊。"""
        conn = connect(self.db_path)
        try:
            conn.execute("DELETE FROM clips WHERE session_id=?", (session_id,))
            conn.commit()
        finally:
            conn.close()

    # ── jobs ─────────────────────────────────────────────────
    def create_job(self, id: str, session_id: str, kind: str) -> None:
        now = _now()
        conn = connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO jobs (id, session_id, kind, status, created_at, updated_at)"
                " VALUES (?,?,?,'queued',?,?)",
                (id, session_id, kind, now, now),
            )
            conn.commit()
        finally:
            conn.close()

    def _job(self, r) -> Job:
        return Job(id=r["id"], session_id=r["session_id"], kind=r["kind"], status=r["status"],
                   progress=r["progress"], detail=r["detail"], error=r["error"],
                   warnings=json.loads(r["warnings"]))

    def get_job(self, id: str) -> Job | None:
        conn = connect(self.db_path)
        try:
            r = conn.execute("SELECT * FROM jobs WHERE id=?", (id,)).fetchone()
        finally:
            conn.close()
        return self._job(r) if r else None

    def claim_next_job(self) -> Job | None:
        """把最舊的 queued job 原子地標成 running 並回傳。BEGIN IMMEDIATE 鎖住寫入，
        兩個 worker（理論上只有一個）不會搶到同一支。"""
        conn = connect(self.db_path)
        try:
            conn.execute("BEGIN IMMEDIATE")
            r = conn.execute(
                "SELECT * FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1"
            ).fetchone()
            if r is None:
                conn.commit()
                return None
            conn.execute("UPDATE jobs SET status='running', updated_at=? WHERE id=?",
                         (_now(), r["id"]))
            conn.commit()
            return self.get_job(r["id"])
        finally:
            conn.close()

    def set_job_progress(self, id: str, progress: float, detail: str = "") -> None:
        conn = connect(self.db_path)
        try:
            conn.execute("UPDATE jobs SET progress=?, detail=?, updated_at=? WHERE id=?",
                         (round(progress, 3), detail, _now(), id))
            conn.commit()
        finally:
            conn.close()

    def finish_job(self, id: str, *, warnings: list[str] | None = None) -> None:
        conn = connect(self.db_path)
        try:
            conn.execute(
                "UPDATE jobs SET status='done', progress=1.0, warnings=?, updated_at=? WHERE id=?",
                (json.dumps(warnings or [], ensure_ascii=False), _now(), id),
            )
            conn.commit()
        finally:
            conn.close()

    def fail_job(self, id: str, error: str) -> None:
        conn = connect(self.db_path)
        try:
            conn.execute("UPDATE jobs SET status='error', error=?, updated_at=? WHERE id=?",
                         (error[:2000], _now(), id))
            conn.commit()
        finally:
            conn.close()

    def reset_running_jobs(self) -> int:
        """啟動復原：上次被砍在 running 的 job 重設回 queued。"""
        conn = connect(self.db_path)
        try:
            cur = conn.execute(
                "UPDATE jobs SET status='queued', updated_at=? WHERE status='running'", (_now(),)
            )
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()
```

- [ ] **Step 5: 跑測試確認通過**

Run: `uv run pytest tests/test_store_repo.py -q`
Expected: 9 passed

- [ ] **Step 6: Commit**

```bash
git add backend/store/models.py backend/store/repo.py tests/test_store_repo.py
git commit -m "feat(store): repo CRUD for streamers/sessions/clips/jobs

claim_next_job 用 BEGIN IMMEDIATE 原子地把 queued 標成 running；
reset_running_jobs 做啟動崩潰復原。giftCount 恆 0（無資料）。"
```

---

### Task 3: 持久 job worker

**Files:**
- Create: `backend/jobs/__init__.py`、`backend/jobs/worker.py`
- Create: `tests/test_job_worker.py`

**Interfaces:**
- Consumes: `Repo`
- Produces:
  - `JobHandler = Callable[[Job], list[str]]`（回傳 warnings；丟例外代表 job 失敗）
  - `JobWorker(repo, handlers: dict[str, JobHandler])`
    - `run_next() -> bool`：claim 一支跑完（同步、可單測），有跑到回 True
    - `recover() -> int`：啟動時呼叫，reset_running_jobs
    - `start()` / `stop()`：背景 thread 版（loop 呼叫 run_next，queue 空就短睡）

- [ ] **Step 1: 寫失敗的測試**

```python
# tests/test_job_worker.py
from pathlib import Path

import pytest

from backend.jobs.worker import JobWorker
from backend.store.db import init_schema
from backend.store.repo import Repo, SessionRow


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    db = tmp_path / "t.db"
    init_schema(db)
    r = Repo(db)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(SessionRow(
        id="sess1", streamer_id="3654414", title="t", duration_sec=1.0,
        comment_count=0, gift_count=0, highlight_count=0,
        video_path="/x", log_path=None, created_at="2026-01-01T00:00:00Z"))
    return r


def test_run_next_executes_handler_and_marks_done(repo):
    seen = []
    worker = JobWorker(repo, {"process": lambda job: seen.append(job.id) or ["a warning"]})
    repo.create_job("j1", "sess1", "process")

    assert worker.run_next() is True
    assert seen == ["j1"]
    job = repo.get_job("j1")
    assert job.status == "done"
    assert job.warnings == ["a warning"]


def test_run_next_returns_false_when_queue_empty(repo):
    worker = JobWorker(repo, {"process": lambda job: []})
    assert worker.run_next() is False


def test_handler_exception_marks_job_error(repo):
    def boom(job):
        raise RuntimeError("ASR 掛了")

    worker = JobWorker(repo, {"process": boom})
    repo.create_job("j1", "sess1", "process")

    assert worker.run_next() is True  # 有處理到（雖然失敗）
    job = repo.get_job("j1")
    assert job.status == "error"
    assert "ASR 掛了" in job.error


def test_unknown_kind_fails_the_job(repo):
    worker = JobWorker(repo, {})  # 沒註冊任何 handler
    repo.create_job("j1", "sess1", "process")
    worker.run_next()
    assert repo.get_job("j1").status == "error"


def test_recover_requeues_stuck_running_jobs(repo):
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()  # → running（模擬上次跑到一半被砍）
    worker = JobWorker(repo, {"process": lambda job: []})

    assert worker.recover() == 1
    assert repo.get_job("j1").status == "queued"
    assert worker.run_next() is True  # 復原後跑得起來
    assert repo.get_job("j1").status == "done"
```

- [ ] **Step 2: 跑測試確認失敗** → `ModuleNotFoundError`

- [ ] **Step 3: 實作 worker.py**

```python
# backend/jobs/worker.py
"""行程內的持久 job worker。

一次跑一支（ASR 吃滿 CPU，並行沒有意義）。狀態全在 SQLite：
- run_next() 同步跑一支，方便單測與 e2e（不必跟 thread 的時序賽跑）。
- start()/stop() 是 thread 版，正式服務用；loop 就是不斷呼叫 run_next()。
- recover() 在啟動時把上次被砍在 running 的 job 重設回 queued（設計 §9 持久 job）。
"""
from __future__ import annotations

import threading
import time
import traceback
from collections.abc import Callable

from backend.store.models import Job
from backend.store.repo import Repo

JobHandler = Callable[[Job], list[str]]

_IDLE_SLEEP = 1.0


class JobWorker:
    def __init__(self, repo: Repo, handlers: dict[str, JobHandler]) -> None:
        self.repo = repo
        self.handlers = handlers
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def run_next(self) -> bool:
        job = self.repo.claim_next_job()
        if job is None:
            return False
        handler = self.handlers.get(job.kind)
        if handler is None:
            self.repo.fail_job(job.id, f"沒有註冊 job kind 的 handler：{job.kind}")
            return True
        try:
            warnings = handler(job)
            self.repo.finish_job(job.id, warnings=warnings or [])
        except Exception as exc:  # noqa: BLE001 — job 失敗要記錄、不能讓 worker thread 死掉
            traceback.print_exc()
            self.repo.fail_job(job.id, f"{type(exc).__name__}: {exc}")
        return True

    def recover(self) -> int:
        return self.repo.reset_running_jobs()

    def start(self) -> None:
        self.recover()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="prism-job-worker", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if not self.run_next():
                    self._stop.wait(_IDLE_SLEEP)
            except Exception:  # noqa: BLE001 — loop 永遠不能因單支 job 死掉
                traceback.print_exc()
                self._stop.wait(_IDLE_SLEEP)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_job_worker.py -q`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/jobs/__init__.py backend/jobs/worker.py tests/test_job_worker.py
git commit -m "feat(jobs): persistent in-process job worker

run_next() 同步版方便單測；start()/stop() thread 版正式用；
recover() 做啟動崩潰復原。handler 丟例外 → job 標 error 且 worker 不死。"
```

---

### Task 4: ASR 快取 + process job 內容

**Files:**
- Create: `backend/asr/cache.py`、`backend/jobs/process.py`
- Create: `tests/test_asr_cache.py`、`tests/test_process_job.py`

**Interfaces:**
- Produces:
  - `transcript_cache_path(transcripts_dir, video) -> Path`（key = 影片 sha256）
  - `load_cached_transcript(...) -> AnnotatedTranscript | None`
  - `save_transcript(..., transcript) -> None`
  - `make_process_handler(repo, settings, llm=None, asr=None) -> JobHandler`

- [ ] **Step 1: 寫 ASR 快取的測試**

```python
# tests/test_asr_cache.py
from pathlib import Path

from backend.asr.cache import load_cached_transcript, save_transcript, transcript_cache_path
from backend.asr.models import AnnotatedTranscript, TranscriptSegment


def test_cache_key_follows_content_not_name(tmp_path: Path):
    a = tmp_path / "a.mp4"; a.write_bytes(b"video-bytes")
    b = tmp_path / "b.mp4"; b.write_bytes(b"video-bytes")  # 同內容不同檔名
    assert transcript_cache_path(tmp_path, a).name == transcript_cache_path(tmp_path, b).name


def test_save_then_load_round_trip(tmp_path: Path):
    video = tmp_path / "v.mp4"; video.write_bytes(b"xyz")
    t = AnnotatedTranscript(segments=[
        TranscriptSegment(start=0.0, end=1.0, speaker="主播", text="哈囉")])
    save_transcript(tmp_path, video, t)
    loaded = load_cached_transcript(tmp_path, video)
    assert loaded is not None
    assert loaded.segments[0].text == "哈囉"


def test_miss_returns_none(tmp_path: Path):
    video = tmp_path / "v.mp4"; video.write_bytes(b"xyz")
    assert load_cached_transcript(tmp_path, video) is None
```

- [ ] **Step 2: 實作 cache.py**

```python
# backend/asr/cache.py
"""逐字稿 sidecar 快取。key = 影片內容的 sha256 —— 重跑 job 不必重付 30-60 分鐘 ASR。

用內容而非檔名當 key：同一支影片就算改名或重新上傳，也命中同一份逐字稿。
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from backend.asr.models import AnnotatedTranscript

_CHUNK = 1 << 20  # 1 MiB


def _sha256(video: Path) -> str:
    h = hashlib.sha256()
    with video.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def transcript_cache_path(transcripts_dir: Path, video: Path) -> Path:
    return transcripts_dir / f"{_sha256(video)}.json"


def load_cached_transcript(transcripts_dir: Path, video: Path) -> AnnotatedTranscript | None:
    path = transcript_cache_path(transcripts_dir, video)
    if not path.exists():
        return None
    return AnnotatedTranscript.model_validate_json(path.read_text(encoding="utf-8"))


def save_transcript(transcripts_dir: Path, video: Path, transcript: AnnotatedTranscript) -> None:
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    transcript_cache_path(transcripts_dir, video).write_text(
        transcript.model_dump_json(indent=2), encoding="utf-8"
    )
```

- [ ] **Step 3: 跑快取測試** → `uv run pytest tests/test_asr_cache.py -q` → 3 passed

- [ ] **Step 4: 寫 process job 的測試**

```python
# tests/test_process_job.py
import json
from pathlib import Path

import pytest

from backend.asr.cache import save_transcript
from backend.asr.models import AnnotatedTranscript
from backend.config import Settings
from backend.jobs.process import make_process_handler
from backend.llm.client import FakeLLM
from backend.store.db import init_schema
from backend.store.repo import Repo, SessionRow

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


class _ExplodingASR:
    """如果被呼叫就代表快取沒命中 —— process job 不該在有快取時還去轉錄。"""
    def transcribe(self, video, on_progress=None):
        raise AssertionError("ASR 不該被呼叫（快取應命中）")


@pytest.fixture
def ctx(tmp_path: Path):
    settings = Settings(data_dir=tmp_path)
    init_schema(settings.db_path)
    repo = Repo(settings.db_path)
    repo.upsert_streamer("3654414", "村莊妮")
    video = tmp_path / "v.mp4"; video.write_bytes(b"fake-video")
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    save_transcript(settings.transcripts_dir, video, transcript)  # 預先塞快取
    repo.create_session(SessionRow(
        id="sess1", streamer_id="3654414", title="測試", duration_sec=transcript.segments[-1].end,
        comment_count=0, gift_count=0, highlight_count=0,
        video_path=str(video), log_path=None, created_at="2026-01-01T00:00:00Z"))
    return settings, repo, transcript


def _director_reply(transcript):
    lo, hi = transcript.segments[20], transcript.segments[30]
    return {"usable": True, "segments": [{"start": lo.start, "end": hi.end}],
            "clip_type": "retention", "style": "funny", "title": "測試標題",
            "hashtags": ["#t"], "reason": "r", "highlight_words": [lo.text[:2]],
            "overlay_cues": []}


def test_process_job_uses_cache_and_stores_clips(ctx):
    settings, repo, transcript = ctx
    lo = transcript.segments[20]
    llm = FakeLLM([
        {"segments": [{"start": lo.start, "end": transcript.segments[30].end,
                       "topic": "t", "score": 8, "reason": "r"}]},
        {"singing": []},
        _director_reply(transcript),
        {"passed": True, "issues": [], "notes": ""},
    ])
    handler = make_process_handler(repo, settings, llm=llm, asr=_ExplodingASR())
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
    settings, repo, transcript = ctx
    lo = transcript.segments[20]
    replies = lambda: [
        {"segments": [{"start": lo.start, "end": transcript.segments[30].end,
                       "topic": "t", "score": 8, "reason": "r"}]},
        {"singing": []}, _director_reply(transcript),
        {"passed": True, "issues": [], "notes": ""}]
    for i in range(2):  # 每輪不同 job id，避免撞主鍵
        handler = make_process_handler(repo, settings, llm=FakeLLM(replies()), asr=_ExplodingASR())
        repo.create_job(f"j{i}", "sess1", "process")
        handler(repo.claim_next_job())
    assert len(repo.get_clips("sess1")) == 1  # 不是 2（process 重跑先 clear_clips）
```

- [ ] **Step 5: 實作 process.py**

```python
# backend/jobs/process.py
"""process job：session → 多軌 Clip[]，存進 DB。

= Phase 2a 的 analyse()，外加：
- ASR 快取（命中就跳過 30-60 分鐘轉錄）
- 進度回報寫進 jobs 表
- 產出的 clip 存進 clips 表、更新 session.highlight_count
- 重跑先清舊 clip（不堆疊）
"""
from __future__ import annotations

from pathlib import Path

from backend.asr.cache import load_cached_transcript, save_transcript
from backend.asr.whisper import ASRProvider, FasterWhisperASR
from backend.config import Settings
from backend.jobs.worker import JobHandler
from backend.llm.client import LLMProvider
from backend.pipeline import analyse
from backend.store.models import Job
from backend.store.repo import Repo


def make_process_handler(
    repo: Repo, settings: Settings,
    llm: LLMProvider | None = None, asr: ASRProvider | None = None,
) -> JobHandler:
    def handle(job: Job) -> list[str]:
        session = repo.get_session(job.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{job.session_id}")
        video = Path(session.video_path)
        log = Path(session.log_path) if session.log_path else None

        # 1. 逐字稿：先查快取
        repo.set_job_progress(job.id, 0.05, "檢查逐字稿快取")
        transcript = load_cached_transcript(settings.transcripts_dir, video)
        if transcript is None:
            repo.set_job_progress(job.id, 0.1, "轉錄中（首次，約需數分鐘）")
            provider = asr or FasterWhisperASR()
            transcript = provider.transcribe(video)
            save_transcript(settings.transcripts_dir, video, transcript)

        # 2. 分析（沿用 Phase 2a 的 pipeline；逐字稿已備好，注入避免重轉）
        repo.set_job_progress(job.id, 0.5, "分析選段與導演")
        clips = analyse(
            video=video, log=log, duration_sec=session.duration_sec,
            session_id=session.id, llm=llm, transcript=transcript,
        )

        # 3. 落 DB（重跑先清舊）
        repo.set_job_progress(job.id, 0.9, "寫入結果")
        repo.clear_clips(session.id)
        for clip in clips:
            repo.save_clip(clip.id, session.id, clip.model_dump_json(by_alias=True))
        repo.set_session_counts(session.id, highlight_count=len(clips))

        if not clips:
            return ["這支直播沒有產出任何精華片段（可能候選過稀或全被審片閘門退件）"]
        return []

    return handle
```

- [ ] **Step 6: 修正並跑測試**

修正 `test_process_job_reruns_cleanly` 的 job id（每輪 `f"j{i}"`）。
Run: `uv run pytest tests/test_process_job.py tests/test_asr_cache.py -q`
Expected: 5 passed

- [ ] **Step 7: Commit**

```bash
git add backend/asr/cache.py backend/jobs/process.py tests/test_asr_cache.py tests/test_process_job.py
git commit -m "feat(jobs): process handler with ASR cache

process job = Phase 2a 的 analyse() + 逐字稿快取（key=影片 sha256，命中跳過
轉錄）+ 進度回報 + 落 DB + 更新 highlight_count。重跑先清舊 clip 不堆疊。"
```

---

### Task 5: HTTP — POST /api/sessions + streamers

**Files:**
- Create: `backend/api/deps.py`、`backend/api/routes/sessions.py`、`backend/api/routes/streamers.py`
- Modify: `backend/api/app.py`（掛 router + 啟動 worker）
- Create: `tests/test_api_sessions.py`、`tests/test_api_streamers.py`
- Create: `tests/fixtures/tiny.mp4`、`tests/fixtures/tiny_log.csv`

**Interfaces:**
- `POST /api/sessions`（multipart）→ `{sessionId}`；欄位：`video`(file)、`log`(file, 選)、`streamerId`(str)、`streamerName`(str)、`title`(str)
- `GET /api/streamers` → `Streamer[]`
- `GET /api/streamers/{id}/sessions` → `Session[]`

- [ ] **Step 0: 加 multipart 依賴**

FastAPI 的 `Form` / `File`（multipart）需要 `python-multipart`，目前沒裝：

```bash
uv add python-multipart
```

- [ ] **Step 1: 做極短測試素材**

```bash
# 1 秒的黑畫面 + 靜音，當 multipart 測試素材（真檔案、極小）
ffmpeg -y -v error -f lavfi -i color=c=black:s=64x64:d=1 -f lavfi -i anullsrc \
  -t 1 -c:v libx264 -c:a aac tests/fixtures/tiny.mp4
```

`tests/fixtures/tiny_log.csv`：用 `scripts/make_test_clip.py` 產一份、或手寫一份含 `onRoomCreated` / `owner_leave` / 幾則 `msg` 的最小 CSV，對齊到 0–1s。撰寫時直接複製 Phase 2a 切出來的 `clip8min_log.csv` 的表頭與三五列、把時間改到片段內。

- [ ] **Step 2: 寫 deps.py**

```python
# backend/api/deps.py
"""依賴注入：Repo 與 JobWorker 掛在 app.state，路由從這裡取。"""
from __future__ import annotations

from fastapi import Request

from backend.jobs.worker import JobWorker
from backend.store.repo import Repo


def get_repo(request: Request) -> Repo:
    return request.app.state.repo


def get_worker(request: Request) -> JobWorker:
    return request.app.state.worker
```

- [ ] **Step 3: 寫 streamers 路由**

```python
# backend/api/routes/streamers.py
from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_repo
from backend.store.models import Session, Streamer
from backend.store.repo import Repo

router = APIRouter(prefix="/api", tags=["streamers"])


@router.get("/streamers", response_model=list[Streamer], response_model_by_alias=True)
def list_streamers(repo: Repo = Depends(get_repo)) -> list[Streamer]:
    return repo.list_streamers()


@router.get("/streamers/{streamer_id}/sessions", response_model=list[Session],
            response_model_by_alias=True)
def list_sessions(streamer_id: str, repo: Repo = Depends(get_repo)) -> list[Session]:
    if not any(s.id == streamer_id for s in repo.list_streamers()):
        raise HTTPException(status_code=404, detail="streamer 不存在")
    return repo.list_sessions(streamer_id)
```

- [ ] **Step 4: 寫 sessions 路由（建立）**

```python
# backend/api/routes/sessions.py
"""session 生命週期。

上傳是機器對機器：直播結束後直播服務把檔案 POST 過來（不是使用者從瀏覽器上傳）。
"""
from __future__ import annotations

from datetime import datetime, timezone
import subprocess
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from backend.api.deps import get_repo
from backend.config import Settings, get_settings
from backend.ingest.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.store.repo import Repo, SessionRow

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

_UPLOAD_CHUNK = 1 << 20


def _save_upload(upload: UploadFile, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as fh:
        while chunk := upload.file.read(_UPLOAD_CHUNK):
            fh.write(chunk)


def _probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


@router.post("", status_code=201)
def create_session(
    video: UploadFile = File(...),
    streamerId: str = Form(...),
    streamerName: str = Form(...),
    title: str = Form(...),
    log: UploadFile | None = File(None),
    repo: Repo = Depends(get_repo),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    session_id = uuid.uuid4().hex
    session_dir = settings.sessions_dir / session_id
    video_path = session_dir / "video.mp4"
    _save_upload(video, video_path)

    log_path: Path | None = None
    if log is not None:
        log_path = session_dir / "log.csv"
        _save_upload(log, log_path)

    try:
        duration = _probe_duration(video_path)
    except (subprocess.CalledProcessError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"無法讀取影片長度：{exc}") from exc

    # comment_count 從 log 推（沒有 log 就 0）
    comment_count = 0
    if log_path is not None:
        try:
            result = AutoDetectChatLogReader().read(
                str(log_path), video_duration_ms=int(duration * 1000))
            comment_count = len(result.events)
        except ChatLogFormatError:
            log_path = None  # log 壞掉不擋建立 session，只是沒有反應型訊號

    repo.upsert_streamer(streamerId, streamerName)
    repo.create_session(SessionRow(
        id=session_id, streamer_id=streamerId, title=title, duration_sec=duration,
        comment_count=comment_count, gift_count=0, highlight_count=0,
        video_path=str(video_path), log_path=str(log_path) if log_path else None,
        created_at=datetime.now(timezone.utc).isoformat(),
    ))
    return {"sessionId": session_id}
```

- [ ] **Step 5: 掛進 app + 啟動 worker（lifespan）**

改 `backend/api/app.py`：

```python
from contextlib import asynccontextmanager

from backend.api.routes import catalogs, clips, jobs, sessions, streamers
from backend.jobs.process import make_process_handler
from backend.jobs.worker import JobWorker
from backend.store.db import init_schema
from backend.store.repo import Repo


@asynccontextmanager
async def _lifespan(app):
    settings = get_settings()
    init_schema(settings.db_path)
    repo = Repo(settings.db_path)
    worker = JobWorker(repo, {"process": make_process_handler(repo, settings)})
    app.state.repo = repo
    app.state.worker = worker
    worker.start()  # 內含 recover()：把上次被砍在 running 的 job 重排
    try:
        yield
    finally:
        worker.stop()


def create_app() -> FastAPI:
    app = FastAPI(title="PRISM Backend", version="0.3.0", lifespan=_lifespan)
    ...
    app.include_router(catalogs.router)
    app.include_router(streamers.router)
    app.include_router(sessions.router)
    app.include_router(clips.router)
    app.include_router(jobs.router)
    ...
```

**測試如何拿到同一個 Repo/worker：** `TestClient(app)` 進 `with` 區塊會觸發 lifespan，`app.state.repo` 就緒。測試要用**獨立 tmp db**，所以測試不直接用 `create_app()`，而是用一個 helper 覆寫 `get_settings`（見下）。

**保留既有的 `client` fixture**：`tests/conftest.py` 已有一個 `client` fixture（catalogs 測試在用），它是 `TestClient(create_app())` **沒有** `with` —— 所以 lifespan（worker + db）不會被觸發，不會污染真實 data_dir。**新的 `api` fixture 是「追加」，不是取代**；兩個並存。加 lifespan 不會動到 catalogs 測試，因為它們不進 `with`、也不用到 repo。

- [ ] **Step 6: 寫測試（含 settings 覆寫）**

```python
# tests/conftest.py（新增或追加）
import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.config import Settings, get_settings


@pytest.fixture
def api(tmp_path):
    """每個測試一個乾淨的 tmp data_dir；worker 用同步 run_next，不開 thread。"""
    settings = Settings(data_dir=tmp_path)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    # 用不開 thread 的 worker：lifespan 會 start()，但我們在測試裡直接 run_next
    with TestClient(app) as client:
        # 把 app.state 的 worker 停掉 thread，改由測試手動 drain
        client.app.state.worker.stop()
        yield client, client.app.state.repo, client.app.state.worker
```

**注意：** lifespan 用的是 `get_settings()`（真的那個），dependency_overrides 不影響 lifespan。要讓 lifespan 也吃 tmp db，最乾淨的做法是讓 `_lifespan` 也走 `app.dependency_overrides` —— 但 lifespan 不是 dependency。**改用環境變數**：測試設 `PRISM_DATA_DIR=tmp_path`（`Settings` 已支援 `env_prefix="PRISM_"`），並 `get_settings.cache_clear()`。撰寫 conftest 時採這個方式：

```python
# tests/conftest.py
import pytest
from fastapi.testclient import TestClient

from backend.api.app import create_app
from backend.config import get_settings


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("PRISM_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    app = create_app()
    with TestClient(app) as client:
        client.app.state.worker.stop()  # 測試手動 drain，不跟 thread 賽跑
        yield client, client.app.state.repo, client.app.state.worker
    get_settings.cache_clear()
```

```python
# tests/test_api_sessions.py
from pathlib import Path

FIX = Path(__file__).parent / "fixtures"


def _create(client, with_log=True):
    files = {"video": ("tiny.mp4", (FIX / "tiny.mp4").read_bytes(), "video/mp4")}
    if with_log:
        files["log"] = ("log.csv", (FIX / "tiny_log.csv").read_bytes(), "text/csv")
    data = {"streamerId": "3654414", "streamerName": "村莊妮", "title": "測試直播"}
    return client.post("/api/sessions", files=files, data=data)


def test_create_session_returns_id_and_persists(api):
    client, repo, _ = api
    resp = _create(client)
    assert resp.status_code == 201
    sid = resp.json()["sessionId"]
    session = repo.get_session(sid)
    assert session is not None
    assert session.title == "測試直播"
    assert session.duration_sec > 0
    assert Path(session.video_path).exists()


def test_create_session_registers_streamer(api):
    client, repo, _ = api
    _create(client, with_log=False)
    streamers = repo.list_streamers()
    assert [s.id for s in streamers] == ["3654414"]


def test_create_session_without_log_is_ok(api):
    client, repo, _ = api
    resp = _create(client, with_log=False)
    assert resp.status_code == 201
    assert repo.get_session(resp.json()["sessionId"]).comment_count == 0
```

```python
# tests/test_api_streamers.py
from tests.test_api_sessions import _create


def test_streamers_and_sessions_navigation(api):
    client, _, _ = api
    _create(client, with_log=False)

    streamers = client.get("/api/streamers").json()
    assert streamers[0]["id"] == "3654414"
    assert "contract" in streamers[0]  # camelCase 欄位齊全

    sessions = client.get("/api/streamers/3654414/sessions").json()
    assert len(sessions) == 1
    assert sessions[0]["streamerId"] == "3654414"  # camelCase


def test_unknown_streamer_is_404(api):
    client, _, _ = api
    assert client.get("/api/streamers/0000000/sessions").status_code == 404
```

- [ ] **Step 7: 跑測試**

Run: `uv run pytest tests/test_api_sessions.py tests/test_api_streamers.py -q`
Expected: 5 passed

- [ ] **Step 8: Commit**

```bash
git add backend/api/deps.py backend/api/routes/sessions.py backend/api/routes/streamers.py \
        backend/api/app.py tests/conftest.py tests/test_api_sessions.py tests/test_api_streamers.py \
        tests/fixtures/tiny.mp4 tests/fixtures/tiny_log.csv
git commit -m "feat(api): POST /api/sessions (multipart) + streamer navigation

上傳是機器對機器；建 session 時存檔、ffprobe 取長度、從 log 推 commentCount、
註冊 streamer。worker 在 app lifespan 啟動（含崩潰復原）。"
```

---

### Task 6: HTTP — process / jobs / clips / source

**Files:**
- Modify: `backend/api/routes/sessions.py`（加 process / source / clips）
- Create: `backend/api/routes/jobs.py`、`backend/api/routes/clips.py`
- Create: `tests/test_api_clips_and_jobs.py`

**Interfaces:**
- `POST /api/sessions/{id}/process` → `{jobId}`
- `GET /api/sessions/{id}/source` → mp4（Range）
- `GET /api/sessions/{id}/clips` → `Clip[]`
- `GET /api/jobs/{id}` → `{status, progress, detail, warnings, error}`
- `PUT /api/clips/{id}` → 存前端編輯後的 Clip（domain 驗證）

- [ ] **Step 1: 加 process / source / clips 到 sessions.py**

```python
# backend/api/routes/sessions.py（追加）
import uuid

from fastapi.responses import FileResponse

from backend.api.deps import get_worker
from backend.jobs.worker import JobWorker


@router.post("/{session_id}/process", status_code=202)
def start_process(
    session_id: str,
    repo: Repo = Depends(get_repo),
    worker: JobWorker = Depends(get_worker),
) -> dict[str, str]:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    job_id = uuid.uuid4().hex
    repo.create_job(job_id, session_id, "process")
    return {"jobId": job_id}


@router.get("/{session_id}/source")
def get_source(session_id: str, repo: Repo = Depends(get_repo)) -> FileResponse:
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    # FileResponse 原生支援 Range（Starlette 會處理 206）
    return FileResponse(session.video_path, media_type="video/mp4")


@router.get("/{session_id}/clips")
def get_clips(session_id: str, repo: Repo = Depends(get_repo)) -> list[dict]:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    return repo.get_clips(session_id)  # 已是 camelCase JSON（存進去時 by_alias）
```

- [ ] **Step 2: jobs 路由**

```python
# backend/api/routes/jobs.py
from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_repo
from backend.store.models import Job
from backend.store.repo import Repo

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=Job, response_model_by_alias=True)
def get_job(job_id: str, repo: Repo = Depends(get_repo)) -> Job:
    job = repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job 不存在")
    return job
```

- [ ] **Step 3: clips 路由（PUT）**

```python
# backend/api/routes/clips.py
"""前端編輯後存回 Clip。用 domain 的 Clip 驗證 —— 擋掉破壞不變量的編輯。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_repo
from backend.domain.clip import Clip
from backend.store.repo import Repo

router = APIRouter(prefix="/api/clips", tags=["clips"])


@router.put("/{clip_id}")
def save_clip(clip_id: str, clip: Clip, repo: Repo = Depends(get_repo)) -> dict[str, str]:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    if clip.id != clip_id:
        raise HTTPException(status_code=400, detail="body 的 clip.id 與路徑不符")
    repo.update_clip(clip_id, clip.model_dump_json(by_alias=True))
    return {"status": "saved"}
```

- [ ] **Step 4: 寫測試**

```python
# tests/test_api_clips_and_jobs.py
import json
from pathlib import Path

from backend.asr.cache import save_transcript
from backend.asr.models import AnnotatedTranscript
from backend.llm.client import FakeLLM
from backend.jobs.process import make_process_handler
from tests.test_api_sessions import _create

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


def _seed_and_process(api):
    """建 session、預塞逐字稿快取、用 FakeLLM 同步跑完 process job，回傳 (client, repo, session_id)。"""
    client, repo, worker = api
    sid = _create(client, with_log=False).json()["sessionId"]
    session = repo.get_session(sid)

    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    # 把 duration 對齊逐字稿、快取塞好（不然會真的跑 ASR）
    from backend.config import get_settings
    settings = get_settings()
    save_transcript(settings.transcripts_dir, Path(session.video_path), transcript)

    lo = transcript.segments[20]
    llm = FakeLLM([
        {"segments": [{"start": lo.start, "end": transcript.segments[30].end,
                       "topic": "t", "score": 8, "reason": "r"}]},
        {"singing": []},
        {"usable": True, "segments": [{"start": lo.start, "end": transcript.segments[30].end}],
         "clip_type": "retention", "style": "funny", "title": "測試標題", "hashtags": ["#t"],
         "reason": "r", "highlight_words": [lo.text[:2]], "overlay_cues": []},
        {"passed": True, "issues": [], "notes": ""},
    ])
    # 換掉 worker 的 handler 成注入 FakeLLM 的版本，手動 drain
    worker.handlers = {"process": make_process_handler(repo, settings, llm=llm)}
    job_id = client.post(f"/api/sessions/{sid}/process").json()["jobId"]
    assert worker.run_next() is True
    return client, repo, sid, job_id


def test_process_then_poll_job_done(api):
    client, repo, sid, job_id = _seed_and_process(api)
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "done"
    assert job["progress"] == 1.0


def test_get_clips_after_process(api):
    client, repo, sid, job_id = _seed_and_process(api)
    clips = client.get(f"/api/sessions/{sid}/clips").json()
    assert len(clips) == 1
    assert clips[0]["title"] == "測試標題"
    assert clips[0]["segments"][0]["srcStart"] >= 0  # camelCase、來源時間


def test_put_clip_saves_edit(api):
    client, repo, sid, job_id = _seed_and_process(api)
    clip = client.get(f"/api/sessions/{sid}/clips").json()[0]
    clip["title"] = "改過的標題"
    resp = client.put(f"/api/clips/{clip['id']}", json=clip)
    assert resp.status_code == 200
    assert client.get(f"/api/sessions/{sid}/clips").json()[0]["title"] == "改過的標題"


def test_put_clip_rejects_broken_invariant(api):
    client, repo, sid, job_id = _seed_and_process(api)
    clip = client.get(f"/api/sessions/{sid}/clips").json()[0]
    clip["segments"][0]["srcEnd"] = clip["segments"][0]["srcStart"]  # 破壞 srcEnd>srcStart
    resp = client.put(f"/api/clips/{clip['id']}", json=clip)
    assert resp.status_code == 422  # domain 驗證擋下

def test_source_supports_range(api):
    client, repo, sid, job_id = _seed_and_process(api)
    resp = client.get(f"/api/sessions/{sid}/source", headers={"Range": "bytes=0-99"})
    assert resp.status_code == 206
    assert resp.headers["content-range"].startswith("bytes 0-99/")


def test_get_job_404(api):
    client, *_ = api
    assert client.get("/api/jobs/nope").status_code == 404
```

- [ ] **Step 5: 跑測試**

Run: `uv run pytest tests/test_api_clips_and_jobs.py -q`
Expected: 6 passed

- [ ] **Step 6: Commit**

```bash
git add backend/api/routes/sessions.py backend/api/routes/jobs.py backend/api/routes/clips.py \
        tests/test_api_clips_and_jobs.py
git commit -m "feat(api): process/jobs/clips/source endpoints

POST process 排 job、GET jobs 輪詢、GET clips 取多軌 Clip、PUT clips 存編輯
（domain 驗證擋破壞不變量的編輯）、GET source 支援 Range。"
```

---

### Task 7: OpenAPI 契約重匯出

**Files:**
- Modify: `contracts/openapi/prism-backend-v1.json`（重新產生）
- Modify: `tests/test_contract_export.py`

**Interfaces:** 無新程式，重匯出契約並釘住新端點存在。

- [ ] **Step 1: 重匯出契約**

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
```

- [ ] **Step 2: 擴充契約測試**

```python
# tests/test_contract_export.py（追加）
def test_contract_has_the_2b_endpoints():
    import json
    from pathlib import Path
    schema = json.loads(
        (Path(__file__).parent.parent / "contracts/openapi/prism-backend-v1.json").read_text("utf-8"))
    for path in ("/api/sessions", "/api/sessions/{session_id}/process",
                 "/api/sessions/{session_id}/clips", "/api/sessions/{session_id}/source",
                 "/api/streamers", "/api/streamers/{streamer_id}/sessions",
                 "/api/clips/{clip_id}", "/api/jobs/{job_id}"):
        assert path in schema["paths"], f"契約缺少 {path}"


def test_contract_streamer_session_fields_are_camel_case():
    import json
    from pathlib import Path
    schema = json.loads(
        (Path(__file__).parent.parent / "contracts/openapi/prism-backend-v1.json").read_text("utf-8"))
    session = schema["components"]["schemas"]["Session"]["properties"]
    assert {"streamerId", "durationSec", "commentCount", "highlightCount"} <= set(session)
    assert "streamer_id" not in session
```

- [ ] **Step 3: 跑契約測試**

Run: `uv run pytest tests/test_contract_export.py -q`
Expected: 全過（含既有的 up-to-date 檢查）

**若 `test_contract_is_up_to_date` 失敗**：代表匯出不是 deterministic 或忘了重跑 Step 1。重跑匯出即可。

- [ ] **Step 4: Commit**

```bash
git add contracts/openapi/prism-backend-v1.json tests/test_contract_export.py
git commit -m "feat(contracts): add phase 2b endpoints to the openapi contract

sessions / process / clips / source / streamers / jobs。契約 camelCase 欄位釘住。"
```

---

### Task 8: 端到端整合測試（HTTP 全鏈）

**Files:**
- Create: `tests/test_api_e2e.py`

**Interfaces:** 無新程式；驗「建 session → 排 job → 跑完 → 取 clip → 編輯 → 存回」整條 HTTP 鏈。

- [ ] **Step 1: 寫 e2e 測試**

```python
# tests/test_api_e2e.py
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
from tests.test_api_sessions import _create

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


def test_full_http_lifecycle(api):
    client, repo, worker = api

    # 1. 直播服務把檔案送進來
    sid = _create(client, with_log=False).json()["sessionId"]

    # 2. 預塞逐字稿快取（正式環境這步是 ASR，這裡跳過 30-60 分鐘）
    settings = get_settings()
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    session = repo.get_session(sid)
    save_transcript(settings.transcripts_dir, Path(session.video_path), transcript)

    # 3. 排 process job（handler 注入 FakeLLM）
    lo = transcript.segments[20]
    worker.handlers = {"process": make_process_handler(repo, settings, llm=FakeLLM([
        {"segments": [{"start": lo.start, "end": transcript.segments[30].end,
                       "topic": "t", "score": 8, "reason": "r"}]},
        {"singing": []},
        {"usable": True, "segments": [{"start": lo.start, "end": transcript.segments[30].end}],
         "clip_type": "retention", "style": "funny", "title": "南北粽大戰", "hashtags": ["#粽"],
         "reason": "r", "highlight_words": [lo.text[:2]], "overlay_cues": []},
        {"passed": True, "issues": [], "notes": ""},
    ]))}
    job_id = client.post(f"/api/sessions/{sid}/process").json()["jobId"]

    # 4. 輪詢前是 queued
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "queued"
    worker.run_next()  # 正式環境是背景 thread 跑；測試手動 drain
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "done"

    # 5. session 的 highlightCount 反映產出數
    sessions = client.get(f"/api/streamers/3654414/sessions").json()
    assert sessions[0]["highlightCount"] == 1

    # 6. 取 clip、確認是合法多軌 Clip
    clips = client.get(f"/api/sessions/{sid}/clips").json()
    assert len(clips) == 1
    clip = clips[0]
    assert clip["title"] == "南北粽大戰"
    assert [t["kind"] for t in clip["tracks"]] == ["text", "sticker", "vfx", "filter"]

    # 7. 前端編輯後存回，再取確認持久化
    clip["title"] = "南北粽大戰（編輯版）"
    assert client.put(f"/api/clips/{clip['id']}", json=clip).status_code == 200
    assert client.get(f"/api/sessions/{sid}/clips").json()[0]["title"] == "南北粽大戰（編輯版）"
```

- [ ] **Step 2: 跑 e2e**

Run: `uv run pytest tests/test_api_e2e.py -q`
Expected: 1 passed

- [ ] **Step 3: 跑全套（確認無回歸）**

Run: `uv run pytest -q`
Expected: 全過（Phase 1 + 2a + 2b）

- [ ] **Step 4: 真的起服務手動驗一次（可選但建議）**

```bash
uv run uvicorn backend.api.app:app --port 8000 &
# 用 8 分鐘測試片段真的打一次（機器對機器的 multipart）
curl -s -X POST http://localhost:8000/api/sessions \
  -F video=@.local/testdata/clip8min.mp4 \
  -F log=@.local/testdata/clip8min_log.csv \
  -F streamerId=3654414 -F streamerName=村莊妮 -F title="南北粽直播"
# → {"sessionId": "..."}；預塞逐字稿快取後 POST /process，輪詢 job，GET clips
```

**檢查點**：job 會真的跑 analyse()（除非先塞快取，否則會等 ASR）。輪詢到 `done` 後 `GET /api/sessions/{id}/clips` 應回跟 Phase 2a 一致的多軌 Clip。

- [ ] **Step 5: Commit**

```bash
git add tests/test_api_e2e.py
git commit -m "test(api): full HTTP lifecycle e2e

建 session（multipart）→ 排 job → drain → 輪詢 done → 取多軌 Clip → 編輯 → 存回。
注入 FakeLLM、預塞逐字稿快取，不打網路不跑 ASR。"
```

---

## 完成後的狀態

Phase 2b 完成時，PRISM 是一個**跑得起來、重啟不掉 job 的 HTTP 服務**：

- 直播服務 `POST /api/sessions`（multipart）→ 建 session、存檔、註冊 streamer
- `POST /api/sessions/{id}/process` → 持久 job → 背景轉出多軌 Clip（ASR 快取）
- 前端輪詢 `GET /api/jobs/{id}`、載入 `GET /api/sessions/{id}/clips`、預覽 `GET /api/sessions/{id}/source`、存編輯 `PUT /api/clips/{id}`
- streamers → sessions → clips 三層導覽都接得上

**還沒有的（Phase 3）：** render compiler —— 目前 clip 還不能變成 mp4。`POST /api/clips/{id}/render`、`GET /api/clips/{id}/video` 未實作。

**還沒有的（Phase 4）：** `POST /api/clips/{id}/recut`。

## 已知的風險與限制

- **單 worker、序列處理**：ASR 吃滿 CPU，一次一支。多場直播同時進來會排隊。hackathon 尺度夠用；要並行得改成多 worker + 每支 job 綁定資源。
- **SQLite 每操作開短連線**：WAL 下多讀單寫沒問題，但高並發寫入會有鎖競爭。hackathon 尺度夠用。
- **process job 首次仍要跑 30-60 分鐘 ASR**（除非預塞快取）。job 持久化就是為了這個 —— 重啟或重跑不必重付。
- **上傳無認證**：機器對機器的內網呼叫，本 Phase 不做鑑權。上線前要加。
- **大檔 multipart**：4GB 影片走 multipart 會佔記憶體與磁碟。`_save_upload` 用串流寫檔（不整包讀進記憶體），但仍需足夠磁碟。
