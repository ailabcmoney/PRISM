"""Batch event replay and retention-gap policy independent of ASGI."""

from dataclasses import dataclass

from backend.application.ports import EventReader, UnitOfWorkFactory
from backend.domain.jobs import JobEvent


@dataclass(frozen=True, slots=True)
class EventReplayPage:
    events: tuple[JobEvent, ...]
    current_cursor: int
    resync_required: bool


class StreamBatchEvents:
    def __init__(self, reader: EventReader) -> None:
        self._reader = reader

    async def read_page(
        self, batch_id: str, *, after: int, limit: int
    ) -> EventReplayPage:
        if after < 0:
            raise ValueError("event cursor cannot be negative")
        if limit <= 0:
            raise ValueError("event page limit must be positive")
        earliest = await self._reader.earliest_event_id(batch_id)
        latest = await self._reader.latest_event_id(batch_id)
        has_retention_gap = (
            earliest is not None and after != 0 and after < earliest - 1
        )
        is_ahead = after > latest
        if has_retention_gap or is_ahead:
            return EventReplayPage((), latest, True)
        events = tuple(await self._reader.list_after(batch_id, after, limit))
        cursor = int(events[-1].event_id or 0) if events else after
        return EventReplayPage(events, cursor, False)

    async def is_terminal(self, batch_id: str) -> bool:
        return await self._reader.is_batch_terminal(batch_id)


class UnitOfWorkEventReader:
    """Short-lived UoW adapter for event replay and terminal-state checks."""

    def __init__(self, uows: UnitOfWorkFactory) -> None:
        self._uows = uows

    async def list_after(
        self, batch_id: str, after: int, limit: int
    ) -> tuple[JobEvent, ...]:
        async with self._uows() as uow:
            return tuple(await uow.list_events_after(batch_id, after, limit))

    async def latest_event_id(self, batch_id: str) -> int:
        async with self._uows() as uow:
            return await uow.latest_event_id(batch_id)

    async def earliest_event_id(self, batch_id: str) -> int | None:
        async with self._uows() as uow:
            return await uow.earliest_event_id(batch_id)

    async def is_batch_terminal(self, batch_id: str) -> bool:
        async with self._uows() as uow:
            return await uow.is_batch_terminal(batch_id)
