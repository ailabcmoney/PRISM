"""逐字稿 sidecar 快取。key = 影片內容的 sha256 —— 重跑 job 不必重付 30-60 分鐘 ASR。

用內容而非檔名當 key：同一支影片就算改名或重新上傳，也命中同一份逐字稿。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from backend.asr.models import AnnotatedTranscript

_CHUNK = 1 << 20  # 1 MiB


def _sha256(video: Path) -> str:
    h = hashlib.sha256()
    with video.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def transcript_cache_path(transcripts_dir: Path, video: Path) -> Path:
    return transcripts_dir / f"{_sha256(video)}.json"


def load_cached_transcript(transcripts_dir: Path, video: Path) -> AnnotatedTranscript | None:
    path = transcript_cache_path(transcripts_dir, video)
    if not path.exists():
        return None
    return AnnotatedTranscript.model_validate_json(path.read_text(encoding="utf-8"))


def save_transcript(transcripts_dir: Path, video: Path, transcript: AnnotatedTranscript) -> None:
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    transcript_cache_path(transcripts_dir, video).write_text(
        transcript.model_dump_json(indent=2), encoding="utf-8"
    )
