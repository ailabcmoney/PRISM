"""種子：手動維護主播 metadata（簽約/新人/才藝）。

用法（指向共用或 tunnel 的 Postgres）：
    PRISM_DATABASE_URL=postgresql://... uv run python scripts/seed_streamers.py
"""

from __future__ import annotations

from backend.config import get_settings
from backend.store.db import init_schema, make_pool
from backend.store.repo import Repo

STREAMERS = [
    {"id": "3654414", "name": "村莊妮", "contract": "簽約", "rookie": False, "skills": ["雜談", "唱歌"]},
    {"id": "7000001", "name": "新人小美", "contract": "非簽約", "rookie": True, "skills": ["遊戲"]},
]


def main() -> None:
    settings = get_settings()
    pool = make_pool(settings.database_url)
    init_schema(pool)
    repo = Repo(pool)
    for s in STREAMERS:
        repo.upsert_streamer_meta(
            s["id"], s["contract"], s["rookie"], s["skills"], name=s["name"]
        )
        print(f"upserted streamer {s['id']} ({s['name']})")
    pool.close()


if __name__ == "__main__":
    main()
