"""Source-media command and query routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, status

from backend.api.dependencies import ApiContainer, get_container
from backend.api.presenters import present_source
from backend.api.schemas import RegisterSourceRequest, SourceMediaResponse
from backend.application.register_source import RegisterSourceCommand


router = APIRouter(tags=["source-media"])
Container = Annotated[ApiContainer, Depends(get_container)]
IdempotencyKey = Annotated[
    str,
    Header(alias="Idempotency-Key", min_length=1, max_length=200),
]


@router.post(
    "/source-media",
    response_model=SourceMediaResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_source_media(
    request: RegisterSourceRequest,
    container: Container,
    idempotency_key: IdempotencyKey,
) -> SourceMediaResponse:
    source = await container.register_source.execute(
        RegisterSourceCommand(
            original_locator=request.original_locator,
            content_sha256=request.content_sha256,
            size_bytes=request.size_bytes,
        ),
        idempotency_key=idempotency_key,
    )
    return present_source(source)


@router.get(
    "/source-media/{sourceMediaId}",
    response_model=SourceMediaResponse,
)
async def get_source_media(
    sourceMediaId: str, container: Container
) -> SourceMediaResponse:
    return present_source(await container.queries.get_source(sourceMediaId))
