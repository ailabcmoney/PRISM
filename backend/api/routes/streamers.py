from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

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
