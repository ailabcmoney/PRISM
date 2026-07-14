"""Content-addressed filesystem object store and artifact service tests."""

from pathlib import Path
import tempfile
import unittest
from urllib.parse import unquote, urlparse

from backend.adapters.filesystem_object_store import FileSystemObjectStore
from backend.application.artifact_service import ArtifactService
from tests.foundation_fakes import FakeClock, FakeIdFactory, InMemoryUnitOfWorkFactory


class FileSystemObjectStoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name) / "artifact root"
        self.store = FileSystemObjectStore(self.root)

    async def test_same_content_has_one_stable_sharded_locator(self) -> None:
        content = b'{"schemaVersion":"fixture-1"}'

        first = await self.store.put_bytes(content, "application/json")
        second = await self.store.put_bytes(content, "application/json")

        locator, digest, size = first
        self.assertEqual(first, second)
        self.assertEqual(len(content), size)
        self.assertIn(f"/sha256/{digest[:2]}/{digest[2:4]}/{digest}", locator)
        self.assertEqual(content, await self.store.get_bytes(locator))
        self.assertEqual(1, len(tuple(self.root.rglob(digest))))
        self.assertEqual([], list(self.root.rglob("*.tmp")))

    async def test_empty_media_type_is_rejected_without_writing(self) -> None:
        with self.assertRaisesRegex(ValueError, "media_type"):
            await self.store.put_bytes(b"payload", "")
        self.assertFalse(self.root.exists())

    async def test_non_file_and_outside_root_locators_are_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "file locator"):
            await self.store.get_bytes("https://example.invalid/object")
        outside = (Path(self.temporary_directory.name) / "outside").resolve()
        outside.write_bytes(b"not allowed")
        with self.assertRaisesRegex(ValueError, "outside object store root"):
            await self.store.get_bytes(outside.as_uri())

    async def test_tampered_content_addressed_object_is_detected(self) -> None:
        locator, _, _ = await self.store.put_bytes(b"original", "text/plain")
        path = Path(unquote(urlparse(locator).path))
        path.write_bytes(b"tampered")

        with self.assertRaisesRegex(OSError, "digest mismatch"):
            await self.store.get_bytes(locator)


class ArtifactServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_create_writes_payload_and_registers_complete_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            store = FileSystemObjectStore(Path(directory))
            uows = InMemoryUnitOfWorkFactory()
            service = ArtifactService(
                store, uows, FakeIdFactory(), FakeClock()
            )

            artifact = await service.create(
                content=b"analysis",
                media_type="application/json",
                artifact_type="source-analysis",
                schema_version="prism.source-analysis/1",
                producer_job_id="job-1",
                producer_attempt_id="attempt-1",
                input_artifact_ids=("source-artifact",),
                provenance={"modelVersion": "fixture-1"},
                retention_class="standard",
            )

            self.assertEqual(artifact, uows.snapshot.artifacts[artifact.artifact_id])
            self.assertEqual("attempt-1", artifact.producer_attempt_id)
            self.assertEqual(("source-artifact",), artifact.input_artifact_ids)
            self.assertEqual(b"analysis", await store.get_bytes(artifact.locator))


if __name__ == "__main__":
    unittest.main()
