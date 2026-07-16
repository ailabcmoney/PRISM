"""所有 CRUD 集中在一個 Repo。連線由 psycopg_pool 管理：每個方法從 pool 借一條連線，
交易區塊（with self.pool.connection()）結束時自動 commit、出錯自動 rollback。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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

    def upsert_streamer_meta(
        self,
        id: str,
        contract: str,
        rookie: bool,
        skills: list[str],
        name: str | None = None,
    ) -> None:
        """後台維護主播 metadata。ON CONFLICT 更新 contract/rookie/skills；name 給 None
        時保留既有（不覆寫）。與上片路徑的 upsert_streamer 分開，後者只碰 name、永不動 metadata。"""
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO streamers (id, name, contract, rookie, skills, created_at)"
                " VALUES (%s,%s,%s,%s,%s,%s)"
                " ON CONFLICT (id) DO UPDATE SET"
                " name = COALESCE(%s, streamers.name),"
                " contract = EXCLUDED.contract,"
                " rookie = EXCLUDED.rookie,"
                " skills = EXCLUDED.skills",
                (id, name or id, contract, rookie, Jsonb(skills), _now(), name),
            )

    def link_session_streamer(
        self, session_id: str, streamer_id: str, role: str = "host"
    ) -> None:
        """把一位主播關聯到一場 session（多對多）。同對再 link → 更新 role。
        sessions.streamer_id 仍是「主要主持」，這張表補上完整卡司。"""
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO session_streamers (session_id, streamer_id, role)"
                " VALUES (%s,%s,%s)"
                " ON CONFLICT (session_id, streamer_id) DO UPDATE SET role = EXCLUDED.role",
                (session_id, streamer_id, role),
            )

    def list_session_streamers(self, session_id: str) -> list[tuple[str, str, str]]:
        """回一場的完整卡司 [(streamer_id, name, role), ...]，依 streamer_id 排序。"""
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT ss.streamer_id, s.name, ss.role FROM session_streamers ss"
                " JOIN streamers s ON s.id = ss.streamer_id"
                " WHERE ss.session_id=%s ORDER BY ss.streamer_id",
                (session_id,),
            ).fetchall()
        return [(r["streamer_id"], r["name"], r["role"]) for r in rows]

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
        """這位主播的場：主要主持（sessions.streamer_id）＋共演（session_streamers）。
        UNION 自動去重，所以同時是主持又列在卡司裡也只算一次。"""
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM sessions WHERE streamer_id=%s"
                " UNION"
                " SELECT s.* FROM sessions s"
                " JOIN session_streamers ss ON ss.session_id = s.id"
                " WHERE ss.streamer_id=%s"
                " ORDER BY created_at DESC",
                (streamer_id, streamer_id),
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

    def get_clip_copy(self, clip_id: str) -> str | None:
        with self.pool.connection() as conn:
            r = conn.execute("SELECT copy FROM clips WHERE id=%s", (clip_id,)).fetchone()
        return r["copy"] if r else None

    def set_clip_copy(self, clip_id: str, copy: str | None) -> None:
        """文案是獨立欄位，不進 data JSON——改文案不影響 render hash 與 editor 存檔。"""
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE clips SET copy=%s, updated_at=%s WHERE id=%s",
                (copy, _now(), clip_id),
            )

    def clear_clips(self, session_id: str) -> None:
        """重跑 process job 前清掉舊 clip，避免重複堆疊。"""
        with self.pool.connection() as conn:
            conn.execute("DELETE FROM clips WHERE session_id=%s", (session_id,))

    def clear_generated_clips(self, session_id: str) -> int:
        """process 重跑前清舊——只清「process 產生且從沒被編輯過」的片。

        angle 片（id 含 -angle-）與編輯過的片（updated_at > created_at，
        update_clip 會刷新）是使用者資產，重跑分析不得摧毀。"""
        with self.pool.connection() as conn:
            cur = conn.execute(
                "DELETE FROM clips WHERE session_id=%s AND id LIKE %s"
                " AND updated_at = created_at",
                (session_id, f"{session_id}-clip%"),
            )
            return cur.rowcount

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

    def create_angle_job(self, id: str, session_id: str, payload: dict) -> None:
        now = _now()
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO jobs (id, session_id, kind, status, payload, created_at, updated_at)"
                " VALUES (%s,%s,'angle','queued',%s,%s,%s)",
                (id, session_id, Jsonb(payload), now, now),
            )

    def active_job(self, session_id: str, kind: str) -> Job | None:
        """該場還在排隊/執行中的指定 kind job——/process 冪等去重用。"""
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE session_id=%s AND kind=%s"
                " AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 1",
                (session_id, kind),
            ).fetchone()
        return self._job(row) if row else None

    def active_render_job(self, clip_id: str) -> Job | None:
        """同一支 clip 還在排隊/執行中的 render job——連按 ▶/輸出不重複燒 CPU。"""
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE clip_id=%s AND kind='render'"
                " AND status IN ('queued','running') ORDER BY created_at DESC LIMIT 1",
                (clip_id,),
            ).fetchone()
        return self._job(row) if row else None

    def active_angle_jobs(self, session_id: str) -> list[Job]:
        """該場還在排隊/生成中的 angle job——前端重新載入頁面時恢復進度卡用。"""
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE session_id=%s AND kind='angle'"
                " AND status IN ('queued','running') ORDER BY created_at",
                (session_id,),
            ).fetchall()
        return [self._job(r) for r in rows]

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
            payload=r.get("payload"),
            created_at=r.get("created_at"),
        )

    def queue_stats(self) -> dict:
        """queue 深度與隊首等待——背壓觀測用。單一 GROUP BY，走 idx_jobs_status。"""
        with self.pool.connection() as conn:
            rows = conn.execute(
                "SELECT kind, status, COUNT(*) AS n, MIN(created_at) AS oldest"
                " FROM jobs WHERE status IN ('queued','running') GROUP BY kind, status"
            ).fetchall()
        queued: dict[str, int] = {}
        running: dict[str, int] = {}
        oldest: str | None = None
        for r in rows:
            (queued if r["status"] == "queued" else running)[r["kind"]] = r["n"]
            if r["status"] == "queued" and (oldest is None or r["oldest"] < oldest):
                oldest = r["oldest"]
        return {"queued": queued, "running": running, "oldest_queued_at": oldest}

    def stalled_running_count(self, older_than_sec: float) -> int:
        """running 且 updated_at 太久沒動的 job 數——「job 遺失」的現在進行式。
        時間戳是同格式 ISO 字串，字典序比較即時間比較。"""
        cutoff = (
            datetime.now(timezone.utc) - timedelta(seconds=older_than_sec)
        ).isoformat()
        with self.pool.connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM jobs WHERE status='running' AND updated_at < %s",
                (cutoff,),
            ).fetchone()
        return row["n"]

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
