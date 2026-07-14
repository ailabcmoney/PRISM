"""Pure-domain contracts for durable batches, jobs, and artifacts."""

from datetime import datetime, timezone
import unittest

from backend.domain.artifacts import Artifact, ArtifactLifecycle
from backend.domain.batches import (
    AnalysisRun,
    GenerationBatch,
    ProbeStatus,
    SourceMedia,
    SourceMediaState,
)
from backend.domain.jobs import (
    InvalidJobTransition,
    Job,
    JobAttempt,
    JobProgress,
    JobState,
    JobType,
)
from backend.domain.profiles import ALL_EDITORIAL_PROFILES, resolve_profile_ids


NOW = datetime(2026, 7, 14, tzinfo=timezone.utc)
LATER = datetime(2026, 7, 14, 0, 1, tzinfo=timezone.utc)


class ProfileRegistryTests(unittest.TestCase):
    def test_registry_is_the_fixed_three_by_three_matrix(self) -> None:
        self.assertEqual(
            (
                "hot.tiktok",
                "hot.youtube_shorts",
                "hot.facebook_reels",
                "fun.tiktok",
                "fun.youtube_shorts",
                "fun.facebook_reels",
                "warm.tiktok",
                "warm.youtube_shorts",
                "warm.facebook_reels",
            ),
            tuple(item.profile_id for item in ALL_EDITORIAL_PROFILES),
        )
        self.assertEqual(120_000, GenerationBatch.DEFAULT_TARGET_DURATION_MS)

    def test_empty_selection_expands_to_all_profiles(self) -> None:
        self.assertEqual(9, len(resolve_profile_ids(())))

    def test_explicit_subset_keeps_client_order(self) -> None:
        requested = ("warm.facebook_reels", "hot.tiktok")
        self.assertEqual(requested, resolve_profile_ids(requested))

    def test_unknown_and_duplicate_profiles_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "duplicates"):
            resolve_profile_ids(("hot.tiktok", "hot.tiktok"))
        with self.assertRaisesRegex(ValueError, "unknown"):
            resolve_profile_ids(("hot.unknown",))


class SourceAndBatchTests(unittest.TestCase):
    def test_source_exposes_probe_tracks_chat_and_lifecycle_contract(self) -> None:
        source = SourceMedia(
            source_media_id="source-1",
            original_locator="file:///fixtures/source.mp4",
            created_at=NOW,
            content_sha256="a" * 64,
            size_bytes=123,
            probe_status=ProbeStatus.SUCCEEDED,
            duration_ms=240_000,
            video_tracks=({"codec": "h264", "width": 1920, "height": 1080},),
            audio_tracks=({"codec": "aac", "channels": 2},),
            chat_log_artifact_id="artifact-chat",
            lifecycle_state=SourceMediaState.SEALED,
        )

        self.assertEqual("prism.source-media/1", source.schema_version)
        self.assertEqual(240_000, source.duration_ms)
        self.assertEqual("artifact-chat", source.chat_log_artifact_id)

    def test_source_rejects_invalid_hash_and_negative_sizes(self) -> None:
        with self.assertRaisesRegex(ValueError, "content_sha256"):
            SourceMedia("source-1", "file:///x", NOW, content_sha256="nope")
        with self.assertRaisesRegex(ValueError, "size_bytes"):
            SourceMedia("source-1", "file:///x", NOW, size_bytes=-1)

    def test_batch_keeps_normalized_config_snapshots_and_duration_overrides(self) -> None:
        batch = GenerationBatch(
            batch_id="batch-1",
            source_media_id="source-1",
            analysis_run_id="analysis-1",
            profile_ids=("hot.tiktok",),
            default_target_duration_ms=120_000,
            created_at=NOW,
            variant_job_ids=("job-variant",),
            per_profile_target_duration_ms=(("hot.tiktok", 90_000),),
            analysis_config={"languagePolicy": "auto"},
            editorial_config={"selector": "evidence-first"},
        )

        self.assertEqual("prism.generation-batch/1", batch.schema_version)
        self.assertEqual(90_000, batch.target_duration_ms_for("hot.tiktok"))
        self.assertEqual("auto", batch.analysis_config["languagePolicy"])

    def test_batch_rejects_invalid_job_matrix_and_duration_override(self) -> None:
        with self.assertRaisesRegex(ValueError, "one variant job"):
            GenerationBatch(
                "batch-1",
                "source-1",
                "analysis-1",
                ("hot.tiktok",),
                120_000,
                NOW,
                (),
            )
        with self.assertRaisesRegex(ValueError, "selected profiles"):
            GenerationBatch(
                "batch-1",
                "source-1",
                "analysis-1",
                ("hot.tiktok",),
                120_000,
                NOW,
                ("job-1",),
                (("warm.tiktok", 90_000),),
            )

    def test_analysis_run_keeps_compatibility_and_output_lineage(self) -> None:
        run = AnalysisRun(
            analysis_run_id="analysis-1",
            batch_id="batch-1",
            job_id="job-analysis",
            compatibility_key="sha:model:roster:detector:schema",
            config_snapshot={"modelVersion": "fixture-1"},
            output_artifact_ids=("artifact-analysis",),
        )
        self.assertEqual("prism.analysis-run/1", run.schema_version)
        self.assertEqual(("artifact-analysis",), run.output_artifact_ids)


class JobStateTests(unittest.TestCase):
    def make_job(self, state: JobState = JobState.QUEUED) -> Job:
        return Job(
            job_id="job-1",
            batch_id="batch-1",
            job_type=JobType.ANALYSIS,
            state=state,
            stage="analysis",
            created_at=NOW,
            updated_at=NOW,
            input_artifact_ids=("artifact-source",),
        )

    def test_valid_transition_returns_a_new_value(self) -> None:
        original = self.make_job()
        running = original.transition_to(JobState.RUNNING, LATER)
        self.assertEqual(JobState.RUNNING, running.state)
        self.assertEqual(JobState.QUEUED, original.state)

    def test_invalid_transition_is_rejected(self) -> None:
        with self.assertRaises(InvalidJobTransition):
            self.make_job().transition_to(JobState.SUCCEEDED, LATER)

    def test_cancel_transitions_capture_timestamps(self) -> None:
        requested = self.make_job().transition_to(JobState.CANCEL_REQUESTED, NOW)
        canceled = requested.transition_to(JobState.CANCELED, LATER)
        self.assertEqual(NOW, canceled.cancel_requested_at)
        self.assertEqual(LATER, canceled.canceled_at)

    def test_progress_uses_nonnegative_completed_and_optional_total_units(self) -> None:
        self.assertEqual(JobProgress(), self.make_job().progress)
        self.assertEqual(JobProgress(completed=2, total=5), JobProgress(2, 5))
        with self.assertRaises(ValueError):
            JobProgress(completed=-1)
        with self.assertRaises(ValueError):
            JobProgress(completed=6, total=5)

    def test_attempt_keeps_trace_and_typed_error(self) -> None:
        attempt = JobAttempt(
            attempt_id="attempt-1",
            job_id="job-1",
            attempt_number=1,
            worker_id="worker-a",
            trace_id="trace-1",
            started_at=NOW,
            finished_at=LATER,
            outcome="failed",
            error={"code": "provider_timeout", "retryable": True},
        )
        self.assertEqual("trace-1", attempt.trace_id)
        self.assertTrue(attempt.error["retryable"])


class ArtifactTests(unittest.TestCase):
    def test_artifact_keeps_attempt_provenance_lineage_and_retention(self) -> None:
        artifact = Artifact(
            artifact_id="artifact-1",
            artifact_type="source-analysis",
            schema_version="prism.source-analysis/1",
            locator="file:///objects/ab/hash.json",
            content_sha256="b" * 64,
            size_bytes=42,
            media_type="application/json",
            producer_job_id="job-1",
            producer_attempt_id="attempt-1",
            created_at=NOW,
            input_artifact_ids=("artifact-source",),
            provenance={"modelVersion": "fixture-1", "rulesVersion": "rules-1"},
            lifecycle=ArtifactLifecycle.AVAILABLE,
            retention_class="standard",
        )

        self.assertEqual("attempt-1", artifact.producer_attempt_id)
        self.assertEqual(("artifact-source",), artifact.input_artifact_ids)
        self.assertEqual("standard", artifact.retention_class)

    def test_artifact_rejects_invalid_digest_or_size(self) -> None:
        values = dict(
            artifact_id="artifact-1",
            artifact_type="source-analysis",
            schema_version="prism.source-analysis/1",
            locator="file:///objects/hash.json",
            content_sha256="x",
            size_bytes=1,
            media_type="application/json",
            producer_job_id="job-1",
            producer_attempt_id="attempt-1",
            created_at=NOW,
        )
        with self.assertRaisesRegex(ValueError, "content_sha256"):
            Artifact(**values)
        values["content_sha256"] = "c" * 64
        values["size_bytes"] = -1
        with self.assertRaisesRegex(ValueError, "size_bytes"):
            Artifact(**values)


if __name__ == "__main__":
    unittest.main()
