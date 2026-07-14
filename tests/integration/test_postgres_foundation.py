"""PostgreSQL migration and persistence-model contract tests."""

import os
import unittest

from sqlalchemy import inspect

from backend.adapters.postgres.database import create_engine_and_sessions


DATABASE_URL = os.environ.get(
    "PRISM_TEST_DATABASE_URL",
    "postgresql+psycopg://prism:prism@localhost:5432/prism",
)


class PostgresMigrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.engine, _ = create_engine_and_sessions(DATABASE_URL)
        self.addAsyncCleanup(self.engine.dispose)

    async def schema_inventory(self) -> dict[str, set[str]]:
        async with self.engine.connect() as connection:
            return await connection.run_sync(
                lambda sync_connection: {
                    table: {
                        column["name"]
                        for column in inspect(sync_connection).get_columns(table)
                    }
                    for table in inspect(sync_connection).get_table_names()
                }
            )

    async def test_foundation_tables_exist_after_migration(self) -> None:
        inventory = await self.schema_inventory()
        self.assertTrue(
            {
                "source_media",
                "generation_batches",
                "analysis_runs",
                "jobs",
                "job_attempts",
                "job_events",
                "artifacts",
                "outbox_messages",
                "idempotency_keys",
            }.issubset(inventory)
        )

    async def test_schema_keeps_progress_attempt_lineage_and_reconnect_cursor(
        self,
    ) -> None:
        inventory = await self.schema_inventory()
        self.assertTrue(
            {
                "probe_status",
                "duration_ms",
                "video_tracks",
                "audio_tracks",
                "lifecycle_state",
            }.issubset(inventory["source_media"])
        )
        self.assertTrue(
            {
                "progress",
                "input_artifact_ids",
                "output_artifact_ids",
                "cancel_requested_at",
                "canceled_at",
            }.issubset(inventory["jobs"])
        )
        self.assertTrue(
            {"trace_id", "attempt_number", "outcome"}.issubset(
                inventory["job_attempts"]
            )
        )
        self.assertTrue(
            {"producer_attempt_id", "provenance", "retention_class"}.issubset(
                inventory["artifacts"]
            )
        )
        self.assertIn("event_id", inventory["job_events"])


if __name__ == "__main__":
    unittest.main()
