"""ffmpeg 濾鏡鏈 → 等效的 CSS filter（前端即時預覽用）。

移植自 Clark 的 dcut/webedit/index.html:859 vfToCss()。

這是「近似」不是「等價」：色彩類的 filter 有合理的 CSS 對應，
幾何（crop/scale）與時間（setpts）類的沒有，一律略過。
前端拿它在 <video> 上做即時預覽，真正的成品仍由 ffmpeg 用原始的 vf 渲染。
"""

from __future__ import annotations

import math
import re

_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def _num(s: str) -> float:
    m = _NUM.search(s or "")
    return float(m.group(0)) if m else 0.0


def _split_args(arg: str) -> dict[str, str]:
    kv: dict[str, str] = {}
    for part in arg.split(":"):
        j = part.find("=")
        if j > 0:
            kv[part[:j].strip()] = part[j + 1 :].strip()
    return kv


def vf_to_css(vf: str) -> str:
    sat = con = bri = 1.0
    hue = sep = blur = 0.0
    inv = False

    for part in (vf or "").split(","):
        part = part.strip()
        if not part:
            continue
        eq = part.find("=")
        name = part if eq < 0 else part[:eq]
        kv = _split_args("" if eq < 0 else part[eq + 1 :])

        if name == "eq":
            if "saturation" in kv:
                sat *= _num(kv["saturation"])
            if "contrast" in kv:
                con *= _num(kv["contrast"])
            if "brightness" in kv:
                # ffmpeg 的 brightness 是加法偏移（-1..1），CSS 的是乘法
                bri *= 1.0 + _num(kv["brightness"])
        elif name == "colorbalance":
            rs = _num(kv.get("rs", "0"))
            gs = _num(kv.get("gs", "0"))
            bs = _num(kv.get("bs", "0"))
            if rs - bs > 0:
                sep += min(0.5, (rs - bs) * 1.4)
            hue += (bs - rs) * 70 + gs * 22
        elif name == "hue":
            if "s" in kv:
                sat *= _num(kv["s"])
            if "h" in kv:
                hue += _num(kv["h"])
            if "H" in kv:
                hue += _num(kv["H"]) * 180 / math.pi
        elif name == "curves":
            preset = kv.get("preset", "")
            if preset == "vintage":
                sep += 0.35
                con *= 1.03
                sat *= 0.9
            elif preset == "cross_process":
                sat *= 1.2
                con *= 1.1
                hue += -8
            elif "contrast" in preset:
                con *= 1.2
            elif preset == "lighter":
                bri *= 1.08
            elif preset == "darker":
                bri *= 0.92
        elif name == "colorchannelmixer":
            sep += 0.6
            sat *= 0.65
        elif name == "negate":
            inv = True
        elif name == "gblur":
            blur += min(4.0, _num(kv.get("sigma", "1")) * 0.6)
        # crop / scale / setpts / tblend / tmix / lagfun / vignette / noise …
        # 幾何、時間與紋理類：CSS filter 表達不了，略過

    out: list[str] = []
    if inv:
        out.append("invert(1)")
    if abs(sat - 1) > 0.005:
        out.append(f"saturate({sat:.3f})")
    if abs(con - 1) > 0.005:
        out.append(f"contrast({con:.3f})")
    if abs(bri - 1) > 0.005:
        out.append(f"brightness({bri:.3f})")
    if abs(hue) > 0.5:
        out.append(f"hue-rotate({hue:.1f}deg)")
    if sep > 0.01:
        out.append(f"sepia({min(1.0, sep):.3f})")
    if blur > 0.05:
        out.append(f"blur({blur:.1f}px)")

    return " ".join(out) if out else "none"
