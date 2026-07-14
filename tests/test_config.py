"""Configuration contract tests for the backend runtime."""

from pathlib import Path
import os
import unittest
from unittest.mock import patch

from backend.config import Settings


class SettingsTests(unittest.TestCase):
    def test_defaults_are_local_and_non_secret(self) -> None:
        settings = Settings(_env_file=None)

        self.assertEqual(
            "postgresql+psycopg://prism:prism@localhost:5432/prism",
            settings.database_url,
        )
        self.assertEqual(Path(".local/prism-artifacts"), settings.object_store_root)
        self.assertEqual(250, settings.sse_poll_interval_ms)
        self.assertEqual(15_000, settings.sse_heartbeat_ms)
        self.assertEqual(30_000, settings.worker_lease_ms)

    def test_environment_overrides_use_prism_prefix(self) -> None:
        with patch.dict(
            os.environ,
            {
                "PRISM_DATABASE_URL": "postgresql+psycopg://u:p@db:5432/x",
                "PRISM_CORS_ORIGINS": '["http://partner.local"]',
            },
            clear=False,
        ):
            settings = Settings(_env_file=None)

        self.assertEqual("postgresql+psycopg://u:p@db:5432/x", settings.database_url)
        self.assertEqual(("http://partner.local",), settings.cors_origins)


if __name__ == "__main__":
    unittest.main()
