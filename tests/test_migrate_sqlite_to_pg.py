import sqlite3
from pathlib import Path

from backend.store.blobs import LocalStorage
from backend.store.repo import Repo
from scripts.migrate.sqlite_to_pg import migrate

_LEGACY_SCHEMA = """
CREATE TABLE streamers (id TEXT PRIMARY KEY, name TEXT NOT NULL,
    contract TEXT NOT NULL DEFAULT '非簽約', rookie INTEGER NOT NULL DEFAULT 0,
    skills TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL);
CREATE TABLE sessions (id TEXT PRIMARY KEY, streamer_id TEXT NOT NULL,
    title TEXT NOT NULL, duration_sec REAL NOT NULL, comment_count INTEGER NOT NULL DEFAULT 0,
    gift_count INTEGER NOT NULL DEFAULT 0, highlight_count INTEGER NOT NULL DEFAULT 0,
    video_path TEXT NOT NULL, log_path TEXT, created_at TEXT NOT NULL);
CREATE TABLE clips (id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
    data TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
"""


def _legacy_db(tmp_path: Path) -> Path:
    p = tmp_path / "prism.db"
    conn = sqlite3.connect(p)
    conn.executescript(_LEGACY_SCHEMA)
    conn.execute(
        "INSERT INTO streamers VALUES ('3654414','村莊妮','非簽約',0,'[]','2026-01-01T00:00:00Z')"
    )
    conn.execute(
        "INSERT INTO sessions VALUES "
        "('sess1','3654414','t',480.0,3,0,1,'/data/sessions/sess1/video.mp4',"
        "'/data/sessions/sess1/log.csv','2026-01-01T00:00:00Z')"
    )
    conn.execute(
        "INSERT INTO clips VALUES ('clip1','sess1','{\"title\":\"x\"}',"
        "'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')"
    )
    conn.commit()
    conn.close()
    return p


def _legacy_files(tmp_path: Path) -> Path:
    data = tmp_path / "data"
    (data / "sessions" / "sess1").mkdir(parents=True)
    (data / "sessions" / "sess1" / "video.mp4").write_bytes(b"VIDEO")
    (data / "sessions" / "sess1" / "log.csv").write_bytes(b"LOG")
    (data / "renders").mkdir()
    (data / "renders" / "clip1.mp4").write_bytes(b"RENDER")
    (data / "transcripts").mkdir()
    (data / "transcripts" / "abc123.json").write_text('{"segments": []}', encoding="utf-8")
    return data


def test_migrate_moves_rows_and_files(pool, tmp_path):
    sqlite_path = _legacy_db(tmp_path)
    data_dir = _legacy_files(tmp_path)
    repo = Repo(pool)
    storage = LocalStorage(tmp_path / "blobs")

    counts = migrate(sqlite_path, data_dir, repo, storage)

    assert counts == {
        "streamers": 1, "sessions": 1, "clips": 1,
        "renders": 1, "transcripts": 1, "missing": 0,
    }
    assert [s.id for s in repo.list_streamers()] == ["3654414"]
    session = repo.get_session("sess1")
    assert session.video_path == "sessions/sess1/source.mp4"
    assert session.log_path == "sessions/sess1/log.csv"
    assert session.comment_count == 3
    assert repo.get_clips("sess1") == [{"title": "x"}]
    assert storage.exists("sessions/sess1/source.mp4")
    assert storage.exists("sessions/sess1/log.csv")
    assert storage.exists("renders/clip1.mp4")
    assert storage.exists("transcripts/abc123.json")
    with storage.materialize("sessions/sess1/source.mp4") as v:
        assert v.read_bytes() == b"VIDEO"


def test_migrate_is_idempotent(pool, tmp_path):
    sqlite_path = _legacy_db(tmp_path)
    data_dir = _legacy_files(tmp_path)
    repo = Repo(pool)
    storage = LocalStorage(tmp_path / "blobs")

    migrate(sqlite_path, data_dir, repo, storage)
    migrate(sqlite_path, data_dir, repo, storage)  # 再跑一次不該爆、不該重複

    assert len(repo.list_sessions("3654414")) == 1
    assert repo.get_clips("sess1") == [{"title": "x"}]


def test_migrate_dry_run_writes_nothing(pool, tmp_path):
    sqlite_path = _legacy_db(tmp_path)
    data_dir = _legacy_files(tmp_path)
    repo = Repo(pool)
    storage = LocalStorage(tmp_path / "blobs")

    migrate(sqlite_path, data_dir, repo, storage, dry_run=True)

    assert repo.list_streamers() == []
    assert storage.exists("sessions/sess1/source.mp4") is False
