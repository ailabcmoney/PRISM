"""session 生命週期。

上傳是機器對機器：直播結束後直播服務把檔案 POST 過來（不是使用者從瀏覽器上傳）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import subprocess
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from backend.api.deps import get_repo, get_worker
from backend.config import Settings, get_settings
from backend.ingest.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.jobs.worker import JobWorker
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
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    session_id = uuid.uuid4().hex
    session_dir = settings.sessions_dir / session_id
    video_path = session_dir / "video.mp4"
    _save_upload(video, video_path)

    log_path: Path | None = None
    if log is not None:
        log_path = session_dir / "log.csv"
        _save_upload(log, log_path)

    try:
        duration = _probe_duration(video_path)
    except (subprocess.CalledProcessError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=f"無法讀取影片長度：{exc}") from exc

    # comment_count 從 log 推（沒有 log 就 0）
    comment_count = 0
    if log_path is not None:
        try:
            result = AutoDetectChatLogReader().read(
                str(log_path), video_duration_ms=int(duration * 1000)
            )
            comment_count = len(result.events)
        except ChatLogFormatError:
            log_path = None  # log 壞掉不擋建立 session，只是沒有反應型訊號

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
            video_path=str(video_path),
            log_path=str(log_path) if log_path else None,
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
    job_id = uuid.uuid4().hex
    repo.create_job(job_id, session_id, "process")
    return {"jobId": job_id}


@router.get("/{session_id}/source")
def get_source(session_id: str, repo: Repo = Depends(get_repo)) -> FileResponse:
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    # FileResponse 原生支援 Range（Starlette 會處理 206）
    return FileResponse(session.video_path, media_type="video/mp4")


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
