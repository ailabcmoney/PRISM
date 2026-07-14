"""FFprobe adapter for reading immutable source video metadata."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
import subprocess

from backend.application.generate_project import MediaProbeResult


class MediaProbeError(RuntimeError):
    pass


class FfprobeMediaProbe:
    def __init__(self, executable: str = "ffprobe", timeout_seconds: int = 30) -> None:
        self._executable = executable
        self._timeout_seconds = timeout_seconds

    def probe(self, locator: str) -> MediaProbeResult:
        path = Path(locator).expanduser()
        if not path.exists():
            raise MediaProbeError(f"video does not exist: {path}")
        if not path.is_file():
            raise MediaProbeError(f"video is not a file: {path}")
        resolved = path.resolve()
        command = [
            self._executable,
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,avg_frame_rate,r_frame_rate",
            "-of",
            "json",
            str(resolved),
        ]
        try:
            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                timeout=self._timeout_seconds,
            )
        except FileNotFoundError as exc:
            raise MediaProbeError(f"ffprobe executable not found: {self._executable}") from exc
        except subprocess.TimeoutExpired as exc:
            raise MediaProbeError(f"ffprobe timed out for video: {resolved}") from exc
        if result.returncode != 0:
            detail = result.stderr.strip() or "unknown ffprobe error"
            raise MediaProbeError(f"cannot probe video {resolved}: {detail}")

        try:
            payload = json.loads(result.stdout)
            streams = payload.get("streams", [])
            video_stream = next(stream for stream in streams if stream.get("codec_type") == "video")
            duration_ms = self._duration_ms(payload.get("format", {}).get("duration"))
            width = int(video_stream["width"])
            height = int(video_stream["height"])
        except (KeyError, StopIteration, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise MediaProbeError(f"ffprobe returned incomplete video metadata for {resolved}") from exc

        frame_rate = video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate")
        if not frame_rate or frame_rate == "0/0":
            raise MediaProbeError(f"ffprobe returned no valid frame rate for {resolved}")
        has_audio = any(stream.get("codec_type") == "audio" for stream in streams)
        return MediaProbeResult(
            locator=str(resolved),
            duration_ms=duration_ms,
            width=width,
            height=height,
            frame_rate=str(frame_rate),
            has_audio=has_audio,
        )

    @staticmethod
    def _duration_ms(value: object) -> int:
        try:
            duration_ms = int(
                (Decimal(str(value)) * Decimal(1000)).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
            )
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise MediaProbeError("ffprobe returned no valid duration") from exc
        if duration_ms <= 0:
            raise MediaProbeError("video duration must be positive")
        return duration_ms
