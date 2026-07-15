"""一次性補圖：既有 session/clip 沒有 poster 的補抽。

用法：
    uv run python scripts/backfill_posters.py [--force]

環境（PRISM_DATABASE_URL / PRISM_BLOB_BUCKET…）從 .env / 環境變數讀。
"""
from __future__ import annotations

import argparse

from backend.config import get_settings
from backend.render.poster import make_poster
from backend.store.blobs import Storage, make_storage
from backend.store.db import make_pool
from backend.store.repo import Repo


def backfill(repo: Repo, storage: Storage, *, force: bool = False) -> None:
    seen: set[str] = set()
    for streamer in repo.list_streamers():
        for s in repo.list_sessions(streamer.id):
            if s.id in seen:
                continue
            seen.add(s.id)
            row = repo.get_session(s.id)
            skey = f"posters/{s.id}.jpg"
            if force or not storage.exists(skey):
                try:
                    with storage.materialize(row.video_path) as src:
                        make_poster(src, storage, skey, seed=s.id)
                    print(f"[session] {s.id} ✓")
                except Exception as exc:  # noqa: BLE001
                    print(f"[session] {s.id} ✗ {type(exc).__name__}: {exc}")
            for clip in repo.get_clips(s.id):
                cid = clip["id"]
                ckey = f"posters/{cid}.jpg"
                if not force and storage.exists(ckey):
                    continue
                rkey = f"renders/{cid}.mp4"
                if not storage.exists(rkey):
                    print(f"[clip] {cid} ✗ 無 render，跳過")
                    continue
                try:
                    with storage.materialize(rkey) as r:
                        make_poster(r, storage, ckey, seed=cid)
                    print(f"[clip] {cid} ✓")
                except Exception as exc:  # noqa: BLE001
                    print(f"[clip] {cid} ✗ {type(exc).__name__}: {exc}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="覆蓋已存在的 poster")
    args = ap.parse_args()
    settings = get_settings()
    backfill(Repo(make_pool(settings.database_url)), make_storage(settings), force=args.force)


if __name__ == "__main__":
    main()
