"""Full API-to-worker restart recovery proof for the Foundation slice."""

from pathlib import Path
import tempfile
import unittest

import httpx

from backend.config import Settings
from backend.runtime import build_runtime
from tests.integration.foundation_harness import (
    DATABASE_URL,
    PostgresFoundationHarness,
)


class FoundationEndToEndTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.object_store = tempfile.TemporaryDirectory(prefix="prism-e2e-")
        self.addCleanup(self.object_store.cleanup)
        harness = await PostgresFoundationHarness.create(clean_database=True)
        await harness.close()
        self.settings = Settings(
            _env_file=None,
            database_url=DATABASE_URL,
            object_store_root=Path(self.object_store.name),
        )

    async def test_batch_survives_restart_and_finishes_nine_variants(
        self,
    ) -> None:
        first_runtime = build_runtime(self.settings)
        try:
            transport = httpx.ASGITransport(app=first_runtime.app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                source_response = await client.post(
                    "/v1/source-media",
                    headers={"Idempotency-Key": "e2e-source"},
                    json={"originalLocator": "file:///fixtures/source.mp4"},
                )
                source_response.raise_for_status()
                source = source_response.json()

                repeated_source = await client.post(
                    "/v1/source-media",
                    headers={"Idempotency-Key": "e2e-source"},
                    json={"originalLocator": "file:///fixtures/source.mp4"},
                )
                repeated_source.raise_for_status()
                self.assertEqual(
                    source["sourceMediaId"],
                    repeated_source.json()["sourceMediaId"],
                )

                batch_response = await client.post(
                    "/v1/generation-batches",
                    headers={"Idempotency-Key": "e2e-batch"},
                    json={"sourceMediaId": source["sourceMediaId"]},
                )
                batch_response.raise_for_status()
                created = batch_response.json()

                repeated_batch = await client.post(
                    "/v1/generation-batches",
                    headers={"Idempotency-Key": "e2e-batch"},
                    json={"sourceMediaId": source["sourceMediaId"]},
                )
                repeated_batch.raise_for_status()
                self.assertEqual(
                    created["batchId"], repeated_batch.json()["batchId"]
                )
        finally:
            await first_runtime.close()

        batch_id = created["batchId"]
        second_runtime = build_runtime(self.settings)
        try:
            processed = 0
            while await second_runtime.worker.run_once():
                processed += 1
                self.assertLessEqual(processed, 10)

            snapshot = await second_runtime.queries.get_batch_snapshot(batch_id)
            self.assertEqual(10, processed)
            self.assertEqual("completed", snapshot.state)
            self.assertEqual(10, len(snapshot.jobs))
            self.assertEqual(
                10,
                sum(job.state.value == "succeeded" for job in snapshot.jobs),
            )
            self.assertEqual(
                1,
                sum(job.job_type.value == "analysis" for job in snapshot.jobs),
            )
            self.assertEqual(
                9,
                sum(job.job_type.value == "variant" for job in snapshot.jobs),
            )
            self.assertEqual(10, len(snapshot.output_artifact_ids))
            self.assertEqual(21, snapshot.event_cursor)

            transport = httpx.ASGITransport(app=second_runtime.app)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                response = await client.get(
                    f"/v1/generation-batches/{batch_id}"
                )
                response.raise_for_status()
                payload = response.json()
                self.assertEqual("completed", payload["state"])
                self.assertEqual(10, len(payload["jobs"]))
                self.assertEqual(21, payload["eventCursor"])
        finally:
            await second_runtime.close()


if __name__ == "__main__":
    unittest.main()
