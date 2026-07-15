"""CLI：clips.json + 來源影片 → mp4。

用法：
    uv run python scripts/render.py --clips .local/out/clips.json \
      --source .local/testdata/clip8min.mp4 --out-dir .local/out/renders
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.domain.clip import Clip
from backend.render.compiler import compile_clip


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clips", type=Path, required=True)
    ap.add_argument("--source", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, default=Path(".local/out/renders"))
    args = ap.parse_args()

    clips = [Clip.model_validate(c) for c in json.loads(args.clips.read_text("utf-8"))]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for clip in clips:
        out = args.out_dir / f"{clip.id}.mp4"
        result = compile_clip(clip, args.source, out, args.out_dir / f"work-{clip.id}")
        print(f"✅ {clip.title} → {out}")
        for w in result.warnings:
            print(f"   ⚠ {w}")


if __name__ == "__main__":
    main()
