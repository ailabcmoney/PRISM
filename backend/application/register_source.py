"""Idempotent source-media registration use case."""

from dataclasses import asdict, dataclass

from backend.application.idempotency import (
    canonical_request_hash,
    require_idempotency_key,
)
from backend.application.ports import Clock, IdFactory, UnitOfWorkFactory
from backend.domain.batches import SourceMedia


@dataclass(frozen=True, slots=True)
class RegisterSourceCommand:
    original_locator: str
    content_sha256: str | None = None
    size_bytes: int | None = None


class RegisterSourceMedia:
    """Register one immutable logical source without duplicate retries."""

    def __init__(
        self, uows: UnitOfWorkFactory, ids: IdFactory, clock: Clock
    ) -> None:
        self._uows = uows
        self._ids = ids
        self._clock = clock

    async def execute(
        self, command: RegisterSourceCommand, *, idempotency_key: str
    ) -> SourceMedia:
        key = require_idempotency_key(idempotency_key)
        request_hash = canonical_request_hash(asdict(command))
        async with self._uows() as uow:
            previous = await uow.get_idempotent_result(
                "register-source", key, request_hash
            )
            if previous is not None:
                existing = await uow.get_source(str(previous["sourceMediaId"]))
                if existing is None:
                    raise RuntimeError(
                        "idempotency record references a missing source"
                    )
                return existing

            source = SourceMedia(
                source_media_id=self._ids.new("source"),
                original_locator=command.original_locator,
                content_sha256=command.content_sha256,
                size_bytes=command.size_bytes,
                created_at=self._clock.now(),
            )
            await uow.add_source(source)
            await uow.save_idempotent_result(
                "register-source",
                key,
                request_hash,
                {"sourceMediaId": source.source_media_id},
            )
            await uow.commit()
            return source
