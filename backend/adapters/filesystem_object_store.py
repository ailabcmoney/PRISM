"""Atomic content-addressed object storage for local development."""

import asyncio
import hashlib
import os
from pathlib import Path
import tempfile
from urllib.parse import unquote, urlparse


class FileSystemObjectStore:
    """Store immutable bytes below a SHA-256 sharded local root."""

    def __init__(self, root: Path) -> None:
        self._root = root.expanduser().resolve()

    async def put_bytes(
        self, content: bytes, media_type: str
    ) -> tuple[str, str, int]:
        if not media_type.strip():
            raise ValueError("media_type must not be empty")
        digest = hashlib.sha256(content).hexdigest()
        destination = self._root / "sha256" / digest[:2] / digest[2:4] / digest
        await asyncio.to_thread(self._write_atomically, destination, content)
        return destination.as_uri(), digest, len(content)

    async def get_bytes(self, locator: str) -> bytes:
        path = self._resolve_locator(locator)
        return await asyncio.to_thread(self._read_verified, path)

    def _resolve_locator(self, locator: str) -> Path:
        parsed = urlparse(locator)
        if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
            raise ValueError("object store requires a local file locator")
        path = Path(unquote(parsed.path)).resolve()
        try:
            path.relative_to(self._root)
        except ValueError as error:
            raise ValueError("locator is outside object store root") from error
        return path

    @staticmethod
    def _write_atomically(destination: Path, content: bytes) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            return
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=destination.parent,
                prefix=f".{destination.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(content)
                temporary.flush()
                os.fsync(temporary.fileno())
            os.replace(temporary_path, destination)
            temporary_path = None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    @staticmethod
    def _read_verified(path: Path) -> bytes:
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != path.name:
            raise OSError("content-addressed object digest mismatch")
        return content
