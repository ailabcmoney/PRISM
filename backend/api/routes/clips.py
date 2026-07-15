"""前端編輯後存回 Clip、觸發 render、取回成品。用 domain 的 Clip 驗證編輯 —— 擋掉破壞不變量的編輯。"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response

from backend.api.deps import get_repo, get_storage
from backend.domain.clip import Clip
from backend.render.cliphash import clip_hash, render_key
from backend.store.blobs import Storage
from backend.store.repo import Repo

router = APIRouter(prefix="/api/clips", tags=["clips"])


@router.put("/{clip_id}")
def save_clip(clip_id: str, clip: Clip, repo: Repo = Depends(get_repo)) -> dict[str, str]:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    if clip.id != clip_id:
        raise HTTPException(status_code=400, detail="body 的 clip.id 與路徑不符")
    repo.update_clip(clip_id, clip.model_dump_json(by_alias=True))
    return {"status": "saved"}


@router.post("/{clip_id}/render", status_code=202)
def start_render(clip_id: str, repo: Repo = Depends(get_repo)) -> dict[str, str]:
    session_id = repo.clip_session(clip_id)
    if session_id is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    job_id = uuid.uuid4().hex
    repo.create_render_job(job_id, session_id, clip_id)
    return {"jobId": job_id}


@router.get("/{clip_id}/video")
def get_video(
    clip_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    data = repo.get_clip(clip_id)
    if data is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    digest = clip_hash(data)
    hkey = render_key(clip_id, digest)
    if storage.exists(hkey):
        if storage.presigned_url(hkey) is not None:
            # S3：307 到同網域 CDN 路徑（CloudFront /renders/* → cache_optimized）。
            # URL 含內容雜湊 → 沒改動快取命中、有改動天然換 URL，免 invalidation。
            return RedirectResponse(f"/renders/{clip_id}/{digest}.mp4")
        return FileResponse(storage.local_path(hkey), media_type="video/mp4")
    key = f"renders/{clip_id}.mp4"  # 相容：hash 版尚未生成的舊資料
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="clip 尚未 render，先 POST /render")
    url = storage.presigned_url(key)
    if url is not None:
        return RedirectResponse(url)
    return FileResponse(storage.local_path(key), media_type="video/mp4")


@router.get("/{clip_id}/poster")
def get_poster(
    clip_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    key = f"posters/{clip_id}.jpg"
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="尚無縮圖")
    url = storage.presigned_url(key)
    if url is not None:
        return RedirectResponse(url)
    return FileResponse(storage.local_path(key), media_type="image/jpeg")
