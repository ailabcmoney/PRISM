"""從影片抽一張代表幀 JPEG 當縮圖。純 ffmpeg + 檔案路徑，不碰 DB。

thumbnail 濾鏡在一小段窗內挑「代表幀」（避開黑/糊），配合用 id 當種子的隨機起點
給變化與可重現性。實測抽一張 ~0.12–0.15s。
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import tempfile

from backend.store.blobs import Storage

POSTER_WINDOW = 4.0  # 秒；thumbnail 掃描窗


def probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def poster_time(duration: float, seed: str) -> float:
    """用 seed 挑一個可重現的隨機起點，落在 [10%, 90%]。duration <= 窗長 → 0.0。"""
    if duration <= POSTER_WINDOW:
        return 0.0
    lo, hi = 0.1 * duration, 0.9 * duration
    frac = int(hashlib.sha256(seed.encode("utf-8")).hexdigest(), 16) / (16 ** 64)
    return round(lo + frac * (hi - lo), 3)


def extract_poster(video: Path, out: Path, at: float, window: float = POSTER_WINDOW) -> None:
    """從 at 秒起、window 秒窗內用 thumbnail 濾鏡挑代表幀，寫成 JPEG。ffmpeg 失敗會 raise。"""
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video),
         "-t", str(window), "-vf", "thumbnail", "-frames:v", "1", "-q:v", "3", str(out)],
        check=True, capture_output=True,
    )


def make_poster(
    video: Path, storage: Storage, key: str, seed: str, duration: float | None = None
) -> None:
    """量長度（沒給就 probe）→ poster_time → extract_poster → storage.put(key)。"""
    if duration is None:
        duration = probe_duration(video)
    at = poster_time(duration, seed)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "poster.jpg"
        extract_poster(video, out, at)
        storage.put(key, out, content_type="image/jpeg")
