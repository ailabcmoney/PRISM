"""驗證：真實 lang-live log → events → CastScout → 印出卡司。

用法：
    uv run python scripts/infer_cast.py --log <log.csv> --video <video.mp4> [--transcript <t.json>]

沒有逐字稿時（多人直播還沒轉錄）就只靠留言/送禮推名字。
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from backend.asr.models import AnnotatedTranscript
from backend.ingest.chat_log import AutoDetectChatLogReader
from backend.llm.agents.cast_scout import CastScout


def _probe_ms(video: Path) -> int:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return int(float(out.stdout.strip()) * 1000)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--transcript", type=Path)
    args = ap.parse_args()

    dur_ms = _probe_ms(args.video)
    result = AutoDetectChatLogReader().read(str(args.log), video_duration_ms=dur_ms)
    events = list(result.events)
    print(f"影片 {dur_ms / 1000:.0f}s，留言事件 {len(events)} 則", flush=True)

    transcript = (
        AnnotatedTranscript.model_validate_json(args.transcript.read_text("utf-8"))
        if args.transcript
        else AnnotatedTranscript(segments=[])
    )

    cast = CastScout().identify(transcript, events)
    print(f"\n推斷人數：{cast.count}")
    for p in cast.people:
        alias = f"（{'、'.join(p.aliases)}）" if p.aliases else ""
        print(f"  - {p.name}{alias}  [{p.role}]  ← {p.evidence}")


if __name__ == "__main__":
    main()
