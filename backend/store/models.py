from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

JobStatus = Literal["queued", "running", "done", "error"]
JobKind = Literal["process", "render", "angle"]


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
    clip_id: str | None = None
    progress: float = 0.0
    detail: str = ""
    error: str = ""
    warnings: list[str] = []
    payload: dict | None = None  # angle job 的 Angle JSON；其他 kind 為 None
    created_at: str | None = None  # 排隊等待時間（JobWaitSec metric）的分母
