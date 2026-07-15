"""去留白：把 Director 選的粗略區間，依【真實音訊靜音】切成多段緊湊有聲片段。

關鍵：用 ffmpeg silencedetect 找真正的靜音段，**不**信逐字稿句子空檔——後者只是
whisper 斷句時間戳的鬆動（medium + vad_filter 尤其明顯），把它當靜音會剪到真語音、
造成聲音跳接與字幕對不上。

聊天室在動的靜音（主播看/回聊天室）是有內容的沉默 → 用 chat_reaction_strength 保留。
"""
from __future__ import annotations

import re
import subprocess
from collections.abc import Sequence
from pathlib import Path

from backend.ingest.events import AudienceEvent
from backend.planning.models import ClipSegment
from backend.signals.reaction import chat_reaction_strength

SILENCE_CUT = 0.8   # 靜音段 ≥ 這個秒數才切（更短的乾等不值得切、且怕切到氣口）
PAD = 0.15          # 靜音兩端各留一點，避免切到字頭字尾
CHAT_KEEP = 0.5     # 靜音內聊天熱度 ≥ 這個值 → 保留（有內容的沉默）
NOISE_DB = -30      # 低於此音量視為靜音
DETECT_MIN = 0.5    # silencedetect 至少偵測這麼長的靜音

_SIL_START = re.compile(r"silence_start:\s*(-?[0-9.]+)")
_SIL_END = re.compile(r"silence_end:\s*(-?[0-9.]+)")


def detect_silences(
    video: Path, noise_db: int = NOISE_DB, min_d: float = DETECT_MIN
) -> list[tuple[float, float]]:
    """對音訊跑 silencedetect，回真實靜音段（來源時間）。檔案壞/ffmpeg 失敗回 []。"""
    try:
        out = subprocess.run(
            ["ffmpeg", "-nostats", "-loglevel", "info", "-i", str(video),
             "-af", f"silencedetect=n={noise_db}dB:d={min_d}", "-f", "null", "-"],
            capture_output=True, text=True,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode != 0:
        return []
    starts = [float(m) for m in _SIL_START.findall(out.stderr)]
    ends = [float(m) for m in _SIL_END.findall(out.stderr)]
    return [(s, e) for s, e in zip(starts, ends) if e > s]


def tighten_ranges(
    segments: Sequence[ClipSegment],
    silences: Sequence[tuple[float, float]],
    events: Sequence[AudienceEvent],
    duration_sec: float,
) -> list[list[tuple[float, float]]]:
    """回傳依輸入段落分組的去留白區間。每組 = 該段落挖掉真實靜音後的多個 [start, end]。"""
    groups: list[list[tuple[float, float]]] = []
    for seg in segments:
        s, e = seg.start, seg.end
        cuts: list[tuple[float, float]] = []
        for sil_s, sil_e in silences:
            a, b = max(s, sil_s), min(e, sil_e)
            if b - a < SILENCE_CUT:
                continue  # 太短，不切
            if chat_reaction_strength(events, duration_sec, a, b) >= CHAT_KEEP:
                continue  # 聊天在動 → 保留這段沉默
            rs, re_ = a + PAD, b - PAD  # 兩端留 PAD
            if re_ > rs:
                cuts.append((rs, re_))
        cuts.sort()
        pieces: list[tuple[float, float]] = []
        cursor = s
        for rs, re_ in cuts:
            if rs > cursor:
                pieces.append((cursor, rs))
            cursor = max(cursor, re_)
        if cursor < e:
            pieces.append((cursor, e))
        groups.append(pieces if pieces else [(s, e)])
    return groups
