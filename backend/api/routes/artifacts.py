"""Artifact metadata query routes; payload bytes are never embedded."""

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.api.dependencies import ApiContainer, get_container
from backend.api.presenters import present_artifact
from backend.api.schemas import ArtifactMetadataResponse


router = APIRouter(tags=["artifacts"])
Container = Annotated[ApiContainer, Depends(get_container)]


@router.get("/artifacts/{artifactId}", response_model=ArtifactMetadataResponse)
async def get_artifact(
    artifactId: str, container: Container
) -> ArtifactMetadataResponse:
    return present_artifact(await container.queries.get_artifact(artifactId))
