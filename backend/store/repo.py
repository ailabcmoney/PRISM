"""所有 CRUD 集中在一個 Repo。每個方法開一條短連線 —— thread-safe 最單純的做法。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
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
    def upsert_streamer(
        self,
        id: str,
        name: str,
        *,
        contract: str = "非簽約",
        rookie: bool = False,
        skills: list[str] | None = None,
    ) -> None:
        conn = connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO streamers (id, name, contract, rookie, skills, created_at)"
                " VALUES (?,?,?,?,?,?)"
                " ON CONFLICT(id) DO UPDATE SET name=excluded.name",
                (
                    id,
                    name,
                    contract,
                    int(rookie),
                    json.dumps(skills or [], ensure_ascii=False),
                    _now(),
                ),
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
            Streamer(
                id=r["id"],
                name=r["name"],
                contract=r["contract"],
                rookie=bool(r["rookie"]),
                skills=json.loads(r["skills"]),
            )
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
        conn = connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM sessions WHERE streamer_id=? ORDER BY created_at DESC",
                (streamer_id,),
            ).fetchall()
        finally:
            conn.close()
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
        conn = connect(self.db_path)
        try:
            conn.execute("UPDATE sessions SET duration_sec=? WHERE id=?", (duration_sec, id))
            conn.commit()
        finally:
            conn.close()

    def set_session_counts(
        self,
        id: str,
        *,
        highlight_count: int | None = None,
        comment_count: int | None = None,
    ) -> None:
        sets, vals = [], []
        if highlight_count is not None:
            sets.append("highlight_count=?")
            vals.append(highlight_count)
        if comment_count is not None:
            sets.append("comment_count=?")
            vals.append(comment_count)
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

    def get_clip(self, clip_id: str) -> dict | None:
        conn = connect(self.db_path)
        try:
            r = conn.execute("SELECT data FROM clips WHERE id=?", (clip_id,)).fetchone()
        finally:
            conn.close()
        return json.loads(r["data"]) if r else None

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

    def create_render_job(self, id: str, session_id: str, clip_id: str) -> None:
        now = _now()
        conn = connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO jobs (id, session_id, clip_id, kind, status, created_at, updated_at)"
                " VALUES (?,?,?,'render','queued',?,?)",
                (id, session_id, clip_id, now, now),
            )
            conn.commit()
        finally:
            conn.close()

    def _job(self, r) -> Job:
        keys = r.keys()
        return Job(
            id=r["id"],
            session_id=r["session_id"],
            kind=r["kind"],
            status=r["status"],
            clip_id=r["clip_id"] if "clip_id" in keys else None,
            progress=r["progress"],
            detail=r["detail"],
            error=r["error"],
            warnings=json.loads(r["warnings"]),
        )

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
            conn.execute(
                "UPDATE jobs SET status='running', updated_at=? WHERE id=?", (_now(), r["id"])
            )
            conn.commit()
            claimed_id = r["id"]
        finally:
            conn.close()
        return self.get_job(claimed_id)

    def set_job_progress(self, id: str, progress: float, detail: str = "") -> None:
        conn = connect(self.db_path)
        try:
            conn.execute(
                "UPDATE jobs SET progress=?, detail=?, updated_at=? WHERE id=?",
                (round(progress, 3), detail, _now(), id),
            )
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
            conn.execute(
                "UPDATE jobs SET status='error', error=?, updated_at=? WHERE id=?",
                (error[:2000], _now(), id),
            )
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
