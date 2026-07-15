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
    CREATE TABLE IF NOT EXISTS session_streamers (
        session_id TEXT NOT NULL REFERENCES sessions(id),
        streamer_id TEXT NOT NULL REFERENCES streamers(id),
        role TEXT NOT NULL DEFAULT 'host',
        PRIMARY KEY (session_id, streamer_id)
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
    # angle job 的 Angle JSON（其他 kind 為 NULL）。ADD COLUMN IF NOT EXISTS 讓既有 DB 免遷移工具。
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS payload JSONB",
    "ALTER TABLE clips ADD COLUMN IF NOT EXISTS copy TEXT",
    "CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status)",
    "CREATE INDEX IF NOT EXISTS idx_sessions_streamer ON sessions(streamer_id)",
    "CREATE INDEX IF NOT EXISTS idx_session_streamers_streamer ON session_streamers(streamer_id)",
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
