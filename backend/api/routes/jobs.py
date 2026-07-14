"""Logical Job query routes."""

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.dependencies import ApiContainer, get_container
from backend.api.presenters import present_job
from backend.api.schemas import JobResponse


router = APIRouter(tags=["jobs"])
Container = Annotated[ApiContainer, Depends(get_container)]


@router.get("/jobs/{jobId}", response_model=JobResponse)
async def get_job(jobId: str, container: Container) -> JobResponse:
    return present_job(await container.queries.get_job(jobId))
