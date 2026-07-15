from __future__ import annotations

import subprocess
from pathlib import Path


def _ffprobe(video: Path, entries: str) -> str:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", entries, "-of", "csv=p=0:s=x", str(video)],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def probe_dimensions(video: Path) -> tuple[int, int]:
    w, h = _ffprobe(video, "stream=width,height").split("x")
    return int(w), int(h)


def probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())
