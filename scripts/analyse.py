"""CLI：影片 + log → Clip JSON。

用法：
    uv run python scripts/analyse.py \
      --video .local/testdata/clip8min.mp4 \
      --log .local/testdata/clip8min_log.csv \
      --out .local/out/clips.json

    # 已經有逐字稿時跳過 ASR（省 30-60 分鐘）
    uv run python scripts/analyse.py --video ... --transcript tests/fixtures/transcript_sample.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess

from backend.asr.models import AnnotatedTranscript
from backend.pipeline import analyse


def _probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout.strip())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--log", type=Path)
    ap.add_argument("--transcript", type=Path, help="跳過 ASR，直接用這份逐字稿")
    ap.add_argument("--out", type=Path, default=Path(".local/out/clips.json"))
    ap.add_argument("--session-id", default="sess1")
    args = ap.parse_args()

    duration = _probe_duration(args.video)
    print(f"影片長度：{duration:.1f}s")

    transcript = None
    if args.transcript:
        transcript = AnnotatedTranscript.model_validate_json(
            args.transcript.read_text(encoding="utf-8")
        )
        print(f"用現成逐字稿：{len(transcript.segments)} 句")

    clips = analyse(
        video=args.video,
        log=args.log,
        duration_sec=duration,
        session_id=args.session_id,
        transcript=transcript,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps([c.model_dump(by_alias=True) for c in clips], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n✅ 產出 {len(clips)} 支 clip → {args.out}")
    for c in clips:
        subs = sum(len(t.items) for t in c.tracks if t.kind == "text")
        print(f"  「{c.title}」 {c.program_duration():.1f}s / {len(c.segments)} 段 / {subs} 個文字項目")


if __name__ == "__main__":
    main()
