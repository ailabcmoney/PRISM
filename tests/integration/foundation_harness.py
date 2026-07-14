"""Real PostgreSQL/local-object-store harness for Foundation pipeline tests."""

from dataclasses import dataclass
import os
from pathlib import Path
import tempfile

from sqlalchemy import text

from backend.adapters.filesystem_object_store import FileSystemObjectStore
from backend.adapters.postgres.database import create_engine_and_sessions
from backend.adapters.postgres.task_dispatcher import PostgresTaskDispatcher
from backend.adapters.postgres.unit_of_work import PostgresUnitOfWorkFactory
from backend.application.artifact_service import ArtifactService
from backend.application.create_batch import CreateBatchCommand, CreateGenerationBatch
from backend.application.register_source import RegisterSourceCommand, RegisterSourceMedia
from backend.workers.handlers import WorkerContext, build_fake_handler_registry
from backend.workers.runner import WorkerRunner
from tests.foundation_fakes import AdjustableClock, FakeIdFactory


DATABASE_URL = os.environ.get(
    "PRISM_TEST_DATABASE_URL",
    "postgresql+psycopg://prism:prism@localhost:5432/prism",
)


@dataclass
class PostgresFoundationHarness:
    engine: object
    uows: PostgresUnitOfWorkFactory
    ids: FakeIdFactory
    clock: AdjustableClock
    register_source: RegisterSourceMedia
    create_batch: CreateGenerationBatch
    dispatcher: PostgresTaskDispatcher
    context: WorkerContext
    runner: WorkerRunner
    temporary_directory: tempfile.TemporaryDirectory

    @classmethod
    async def create(cls, *, clean_database: bool = True) -> "PostgresFoundationHarness":
        engine, sessions = create_engine_and_sessions(DATABASE_URL)
        if clean_database:
            async with engine.begin() as connection:
                await connection.execute(
                    text(
                        "TRUNCATE TABLE idempotency_keys, outbox_messages, artifacts, "
                        "job_events, job_attempts, analysis_runs, jobs, "
                        "generation_batches, source_media RESTART IDENTITY CASCADE"
                    )
                )
        uows = PostgresUnitOfWorkFactory(sessions)
        ids = FakeIdFactory()
        clock = AdjustableClock()
        temporary_directory = tempfile.TemporaryDirectory()
        artifacts = ArtifactService(
            FileSystemObjectStore(Path(temporary_directory.name)),
            uows,
            ids,
            clock,
        )
        dispatcher = PostgresTaskDispatcher(sessions, ids)
        context = WorkerContext(uows, artifacts, ids, clock)
        runner = WorkerRunner(
            dispatcher=dispatcher,
            uows=uows,
            context=context,
            handlers=build_fake_handler_registry(),
            ids=ids,
            clock=clock,
            worker_id="worker-test",
            lease_ms=30_000,
        )
        return cls(
            engine=engine,
            uows=uows,
            ids=ids,
            clock=clock,
            register_source=RegisterSourceMedia(uows, ids, clock),
            create_batch=CreateGenerationBatch(uows, ids, clock),
            dispatcher=dispatcher,
            context=context,
            runner=runner,
            temporary_directory=temporary_directory,
        )

    async def create_default_batch(self):
        source = await self.register_source.execute(
            RegisterSourceCommand(
                "file:///fixtures/source.mp4", content_sha256="a" * 64
            ),
            idempotency_key="worker-source",
        )
        return await self.create_batch.execute(
            CreateBatchCommand(source.source_media_id),
            idempotency_key="worker-batch",
        )

    async def close(self) -> None:
        await self.engine.dispose()
        self.temporary_directory.cleanup()
