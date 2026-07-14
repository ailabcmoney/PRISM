"""Application service joining immutable object writes with artifact metadata."""

from typing import Any, Mapping

from backend.application.ports import Clock, IdFactory, ObjectStore, UnitOfWorkFactory
from backend.domain.artifacts import Artifact


class ArtifactService:
    """Write content-addressed bytes and register their durable lineage."""

    def __init__(
        self,
        store: ObjectStore,
        uows: UnitOfWorkFactory,
        ids: IdFactory,
        clock: Clock,
    ) -> None:
        self._store = store
        self._uows = uows
        self._ids = ids
        self._clock = clock

    async def create(
        self,
        *,
        content: bytes,
        media_type: str,
        artifact_type: str,
        schema_version: str,
        producer_job_id: str,
        producer_attempt_id: str | None,
        input_artifact_ids: tuple[str, ...] = (),
        provenance: Mapping[str, Any] | None = None,
        retention_class: str = "standard",
    ) -> Artifact:
        locator, digest, size = await self._store.put_bytes(content, media_type)
        artifact = Artifact(
            artifact_id=self._ids.new("artifact"),
            artifact_type=artifact_type,
            schema_version=schema_version,
            locator=locator,
            content_sha256=digest,
            size_bytes=size,
            media_type=media_type,
            producer_job_id=producer_job_id,
            producer_attempt_id=producer_attempt_id,
            input_artifact_ids=input_artifact_ids,
            provenance=dict(provenance or {}),
            retention_class=retention_class,
            created_at=self._clock.now(),
        )
        async with self._uows() as uow:
            await uow.add_artifact(artifact)
            await uow.commit()
        return artifact
