"""逐字稿 sidecar 快取。key = 影片內容的 sha256 —— 重跑 job 不必重付 30-60 分鐘 ASR。

用內容而非檔名當 key：同一支影片就算改名或重新上傳，也命中同一份逐字稿。
逐字稿本身存進 Storage（prod 在 S3、測試在本機）。
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile

from backend.asr.models import AnnotatedTranscript
from backend.store.blobs import Storage

_CHUNK = 1 << 20  # 1 MiB


def _sha256(video: Path) -> str:
    h = hashlib.sha256()
    with video.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def transcript_key(video: Path) -> str:
    return f"transcripts/{_sha256(video)}.json"


def load_cached_transcript(storage: Storage, video: Path) -> AnnotatedTranscript | None:
    key = transcript_key(video)
    if not storage.exists(key):
        return None
    with storage.materialize(key) as path:
        return AnnotatedTranscript.model_validate_json(path.read_text(encoding="utf-8"))


def save_transcript(storage: Storage, video: Path, transcript: AnnotatedTranscript) -> None:
    key = transcript_key(video)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "transcript.json"
        tmp.write_text(transcript.model_dump_json(indent=2), encoding="utf-8")
        storage.put(key, tmp)


def session_transcript_key(session_id: str) -> str:
    return f"sessions/{session_id}/transcript.json"


def save_session_transcript(
    storage: Storage, session_id: str, transcript: AnnotatedTranscript
) -> None:
    """存一份 session-scoped 逐字稿，供 transcript 端點 O(1) 反查（免重算影片 sha256）。"""
    key = session_transcript_key(session_id)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "transcript.json"
        tmp.write_text(transcript.model_dump_json(indent=2), encoding="utf-8")
        storage.put(key, tmp)


def load_session_transcript(storage: Storage, session_id: str) -> AnnotatedTranscript | None:
    key = session_transcript_key(session_id)
    if not storage.exists(key):
        return None
    with storage.materialize(key) as path:
        return AnnotatedTranscript.model_validate_json(path.read_text(encoding="utf-8"))
