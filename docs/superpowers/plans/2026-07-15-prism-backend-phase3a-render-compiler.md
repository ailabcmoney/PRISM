# PRISM 後端重做 Phase 3a：Render Compiler（ffmpeg-only）— 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把多軌 `Clip` 編譯成一支可播的 9:16 mp4，並接上 HTTP：`POST /api/clips/{id}/render` → 持久 render job → `GET /api/clips/{id}/video`。這一階段**只用 ffmpeg**，花字模板（HyperFrames）暫以純文字 ASS 呈現並回 warning，留給 3b。

**Architecture:** 兩趟。Pass 1 逐段 `-ss/-t` 切出、統一編碼、`concat -c copy` 拼成 master（搬 Anri 的 `_cut_and_concat`，最穩）。Pass 2 單一 `filter_complex` 風格化：畫布 → 濾鏡（in-place 鏈式）→ vfx（`split+overlay+enable` 時間閘）→ 貼圖（PNG overlay）→ 字幕（ASS burn）→ 音訊 loudnorm。**Pass 2 失敗即輸出 Pass 1 的 master + warning —— demo 永遠有片可播（設計 §9）。**

**Tech Stack:** ffmpeg（homebrew-ffmpeg 版，含 libass/libfreetype，實測 `ass`/`subtitles`/`drawtext`/`overlay` 都在）、libass ASS 字幕、Phase 2b 的 SQLite job queue。

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-backend-rebuild-design.md`（§5 render compiler、§9 錯誤降級）
**前置：** Phase 1/2a/2b 已合併進 main。`backend.domain.clip.*`、`backend.catalog.*`、`backend.store.repo.Repo`、`backend.jobs.worker.JobWorker` 都可用。

## Global Constraints

- **只用 ffmpeg**（設計 §5）。花字模板（`templateId != null`）暫降級為純文字 ASS + warning（3b 再接 HyperFrames）。
- **硬不變量**：`programDuration = Σ(srcEnd − srcStart)`。轉場只在段落邊界內做（fade），不吃時間。`transitionOut` 為 **推移／縮放** → 降級為淡入淡出 + warning（設計 §8.2）；`null` → 硬切；**淡入淡出** → fade。
- **來源已是 1080×1920 直式** → 畫布 pass through（設計 §5.0）。但保留「非直式 → fit + 模糊補邊」分支（搬 Anri）以免日後餵橫式素材直接壞。
- **疊加順序**：`tracks[0]` 是螢幕最上層（前端型別註解）→ compiler 由下而上：畫布 → filter → vfx → sticker → text（設計 §5.2）。
- **所有降級都是 machine-readable warning**，隨 render job 回傳，不可靜默（設計 §9）。
- **不做 BGM**（設計 §13）。音訊只做 `loudnorm=I=-16:TP=-1.5:LRA=11`。
- **`build_*` 一律純函式**（設計 §10：Clark 最好的設計決定）。ffmpeg 指令與 filter_complex 的組字串邏輯必須無副作用、可單測。
- **未知 catalog id → 忽略該 item 並回 warning**，不可讓 `next()`/`KeyError` 變成 500（設計 §9）。
- CJK 字型 `assets/fonts/jf-openhuninn-2.1.ttf` 已 vendored；ASS burn 用 `subtitles=...:fontsdir='<assets>/fonts'`。

## File Structure

```
backend/
  render/
    __init__.py
    models.py          RenderResult（output_path / warnings）
    probe.py           probe_dimensions / probe_duration（ffprobe）
    assets.py          catalog id → vf 字串 / png 路徑；未知 id → None
    concat.py          Pass 1：segment_cut_cmd（純）+ cut_and_concat（runner）+ 轉場降級
    subtitles_ass.py   Clip 的 text 軌 → .ass（\pos 定位、spans → inline 換色）純函式
    filtergraph.py     Pass 2：build_style_filtergraph（★ 核心純函式）
    compiler.py        compile_clip：Clip + 來源 → mp4（跑 ffmpeg、Pass 2 失敗降級）
  jobs/
    render.py          make_render_handler（render job 內容）
scripts/
  render.py            CLI：clips.json + 來源 → mp4
tests/
  test_render_assets.py
  test_render_concat.py
  test_render_subtitles_ass.py
  test_render_filtergraph.py   ★ 核心
  test_render_compiler.py      整合（真 ffmpeg，tiny.mp4）
  test_api_render.py           HTTP e2e
```

---

### Task 1: probe + 素材解析

**Files:**
- Create: `backend/render/__init__.py`、`backend/render/models.py`、`backend/render/probe.py`、`backend/render/assets.py`
- Create: `tests/test_render_assets.py`

**Interfaces:**
- Produces:
  - `RenderResult`：`output_path: Path`、`warnings: list[str]`
  - `probe_dimensions(video: Path) -> tuple[int, int]`
  - `probe_duration(video: Path) -> float`
  - `resolve_filter(filter_id: str) -> tuple[str, bool] | None` —（vf, needs_overlay）；未知回 None
  - `resolve_vfx(effect_id: str, intensity: float) -> str | None`
  - `resolve_sticker_path(asset_id: str) -> Path | None`

- [ ] **Step 1: 寫測試**

```python
# tests/test_render_assets.py
from pathlib import Path

from backend.render.assets import resolve_filter, resolve_sticker_path, resolve_vfx


def test_known_filter_resolves_to_portrait_vf():
    vf, needs_overlay = resolve_filter("color-01-vivid")
    assert vf.startswith("eq=")
    assert "1920:1080" not in vf  # 已轉正
    assert needs_overlay is False


def test_unknown_filter_returns_none():
    assert resolve_filter("filter-does-not-exist") is None


def test_vfx_resolves_with_intensity():
    vf = resolve_vfx("vfx-shake", 100.0)
    assert "crop=" in vf and "1080:1920" in vf


def test_unknown_vfx_returns_none():
    assert resolve_vfx("vfx-nope", 100.0) is None


def test_sticker_path_resolves_to_a_real_png():
    p = resolve_sticker_path("laugh_tears")
    assert p is not None and p.exists() and p.suffix == ".png"


def test_unknown_sticker_returns_none():
    assert resolve_sticker_path("st-nope") is None
```

- [ ] **Step 2: 跑測試確認失敗** → `ModuleNotFoundError`

- [ ] **Step 3: 實作 models.py**

```python
# backend/render/models.py
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RenderResult:
    output_path: Path
    warnings: list[str] = field(default_factory=list)
```

- [ ] **Step 4: 實作 probe.py**

```python
# backend/render/probe.py
from __future__ import annotations

import subprocess
from pathlib import Path


def _ffprobe(video: Path, entries: str) -> str:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", entries, "-of", "csv=p=0:s=x", str(video)],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def probe_dimensions(video: Path) -> tuple[int, int]:
    w, h = _ffprobe(video, "stream=width,height").split("x")
    return int(w), int(h)


def probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())
```

- [ ] **Step 5: 實作 assets.py**

```python
# backend/render/assets.py
"""catalog id → render 需要的 vf 字串 / 素材路徑。

一律「未知 id → None」，由呼叫端忽略該 item 並回 warning（設計 §9），
不讓 KeyError 變成 500。
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from backend.catalog.filters import load_filters
from backend.catalog.stickers import load_stickers
from backend.catalog.vfx import vfx_vf
from backend.config import get_settings


@lru_cache
def _filter_index() -> dict[str, tuple[str, bool]]:
    return {f.id: (f.vf, f.needs_overlay) for f in load_filters()}


def resolve_filter(filter_id: str) -> tuple[str, bool] | None:
    """回 (vf, needs_overlay)；未知回 None。"""
    return _filter_index().get(filter_id)


def resolve_vfx(effect_id: str, intensity: float) -> str | None:
    try:
        return vfx_vf(effect_id, intensity)
    except KeyError:
        return None


@lru_cache
def _sticker_index() -> dict[str, str]:
    # StickerAsset.image_url 形如 "/assets/<file>"；轉成 assets_dir 下的實體路徑
    return {s.id: s.image_url for s in load_stickers()}


def resolve_sticker_path(asset_id: str) -> Path | None:
    url = _sticker_index().get(asset_id)
    if url is None:
        return None
    settings = get_settings()
    rel = url.removeprefix("/assets/")
    path = settings.assets_dir / rel
    return path if path.exists() else None
```

- [ ] **Step 6: 跑測試確認通過** → 6 passed

- [ ] **Step 7: Commit**

```bash
git add backend/render/__init__.py backend/render/models.py backend/render/probe.py \
        backend/render/assets.py tests/test_render_assets.py
git commit -m "feat(render): probe + catalog asset resolution

未知 id 一律回 None，由呼叫端忽略並回 warning（不讓 KeyError 變 500）。"
```

---

### Task 2: Pass 1 — 切段拼接 + 轉場降級

搬 Anri 的 `_cut_and_concat`：逐段 `-ss srcStart -t dur` 切出、統一 `V_ARGS` 重編碼（讓 `concat -c copy` 合法）、內部接點加 fade。

**Files:**
- Create: `backend/render/concat.py`
- Create: `tests/test_render_concat.py`

**Interfaces:**
- Consumes: `backend.domain.clip.VideoSegment`
- Produces:
  - `V_ARGS: list[str]`、`FADE_D = 0.3`
  - `plan_transitions(segments) -> tuple[list[tuple[bool, bool]], list[str]]`：每段 (fade_in, fade_out) + 降級 warnings
  - `segment_cut_cmd(source, seg, out_path, *, fade_in, fade_out) -> list[str]`（純）
  - `cut_and_concat(source, segments, workdir) -> tuple[Path, list[str]]`（runner，回 master.mp4 + 轉場降級 warnings）

- [ ] **Step 1: 寫測試（純函式部分）**

```python
# tests/test_render_concat.py
from pathlib import Path

from backend.domain.clip import VideoSegment
from backend.render.concat import plan_transitions, segment_cut_cmd


def _seg(i, s, e, trans=None):
    return VideoSegment(id=f"s{i}", src_start=s, src_end=e, transition_out=trans)


def test_cut_cmd_uses_input_seek_and_duration():
    cmd = segment_cut_cmd("src.mp4", _seg(0, 10.0, 18.0), "out.mp4", fade_in=False, fade_out=False)
    assert cmd[:2] == ["ffmpeg", "-y"]
    assert "-ss" in cmd and "10.0" in cmd
    assert "-t" in cmd and "8.0" in cmd  # srcEnd - srcStart
    assert cmd[-1] == "out.mp4"


def test_cut_cmd_adds_fade_when_requested():
    cmd = segment_cut_cmd("s.mp4", _seg(0, 0.0, 10.0), "o.mp4", fade_in=True, fade_out=True)
    vf = cmd[cmd.index("-vf") + 1]
    assert "fade=t=in" in vf and "fade=t=out" in vf


def test_hard_cut_has_no_fade():
    """transitionOut=None → 硬切，段落之間不 fade。"""
    fades, warns = plan_transitions([_seg(0, 0, 10, None), _seg(1, 20, 30, None)])
    assert fades == [(False, False), (False, False)]
    assert warns == []


def test_fade_transition():
    """淡入淡出：前段尾 fade_out + 後段頭 fade_in。"""
    fades, warns = plan_transitions([_seg(0, 0, 10, "淡入淡出"), _seg(1, 20, 30, None)])
    assert fades[0][1] is True  # 第一段 fade_out
    assert fades[1][0] is True  # 第二段 fade_in
    assert warns == []


def test_push_transition_degrades_to_fade_with_warning():
    """推移／縮放 → 降級為淡入淡出並回 warning（設計 §8.2，xfade 會吃時間破壞不變量）。"""
    fades, warns = plan_transitions([_seg(0, 0, 10, "推移"), _seg(1, 20, 30, None)])
    assert fades[0][1] is True  # 仍 fade（降級）
    assert any("推移" in w or "降級" in w for w in warns)
```

- [ ] **Step 2: 跑測試確認失敗** → `ModuleNotFoundError`

- [ ] **Step 3: 實作 concat.py**

```python
# backend/render/concat.py
"""Pass 1：切段拼接。搬自 Anri 的 backend/providers/ffmpeg_renderer.py:_cut_and_concat。

每段用 input-seek（-ss 在 -i 前）+ -t，統一 V_ARGS 重編碼，讓 concat -c copy 合法；
內部接點加 0.3s fade。轉場只在段落邊界內做，不吃時間（設計 §4 硬不變量）。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from backend.domain.clip import VideoSegment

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
            segment_cut_cmd(source, seg, str(part), fade_in=fi, fade_out=fo),
            check=True, capture_output=True,
        )
        parts.append(part)

    listfile = workdir / "concat.txt"
    listfile.write_text(
        "".join(f"file '{p.resolve().as_posix()}'\n" for p in parts), encoding="utf-8"
    )
    master = workdir / "master.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", str(listfile), "-c", "copy", "-movflags", "+faststart", str(master)],
        check=True, capture_output=True,
    )
    return master, warnings
```

- [ ] **Step 4: 跑純函式測試確認通過** → 5 passed

- [ ] **Step 5: 整合驗證（真的切一支）**

```bash
uv run python -c "
from pathlib import Path
from backend.domain.clip import VideoSegment
from backend.render.concat import cut_and_concat
import tempfile
segs = [VideoSegment(id='s0', src_start=0.2, src_end=0.6)]
with tempfile.TemporaryDirectory() as td:
    master, warns = cut_and_concat('tests/fixtures/tiny.mp4', segs, Path(td))
    import subprocess
    dur = subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(master)], capture_output=True, text=True).stdout.strip()
    print('master duration:', dur, '(應約 0.4)')
"
```

Expected: 約 0.4s

- [ ] **Step 6: Commit**

```bash
git add backend/render/concat.py tests/test_render_concat.py
git commit -m "feat(render): pass 1 cut + concat with transition degradation

搬 Anri 的 _cut_and_concat：input-seek + 統一 V_ARGS 重編碼 + concat -c copy。
推移／縮放轉場會吃時間破壞不變量 → 降級為淡入淡出並回 warning（設計 §8.2）。"
```

---

### Task 3: ASS 字幕（從 Clip 的 text 軌）

搬 Anri 的 ASS 技術（escaping、timestamp、inline `{\c&H..&}` 換色），但**定位改用 `\pos()` 吃前端的 x/y**（設計 §5.2），spans 用字元索引（比 Anri 的詞級比對更精確）。

**Files:**
- Create: `backend/render/subtitles_ass.py`
- Create: `tests/test_render_subtitles_ass.py`

**Interfaces:**
- Consumes: `backend.domain.clip.TextItem`
- Produces:
  - `hex_to_ass_color(hex_rgb: str) -> str`（`#RRGGBB` → `&HBBGGRR`）
  - `build_ass_text(items: list[TextItem], out_path: Path) -> tuple[Path | None, list[str]]`
    - 無可用 item → (None, warnings)
    - `templateId != null` → 降級為純文字（大字、上移）+ warning

- [ ] **Step 1: 寫測試**

```python
# tests/test_render_subtitles_ass.py
from pathlib import Path

from backend.domain.clip import TextItem, TextSpan, TextStyle
from backend.render.subtitles_ass import build_ass_text, hex_to_ass_color


def _sub(id, start, end, text, x=50.0, y=85.0, template=None, spans=None):
    return TextItem(id=id, kind="text", start=start, end=end, text=text, x=x, y=y,
                    style=TextStyle(template_id=template),
                    spans=spans or [])


def test_hex_to_ass_reverses_rgb_to_bgr():
    # #RRGGBB=ffd93d → ASS 是 BGR 序 → &HBBGGRR=3dd9ff
    assert hex_to_ass_color("#ffd93d") == "&H3dd9ff"


def test_build_ass_positions_with_pos(tmp_path):
    path, warns = build_ass_text([_sub("a", 0.0, 2.0, "哈囉", x=50.0, y=85.0)], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "\\pos(540,1632)" in body  # x=50%*1080=540, y=85%*1920=1632
    assert "Dialogue:" in body
    assert "0:00:00.00" in body and "0:00:02.00" in body


def test_spans_become_inline_color(tmp_path):
    item = _sub("a", 0.0, 2.0, "這句超扯的", spans=[TextSpan(start=2, length=2, color="#ffd93d")])
    path, _ = build_ass_text([item], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "&H3dd9ff" in body       # 「超扯」被上色
    assert "{\\r}" in body          # 上色後 reset


def test_control_chars_are_escaped(tmp_path):
    item = _sub("a", 0.0, 2.0, "大{括號}與\\反斜線")
    path, _ = build_ass_text([item], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "{括號}" not in body  # 半形大括號會被 libass 當控制碼 → 必須轉義/全形化


def test_fancy_template_degrades_to_plain_with_warning(tmp_path):
    item = _sub("t", 0.0, 3.0, "大標題", template="baofxiao-01-slam")
    path, warns = build_ass_text([item], tmp_path / "s.ass")
    assert path is not None  # 仍以純文字呈現
    assert any("花字" in w or "模板" in w for w in warns)


def test_no_items_returns_none(tmp_path):
    path, warns = build_ass_text([], tmp_path / "s.ass")
    assert path is None
```

- [ ] **Step 2: 跑測試確認失敗** → `ModuleNotFoundError`

- [ ] **Step 3: 實作 subtitles_ass.py**

```python
# backend/render/subtitles_ass.py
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
```

- [ ] **Step 4: 跑測試確認通過** → 7 passed

- [ ] **Step 5: Commit**

```bash
git add backend/render/subtitles_ass.py tests/test_render_subtitles_ass.py
git commit -m "feat(render): ASS subtitles from the clip text track

搬 Anri 的 escaping/timestamp/inline 換色技術；定位改用 \\pos() 吃前端 x/y、
spans 用字元索引直接切。花字模板本階段降級為純文字 + warning。"
```

---

### Task 4: ★ Pass 2 — filter_complex 組裝（核心純函式）

這是整個 compiler 的核心，也是最該純函式化、最該單測的一塊（設計 §10）。

**Files:**
- Create: `backend/render/filtergraph.py`
- Create: `tests/test_render_filtergraph.py`

**Interfaces:**
- Consumes: `backend.domain.clip.Clip`、Task 1 的 resolvers
- Produces:
  - `StickerInput`：`item: StickerItem`、`path: Path`（Pass 2 的額外 -i 輸入）
  - `build_style_filtergraph(clip, canvas_wh, ass_path, sticker_inputs, fonts_dir) -> tuple[str, str, str, list[str]]`
    - 回 `(filter_complex, vlabel, alabel, warnings)`：video/audio 的 map 標籤 + warnings
    - **純函式**，不碰檔案系統（sticker 路徑已由呼叫端解析好）

- [ ] **Step 1: 寫測試**

```python
# tests/test_render_filtergraph.py
from pathlib import Path

from backend.domain.clip import (
    Clip, FilterItem, StickerItem, TextItem, TextStyle, Track, VfxItem, VideoSegment,
)
from backend.render.filtergraph import StickerInput, build_style_filtergraph


def _clip(tracks):
    return Clip(id="c", session_id="s", title="t",
                segments=[VideoSegment(id="v", src_start=0.0, src_end=10.0)], tracks=tracks)


def _fc(clip, canvas=(1080, 1920), ass=None, stickers=()):
    return build_style_filtergraph(clip, canvas, ass, list(stickers), Path("assets/fonts"))


def test_portrait_source_passes_through_canvas():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fc, v, a, warns = _fc(clip)
    assert "gblur" not in fc  # 1080x1920 → 不需要模糊補邊
    assert "loudnorm=I=-16:TP=-1.5:LRA=11" in fc


def test_landscape_source_gets_fit_and_blur_pad():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fc, *_ = _fc(clip, canvas=(1920, 1080))
    assert "gblur=sigma=18" in fc  # fit + 模糊補邊


def test_full_clip_filter_is_chained_in_place():
    clip = _clip([Track(id="f", kind="filter",
                        items=[FilterItem(id="fl", kind="filter", start=0.0, end=10.0,
                                          filter_id="color-01-vivid")])])
    fc, *_ = _fc(clip)
    assert "eq=" in fc            # 濾鏡 vf 進了 chain
    assert "split" not in fc.split("loudnorm")[0]  # 全片濾鏡直接鏈，不 split


def test_unknown_filter_is_skipped_with_warning():
    clip = _clip([Track(id="f", kind="filter",
                        items=[FilterItem(id="fl", kind="filter", start=0.0, end=10.0,
                                          filter_id="color-nope")])])
    fc, v, a, warns = _fc(clip)
    assert any("color-nope" in w for w in warns)


def test_vfx_is_time_gated_via_split_overlay():
    clip = _clip([
        Track(id="x", kind="vfx", items=[VfxItem(id="vx", kind="vfx", start=2.0, end=4.0,
                                                 effect_id="vfx-shake", intensity=100.0)]),
        Track(id="f", kind="filter", items=[]),
    ])
    fc, *_ = _fc(clip)
    assert "split" in fc and "overlay" in fc
    assert "enable='between(t,2.0,4.0)'" in fc


def test_sticker_becomes_an_overlay_input():
    item = StickerItem(id="st", kind="sticker", start=1.0, end=3.0, asset_id="laugh_tears",
                       x=50.0, y=40.0, scale=100.0)
    clip = _clip([
        Track(id="st", kind="sticker", items=[item]),
        Track(id="f", kind="filter", items=[]),
    ])
    fc, v, a, warns = _fc(clip, stickers=[StickerInput(item=item, path=Path("laugh.png"))])
    assert "overlay=" in fc
    assert "eof_action=repeat" in fc
    assert "enable='between(t,1.0,3.0)'" in fc


def test_subtitles_are_burned_when_ass_present():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fc, *_ = _fc(clip, ass=Path("/tmp/x.ass"))
    assert "subtitles=" in fc and "fontsdir=" in fc


def test_layer_order_filter_below_text():
    """疊加順序：畫布 → filter → vfx → sticker → 字幕（設計 §5.2）。字幕在濾鏡之後。"""
    clip = _clip([
        Track(id="f", kind="filter", items=[FilterItem(id="fl", kind="filter", start=0.0, end=10.0,
                                                       filter_id="color-01-vivid")]),
    ])
    fc, *_ = _fc(clip, ass=Path("/tmp/x.ass"))
    assert fc.index("eq=") < fc.index("subtitles=")
```

- [ ] **Step 2: 跑測試確認失敗** → `ModuleNotFoundError`

- [ ] **Step 3: 實作 filtergraph.py**

```python
# backend/render/filtergraph.py
"""Pass 2：把多軌 Clip 組成單一 filter_complex。純函式。

疊加順序（設計 §5.2，tracks[0] 是最上層 → 由下而上）：
    畫布 → filter 軌 → vfx 軌 → sticker 軌 → 字幕(ASS) → 音訊 loudnorm

時間閘的統一手法：任何「有起訖的 in-place 效果」（vfx、或非全片的濾鏡塊）都用
    [cur]split[keep][fx];[fx]<vf>[fxed];[keep][fxed]overlay=enable='between(t,s,e)'[out]
—— 由 overlay 的 enable 做閘，跟濾鏡本身支不支援 timeline 無關（連 crop/scale 都能閘）。
全片濾鏡則直接鏈進 chain（不需要閘、也省一次 split 的計算）。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.domain.clip import Clip, FilterItem, StickerItem, VfxItem
from backend.render.assets import resolve_filter, resolve_vfx

CANVAS_W, CANVAS_H = 1080, 1920


@dataclass(frozen=True)
class StickerInput:
    item: StickerItem
    path: Path


def _track(clip: Clip, kind: str):
    for t in clip.tracks:
        if t.kind == kind:
            return t.items
    return []


def _covers_full_clip(item, total: float) -> bool:
    return item.start <= 0.05 and item.end >= total - 0.05


def build_style_filtergraph(
    clip: Clip,
    canvas_wh: tuple[int, int],
    ass_path: Path | None,
    sticker_inputs: list[StickerInput],
    fonts_dir: Path,
) -> tuple[str, str, str, list[str]]:
    total = clip.program_duration()
    warnings: list[str] = []
    fc: list[str] = []
    n = 0

    def nxt() -> str:
        nonlocal n
        n += 1
        return f"v{n}"

    # ── 1. 畫布 ────────────────────────────────────────────
    sw, sh = canvas_wh
    cur = "0:v"
    if (sw, sh) == (CANVAS_W, CANVAS_H):
        lbl = nxt()
        fc.append(f"[{cur}]setsar=1[{lbl}]")  # 直式來源直接 pass through
        cur = lbl
    else:
        # fit + 模糊補邊（搬 Anri）；非直式來源才走這條
        fit = min(CANVAS_W / sw, CANVAS_H / sh)
        fw, fh = round(sw * fit), round(sh * fit)
        fx0, fy0 = (CANVAS_W - fw) // 2, (CANVAS_H - fh) // 2
        lbl = nxt()
        fc.append(
            f"[{cur}]split=2[bga][fga];"
            f"[bga]scale={CANVAS_W}:{CANVAS_H}:force_original_aspect_ratio=increase,"
            f"crop={CANVAS_W}:{CANVAS_H},gblur=sigma=18[bgb];"
            f"[fga]scale={fw}:{fh}[fgs];"
            f"[bgb][fgs]overlay={fx0}:{fy0},setsar=1[{lbl}]"
        )
        cur = lbl

    def gate(vf: str, start: float, end: float) -> None:
        """時間閘：split → 套 vf → overlay(enable)。"""
        nonlocal cur
        keep, fx, fxed, out = nxt(), nxt(), nxt(), nxt()
        fc.append(
            f"[{cur}]split[{keep}][{fx}];[{fx}]{vf}[{fxed}];"
            f"[{keep}][{fxed}]overlay=enable='between(t,{start},{end})'[{out}]"
        )
        cur = out

    # ── 2. filter 軌 ───────────────────────────────────────
    for item in _track(clip, "filter"):
        assert isinstance(item, FilterItem)
        resolved = resolve_filter(item.filter_id)
        if resolved is None:
            warnings.append(f"未知濾鏡 {item.filter_id}，已略過")
            continue
        vf, _needs_overlay = resolved
        if _covers_full_clip(item, total):
            lbl = nxt()
            fc.append(f"[{cur}]{vf}[{lbl}]")
            cur = lbl
        else:
            gate(vf, item.start, item.end)

    # ── 3. vfx 軌 ──────────────────────────────────────────
    for item in _track(clip, "vfx"):
        assert isinstance(item, VfxItem)
        vf = resolve_vfx(item.effect_id, item.intensity)
        if vf is None:
            warnings.append(f"未知特效 {item.effect_id}，已略過")
            continue
        gate(vf, item.start, item.end)

    # ── 4. sticker 軌（額外輸入 1..N）──────────────────────
    for idx, si in enumerate(sticker_inputs, start=1):
        item = si.item
        st_lbl, out = nxt(), nxt()
        s = item.scale / 100.0
        # x/y 是 0..100% 的中心點；overlay 錨點換算成左上角
        xexpr = f"{CANVAS_W}*{item.x / 100:.4f}-w/2"
        yexpr = f"{CANVAS_H}*{item.y / 100:.4f}-h/2"
        fc.append(
            f"[{idx}:v]scale=trunc(iw*{s:.3f}):-1[{st_lbl}];"
            f"[{cur}][{st_lbl}]overlay=x={xexpr}:y={yexpr}:eof_action=repeat"
            f":enable='between(t,{item.start},{item.end})'[{out}]"
        )
        cur = out

    # ── 5. 字幕（ASS burn）─────────────────────────────────
    if ass_path is not None:
        lbl = nxt()
        ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
        fonts = str(fonts_dir).replace("\\", "/").replace(":", "\\:")
        fc.append(f"[{cur}]subtitles=filename='{ass}':fontsdir='{fonts}'[{lbl}]")
        cur = lbl

    # ── 6. 音訊 loudnorm（不做 BGM）────────────────────────
    fc.append("[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]")

    return ";".join(fc), cur, "aout", warnings
```

- [ ] **Step 4: 跑測試確認通過** → 8 passed

- [ ] **Step 5: Commit**

```bash
git add backend/render/filtergraph.py tests/test_render_filtergraph.py
git commit -m "feat(render): pass 2 filter_complex builder (pure)

畫布→filter→vfx→sticker→字幕→loudnorm，由下而上疊（設計 §5.2）。時間閘統一用
split+overlay(enable)，連不支援 timeline 的 crop/scale 也能閘。未知 id 略過並回 warning。"
```

---

### Task 5: Compiler orchestrator + CLI

**Files:**
- Create: `backend/render/compiler.py`、`scripts/render.py`
- Create: `tests/test_render_compiler.py`

**Interfaces:**
- Produces:
  - `compile_clip(clip, source_video, out_path, workdir) -> RenderResult`
  - Pass 2 失敗 → 以 Pass 1 的 master 作為成品 + warning（設計 §9）

- [ ] **Step 1: 寫整合測試（真 ffmpeg，tiny.mp4）**

```python
# tests/test_render_compiler.py
from pathlib import Path

import pytest

from backend.domain.clip import (
    Clip, FilterItem, StickerItem, TextItem, TextStyle, TextSpan, Track, VfxItem, VideoSegment,
)
from backend.render.compiler import compile_clip
from backend.render.probe import probe_dimensions, probe_duration

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def _rich_clip():
    # tiny.mp4 是 1s；用兩小段（各 0.4s）湊出成品，掛上四軌各一個 item
    segs = [VideoSegment(id="s0", src_start=0.1, src_end=0.5, transition_out="淡入淡出"),
            VideoSegment(id="s1", src_start=0.5, src_end=0.9)]
    return Clip(id="c1", session_id="sess1", title="測試",
                segments=segs,
                tracks=[
                    Track(id="text", kind="text", items=[
                        TextItem(id="sub", kind="text", start=0.0, end=0.7, text="哈囉超扯",
                                 x=50.0, y=85.0, style=TextStyle(template_id=None),
                                 spans=[TextSpan(start=2, length=2, color="#ffd93d")])]),
                    Track(id="stk", kind="sticker", items=[
                        StickerItem(id="s", kind="sticker", start=0.1, end=0.6,
                                    asset_id="laugh_tears", x=50.0, y=40.0, scale=100.0)]),
                    Track(id="vfx", kind="vfx", items=[
                        VfxItem(id="v", kind="vfx", start=0.2, end=0.5,
                                effect_id="vfx-flash", intensity=100.0)]),
                    Track(id="flt", kind="filter", items=[
                        FilterItem(id="f", kind="filter", start=0.0, end=0.8,
                                   filter_id="color-01-vivid")]),
                ])


def test_compile_produces_a_portrait_mp4(tmp_path):
    out = tmp_path / "out.mp4"
    result = compile_clip(_rich_clip(), TINY, out, tmp_path / "work")
    assert result.output_path.exists()
    assert probe_dimensions(out) == (1080, 1920)
    # 成品時長 ≈ programDuration（0.4 + 0.4 = 0.8）
    assert probe_duration(out) == pytest.approx(0.8, abs=0.2)


def test_unknown_asset_ids_degrade_but_still_render(tmp_path):
    clip = _rich_clip()
    clip.tracks[3].items[0] = FilterItem(id="f", kind="filter", start=0.0, end=0.8,
                                         filter_id="color-does-not-exist")
    out = tmp_path / "out.mp4"
    result = compile_clip(clip, TINY, out, tmp_path / "work")
    assert out.exists()  # 仍出片
    assert any("color-does-not-exist" in w for w in result.warnings)
```

- [ ] **Step 2: 實作 compiler.py**

```python
# backend/render/compiler.py
"""Clip + 來源影片 → 9:16 mp4。

Pass 1（切拼）→ 建 ASS → 解析貼圖輸入 → Pass 2（風格化）。
Pass 2 失敗即以 Pass 1 的 master 作為成品輸出並記 warning —— demo 永遠有片可播（設計 §9）。
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from backend.config import get_settings
from backend.domain.clip import Clip, StickerItem
from backend.render.assets import resolve_sticker_path
from backend.render.concat import V_ARGS, cut_and_concat
from backend.render.filtergraph import StickerInput, build_style_filtergraph
from backend.render.models import RenderResult
from backend.render.probe import probe_dimensions
from backend.render.subtitles_ass import build_ass_text


def _text_items(clip: Clip):
    for t in clip.tracks:
        if t.kind == "text":
            return t.items
    return []


def _sticker_inputs(clip: Clip, warnings: list[str]) -> list[StickerInput]:
    out: list[StickerInput] = []
    for t in clip.tracks:
        if t.kind != "sticker":
            continue
        for item in t.items:
            assert isinstance(item, StickerItem)
            path = resolve_sticker_path(item.asset_id)
            if path is None:
                warnings.append(f"未知貼圖 {item.asset_id}，已略過")
                continue
            out.append(StickerInput(item=item, path=path))
    return out


def compile_clip(clip: Clip, source_video: Path, out_path: Path, workdir: Path) -> RenderResult:
    workdir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    warnings: list[str] = []

    # Pass 1：切拼
    master, concat_warns = cut_and_concat(str(source_video), clip.segments, workdir)
    warnings += concat_warns

    # ASS 字幕
    ass_path, ass_warns = build_ass_text(_text_items(clip), workdir / "subs.ass")
    warnings += ass_warns

    # 貼圖輸入
    stickers = _sticker_inputs(clip, warnings)

    # Pass 2：風格化
    canvas = probe_dimensions(master)
    fonts_dir = settings.assets_dir / "fonts"
    fc, vlabel, alabel, fc_warns = build_style_filtergraph(
        clip, canvas, ass_path, stickers, fonts_dir
    )
    warnings += fc_warns

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(master)]
    for si in stickers:
        cmd += ["-i", str(si.path)]
    cmd += ["-filter_complex", fc, "-map", f"[{vlabel}]", "-map", f"[{alabel}]",
            *V_ARGS, "-movflags", "+faststart", str(out_path)]

    try:
        subprocess.run(cmd, check=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        # Pass 2 失敗 → 退回 Pass 1 的 master（demo 永遠有片可播，設計 §9）
        stderr = exc.stderr.decode("utf-8", "replace")[-500:] if exc.stderr else ""
        warnings.append(f"風格化（Pass 2）失敗，已輸出未風格化的成品。ffmpeg: {stderr}")
        shutil.copy(master, out_path)

    return RenderResult(output_path=out_path, warnings=warnings)
```

- [ ] **Step 3: 跑整合測試** → 2 passed（第一次會真的跑 ffmpeg）

- [ ] **Step 4: 寫 CLI**

```python
# scripts/render.py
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
```

- [ ] **Step 5: Commit**

```bash
git add backend/render/compiler.py scripts/render.py tests/test_render_compiler.py
git commit -m "feat(render): compiler orchestrator + CLI

Pass 1 切拼 → ASS → Pass 2 風格化。Pass 2 失敗即輸出 Pass 1 的 master + warning
（demo 永遠有片可播，設計 §9）。整合測試用 tiny.mp4 實跑 ffmpeg 驗證 1080x1920。"
```

---

### Task 6: HTTP — render job + 端點

**Files:**
- Create: `backend/jobs/render.py`
- Modify: `backend/store/db.py`（jobs 加 `clip_id` 欄位）、`backend/store/repo.py`（`get_clip` / render job 帶 clip_id）、`backend/config.py`（`renders_dir`）、`backend/api/routes/clips.py`（render / video）、`backend/api/app.py`（註冊 render handler）
- Create: `tests/test_api_render.py`
- Modify: `contracts/openapi/prism-backend-v1.json`、`tests/test_contract_export.py`

**Interfaces:**
- `POST /api/clips/{id}/render` → `{jobId}`（202）
- `GET /api/clips/{id}/video` → mp4（Range；未 render 過 → 404）
- `Repo.get_clip(clip_id) -> dict | None`
- `Repo.create_render_job(job_id, session_id, clip_id)`；`Job.clip_id: str | None`

- [ ] **Step 1: jobs 加 clip_id 欄位**

`backend/store/db.py` 的 jobs 建表加 `clip_id TEXT`，並在 `init_schema` 尾端加輕量遷移（既有 db 補欄位）：

```python
# init_schema() 末尾，executescript 之後、commit 之前：
    try:
        conn.execute("ALTER TABLE jobs ADD COLUMN clip_id TEXT")
    except sqlite3.OperationalError:
        pass  # 欄位已存在
```

（建表字串裡也把 `clip_id TEXT` 寫進去，讓全新 db 一次到位。）

`backend/store/models.py` 的 `Job` 加 `clip_id: str | None = None`。
`Repo._job` 讀 `r["clip_id"]`（用 `r.keys()` 判斷是否有該欄位以相容）。

- [ ] **Step 2: repo 加 get_clip / create_render_job**

```python
# backend/store/repo.py（追加）
    def get_clip(self, clip_id: str) -> dict | None:
        conn = connect(self.db_path)
        try:
            r = conn.execute("SELECT data FROM clips WHERE id=?", (clip_id,)).fetchone()
        finally:
            conn.close()
        return json.loads(r["data"]) if r else None

    def create_render_job(self, id: str, session_id: str, clip_id: str) -> None:
        now = _now()
        conn = connect(self.db_path)
        try:
            conn.execute(
                "INSERT INTO jobs (id, session_id, clip_id, kind, status, created_at, updated_at)"
                " VALUES (?,?,?,'render','queued',?,?)",
                (id, session_id, clip_id, now, now),
            )
            conn.commit()
        finally:
            conn.close()
```

- [ ] **Step 3: config 加 renders_dir**

```python
# backend/config.py Settings
    @property
    def renders_dir(self) -> Path:
        return self.data_dir / "renders"
```

- [ ] **Step 4: render job handler**

```python
# backend/jobs/render.py
"""render job：clip → mp4，存進 renders_dir。

= Phase 3a 的 compile_clip，外加：讀 clip 與其來源影片、進度回報、warnings 落 job。
"""
from __future__ import annotations

from pathlib import Path

from backend.config import Settings
from backend.domain.clip import Clip
from backend.jobs.worker import JobHandler
from backend.render.compiler import compile_clip
from backend.store.models import Job
from backend.store.repo import Repo


def make_render_handler(repo: Repo, settings: Settings) -> JobHandler:
    def handle(job: Job) -> list[str]:
        if not job.clip_id:
            raise ValueError("render job 沒有 clip_id")
        data = repo.get_clip(job.clip_id)
        if data is None:
            raise ValueError(f"clip 不存在：{job.clip_id}")
        clip = Clip.model_validate(data)
        session = repo.get_session(clip.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{clip.session_id}")

        repo.set_job_progress(job.id, 0.1, "切段拼接")
        out = settings.renders_dir / f"{clip.id}.mp4"
        result = compile_clip(
            clip, Path(session.video_path), out, settings.renders_dir / f"work-{clip.id}"
        )
        repo.set_job_progress(job.id, 0.95, "完成")
        return result.warnings

    return handle
```

- [ ] **Step 5: clips 路由加 render / video**

```python
# backend/api/routes/clips.py（追加）
import uuid

from fastapi import Depends, HTTPException
from fastapi.responses import FileResponse

from backend.api.deps import get_repo
from backend.config import Settings, get_settings


@router.post("/{clip_id}/render", status_code=202)
def start_render(clip_id: str, repo: Repo = Depends(get_repo)) -> dict[str, str]:
    session_id = repo.clip_session(clip_id)
    if session_id is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    job_id = uuid.uuid4().hex
    repo.create_render_job(job_id, session_id, clip_id)
    return {"jobId": job_id}


@router.get("/{clip_id}/video")
def get_video(
    clip_id: str,
    repo: Repo = Depends(get_repo),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    path = settings.renders_dir / f"{clip_id}.mp4"
    if not path.exists():
        raise HTTPException(status_code=404, detail="clip 尚未 render，先 POST /render")
    return FileResponse(path, media_type="video/mp4")
```

- [ ] **Step 6: app 註冊 render handler**

`backend/api/app.py` 的 `_lifespan` 把 handler 從單一 process 改成兩種：

```python
from backend.jobs.render import make_render_handler
...
    worker = JobWorker(repo, {
        "process": make_process_handler(repo, settings),
        "render": make_render_handler(repo, settings),
    })
```

- [ ] **Step 7: 寫測試**

```python
# tests/test_api_render.py
from pathlib import Path

from backend.asr.cache import save_transcript
from backend.asr.models import AnnotatedTranscript
from backend.config import get_settings
from backend.jobs.process import make_process_handler
from backend.jobs.render import make_render_handler
from backend.llm.client import FakeLLM

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


def _seed_process_and_get_clip(api, create_session):
    client, repo, worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    session = repo.get_session(sid)
    settings = get_settings()
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text("utf-8"))
    save_transcript(settings.transcripts_dir, Path(session.video_path), transcript)
    repo.set_session_duration(sid, transcript.segments[-1].end)
    lo = transcript.segments[20]
    worker.handlers["process"] = make_process_handler(repo, settings, llm=FakeLLM([
        {"segments": [{"start": lo.start, "end": transcript.segments[30].end,
                       "topic": "t", "score": 8, "reason": "r"}]},
        {"singing": []},
        {"usable": True, "segments": [{"start": lo.start, "end": transcript.segments[30].end}],
         "clip_type": "retention", "style": "funny", "title": "測試", "hashtags": ["#t"],
         "reason": "r", "highlight_words": [lo.text[:2]], "overlay_cues": []},
        {"passed": True, "issues": [], "notes": ""},
    ]))
    client.post(f"/api/sessions/{sid}/process")
    worker.run_next()
    clip = client.get(f"/api/sessions/{sid}/clips").json()[0]
    return client, repo, worker, settings, sid, clip


def test_render_before_run_video_is_404(api, create_session):
    client, repo, worker, settings, sid, clip = _seed_process_and_get_clip(api, create_session)
    assert client.get(f"/api/clips/{clip['id']}/video").status_code == 404


def test_render_job_produces_video(api, create_session, monkeypatch):
    client, repo, worker, settings, sid, clip = _seed_process_and_get_clip(api, create_session)

    # 來源用 tiny.mp4（session.video_path 指向 tmp 的 tiny）；render 真的跑 ffmpeg
    job_id = client.post(f"/api/clips/{clip['id']}/render").json()["jobId"]
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "queued"
    worker.run_next()
    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "done"

    resp = client.get(f"/api/clips/{clip['id']}/video")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "video/mp4"


def test_render_unknown_clip_is_404(api, create_session):
    client, *_ = api
    assert client.post("/api/clips/nope/render").status_code == 404
```

**注意**：`test_render_job_produces_video` 的 clip 段落是 92.7–127.5s，但 tiny.mp4 只有 1s。render 時 `-ss 92.7` 會切到空、Pass 1 可能產生 0 幀。**改法**：這個測試建 session 後，把 clip 的 segments 改成落在 tiny.mp4 內（0–1s）再存回 DB，或另存一個 segments 在 0–1s 的 clip。撰寫時用 `repo.save_clip` 覆蓋成 `srcStart=0.1/srcEnd=0.9` 的單段 clip，確保 render 有畫面。

- [ ] **Step 8: 跑測試**

Run: `uv run pytest tests/test_api_render.py -q`
Expected: 3 passed（含真的跑一次 ffmpeg）

- [ ] **Step 9: 重匯出契約 + 擴充契約測試**

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
```

`tests/test_contract_export.py` 的 `test_contract_has_the_2b_endpoints` 之外加：

```python
def test_contract_has_the_render_endpoints():
    schema = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert "/api/clips/{clip_id}/render" in schema["paths"]
    assert "/api/clips/{clip_id}/video" in schema["paths"]
```

- [ ] **Step 10: 跑契約 + 全套**

Run: `uv run pytest tests/test_contract_export.py tests/test_api_render.py -q`

- [ ] **Step 11: Commit**

```bash
git add backend/jobs/render.py backend/store/db.py backend/store/repo.py backend/store/models.py \
        backend/config.py backend/api/routes/clips.py backend/api/app.py \
        contracts/openapi/prism-backend-v1.json tests/test_api_render.py tests/test_contract_export.py
git commit -m "feat(api): render job + POST /render + GET /video

render job kind 進 2b 的 worker（jobs 加 clip_id）。POST /api/clips/{id}/render 排 job、
GET /api/clips/{id}/video 取成品（Range；未 render 過 → 404）。契約同步更新。"
```

---

### Task 7: 真實驗收（render 真實 clip → 可播 mp4）

**Files:** 無新程式。用真實素材驗收整條 render 鏈。

- [ ] **Step 1: 用 Phase 2a 產出的真實 clips render**

若 `.local/out/clips.json` 還在（Phase 2a 的產出，段落落在 clip8min.mp4 範圍內）：

```bash
uv run python scripts/render.py \
  --clips .local/out/clips.json \
  --source .local/testdata/clip8min.mp4 \
  --out-dir .local/out/renders
```

若不在，先重跑 Phase 2a 的 `scripts/analyse.py` 產生。

- [ ] **Step 2: 驗收每一支成品**

```bash
for f in .local/out/renders/*.mp4; do
  echo "$f:"
  ffprobe -v error -show_entries stream=width,height,codec_name -select_streams v:0 -of csv=p=0 "$f"
  ffprobe -v error -show_entries format=duration -of csv=p=0 "$f"
done
```

**檢查點**：
- [ ] 每支都是 **1080×1920 / h264**
- [ ] 時長 ≈ 該 clip 的 `programDuration`（`Σ(srcEnd−srcStart)`）
- [ ] 用播放器打開：字幕看得到（含重點字換色）、貼圖/特效有出現、濾鏡有套上、聲音正常
- [ ] 若有花字標題 → 以純文字呈現（本階段預期），warning 有記錄

- [ ] **Step 3: 跑全套測試（確認無回歸）**

Run: `uv run pytest -q`
Expected: 全過（2b 的 254 + Phase 3a 新增）

- [ ] **Step 4: 手動起服務，走完整 HTTP render 流程（可選但建議）**

```bash
uv run uvicorn backend.api.app:app --port 8000 &
# 用已存在的 session（或重建），POST /api/clips/{id}/render，輪詢 job，GET /video 存檔播放
```

**若成品明顯有問題**（濾鏡把畫面壓扁、字幕位置跑掉、貼圖蓋住臉）：記錄下來，判斷是 filter_complex 的 bug（要修）還是素材/座標的預期落差（記進 warning 或留給前端調）。

- [ ] **Step 5: Commit（若驗收過程有修正）**

```bash
git add -A && git commit -m "test(render): real-clip acceptance"
```

---

## 完成後的狀態

Phase 3a 完成時，多軌 `Clip` 可編譯成可播的 9:16 mp4，且前端能透過 HTTP 觸發 render 並取回成品：

- `POST /api/clips/{id}/render` → 持久 render job → 背景 ffmpeg 編譯
- `GET /api/clips/{id}/video` → 成品 mp4（Range）
- 濾鏡、vfx、貼圖、ASS 字幕（含重點字換色）、音訊 loudnorm、轉場 fade（推移/縮放降級）全數生效
- Pass 2 失敗仍出 Pass 1 的 master —— demo 永遠有片可播

**還沒有的（Phase 3b）：** 花字模板走 HyperFrames render 成 alpha MOV overlay（本階段以純文字 ASS 降級 + warning）。

**還沒有的（Phase 4）：** `POST /api/clips/{id}/recut`。

## 已知的風險與限制

- **花字標題暫為純文字**（3b 才接 HyperFrames）。指定 templateId 的文字會記 warning。
- **時間閘的 vfx 每幀都算 vf、只在視窗內顯示**（split+overlay 的代價），較耗 CPU 但正確。全片濾鏡則直接鏈、不 split。
- **貼圖用固定 x/y 座標**（前端給的百分比），不做 Anri 的「避開人臉/字幕安全區」自動選位 —— 那需要逐幀分析，成本高，本階段交給前端擺位。
- **B 類濾鏡（含 crop/scale）作為「非全片時間塊」時**用 split+overlay 閘，若該 vf 未把畫面 scale 回 1080×1920，overlay 尺寸可能對不上 —— 目前 AI 只產全片濾鏡，這是邊角情況；真的遇到再處理。
- **render 是 CPU ffmpeg**，8 分鐘素材切幾段風格化約數十秒到數分鐘。job 持久化（2b）讓重啟/重跑不必重來。
