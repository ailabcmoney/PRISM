from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_repo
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
