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
