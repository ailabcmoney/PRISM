from fastapi import APIRouter, Depends, HTTPException

from backend.api.deps import get_repo
from backend.store.models import Job
from backend.store.repo import Repo

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=Job, response_model_by_alias=True)
def get_job(job_id: str, repo: Repo = Depends(get_repo)) -> Job:
    job = repo.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="job 不存在")
    return job
