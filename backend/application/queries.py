"""Read-model aggregation for Foundation REST and SSE consumers."""

from dataclasses import dataclass

from backend.application.ports import UnitOfWorkFactory
from backend.domain.artifacts import Artifact
from backend.domain.batches import GenerationBatch, SourceMedia
from backend.domain.jobs import Job, JobState, JobType
from backend.domain.profiles import PROFILE_BY_ID


@dataclass(frozen=True, slots=True)
class BatchSnapshot:
    batch: GenerationBatch
    state: str
    jobs: tuple[Job, ...]
    output_artifact_ids: tuple[str, ...]
    event_cursor: int


def derive_batch_state(jobs: tuple[Job, ...]) -> str:
    """Derive display state from child terminal states, never from percentages."""

    states = {job.state for job in jobs}
    if not jobs or states & {
        JobState.QUEUED,
        JobState.RUNNING,
        JobState.CANCEL_REQUESTED,
    }:
        return "running"
    if states == {JobState.CANCELED}:
        return "canceled"
    if states & {JobState.FAILED, JobState.BLOCKED}:
        return "failed"
    if states & {JobState.CANCELED, JobState.SUCCEEDED_WITH_WARNINGS}:
        return "completed_with_warnings"
    return "completed"


class FoundationQueries:
    """Open one short UoW for each resource/snapshot query."""

    def __init__(self, uows: UnitOfWorkFactory) -> None:
        self._uows = uows

    async def get_source(self, source_media_id: str) -> SourceMedia:
        async with self._uows() as uow:
            source = await uow.get_source(source_media_id)
        if source is None:
            raise LookupError("source media not found")
        return source

    async def get_job(self, job_id: str) -> Job:
        async with self._uows() as uow:
            job = await uow.get_job(job_id)
        if job is None:
            raise LookupError("job not found")
        return job

    async def get_artifact(self, artifact_id: str) -> Artifact:
        async with self._uows() as uow:
            artifact = await uow.get_artifact(artifact_id)
        if artifact is None:
            raise LookupError("artifact not found")
        return artifact

    async def get_batch_snapshot(self, batch_id: str) -> BatchSnapshot:
        async with self._uows() as uow:
            batch = await uow.get_batch(batch_id)
            if batch is None:
                raise LookupError("generation batch not found")
            jobs = tuple(await uow.list_jobs_for_batch(batch_id))
            event_cursor = await uow.latest_event_id(batch_id)

        profile_order = {
            profile_id: index
            for index, profile_id in enumerate(PROFILE_BY_ID)
        }
        ordered_jobs = tuple(
            sorted(
                jobs,
                key=lambda job: (
                    0 if job.job_type is JobType.ANALYSIS else 1,
                    profile_order.get(job.profile_id or "", len(profile_order)),
                    job.job_id,
                ),
            )
        )
        output_artifact_ids = tuple(
            dict.fromkeys(
                artifact_id
                for job in ordered_jobs
                for artifact_id in job.output_artifact_ids
            )
        )
        return BatchSnapshot(
            batch=batch,
            state=derive_batch_state(ordered_jobs),
            jobs=ordered_jobs,
            output_artifact_ids=output_artifact_ids,
            event_cursor=event_cursor,
        )
