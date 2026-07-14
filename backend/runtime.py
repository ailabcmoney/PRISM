"""Composition root for API, worker, and contract-only runtimes."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import tempfile
from uuid import uuid4

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine

from backend.adapters.filesystem_object_store import FileSystemObjectStore
from backend.adapters.memory import MemoryTaskDispatcher, MemoryUnitOfWorkFactory
from backend.adapters.postgres.database import create_engine_and_sessions
from backend.adapters.postgres.task_dispatcher import PostgresTaskDispatcher
from backend.adapters.postgres.unit_of_work import PostgresUnitOfWorkFactory
from backend.api.app import create_app
from backend.api.dependencies import ApiContainer
from backend.application.artifact_service import ArtifactService
from backend.application.create_batch import CreateGenerationBatch
from backend.application.job_control import CancelGenerationBatch, CancelJob, RetryJob
from backend.application.ports import Clock, IdFactory, UnitOfWorkFactory
from backend.application.queries import FoundationQueries
from backend.application.register_source import RegisterSourceMedia
from backend.application.stream_events import StreamBatchEvents, UnitOfWorkEventReader
from backend.config import Settings
from backend.workers.handlers import WorkerContext, build_fake_handler_registry
from backend.workers.runner import TaskDispatcher, WorkerRunner


class UtcClock:
    def now(self) -> datetime:
        return datetime.now(timezone.utc)


class UuidIdFactory:
    def new(self, prefix: str) -> str:
        return f"{prefix}_{uuid4().hex}"


@dataclass(frozen=True, slots=True)
class Runtime:
    """Process-owned resources shared by one API or worker process."""

    settings: Settings
    engine: AsyncEngine | None
    app: FastAPI
    worker: WorkerRunner
    queries: FoundationQueries
    _owned_temporary_directory: tempfile.TemporaryDirectory[str] | None = None

    async def close(self) -> None:
        if self.engine is not None:
            await self.engine.dispose()
        if self._owned_temporary_directory is not None:
            self._owned_temporary_directory.cleanup()

    def close_sync(self) -> None:
        """Close a runtime from synchronous tooling such as OpenAPI tests."""

        if self.engine is None:
            if self._owned_temporary_directory is not None:
                self._owned_temporary_directory.cleanup()
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(self.close())
            return
        raise RuntimeError("use 'await runtime.close()' inside an event loop")


def _compose_runtime(
    *,
    settings: Settings,
    engine: AsyncEngine | None,
    uows: UnitOfWorkFactory,
    dispatcher: TaskDispatcher,
    ids: IdFactory,
    clock: Clock,
    object_store_root: Path,
    owned_temporary_directory: tempfile.TemporaryDirectory[str] | None = None,
) -> Runtime:
    store = FileSystemObjectStore(object_store_root)
    register_source = RegisterSourceMedia(uows, ids, clock)
    create_batch = CreateGenerationBatch(uows, ids, clock)
    retry_job = RetryJob(uows, ids, clock)
    cancel_job = CancelJob(uows, clock)
    cancel_batch = CancelGenerationBatch(uows, clock)
    queries = FoundationQueries(uows)
    event_reader = UnitOfWorkEventReader(uows)
    artifact_service = ArtifactService(store, uows, ids, clock)
    worker_context = WorkerContext(uows, artifact_service, ids, clock)
    worker = WorkerRunner(
        dispatcher=dispatcher,
        uows=uows,
        context=worker_context,
        handlers=build_fake_handler_registry(),
        ids=ids,
        clock=clock,
        worker_id=ids.new("worker"),
        lease_ms=settings.worker_lease_ms,
    )
    container = ApiContainer(
        settings=settings,
        register_source=register_source,
        create_batch=create_batch,
        retry_job=retry_job,
        cancel_job=cancel_job,
        cancel_batch=cancel_batch,
        queries=queries,
        event_stream=StreamBatchEvents(event_reader),
    )
    return Runtime(
        settings=settings,
        engine=engine,
        app=create_app(container),
        worker=worker,
        queries=queries,
        _owned_temporary_directory=owned_temporary_directory,
    )


def build_runtime(settings: Settings | None = None) -> Runtime:
    """Build a PostgreSQL-backed runtime without connecting or migrating."""

    resolved = settings or Settings()
    engine, sessions = create_engine_and_sessions(resolved.database_url)
    uows = PostgresUnitOfWorkFactory(sessions)
    ids = UuidIdFactory()
    clock = UtcClock()
    dispatcher = PostgresTaskDispatcher(sessions, ids)
    return _compose_runtime(
        settings=resolved,
        engine=engine,
        uows=uows,
        dispatcher=dispatcher,
        ids=ids,
        clock=clock,
        object_store_root=resolved.object_store_root,
    )


def build_test_runtime() -> Runtime:
    """Build a PostgreSQL-free runtime for schema export and contract tests."""

    temporary_directory = tempfile.TemporaryDirectory(prefix="prism-contract-")
    root = Path(temporary_directory.name)
    settings = Settings(_env_file=None, object_store_root=root)
    uows = MemoryUnitOfWorkFactory()
    ids = UuidIdFactory()
    clock = UtcClock()
    dispatcher = MemoryTaskDispatcher(uows, ids)
    return _compose_runtime(
        settings=settings,
        engine=None,
        uows=uows,
        dispatcher=dispatcher,
        ids=ids,
        clock=clock,
        object_store_root=root,
        owned_temporary_directory=temporary_directory,
    )
