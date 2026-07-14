"""Deterministic Foundation handlers and their transaction-safe context."""

from dataclasses import replace
import json
from typing import Awaitable, Callable

from backend.application.artifact_service import ArtifactService
from backend.application.ports import Clock, IdFactory, UnitOfWorkFactory
from backend.domain.jobs import (
    Job,
    JobAttempt,
    JobEvent,
    JobProgress,
    JobState,
    JobType,
    TaskMessage,
)


class WorkerContext:
    """Operations handlers may perform without depending on SQLAlchemy."""

    def __init__(
        self,
        uows: UnitOfWorkFactory,
        artifacts: ArtifactService,
        ids: IdFactory,
        clock: Clock,
    ) -> None:
        self._uows = uows
        self.artifacts = artifacts
        self._ids = ids
        self._clock = clock

    async def source_media_id_for_batch(self, batch_id: str) -> str:
        async with self._uows() as uow:
            batch = await uow.get_batch(batch_id)
            if batch is None:
                raise LookupError("generation batch not found")
            return batch.source_media_id

    async def target_duration_ms_for(self, job: Job) -> int:
        if job.profile_id is None:
            raise ValueError("variant job requires a profile_id")
        async with self._uows() as uow:
            batch = await uow.get_batch(job.batch_id)
            if batch is None:
                raise LookupError("generation batch not found")
            return batch.target_duration_ms_for(job.profile_id)

    async def dependency_artifact_ids(self, job: Job) -> tuple[str, ...]:
        result: list[str] = []
        async with self._uows() as uow:
            for dependency_id in job.depends_on:
                dependency = await uow.get_job(dependency_id)
                if dependency is None:
                    raise LookupError("dependency job not found")
                result.extend(dependency.output_artifact_ids)
        return tuple(dict.fromkeys(result))

    async def complete_job(
        self,
        job: Job,
        attempt: JobAttempt,
        artifact_ids: tuple[str, ...],
        event_type: str,
    ) -> bool:
        now = self._clock.now()
        async with self._uows() as uow:
            current = await uow.get_job(job.job_id)
            if (
                current is None
                or current.state is not JobState.RUNNING
                or current.attempt_number != attempt.attempt_number
            ):
                return False
            succeeded = replace(
                current.transition_to(JobState.SUCCEEDED, now),
                output_artifact_ids=artifact_ids,
                progress=JobProgress(1, 1),
                terminal_error=None,
            )
            await uow.save_job(succeeded)
            await uow.finish_job_attempt(
                replace(
                    attempt,
                    finished_at=now,
                    outcome="succeeded",
                    error=None,
                )
            )
            await uow.append_event(
                JobEvent(
                    event_id=None,
                    event_type=event_type,
                    batch_id=job.batch_id,
                    job_id=job.job_id,
                    occurred_at=now,
                    payload={
                        "state": JobState.SUCCEEDED.value,
                        "attemptNumber": attempt.attempt_number,
                        "outputArtifactIds": artifact_ids,
                    },
                )
            )
            await uow.commit()
            return True

    async def enqueue_variant_jobs(self, batch_id: str) -> None:
        now = self._clock.now()
        async with self._uows() as uow:
            batch = await uow.get_batch(batch_id)
            if batch is None:
                raise LookupError("generation batch not found")
            jobs = await uow.list_jobs_for_batch(batch_id)
            by_profile = {
                job.profile_id: job
                for job in jobs
                if job.job_type is JobType.VARIANT
            }
            for profile_id in batch.profile_ids:
                job = by_profile[profile_id]
                if job.state is not JobState.QUEUED:
                    continue
                dependencies = [await uow.get_job(item) for item in job.depends_on]
                if not all(
                    dependency is not None
                    and dependency.state
                    in (JobState.SUCCEEDED, JobState.SUCCEEDED_WITH_WARNINGS)
                    for dependency in dependencies
                ):
                    continue
                message_id = (
                    f"execute:{job.job_id}:attempt:{job.attempt_number + 1}"
                )
                if await uow.task_exists(message_id):
                    continue
                await uow.enqueue_task(
                    TaskMessage(
                        message_id=message_id,
                        message_type="job.execute",
                        batch_id=batch_id,
                        job_id=job.job_id,
                        payload={"attemptNumber": job.attempt_number + 1},
                        available_at=now,
                    )
                )
            await uow.commit()


Handler = Callable[[WorkerContext, Job, JobAttempt], Awaitable[None]]


async def handle_fake_analysis(
    context: WorkerContext, job: Job, attempt: JobAttempt
) -> None:
    source_media_id = await context.source_media_id_for_batch(job.batch_id)
    content = json.dumps(
        {
            "schemaVersion": "prism.source-analysis/fixture-1",
            "sourceMediaId": source_media_id,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    artifact = await context.artifacts.create(
        content=content,
        media_type="application/json",
        artifact_type="source-analysis",
        schema_version="prism.source-analysis/fixture-1",
        producer_job_id=job.job_id,
        producer_attempt_id=attempt.attempt_id,
        provenance={"provider": "fixture", "modelVersion": "fixture-1"},
    )
    completed = await context.complete_job(
        job,
        attempt,
        (artifact.artifact_id,),
        "analysis.completed",
    )
    if completed:
        await context.enqueue_variant_jobs(job.batch_id)


async def handle_fake_variant(
    context: WorkerContext, job: Job, attempt: JobAttempt
) -> None:
    input_artifact_ids = await context.dependency_artifact_ids(job)
    target_duration_ms = await context.target_duration_ms_for(job)
    content = json.dumps(
        {
            "schemaVersion": "prism.project-variant/fixture-1",
            "profileId": job.profile_id,
            "sourceAnalysisJobId": job.parent_job_id,
            "targetDurationMs": target_duration_ms,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    artifact = await context.artifacts.create(
        content=content,
        media_type="application/json",
        artifact_type="project-variant",
        schema_version="prism.project-variant/fixture-1",
        producer_job_id=job.job_id,
        producer_attempt_id=attempt.attempt_id,
        input_artifact_ids=input_artifact_ids,
        provenance={"rulesVersion": "fixture-1"},
    )
    await context.complete_job(
        job,
        attempt,
        (artifact.artifact_id,),
        "variant.completed",
    )


def build_fake_handler_registry() -> dict[JobType, Handler]:
    return {
        JobType.ANALYSIS: handle_fake_analysis,
        JobType.VARIANT: handle_fake_variant,
    }
