"""Atomic creation of one shared analysis and N editorial Variant Jobs."""

from dataclasses import dataclass, field
from typing import Any, Mapping

from backend.application.idempotency import (
    canonical_request_hash,
    require_idempotency_key,
)
from backend.application.ports import Clock, IdFactory, UnitOfWorkFactory
from backend.domain.batches import AnalysisRun, GenerationBatch
from backend.domain.jobs import Job, JobEvent, JobState, JobType, TaskMessage
from backend.domain.profiles import resolve_profile_ids


@dataclass(frozen=True, slots=True)
class CreateBatchCommand:
    source_media_id: str
    profile_ids: tuple[str, ...] = ()
    default_target_duration_ms: int = GenerationBatch.DEFAULT_TARGET_DURATION_MS
    per_profile_target_duration_ms: tuple[tuple[str, int], ...] = ()
    analysis_config: Mapping[str, Any] = field(default_factory=dict)
    editorial_config: Mapping[str, Any] = field(default_factory=dict)


class CreateGenerationBatch:
    """Persist the complete initial Batch graph and first task atomically."""

    def __init__(
        self, uows: UnitOfWorkFactory, ids: IdFactory, clock: Clock
    ) -> None:
        self._uows = uows
        self._ids = ids
        self._clock = clock

    async def execute(
        self, command: CreateBatchCommand, *, idempotency_key: str
    ) -> GenerationBatch:
        key = require_idempotency_key(idempotency_key)
        profile_ids = resolve_profile_ids(command.profile_ids)
        normalized = {
            "sourceMediaId": command.source_media_id,
            "profileIds": profile_ids,
            "defaultTargetDurationMs": command.default_target_duration_ms,
            "perProfileTargetDurationMs": command.per_profile_target_duration_ms,
            "analysisConfig": command.analysis_config,
            "editorialConfig": command.editorial_config,
        }
        request_hash = canonical_request_hash(normalized)
        now = self._clock.now()

        async with self._uows() as uow:
            previous = await uow.get_idempotent_result(
                "create-batch", key, request_hash
            )
            if previous is not None:
                existing = await uow.get_batch(str(previous["batchId"]))
                if existing is None:
                    raise RuntimeError(
                        "idempotency record references a missing batch"
                    )
                return existing

            source = await uow.get_source(command.source_media_id)
            if source is None:
                raise LookupError("source media does not exist")

            batch_id = self._ids.new("batch")
            analysis_job_id = self._ids.new("job")
            analysis_run_id = self._ids.new("analysis")
            variant_job_ids = tuple(
                self._ids.new("job") for _ in profile_ids
            )
            batch = GenerationBatch(
                batch_id=batch_id,
                source_media_id=command.source_media_id,
                analysis_run_id=analysis_run_id,
                profile_ids=profile_ids,
                default_target_duration_ms=command.default_target_duration_ms,
                per_profile_target_duration_ms=(
                    command.per_profile_target_duration_ms
                ),
                analysis_config=dict(command.analysis_config),
                editorial_config=dict(command.editorial_config),
                created_at=now,
                variant_job_ids=variant_job_ids,
            )
            analysis_inputs = (
                (source.chat_log_artifact_id,)
                if source.chat_log_artifact_id is not None
                else ()
            )
            analysis_job = Job(
                job_id=analysis_job_id,
                batch_id=batch_id,
                job_type=JobType.ANALYSIS,
                state=JobState.QUEUED,
                stage="analysis.shared",
                created_at=now,
                updated_at=now,
                input_artifact_ids=analysis_inputs,
            )
            compatibility_key = canonical_request_hash(
                {
                    "sourceIdentity": (
                        source.content_sha256 or source.source_media_id
                    ),
                    "analysisConfig": command.analysis_config,
                }
            )

            await uow.add_batch(batch)
            await uow.add_analysis_run(
                AnalysisRun(
                    analysis_run_id=analysis_run_id,
                    batch_id=batch_id,
                    job_id=analysis_job_id,
                    compatibility_key=compatibility_key,
                    config_snapshot=dict(command.analysis_config),
                    stage_job_ids=(analysis_job_id,),
                )
            )
            await uow.add_job(analysis_job)
            for profile_id, job_id in zip(
                profile_ids, variant_job_ids, strict=True
            ):
                await uow.add_job(
                    Job(
                        job_id=job_id,
                        batch_id=batch_id,
                        job_type=JobType.VARIANT,
                        state=JobState.QUEUED,
                        stage="director.variant",
                        created_at=now,
                        updated_at=now,
                        parent_job_id=analysis_job_id,
                        profile_id=profile_id,
                        depends_on=(analysis_job_id,),
                    )
                )
            await uow.append_event(
                JobEvent(
                    event_id=None,
                    event_type="batch.started",
                    batch_id=batch_id,
                    occurred_at=now,
                    payload={
                        "state": "running",
                        "analysisJobId": analysis_job_id,
                        "variantJobCount": len(variant_job_ids),
                    },
                )
            )
            await uow.enqueue_task(
                TaskMessage(
                    message_id=self._ids.new("task"),
                    message_type="job.execute",
                    batch_id=batch_id,
                    job_id=analysis_job_id,
                    payload={"attemptNumber": 1},
                    available_at=now,
                )
            )
            await uow.save_idempotent_result(
                "create-batch",
                key,
                request_hash,
                {"batchId": batch_id},
            )
            await uow.commit()
            return batch
