# Plan 3 — One-time data migration + cutover (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the *existing* production data — the instance's SQLite `prism.db` rows and
the on-disk `/data/{sessions,renders,transcripts}` files — into the new Postgres DB and S3
bucket, so cutting over to the new code loses nothing.

**Architecture:** A `migrate(sqlite_path, data_dir, repo, storage, *, dry_run)` function
reads the *legacy* SQLite schema with raw `sqlite3`, and writes through the **new**
`Repo` (Postgres) and `Storage` (S3) — the same components the app uses. Injecting `repo`
and `storage` makes it unit-testable against a testcontainers Postgres + `LocalStorage`.
A thin `main()` builds them from env/args for the real cutover, which is documented in a
runbook and run manually **before** merging (so the app never starts on empty stores).

**Tech Stack:** Python 3.12, sqlite3 (read legacy), psycopg (write), boto3/Storage (files).

**Spec:** `docs/superpowers/specs/2026-07-15-durable-storage-migration-design.md`
(Plan 3 of 3; Plans 1 & 2 done).

## Global Constraints

- The **legacy** SQLite schema no longer exists in the codebase (Plan 1 replaced `db.py`).
  The migration and its test carry their own copy of the old `CREATE TABLE` statements.
- Key remap: legacy `{data_dir}/sessions/{sid}/video.mp4` → `sessions/{sid}/source.mp4`
  (note the filename change `video.mp4` → `source.mp4`); `{data_dir}/sessions/{sid}/log.csv`
  → `sessions/{sid}/log.csv`; `{data_dir}/renders/{clip_id}.mp4` → `renders/{clip_id}.mp4`;
  `{data_dir}/transcripts/{sha}.json` → `transcripts/{sha}.json` (sha unchanged — content is
  identical, so the key the new code computes matches).
- File paths are reconstructed from `data_dir` + the known legacy layout, **not** from the
  stored absolute `video_path` (which may not resolve in the run environment).
- Insert order respects FKs: streamers → sessions → clips. **Jobs are intentionally not
  migrated** — they are transient processing records; a fresh deploy starts with none.
- Re-runnable: streamers use upsert; clips use upsert (`save_clip`); sessions are skipped if
  already present; `storage.put` overwrites. `--dry-run` writes nothing.
- Missing source file → warn and still migrate the metadata row (don't drop the session).
- Tests need Docker (testcontainers Postgres). Do **not** `git push` this branch.

## File map

| File | Change |
|---|---|
| `scripts/migrate/sqlite_to_pg.py` | **new** — `migrate()` + `main()` |
| `tests/test_migrate_sqlite_to_pg.py` | **new** — migrate a synthetic legacy DB + files |
| `docs/runbooks/durable-storage-cutover.md` | **new** — the manual cutover procedure |

---

### Task 1: Migration script + test

**Files:**
- Create: `scripts/migrate/sqlite_to_pg.py`
- Create: `tests/test_migrate_sqlite_to_pg.py`

**Interfaces:**
- Produces: `migrate(sqlite_path: Path, data_dir: Path, repo: Repo, storage: Storage, *, dry_run: bool = False) -> dict[str, int]`
  returning counts `{streamers, sessions, clips, renders, transcripts, missing}`.

- [ ] **Step 1: Write the failing migration test**

Create `tests/test_migrate_sqlite_to_pg.py`. It builds a legacy SQLite DB + fake files, then
migrates into the `pool`-backed Postgres + a `LocalStorage`:

```python
import json
import sqlite3
from pathlib import Path

from scripts.migrate.sqlite_to_pg import migrate
from backend.store.blobs import LocalStorage
from backend.store.repo import Repo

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
    # DB rows landed, with remapped keys
    assert [s.id for s in repo.list_streamers()] == ["3654414"]
    session = repo.get_session("sess1")
    assert session.video_path == "sessions/sess1/source.mp4"
    assert session.log_path == "sessions/sess1/log.csv"
    assert session.comment_count == 3
    assert repo.get_clips("sess1") == [{"title": "x"}]
    # files landed in storage under the new key scheme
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
```

Run: `uv run pytest tests/test_migrate_sqlite_to_pg.py -q`
Expected: FAIL — `ModuleNotFoundError: scripts.migrate.sqlite_to_pg`.

- [ ] **Step 2: Create the package marker**

Create empty `scripts/migrate/__init__.py` and `scripts/__init__.py` so
`scripts.migrate.sqlite_to_pg` is importable from tests:

```bash
touch scripts/__init__.py scripts/migrate/__init__.py
```

- [ ] **Step 3: Create `scripts/migrate/sqlite_to_pg.py`**

```python
"""One-time migration: legacy SQLite prism.db + on-disk /data files → Postgres + Storage.

Reads the LEGACY sqlite schema (removed from the app in the Postgres migration) with raw
sqlite3, and writes through the new Repo (Postgres) and Storage (S3/local). Run manually
during cutover — see docs/runbooks/durable-storage-cutover.md.

    uv run python scripts/migrate/sqlite_to_pg.py --sqlite /data/prism.db --data-dir /data [--dry-run]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import sys

from backend.config import get_settings
from backend.store.blobs import Storage, make_storage
from backend.store.db import init_schema, make_pool
from backend.store.repo import Repo, SessionRow


def _put_file(storage: Storage, key: str, local: Path, *, dry_run: bool) -> bool:
    """Upload local→key if it exists. Returns True if uploaded, False if missing."""
    if not local.exists():
        print(f"  ! missing file, skipped: {local}", file=sys.stderr)
        return False
    if not dry_run:
        storage.put(key, local)
    return True


def migrate(
    sqlite_path: Path,
    data_dir: Path,
    repo: Repo,
    storage: Storage,
    *,
    dry_run: bool = False,
) -> dict[str, int]:
    counts = {"streamers": 0, "sessions": 0, "clips": 0, "renders": 0, "transcripts": 0, "missing": 0}
    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    try:
        # streamers → upsert (FK parent first)
        for r in conn.execute("SELECT * FROM streamers ORDER BY created_at"):
            if not dry_run:
                repo.upsert_streamer(
                    r["id"], r["name"], contract=r["contract"],
                    rookie=bool(r["rookie"]), skills=json.loads(r["skills"]),
                )
            counts["streamers"] += 1

        # sessions → upload source/log, remap keys, insert (skip if already present)
        for r in conn.execute("SELECT * FROM sessions ORDER BY created_at"):
            sid = r["id"]
            if repo.get_session(sid) is not None:
                continue  # 已遷移過
            video_key = f"sessions/{sid}/source.mp4"
            if not _put_file(storage, video_key, data_dir / "sessions" / sid / "video.mp4", dry_run=dry_run):
                counts["missing"] += 1
            log_key = None
            if r["log_path"]:
                log_key = f"sessions/{sid}/log.csv"
                if not _put_file(storage, log_key, data_dir / "sessions" / sid / "log.csv", dry_run=dry_run):
                    counts["missing"] += 1
                    log_key = None
            if not dry_run:
                repo.create_session(
                    SessionRow(
                        id=sid, streamer_id=r["streamer_id"], title=r["title"],
                        duration_sec=r["duration_sec"], comment_count=r["comment_count"],
                        gift_count=r["gift_count"], highlight_count=r["highlight_count"],
                        video_path=video_key, log_path=log_key, created_at=r["created_at"],
                    )
                )
            counts["sessions"] += 1

        # clips → upsert
        for r in conn.execute("SELECT * FROM clips ORDER BY created_at"):
            if not dry_run:
                repo.save_clip(r["id"], r["session_id"], r["data"])
            counts["clips"] += 1
    finally:
        conn.close()

    # renders (finished mp4s directly under renders/) → renders/{clip_id}.mp4
    renders = data_dir / "renders"
    if renders.is_dir():
        for f in sorted(renders.glob("*.mp4")):
            if _put_file(storage, f"renders/{f.name}", f, dry_run=dry_run):
                counts["renders"] += 1

    # transcripts (sha-named json) → transcripts/{sha}.json (sha == content hash, unchanged)
    transcripts = data_dir / "transcripts"
    if transcripts.is_dir():
        for f in sorted(transcripts.glob("*.json")):
            if _put_file(storage, f"transcripts/{f.name}", f, dry_run=dry_run):
                counts["transcripts"] += 1

    return counts


def main() -> None:
    ap = argparse.ArgumentParser(description="Migrate legacy SQLite + /data files to Postgres + S3.")
    ap.add_argument("--sqlite", type=Path, default=Path("/data/prism.db"))
    ap.add_argument("--data-dir", type=Path, default=Path("/data"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    settings = get_settings()
    pool = make_pool(settings.database_url)
    init_schema(pool)
    repo = Repo(pool)
    storage = make_storage(settings)

    print(f"Migrating {args.sqlite} + {args.data_dir} → {settings.database_url} / "
          f"{settings.blob_bucket or 'LOCAL:' + str(settings.data_dir)}"
          f"{' (DRY RUN)' if args.dry_run else ''}")
    counts = migrate(args.sqlite, args.data_dir, repo, storage, dry_run=args.dry_run)
    pool.close()
    print("Done:", counts)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run the migration tests**

Run: `uv run pytest tests/test_migrate_sqlite_to_pg.py -v`
Expected: all 3 PASS.

- [ ] **Step 5: Run the full suite**

Run: `uv run pytest -q`
Expected: all PASS (2 deselected).

- [ ] **Step 6: Commit**

```bash
git add scripts/__init__.py scripts/migrate/__init__.py scripts/migrate/sqlite_to_pg.py \
        tests/test_migrate_sqlite_to_pg.py
git commit -m "feat(migrate): one-time SQLite+files → Postgres+S3 migration script"
```

---

### Task 2: Cutover runbook

**Files:**
- Create: `docs/runbooks/durable-storage-cutover.md`

**Interfaces:** none (documentation).

- [ ] **Step 1: Write the runbook**

Create `docs/runbooks/durable-storage-cutover.md` documenting the exact order so the app
never starts on empty stores:

````markdown
# Durable storage cutover runbook

Migrates the running instance's SQLite + local files to Postgres + S3 **before** the new
code goes live. Run manually from a workstation with AWS + SSH access.

## Order matters
The `main` deploy workflow does `terraform apply` → ship code → `docker compose up` in one
run. If you merge first, the app restarts on an empty Postgres/S3. So migrate first.

## Steps

1. **Provision the new stores (no app change yet):**
   ```bash
   cd infra/app && terraform init && terraform apply   # creates Lightsail Postgres + prism-data bucket + IAM
   ```

2. **Capture the new connection details:**
   ```bash
   DB_EP=$(terraform output -raw db_endpoint)
   DB_USER=$(terraform output -raw db_master_username)
   DB_PW=$(terraform output -raw db_password)
   BUCKET=$(terraform output -raw app_data_bucket)
   AKID=$(terraform output -raw s3_reader_access_key_id)
   SECRET=$(terraform output -raw s3_reader_secret)
   IP=$(terraform output -raw instance_ip)
   ```

3. **Ship the migration script + new code to the instance** (it still runs the old app):
   ```bash
   rsync -az -e "ssh -o StrictHostKeyChecking=no -i /tmp/ssh_key" \
     --exclude .git --exclude .venv ./ ubuntu@"$IP":/opt/prism-migrate/
   ```

4. **Dry-run the migration on the instance** (reads /data from the live docker volume):
   ```bash
   ssh ubuntu@"$IP" 'cd /opt/prism-migrate && \
     PRISM_DATABASE_URL="postgresql://'"$DB_USER"':'"$DB_PW"'@'"$DB_EP"':5432/prism" \
     PRISM_BLOB_BUCKET='"$BUCKET"' AWS_ACCESS_KEY_ID='"$AKID"' AWS_SECRET_ACCESS_KEY='"$SECRET"' \
     AWS_DEFAULT_REGION=us-east-1 \
     uv run python scripts/migrate/sqlite_to_pg.py \
       --sqlite /var/lib/docker/volumes/prism-src_prism-data/_data/prism.db \
       --data-dir /var/lib/docker/volumes/prism-src_prism-data/_data --dry-run'
   ```
   (Adjust the volume path to match `docker volume inspect`.) Confirm the printed counts.

5. **Run for real** — drop `--dry-run`. Confirm `Done: {...}` counts match the dry run.

6. **Verify:** row counts in Postgres and a sample object in S3:
   ```bash
   aws s3 ls "s3://$BUCKET/renders/" | head
   ```

7. **Cut over:** merge the `worktree-feat+durable-storage` branch to `main`. The deploy
   workflow re-applies Terraform (idempotent), ships the new code, writes the new `.env`
   (`PRISM_DATABASE_URL` + `PRISM_BLOB_BUCKET`), and restarts — now backed by the populated
   Postgres + S3.

8. **Keep the old `prism-data` docker volume** for a few days as a backup before deleting.
````

- [ ] **Step 2: Commit**

```bash
git add docs/runbooks/durable-storage-cutover.md
git commit -m "docs(runbook): durable storage cutover procedure"
```

---

## Self-Review

**Spec coverage (Plan 3 slice):**
- One-time SQLite rows → Postgres, `video_path`/`log_path` remapped to keys → Task 1. ✅
- On-disk sessions/renders/transcripts → S3 under the key scheme → Task 1. ✅
- Idempotent / re-runnable / `--dry-run` → Task 1 (tested). ✅
- Cutover ordering (migrate before the app restarts on empty stores) → Task 2. ✅

**Placeholder scan:** the runbook's docker volume path is marked "adjust to match
`docker volume inspect`" — an operational parameter, not a code placeholder. All code steps
are complete.

**Type consistency:** `migrate(...) -> dict[str, int]` with keys
`streamers/sessions/clips/renders/transcripts/missing` is asserted verbatim in the test;
`SessionRow` fields and `Repo`/`Storage` method names match Plans 1–2.

**Note:** jobs are intentionally not migrated (transient); documented in Global Constraints.
Streamer/clip `created_at` is reset to migration time (Repo methods don't accept it); session
`created_at` is preserved. Acceptable for a one-time cutover.
