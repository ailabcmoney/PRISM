"""Pass 1：切段拼接。搬自 Anri 的 backend/providers/ffmpeg_renderer.py:_cut_and_concat。

每段用 input-seek（-ss 在 -i 前）+ -t，統一 V_ARGS 重編碼，讓 concat -c copy 合法；
內部接點加 0.3s fade。轉場只在段落邊界內做，不吃時間（設計 §4 硬不變量）。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from backend.domain.clip import VideoSegment
from backend.render.proc import nice_cmd

V_ARGS = [
    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", "30",
    "-c:a", "aac", "-ar", "48000", "-ac", "2",
]
FADE_D = 0.3
# xfade 型轉場會吃掉重疊時間、破壞 programDuration 不變量 → 一律降級為淡入淡出
DEGRADE_TRANSITIONS = {"推移", "縮放", "push", "zoom"}
FADE_TRANSITIONS = {"淡入淡出", "fade"}


def plan_transitions(segments: list[VideoSegment]) -> tuple[list[tuple[bool, bool]], list[str]]:
    """每段回 (fade_in, fade_out)。相鄰段之間若前段 transition_out 要淡出，後段就淡入。"""
    warnings: list[str] = []
    fade_out_flags = [False] * len(segments)
    for i, seg in enumerate(segments[:-1]):  # 最後一段沒有「往下一段」的轉場
        t = seg.transition_out
        if t in FADE_TRANSITIONS:
            fade_out_flags[i] = True
        elif t in DEGRADE_TRANSITIONS:
            fade_out_flags[i] = True
            warnings.append(
                f"段落 {i} 的轉場「{t}」會吃掉時間、破壞成品時長不變量，已降級為淡入淡出"
            )
        # None / 未知 → 硬切
    fades: list[tuple[bool, bool]] = []
    for i in range(len(segments)):
        fade_in = i > 0 and fade_out_flags[i - 1]
        fades.append((fade_in, fade_out_flags[i]))
    return fades, warnings


def segment_cut_cmd(
    source: str, seg: VideoSegment, out_path: str, *, fade_in: bool, fade_out: bool
) -> list[str]:
    dur = round(seg.src_end - seg.src_start, 3)
    cmd = ["ffmpeg", "-y", "-v", "error", "-ss", str(seg.src_start), "-i", source, "-t", str(dur)]
    vf, af = [], []
    if fade_in:
        vf.append(f"fade=t=in:st=0:d={FADE_D}")
        af.append(f"afade=t=in:st=0:d={FADE_D}")
    if fade_out:
        st = round(max(0.0, dur - FADE_D), 3)
        vf.append(f"fade=t=out:st={st}:d={FADE_D}")
        af.append(f"afade=t=out:st={st}:d={FADE_D}")
    if vf:
        cmd += ["-vf", ",".join(vf)]
    if af:
        cmd += ["-af", ",".join(af)]
    return cmd + V_ARGS + [out_path]


def cut_and_concat(source: str, segments: list[VideoSegment], workdir: Path) -> tuple[Path, list[str]]:
    workdir.mkdir(parents=True, exist_ok=True)
    fades, warnings = plan_transitions(segments)
    parts: list[Path] = []
    for i, seg in enumerate(segments):
        part = workdir / f"seg_{i:03d}.mp4"
        fi, fo = fades[i]
        subprocess.run(
            nice_cmd(segment_cut_cmd(source, seg, str(part), fade_in=fi, fade_out=fo)),
            check=True, capture_output=True,
        )
        parts.append(part)

    listfile = workdir / "concat.txt"
    listfile.write_text(
        "".join(f"file '{p.resolve().as_posix()}'\n" for p in parts), encoding="utf-8"
    )
    master = workdir / "master.mp4"
    subprocess.run(
        nice_cmd(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                  "-i", str(listfile), "-c", "copy", "-movflags", "+faststart", str(master)]),
        check=True, capture_output=True,
    )
    return master, warnings
