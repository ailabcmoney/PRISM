"""PostgreSQL SKIP LOCKED dispatcher with fenced execution leases."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Mapping

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.adapters.postgres.models import OutboxMessageRecord
from backend.application.ports import IdFactory


@dataclass(frozen=True, slots=True)
class ClaimedTask:
    message_id: str
    message_type: str
    batch_id: str
    job_id: str
    payload: Mapping[str, Any]
    available_at: datetime
    lease_owner: str
    lease_token: str
    lease_until: datetime
    delivery_attempts: int


class PostgresTaskDispatcher:
    """Claim, acknowledge, or release one durable outbox message at a time."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        ids: IdFactory,
    ) -> None:
        self._sessions = sessions
        self._ids = ids

    async def claim_next(
        self, worker_id: str, now: datetime, *, lease_ms: int
    ) -> ClaimedTask | None:
        async with self._sessions() as session, session.begin():
            record = await session.scalar(
                select(OutboxMessageRecord)
                .where(
                    OutboxMessageRecord.delivered_at.is_(None),
                    OutboxMessageRecord.available_at <= now,
                    or_(
                        OutboxMessageRecord.lease_until.is_(None),
                        OutboxMessageRecord.lease_until < now,
                    ),
                )
                .order_by(
                    OutboxMessageRecord.available_at,
                    OutboxMessageRecord.message_id,
                )
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if record is None:
                return None
            lease_token = self._ids.new("lease")
            lease_until = now + timedelta(milliseconds=lease_ms)
            record.lease_owner = worker_id
            record.lease_token = lease_token
            record.lease_until = lease_until
            record.delivery_attempts += 1
            return ClaimedTask(
                message_id=record.message_id,
                message_type=record.message_type,
                batch_id=record.batch_id,
                job_id=record.job_id,
                payload=dict(record.payload),
                available_at=record.available_at,
                lease_owner=worker_id,
                lease_token=lease_token,
                lease_until=lease_until,
                delivery_attempts=record.delivery_attempts,
            )

    async def ack(
        self, message_id: str, lease_token: str, at: datetime
    ) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(OutboxMessageRecord)
                .where(
                    OutboxMessageRecord.message_id == message_id,
                    OutboxMessageRecord.lease_token == lease_token,
                    OutboxMessageRecord.delivered_at.is_(None),
                )
                .values(
                    delivered_at=at,
                    lease_owner=None,
                    lease_token=None,
                    lease_until=None,
                )
                .returning(OutboxMessageRecord.message_id)
            )
            return result.scalar_one_or_none() is not None

    async def release(
        self,
        message_id: str,
        lease_token: str,
        available_at: datetime,
    ) -> bool:
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(OutboxMessageRecord)
                .where(
                    OutboxMessageRecord.message_id == message_id,
                    OutboxMessageRecord.lease_token == lease_token,
                    OutboxMessageRecord.delivered_at.is_(None),
                )
                .values(
                    available_at=available_at,
                    lease_owner=None,
                    lease_token=None,
                    lease_until=None,
                )
                .returning(OutboxMessageRecord.message_id)
            )
            return result.scalar_one_or_none() is not None

    async def extend(
        self,
        message_id: str,
        lease_token: str,
        now: datetime,
        *,
        lease_ms: int,
    ) -> datetime | None:
        lease_until = now + timedelta(milliseconds=lease_ms)
        async with self._sessions() as session, session.begin():
            result = await session.execute(
                update(OutboxMessageRecord)
                .where(
                    OutboxMessageRecord.message_id == message_id,
                    OutboxMessageRecord.lease_token == lease_token,
                    OutboxMessageRecord.delivered_at.is_(None),
                )
                .values(lease_until=lease_until)
                .returning(OutboxMessageRecord.message_id)
            )
            return lease_until if result.scalar_one_or_none() is not None else None
