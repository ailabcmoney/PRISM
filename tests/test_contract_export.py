"""Contract export and Partner fixture compatibility tests."""

import json
from pathlib import Path
import tempfile
import unittest

from backend.api.schemas import BatchSnapshotResponse, ErrorResponse, EventEnvelope
from backend.runtime import build_test_runtime
from scripts.export_openapi import export_openapi


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "contracts" / "fixtures"


class ContractExportTests(unittest.TestCase):
    def test_export_is_deterministic_and_has_all_foundation_routes(self) -> None:
        runtime = build_test_runtime()
        self.addCleanup(runtime.close_sync)
        self.assertIsNone(runtime.engine)
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "one.json"
            second = Path(directory) / "two.json"
            export_openapi(runtime.app, first)
            export_openapi(runtime.app, second)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            document = json.loads(first.read_text(encoding="utf-8"))

        expected_paths = {
            "/v1/source-media",
            "/v1/source-media/{sourceMediaId}",
            "/v1/generation-batches",
            "/v1/generation-batches/{batchId}",
            "/v1/generation-batches/{batchId}/cancel",
            "/v1/generation-batches/{batchId}/events",
            "/v1/jobs/{jobId}",
            "/v1/jobs/{jobId}/retry",
            "/v1/jobs/{jobId}/cancel",
            "/v1/artifacts/{artifactId}",
        }
        self.assertEqual(expected_paths, set(document["paths"]))
        schemas = document["components"]["schemas"]
        self.assertIn("BatchSnapshotResponse", schemas)
        self.assertIn("ErrorResponse", schemas)

    def test_partner_fixtures_validate_against_api_schemas(self) -> None:
        queued = BatchSnapshotResponse.model_validate_json(
            (FIXTURES / "batch-nine-jobs.json").read_text(encoding="utf-8")
        )
        failed = BatchSnapshotResponse.model_validate_json(
            (FIXTURES / "batch-partial-failure.json").read_text(encoding="utf-8")
        )
        self.assertEqual(10, len(queued.jobs))
        self.assertEqual(9, sum(job.job_type == "variant" for job in queued.jobs))
        self.assertEqual(9, len(queued.variant_job_ids))
        self.assertEqual("failed", failed.state)
        self.assertEqual(8, sum(job.state == "succeeded" and job.job_type == "variant" for job in failed.jobs))
        self.assertEqual(1, sum(job.state == "failed" for job in failed.jobs))
        replay = json.loads(
            (FIXTURES / "sse-replay.json").read_text(encoding="utf-8")
        )
        events = tuple(EventEnvelope.model_validate(item) for item in replay)
        self.assertEqual([1, 2, 3], [event.event_id for event in events])
        ErrorResponse.model_validate_json(
            (FIXTURES / "error-revision-conflict.json").read_text(
                encoding="utf-8"
            )
        )

    def test_partner_fixtures_do_not_contain_secrets_or_local_paths(self) -> None:
        forbidden = (
            "AKIA",
            "ASIA",
            "aws_secret_access_key",
            "X-Amz-Signature",
            "/Users/",
            "/home/",
        )
        for fixture in sorted(FIXTURES.glob("*.json")):
            payload = fixture.read_text(encoding="utf-8")
            for marker in forbidden:
                self.assertNotIn(marker, payload, f"{fixture.name}: {marker}")


if __name__ == "__main__":
    unittest.main()
