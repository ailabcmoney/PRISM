"""Generation-Batch command and snapshot routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from backend.api.dependencies import ApiContainer, get_container
from backend.api.presenters import present_batch_created, present_batch_snapshot
from backend.api.schemas import (
    BatchCreatedResponse,
    BatchSnapshotResponse,
    CreateBatchRequest,
)
from backend.application.create_batch import CreateBatchCommand


router = APIRouter(tags=["generation-batches"])
Container = Annotated[ApiContainer, Depends(get_container)]
IdempotencyKey = Annotated[
    str,
    Header(alias="Idempotency-Key", min_length=1, max_length=200),
]


@router.post(
    "/generation-batches",
    response_model=BatchCreatedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_generation_batch(
    request: CreateBatchRequest,
    container: Container,
    idempotency_key: IdempotencyKey,
) -> BatchCreatedResponse:
    batch = await container.create_batch.execute(
        CreateBatchCommand(
            source_media_id=request.source_media_id,
            profile_ids=request.profile_ids,
            default_target_duration_ms=request.default_target_duration_ms,
            per_profile_target_duration_ms=tuple(
                request.per_profile_target_duration_ms.items()
            ),
            analysis_config=request.analysis_config,
            editorial_config=request.editorial_config,
        ),
        idempotency_key=idempotency_key,
    )
    return present_batch_created(batch)


@router.get(
    "/generation-batches/{batchId}",
    response_model=BatchSnapshotResponse,
)
async def get_generation_batch(
    batchId: str, container: Container
) -> BatchSnapshotResponse:
    return present_batch_snapshot(
        await container.queries.get_batch_snapshot(batchId)
    )


@router.post(
    "/generation-batches/{batchId}/cancel",
    response_model=BatchSnapshotResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def cancel_generation_batch(
    batchId: str,
    container: Container,
    idempotency_key: IdempotencyKey,
) -> BatchSnapshotResponse:
    await container.cancel_batch.execute(
        batchId, idempotency_key=idempotency_key
    )
    return present_batch_snapshot(
        await container.queries.get_batch_snapshot(batchId)
    )
