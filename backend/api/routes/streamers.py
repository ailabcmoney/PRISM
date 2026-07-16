from pathlib import Path
import shutil
import tempfile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from pydantic import BaseModel

from backend.api.deps import get_repo, get_storage
from backend.store.blobs import Storage
from backend.store.models import Session, Streamer
from backend.store.repo import Repo

router = APIRouter(prefix="/api", tags=["streamers"])


@router.get("/streamers", response_model=list[Streamer], response_model_by_alias=True)
def list_streamers(repo: Repo = Depends(get_repo)) -> list[Streamer]:
    return repo.list_streamers()


@router.get(
    "/streamers/{streamer_id}/sessions",
    response_model=list[Session],
    response_model_by_alias=True,
)
def list_sessions(streamer_id: str, repo: Repo = Depends(get_repo)) -> list[Session]:
    if not any(s.id == streamer_id for s in repo.list_streamers()):
        raise HTTPException(status_code=404, detail="streamer 不存在")
    return repo.list_sessions(streamer_id)


class StreamerMeta(BaseModel):
    name: str | None = None
    contract: str = "非簽約"
    rookie: bool = False
    skills: list[str] = []


@router.put("/streamers/{streamer_id}", response_model=Streamer, response_model_by_alias=True)
def put_streamer(
    streamer_id: str, body: StreamerMeta, repo: Repo = Depends(get_repo)
) -> Streamer:
    """後台維護主播 metadata（internal，暫不 gate 認證，比照其餘端點）。"""
    repo.upsert_streamer_meta(
        streamer_id, body.contract, body.rookie, body.skills, name=body.name
    )
    return next(s for s in repo.list_streamers() if s.id == streamer_id)


@router.post("/streamers/{streamer_id}/avatar")
def upload_avatar(
    streamer_id: str,
    image: UploadFile = File(...),
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> dict[str, str]:
    """後台上傳主播頭貼（internal，比照其餘端點不 gate 認證）。原樣存 blob，
    靠 <img> sniff 顯示（與 poster 同套路）。"""
    if not any(s.id == streamer_id for s in repo.list_streamers()):
        raise HTTPException(status_code=404, detail="streamer 不存在")
    with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp:
        shutil.copyfileobj(image.file, tmp)
        tmp.flush()
        storage.put(f"avatars/{streamer_id}.jpg", Path(tmp.name), content_type="image/jpeg")
    return {"status": "uploaded"}


@router.get("/streamers/{streamer_id}/avatar")
def get_avatar(streamer_id: str, storage: Storage = Depends(get_storage)) -> Response:
    key = f"avatars/{streamer_id}.jpg"
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="尚無頭貼")
    if storage.presigned_url(key) is not None:
        # S3：307 到同網域 CDN 路徑（CloudFront /avatars/* → cache_optimized）。
        # 走 presigned 每張圖要付 LB+presign+S3 TLS ~2s 且零快取；頭像幾乎不變，最適合長快取。
        return RedirectResponse(f"/{key}")
    return FileResponse(storage.local_path(key), media_type="image/jpeg")
