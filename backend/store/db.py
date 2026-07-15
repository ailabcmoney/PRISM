"""SQLite 連線與 schema。

每次操作開一條短連線（見 repo.py）—— sqlite 在 WAL 模式下允許多讀單寫，
worker thread 與 request thread 各開各的連線最單純、不會踩 check_same_thread。
"""

from __future__ import annotations

from pathlib import Path
import sqlite3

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
    kind TEXT NOT NULL, status TEXT NOT NULL, clip_id TEXT,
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
        # 輕量遷移：既有 db 的 jobs 表補上 clip_id（render job 需要）
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN clip_id TEXT")
        except sqlite3.OperationalError:
            pass  # 欄位已存在
        conn.commit()
    finally:
        conn.close()
