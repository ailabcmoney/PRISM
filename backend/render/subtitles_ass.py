"""Clip 的 text 軌 → .ass 字幕。

搬 Anri subtitle_builder 的三個技術：時間戳格式、控制碼轉義、inline 換色。
兩處不同（設計 §5.2）：
- 定位改用 \\pos()，吃前端 TextItem 的 x/y（Anri 是固定 bottom-center）。
- spans 用字元索引直接切（前端給的是 {start, length}，比 Anri 的詞級比對更精確）。

花字模板（templateId != null）本階段降級為純文字 + warning（3b 再接 HyperFrames）。
"""
from __future__ import annotations

import unicodedata
from pathlib import Path

from backend.domain.clip import TextItem

PLAY_W, PLAY_H = 1080, 1920
FONT = "jf-openhuninn-2.1"

SAFE_MARGIN_FRAC = 0.06


def _budget(font_px: int) -> float:
    """一行容得下的顯示寬度預算（單位：全形字數）。"""
    return PLAY_W * (1 - 2 * SAFE_MARGIN_FRAC) / font_px


def _wrap_breaks(text: str, budget: float) -> set[int]:
    """回傳要插 \\N 的字元索引（在該索引前換行）。全形字寬 1.0、半形 0.55。"""
    breaks: set[int] = set()
    w = 0.0
    for i, ch in enumerate(text):
        cw = 1.0 if unicodedata.east_asian_width(ch) in ("W", "F", "A") else 0.55
        if w + cw > budget and i > 0:
            breaks.add(i)
            w = 0.0
        w += cw
    return breaks

_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},60,&H00FFFFFF,&H00FFFFFF,&H00141414,&H7F000000,1,0,0,0,100,100,0,0,1,3,1,5,0,0,0,1
Style: Title,{font},84,&H00FFFFFF,&H00FFFFFF,&H00141414,&H7F000000,1,0,0,0,100,100,0,0,1,4,2,5,0,0,0,1
Style: Box,{font},60,&H00FFFFFF,&H00FFFFFF,&H00141414,&H7F000000,1,0,0,0,100,100,0,0,3,6,0,5,0,0,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def hex_to_ass_color(hex_rgb: str) -> str:
    """#RRGGBB → ASS &HBBGGRR（ASS 是 BGR 序）。"""
    h = hex_rgb.lstrip("#")
    rr, gg, bb = h[0:2], h[2:4], h[4:6]
    return f"&H{bb}{gg}{rr}"


def _ts(sec: float) -> str:
    cs = round(sec * 100)
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _esc(text: str) -> str:
    """半形 \\ { } 是 libass 控制碼 → 全形化；換行 → 空格。ASR 文字不可注入控制序列。"""
    return (text.replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", " "))


def _render_runs(text: str, spans: list, breaks: set[int], base_color: str) -> str:
    """逐字掃描：遇顏色變化或斷點就 flush；斷點插 \\N。

    每段都明確帶自己的 {\\c..}：沒被 span 蓋到的字用 base_color（整句的 item.style.color），
    被蓋到的用 span 色。不再用 {\\r} reset —— reset 會退回 Style 的 PrimaryColour（白），
    整句上色就會被吃掉，成品跟前端預覽不一致。
    """
    color_at: dict[int, str] = {}
    for sp in spans:
        if not sp.style.color:  # span 樣式沒指定顏色 → 用 base_color
            continue
        for i in range(sp.start, min(sp.start + sp.length, len(text))):
            color_at[i] = hex_to_ass_color(sp.style.color)

    out: list[str] = []
    buf: list[str] = []
    cur: str | None = None

    def flush() -> None:
        if not buf:
            return
        seg = _esc("".join(buf))
        out.append(f"{{\\c{cur or base_color}}}{seg}")
        buf.clear()

    for i, ch in enumerate(text):
        if i in breaks and buf:
            flush()
            out.append("\\N")  # \N 不經 _esc
        c = color_at.get(i)
        if c != cur:
            flush()
            cur = c
        buf.append(ch)
    flush()
    return "".join(out)


def build_ass_text(items: list[TextItem], out_path: Path) -> tuple[Path | None, list[str]]:
    warnings: list[str] = []
    events: list[str] = []
    for item in items:
        if item.end <= item.start:
            continue
        style = "Sub"
        if item.style.template_id is not None:
            style = "Title"
            warnings.append(
                f"文字「{item.text[:8]}」指定了花字模板 {item.style.template_id}，"
                f"本階段以純文字呈現（花字留待後續）"
            )
        x = round(PLAY_W * item.x / 100)
        y = round(PLAY_H * item.y / 100)
        # Effective size folds fontSize with the scale multiplier (前端是對整塊做
        # transform: scale)；用同一個值算斷行，成品行寬才跟預覽一致。
        font_px = max(1, round(item.style.font_size * item.style.scale / 100))
        breaks = _wrap_breaks(item.text, _budget(font_px))
        # Mirror the editor preview per item: size, weight/italic/strikethrough, shadow toggle,
        # fill colour (前端「顏色」控制項寫入 style.color) as the base, and — only when the item
        # sets a stroke — the outline; otherwise keep the Style's default outline so unstyled
        # subtitles stay readable over bright video.
        base_color = hex_to_ass_color(item.style.color)
        overrides = (
            f"\\pos({x},{y})\\fad(80,80)\\fs{font_px}"
            f"\\b{1 if item.style.bold else 0}\\i{1 if item.style.italic else 0}"
            f"\\s{1 if item.style.strikethrough else 0}"
        )
        if item.style.background is not None:
            # Solid box behind the text (前端的 background 色塊)。ASS 的不透明框走 BorderStyle=3
            # (Box style)：框色吃 OutlineColour，框的內縮吃 Outline 寬。這條路跟文字描邊互斥
            # —— 有底框時描邊被框取代（有實心底色時描邊本來也幾乎看不到）。\4c 一併設，避免
            # 個別 renderer 用 BackColour 上框色。padding 依字級縮放，貼近前端的 padding。
            style = "Box"
            box = hex_to_ass_color(item.style.background)
            pad = max(4, round(font_px * 0.12))
            overrides += f"\\3c{box}\\4c{box}\\bord{pad}\\shad0"
        else:
            if not item.style.shadow:
                overrides += "\\shad0"
            if item.style.stroke_width > 0:
                overrides += f"\\3c{hex_to_ass_color(item.style.stroke_color)}\\bord{item.style.stroke_width}"
        body = f"{{{overrides}}}" + _render_runs(item.text, item.spans, breaks, base_color)
        events.append(f"Dialogue: 0,{_ts(item.start)},{_ts(item.end)},{style},,0,0,0,,{body}")

    if not events:
        return None, warnings
    out_path.write_text(
        _HEADER.format(w=PLAY_W, h=PLAY_H, font=FONT) + "\n".join(events) + "\n",
        encoding="utf-8",
    )
    return out_path, warnings
