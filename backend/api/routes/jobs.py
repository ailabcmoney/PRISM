"""Logical Job query routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from backend.api.dependencies import ApiContainer, get_container
from backend.api.presenters import present_job
from backend.api.schemas import JobResponse


router = APIRouter(tags=["jobs"])
Container = Annotated[ApiContainer, Depends(get_container)]
IdempotencyKey = Annotated[
    str,
    Header(alias="Idempotency-Key", min_length=1, max_length=200),
]


@router.get("/jobs/{jobId}", response_model=JobResponse)
async def get_job(jobId: str, container: Container) -> JobResponse:
    return present_job(await container.queries.get_job(jobId))


@router.post(
    "/jobs/{jobId}/retry",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_job(
    jobId: str, container: Container, idempotency_key: IdempotencyKey
) -> JobResponse:
    return present_job(
        await container.retry_job.execute(
            jobId, idempotency_key=idempotency_key
        )
    )


@router.post(
    "/jobs/{jobId}/cancel",
    response_model=JobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def cancel_job(
    jobId: str, container: Container, idempotency_key: IdempotencyKey
) -> JobResponse:
    return present_job(
        await container.cancel_job.execute(
            jobId, idempotency_key=idempotency_key
        )
    )
