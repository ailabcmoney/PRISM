"""session 生命週期。

上傳是機器對機器：直播結束後直播服務把檔案 POST 過來（不是使用者從瀏覽器上傳）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from backend.api.deps import get_repo, get_storage, get_worker
from backend.asr.cache import load_session_transcript
from backend.catalog.ai_templates import get_ai_template, load_ai_templates
from backend.ingest.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.ingest.events import AudienceEventKind
from backend.jobs.angle import chat_events, hotspot_lines
from backend.jobs.worker import JobWorker
from backend.llm.agents.angle_scout import AngleScout
from backend.planning.angles import STYLES
from backend.store.blobs import Storage
from backend.store.models import Session
from backend.store.repo import Repo, SessionRow

router = APIRouter(prefix="/api/sessions", tags=["sessions"])

_UPLOAD_CHUNK = 1 << 20


def _save_upload(upload: UploadFile, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("wb") as fh:
        while chunk := upload.file.read(_UPLOAD_CHUNK):
            fh.write(chunk)


def _probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout.strip())


@router.post("", status_code=201)
def create_session(
    video: UploadFile = File(...),
    streamerId: str = Form(...),
    streamerName: str = Form(...),
    title: str = Form(...),
    log: UploadFile | None = File(None),
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> dict[str, str]:
    session_id = uuid.uuid4().hex
    video_key = f"sessions/{session_id}/source.mp4"
    log_key: str | None = None

    with tempfile.TemporaryDirectory() as td:
        tmp_video = Path(td) / "source.mp4"
        _save_upload(video, tmp_video)
        try:
            duration = _probe_duration(tmp_video)
        except (subprocess.CalledProcessError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"無法讀取影片長度：{exc}") from exc

        # comment_count 從 log 推（沒有 log 就 0）
        comment_count = 0
        if log is not None:
            tmp_log = Path(td) / "log.csv"
            _save_upload(log, tmp_log)
            try:
                result = AutoDetectChatLogReader().read(
                    str(tmp_log), video_duration_ms=int(duration * 1000)
                )
                comment_count = len(result.events)
                log_key = f"sessions/{session_id}/log.csv"
                storage.put(log_key, tmp_log)
            except ChatLogFormatError:
                log_key = None  # log 壞掉不擋建立 session，只是沒有反應型訊號

        storage.put(video_key, tmp_video)

    repo.upsert_streamer(streamerId, streamerName)
    repo.create_session(
        SessionRow(
            id=session_id,
            streamer_id=streamerId,
            title=title,
            duration_sec=duration,
            comment_count=comment_count,
            gift_count=0,
            highlight_count=0,
            video_path=video_key,
            log_path=log_key,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    return {"sessionId": session_id}


@router.post("/{session_id}/process", status_code=202)
def start_process(
    session_id: str,
    repo: Repo = Depends(get_repo),
    worker: JobWorker = Depends(get_worker),
) -> dict[str, str]:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    # 冪等：排隊/執行中就回同一支 job。重打 /process 不得疊 job——
    # 疊了會重跑整條產線並清掉既有片。
    existing = repo.active_job(session_id, "process")
    if existing is not None:
        return {"jobId": existing.id}
    job_id = uuid.uuid4().hex
    repo.create_job(job_id, session_id, "process")
    return {"jobId": job_id}


@router.get("/{session_id}/source")
def get_source(
    session_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    if storage.presigned_url(session.video_path) is not None:
        # S3：307 到同網域 CDN 路徑（CloudFront sessions/*/source.mp4 → cache_optimized）。
        # 原檔上傳後不可變 → 免 invalidation；Range 由 CloudFront 分段快取。
        # 也免掉 presigned URL 一小時過期、長片暫停後續播 403 的問題。
        return RedirectResponse(f"/{session.video_path}")
    # LocalStorage：FileResponse 原生支援 Range（Starlette 會處理 206）
    return FileResponse(storage.local_path(session.video_path), media_type="video/mp4")


@router.get("/{session_id}/poster")
def get_poster(
    session_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    key = f"posters/{session_id}.jpg"
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="尚無縮圖")
    if storage.presigned_url(key) is not None:
        # S3：307 到同網域 CDN 路徑（CloudFront /posters/* → 60s 短快取，
        # poster 會被同 key 覆寫，短 TTL 換新鮮度）。
        return RedirectResponse(f"/{key}")
    return FileResponse(storage.local_path(key), media_type="image/jpeg")


@router.get("/{session_id}/clips")
def get_clips(session_id: str, repo: Repo = Depends(get_repo)) -> list[dict]:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    return repo.get_clips(session_id)  # 已是 camelCase JSON（存進去時 by_alias）


@router.get("/{session_id}", response_model=Session, response_model_by_alias=True)
def get_session(session_id: str, repo: Repo = Depends(get_repo)) -> Session:
    row = repo.get_session(session_id)
    if row is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    return Session(
        id=row.id,
        streamer_id=row.streamer_id,
        title=row.title,
        duration_sec=row.duration_sec,
        comment_count=row.comment_count,
        gift_count=row.gift_count,
        highlight_count=row.highlight_count,
    )


class Sentence(BaseModel):
    start: float
    end: float
    text: str


@router.get("/{session_id}/transcript", response_model=list[Sentence])
def get_transcript(
    session_id: str,
    response: Response,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> list[Sentence]:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    transcript = load_session_transcript(storage, session_id)
    if transcript is None:  # 尚未跑過 process——空回應不能被快取，就緒後要立刻看得到
        response.headers["Cache-Control"] = "no-store"
        return []
    # 處理完成後內容不再變（重跑 process 才會換）→ CDN/瀏覽器最多舊一小時
    response.headers["Cache-Control"] = "public, max-age=3600"
    return [Sentence(start=s.start, end=s.end, text=s.text) for s in transcript.segments]


class CommentEvent(BaseModel):
    t: float
    type: Literal["chat", "gift"]
    user: str
    text: str
    value: float | None = None


@router.get("/{session_id}/comments", response_model=list[CommentEvent])
def get_comments(
    session_id: str,
    response: Response,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> list[CommentEvent]:
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    # log 上傳後不可變（log_path 建檔時定案）→ 可以放心讓 CDN 快取，
    # 順便卸掉「每個請求重新下載＋parse 整份 log」的後端成本。
    if session.log_path is None:
        response.headers["Cache-Control"] = "public, max-age=86400"
        return []
    with storage.materialize(session.log_path) as path:
        try:
            result = AutoDetectChatLogReader().read(
                str(path), video_duration_ms=int(session.duration_sec * 1000)
            )
        except ChatLogFormatError:
            response.headers["Cache-Control"] = "no-store"  # 降級空陣列不入快取
            return []  # log 壞掉不擋，回空（比照上片時的降級）
    out: list[CommentEvent] = []
    for e in result.events:
        if e.kind == AudienceEventKind.CHAT:
            out.append(
                CommentEvent(t=e.at_ms / 1000, type="chat", user=e.author or "", text=e.text or "")
            )
        elif e.kind == AudienceEventKind.GIFT:
            label = f"{e.gift_name or '禮物'} ×{e.gift_units}" if e.gift_units else (e.gift_name or "禮物")
            out.append(
                CommentEvent(
                    t=e.at_ms / 1000, type="gift", user=e.author or "", text=label, value=e.gift_value
                )
            )
    response.headers["Cache-Control"] = "public, max-age=86400"
    return out


class SuggestBody(BaseModel):
    exclude: list[str] = []


class AngleIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    name: str
    brief: str
    style: str
    template_id: str = Field(alias="templateId")


class GenerateBody(BaseModel):
    angle: AngleIn


@router.post("/{session_id}/angles/suggest")
def suggest_angles(
    session_id: str,
    body: SuggestBody | None = None,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> dict:
    """兩段式生成的第一段：同步回 3 個切角提案（名稱＋選段原因＋推薦模板）。"""
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    transcript = load_session_transcript(storage, session_id)
    if transcript is None:
        raise HTTPException(status_code=409, detail="逐字稿尚未就緒，請先完成處理")
    exclude = set((body.exclude if body else []) or [])
    existing = [c.get("title", "") for c in repo.get_clips(session_id)]
    hotspots = hotspot_lines(chat_events(session, storage), session.duration_sec)
    angles = AngleScout().suggest(
        transcript, session.duration_sec, existing, hotspots, exclude
    )
    names = {t.id: t.name for t in load_ai_templates()}
    return {
        "angles": [
            {"id": a.id, "name": a.name, "brief": a.brief, "style": a.style,
             "templateId": a.template_id, "templateName": names.get(a.template_id, "")}
            for a in angles
        ]
    }


@router.post("/{session_id}/angles/generate", status_code=202)
def generate_angle(
    session_id: str,
    body: GenerateBody,
    repo: Repo = Depends(get_repo),
) -> dict[str, str]:
    """第二段：把選定的切角丟進 angle job（append 新片，不清舊片）。"""
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    a = body.angle
    if a.style not in STYLES:
        raise HTTPException(status_code=422, detail=f"style 不合法：{a.style}")
    if get_ai_template(a.template_id) is None:
        raise HTTPException(status_code=422, detail=f"模板不存在：{a.template_id}")
    if not a.name.strip() or not a.brief.strip():
        raise HTTPException(status_code=422, detail="name/brief 不可為空")
    job_id = uuid.uuid4().hex
    repo.create_angle_job(job_id, session_id, a.model_dump())
    return {"jobId": job_id}


@router.get("/{session_id}/angles/active")
def active_angles(
    session_id: str,
    repo: Repo = Depends(get_repo),
) -> dict:
    """還在排隊/生成中的 angle job——payload 裡就是切角 metadata，前端重整頁面後恢復進度卡。"""
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    names = {t.id: t.name for t in load_ai_templates()}
    jobs = []
    for job in repo.active_angle_jobs(session_id):
        a = job.payload or {}
        template_id = a.get("template_id", "")
        jobs.append({
            "jobId": job.id,
            "status": job.status,
            "progress": job.progress,
            "detail": job.detail,
            "angle": {
                "id": a.get("id", ""),
                "name": a.get("name", ""),
                "brief": a.get("brief", ""),
                "style": a.get("style", ""),
                "templateId": template_id,
                "templateName": names.get(template_id, ""),
            },
        })
    return {"jobs": jobs}
