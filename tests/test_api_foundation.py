"""HTTP contract tests for the backend-only Foundation API."""

import unittest

import httpx

from backend.api.app import create_app
from tests.foundation_fakes import make_api_container


class FoundationApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.container = make_api_container()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(self.container)),
            base_url="http://test",
        )
        self.addAsyncCleanup(self.client.aclose)

    async def create_source(self, key: str = "source-http-1") -> dict:
        response = await self.client.post(
            "/v1/source-media",
            headers={"Idempotency-Key": key},
            json={
                "originalLocator": "file:///tmp/source.mp4",
                "contentSha256": "a" * 64,
                "sizeBytes": 1024,
            },
        )
        self.assertEqual(201, response.status_code, response.text)
        return response.json()

    async def test_create_source_and_default_batch_returns_nine_jobs(self) -> None:
        source = await self.create_source()
        self.assertEqual("prism.source-media/1", source["schemaVersion"])
        self.assertEqual("pending", source["probeStatus"])

        batch_response = await self.client.post(
            "/v1/generation-batches",
            headers={"Idempotency-Key": "batch-http-1"},
            json={"sourceMediaId": source["sourceMediaId"]},
        )
        self.assertEqual(202, batch_response.status_code, batch_response.text)
        created = batch_response.json()
        self.assertEqual(9, len(created["profileIds"]))
        self.assertEqual(9, len(created["variantJobIds"]))
        self.assertEqual(120_000, created["defaultTargetDurationMs"])

        source_query = await self.client.get(
            f'/v1/source-media/{source["sourceMediaId"]}'
        )
        self.assertEqual(source, source_query.json())
        snapshot = await self.client.get(
            f'/v1/generation-batches/{created["batchId"]}'
        )
        self.assertEqual(200, snapshot.status_code, snapshot.text)
        self.assertEqual(10, len(snapshot.json()["jobs"]))
        self.assertEqual("running", snapshot.json()["state"])
        self.assertEqual(1, snapshot.json()["eventCursor"])

        job_id = snapshot.json()["jobs"][0]["jobId"]
        job = await self.client.get(f"/v1/jobs/{job_id}")
        self.assertEqual(200, job.status_code)
        self.assertEqual("prism.job/1", job.json()["schemaVersion"])

    async def test_explicit_profiles_and_duration_overrides_use_camel_case(self) -> None:
        source = await self.create_source("source-subset")
        response = await self.client.post(
            "/v1/generation-batches",
            headers={"Idempotency-Key": "batch-subset"},
            json={
                "sourceMediaId": source["sourceMediaId"],
                "profileIds": ["warm.facebook_reels", "hot.tiktok"],
                "defaultTargetDurationMs": 120_000,
                "perProfileTargetDurationMs": {"hot.tiktok": 45_000},
                "analysisConfig": {"languagePolicy": "auto"},
                "editorialConfig": {"selector": "evidence-first"},
            },
        )
        self.assertEqual(202, response.status_code, response.text)
        self.assertEqual(
            ["warm.facebook_reels", "hot.tiktok"], response.json()["profileIds"]
        )
        self.assertEqual(
            {"hot.tiktok": 45_000}, response.json()["perProfileTargetDurationMs"]
        )

    async def test_missing_idempotency_key_uses_stable_error_envelope(self) -> None:
        response = await self.client.post(
            "/v1/source-media", json={"originalLocator": "file:///tmp/source.mp4"}
        )
        self.assertEqual(422, response.status_code)
        self.assertEqual("request_validation_error", response.json()["code"])
        self.assertEqual("prism.error/1", response.json()["schemaVersion"])
        self.assertEqual(response.json()["traceId"], response.headers["X-Trace-Id"])
        self.assertNotIn("www-authenticate", response.headers)

    async def test_unknown_resource_and_idempotency_conflict_have_stable_codes(self) -> None:
        missing = await self.client.get("/v1/jobs/missing")
        self.assertEqual(404, missing.status_code)
        self.assertEqual("not_found", missing.json()["code"])

        source = await self.create_source("source-conflict")
        first = await self.client.post(
            "/v1/generation-batches",
            headers={"Idempotency-Key": "collision"},
            json={"sourceMediaId": source["sourceMediaId"]},
        )
        self.assertEqual(202, first.status_code)
        conflict = await self.client.post(
            "/v1/generation-batches",
            headers={"Idempotency-Key": "collision"},
            json={
                "sourceMediaId": source["sourceMediaId"],
                "profileIds": ["hot.tiktok"],
            },
        )
        self.assertEqual(409, conflict.status_code)
        self.assertEqual("idempotency_conflict", conflict.json()["code"])

    async def test_unknown_request_fields_are_rejected(self) -> None:
        response = await self.client.post(
            "/v1/source-media",
            headers={"Idempotency-Key": "unknown-field"},
            json={"originalLocator": "file:///tmp/source.mp4", "role": "admin"},
        )
        self.assertEqual(422, response.status_code)
        self.assertEqual("request_validation_error", response.json()["code"])

    async def test_job_and_batch_control_routes_require_keys_and_return_snapshots(
        self,
    ) -> None:
        source = await self.create_source("control-source")
        created_response = await self.client.post(
            "/v1/generation-batches",
            headers={"Idempotency-Key": "control-batch"},
            json={"sourceMediaId": source["sourceMediaId"]},
        )
        created = created_response.json()
        snapshot = (
            await self.client.get(
                f'/v1/generation-batches/{created["batchId"]}'
            )
        ).json()
        variant = next(job for job in snapshot["jobs"] if job["jobType"] == "variant")

        missing_key = await self.client.post(
            f'/v1/jobs/{variant["jobId"]}/cancel'
        )
        self.assertEqual(422, missing_key.status_code)
        canceled = await self.client.post(
            f'/v1/jobs/{variant["jobId"]}/cancel',
            headers={"Idempotency-Key": "cancel-one"},
        )
        self.assertEqual(202, canceled.status_code, canceled.text)
        self.assertEqual("canceled", canceled.json()["state"])

        invalid_retry = await self.client.post(
            f'/v1/jobs/{snapshot["jobs"][0]["jobId"]}/retry',
            headers={"Idempotency-Key": "invalid-retry"},
        )
        self.assertEqual(409, invalid_retry.status_code)
        self.assertEqual(
            "invalid_job_transition", invalid_retry.json()["code"]
        )

        batch_cancel = await self.client.post(
            f'/v1/generation-batches/{created["batchId"]}/cancel',
            headers={"Idempotency-Key": "cancel-all"},
        )
        self.assertEqual(202, batch_cancel.status_code, batch_cancel.text)
        self.assertTrue(
            all(job["state"] == "canceled" for job in batch_cancel.json()["jobs"])
        )


if __name__ == "__main__":
    unittest.main()
