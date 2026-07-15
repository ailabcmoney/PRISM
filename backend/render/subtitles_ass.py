"""Clip 的 text 軌 → .ass 字幕。

搬 Anri subtitle_builder 的三個技術：時間戳格式、控制碼轉義、inline 換色。
兩處不同（設計 §5.2）：
- 定位改用 \\pos()，吃前端 TextItem 的 x/y（Anri 是固定 bottom-center）。
- spans 用字元索引直接切（前端給的是 {start, length}，比 Anri 的詞級比對更精確）。

花字模板（templateId != null）本階段降級為純文字 + warning（3b 再接 HyperFrames）。
"""
from __future__ import annotations

from pathlib import Path

from backend.domain.clip import TextItem

PLAY_W, PLAY_H = 1080, 1920
FONT = "jf-openhuninn-2.1"

_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Sub,{font},60,&H00FFFFFF,&H00FFFFFF,&H00141414,&H7F000000,1,0,0,0,100,100,0,0,1,3,1,5,0,0,0,1
Style: Title,{font},84,&H00FFFFFF,&H00FFFFFF,&H00141414,&H7F000000,1,0,0,0,100,100,0,0,1,4,2,5,0,0,0,1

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


def _render_runs(text: str, spans: list) -> str:
    """把 text 依 spans 切成「一般 / 上色」段，上色段包 {\\c..\\b1}…{\\r}。"""
    marked = [False] * len(text)
    color_at: dict[int, str] = {}
    for sp in spans:
        for i in range(sp.start, min(sp.start + sp.length, len(text))):
            marked[i] = True
            color_at[i] = hex_to_ass_color(sp.color)
    out, i = [], 0
    while i < len(text):
        if marked[i]:
            j = i
            color = color_at[i]
            while j < len(text) and marked[j] and color_at[j] == color:
                j += 1
            out.append(f"{{\\c{color}\\b1}}{_esc(text[i:j])}{{\\r}}")
            i = j
        else:
            j = i
            while j < len(text) and not marked[j]:
                j += 1
            out.append(_esc(text[i:j]))
            i = j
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
        body = f"{{\\pos({x},{y})\\fad(80,80)}}" + _render_runs(item.text, item.spans)
        events.append(f"Dialogue: 0,{_ts(item.start)},{_ts(item.end)},{style},,0,0,0,,{body}")

    if not events:
        return None, warnings
    out_path.write_text(
        _HEADER.format(w=PLAY_W, h=PLAY_H, font=FONT) + "\n".join(events) + "\n",
        encoding="utf-8",
    )
    return out_path, warnings
