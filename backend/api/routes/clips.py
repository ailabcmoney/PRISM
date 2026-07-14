"""前端編輯後存回 Clip。用 domain 的 Clip 驗證 —— 擋掉破壞不變量的編輯。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_repo
from backend.domain.clip import Clip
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
