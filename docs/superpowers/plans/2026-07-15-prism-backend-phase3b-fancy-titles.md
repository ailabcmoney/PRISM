# PRISM 後端 Phase 3b：花字標題（HyperFrames alpha overlay）— 實作計畫

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `templateId != null` 的標題文字用 Clark 的 HyperFrames render 成帶 alpha 的花字 MOV，overlay 進 Pass 2 的成品（懶新式：render job 內現場 render + 內容快取），取代 3a 的純文字降級。

**Architecture:** compiler 分流文字軌 —— `templateId == null` 走 ASS（3a 不變），`templateId != null` 交給可注入的 `fancy_renderer(template_id, text)`（預設真 HyperFrames、測試注入假的）。成功的花字當額外 `-i` alpha 輸入疊在字幕之上；render 失敗退回 ASS「Title」+ warning。

**Tech Stack:** `npx --yes hyperframes@0.7.37 render`（headless Chrome，本機已快取）→ png-sequence → `ffmpeg -c:v qtrle` alpha MOV → Pass 2 `overlay`。

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-backend-phase3b-fancy-titles-design.md`
**前置：** Phase 3a 已合併。`backend/render/{compiler,filtergraph,subtitles_ass,assets,concat,probe,models}.py`、render job 都可用。分支 `feat/fancy-titles`（已建、spec 已提交）。

## Global Constraints

- **只用本機 ffmpeg + HyperFrames（headless Chrome）**。花字 render 版本 pin `hyperframes@0.7.37`（對齊模板 `package.json`）。
- **HyperFrames 0.7.37 產出的幀是 1-indexed**（`frame_000001.png`）→ ffmpeg 必加 `-start_number 1`。
- **花字疊在最上層**：疊加順序 畫布 → filter → vfx → sticker → ASS 字幕 → **花字標題** → loudnorm（設計 §5.2）。
- **所有降級都是 machine-readable warning**，隨 render job 回傳，不靜默（設計 §9）。花字 render 失敗 → 退回 ASS「Title」純文字；`spans` 在花字路徑失效 → warning（設計 §8.2）。
- **`fancy_renderer` 一律可注入**：`compile_clip(..., fancy_renderer=None)`，`None` → 真 HyperFrames；測試注入假的（不開 Chrome）。
- **`build_*` 純函式**：filtergraph 的花字 overlay 組字串無副作用、可單測。
- **未知 template id → renderer 回 None**，由 compiler 降級，不讓例外變 500。
- **真 render 測試掛 `@pytest.mark.hyperframes`，預設不跑**（每支約 15s、需 Chrome）。

## File Structure

```
backend/
  render/
    fancytext.py     新：花字 render + 快取（resolve_template_dir / fill_template /
                     fancy_cache_path / render_fancy_title / make_fancy_renderer）
    filtergraph.py   改：FancyTitleInput + fancy overlay 層（字幕之後）
    compiler.py      改：文字軌分流、注入 fancy_renderer、額外 -i 花字輸入
  config.py          改：fancy_cache_dir
pyproject.toml       改：加 hyperframes marker
tests/
  test_render_fancytext.py       新：純函式 + 假 render
  test_render_filtergraph.py     改：花字 overlay 層
  test_render_compiler.py        改：分流 + 降級（注入假 renderer）
```

---

### Task 1: fancytext 純函式（模板解析 / 填字 / 快取路徑）+ config

**Files:**
- Create: `backend/render/fancytext.py`
- Modify: `backend/config.py`
- Create: `tests/test_render_fancytext.py`

**Interfaces:**
- Consumes: `backend.config.get_settings`
- Produces:
  - `FANCY_FPS = 30`
  - `resolve_template_dir(template_id: str) -> Path | None` —（`assets_dir/fx/<id>`，不存在回 None）
  - `fill_template(html: str, text: str) -> str` —（所有 `__FX_TEXT__` → `html.escape(text)`）
  - `fancy_cache_path(cache_dir: Path, template_id: str, text: str) -> Path` —（`cache_dir/<id>-<sha1(text)[:12]>.mov`）
  - `Settings.fancy_cache_dir -> Path` —（`data_dir/fx-cache`）

- [ ] **Step 1: 寫測試**

```python
# tests/test_render_fancytext.py
from pathlib import Path

from backend.render.fancytext import fancy_cache_path, fill_template, resolve_template_dir


def test_fill_replaces_every_placeholder_and_escapes():
    html = '<div>__FX_TEXT__</div><span>__FX_TEXT__</span>'
    out = fill_template(html, "南北<粽>大戰")
    assert "__FX_TEXT__" not in out          # 全部換掉（namecard 有兩個）
    assert out.count("南北") == 2
    assert "&lt;粽&gt;" in out                # HTML-escape，避免破壞 DOM


def test_cache_path_is_stable_per_text():
    d = Path("/tmp/fx")
    a = fancy_cache_path(d, "biaoti-01-namecard", "同樣的字")
    b = fancy_cache_path(d, "biaoti-01-namecard", "同樣的字")
    c = fancy_cache_path(d, "biaoti-01-namecard", "不同的字")
    assert a == b and a != c
    assert a.parent == d and a.suffix == ".mov"
    assert a.name.startswith("biaoti-01-namecard-")


def test_resolve_known_template_dir_exists():
    p = resolve_template_dir("biaoti-01-namecard")
    assert p is not None and (p / "index.html").exists()


def test_resolve_unknown_template_returns_none():
    assert resolve_template_dir("fx-does-not-exist") is None
```

- [ ] **Step 2: 跑測試確認失敗** → `ModuleNotFoundError`

Run: `uv run pytest tests/test_render_fancytext.py -q`

- [ ] **Step 3: 加 config.fancy_cache_dir**

`backend/config.py`，在 `renders_dir` property 之後加：

```python
    @property
    def fancy_cache_dir(self) -> Path:
        return self.data_dir / "fx-cache"
```

- [ ] **Step 4: 實作 fancytext.py 的純函式部分**

（module header 一次備妥全套 import：`shutil`/`subprocess`/`tempfile`/`Settings` 由 Task 2 的 render 函式使用，本 task 先放進來，避免 Task 2 再改 import 區塊。）

```python
# backend/render/fancytext.py
"""花字標題 render + 快取。搬 Clark dcut/fxtext.py，修正 1-indexed 幀、改走 settings。

templateId != null 的標題 → 複製模板填字 → npx hyperframes render → qtrle alpha MOV。
render 慢（每支約 15s）且需 headless Chrome，故懶 render + 內容快取（設計 §5.1）。
失敗（Chrome 掛/逾時/模板不存在）→ 回 None，由呼叫端降級回 ASS Title。
"""
from __future__ import annotations

import hashlib
import html as html_mod
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from backend.config import Settings, get_settings

FANCY_FPS = 30
HYPERFRAMES_VERSION = "hyperframes@0.7.37"

FancyRenderer = Callable[[str, str], "Path | None"]


def resolve_template_dir(template_id: str) -> Path | None:
    """assets_dir/fx/<id>；不存在回 None（未知 id 不炸）。"""
    d = get_settings().assets_dir / "fx" / template_id
    return d if (d / "index.html").exists() else None


def fill_template(html: str, text: str) -> str:
    """把所有 __FX_TEXT__ 換成 HTML-escape 後的文字（namecard 有兩處：字 + 光暈）。"""
    return html.replace("__FX_TEXT__", html_mod.escape(text))


def fancy_cache_path(cache_dir: Path, template_id: str, text: str) -> Path:
    h = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]
    return cache_dir / f"{template_id}-{h}.mov"
```

- [ ] **Step 5: 跑測試確認通過** → 4 passed

Run: `uv run pytest tests/test_render_fancytext.py -q`
Expected: 4 passed

- [ ] **Step 6: Commit**

```bash
git add backend/render/fancytext.py backend/config.py tests/test_render_fancytext.py
git commit -m "feat(render): fancytext pure helpers + fx cache dir

resolve_template_dir/fill_template/fancy_cache_path：模板解析、填字（全形佔位符全換+escape）、
內容 hash 快取路徑。config 加 fancy_cache_dir。"
```

---

### Task 2: 真 render + 快取 renderer（含 hyperframes marker）

**Files:**
- Modify: `backend/render/fancytext.py`
- Modify: `pyproject.toml`
- Modify: `tests/test_render_fancytext.py`

**Interfaces:**
- Consumes: Task 1 的 `resolve_template_dir` / `fill_template` / `fancy_cache_path` / `FANCY_FPS`
- Produces:
  - `render_fancy_title(template_dir: Path, text: str, out_path: Path, *, fps: int = FANCY_FPS) -> Path`
  - `make_fancy_renderer(settings: Settings) -> FancyRenderer` —（closure：查快取 → resolve → render → 存快取；失敗回 None）

- [ ] **Step 1: 加 hyperframes marker**

`pyproject.toml` 的 `[tool.pytest.ini_options]`，把 markers 與 addopts 改成：

```toml
markers = [
    "gateway: 會真的打 LLM gateway（需要網路與 key）",
    "hyperframes: 會真的開 Chrome render 花字（需 node/chrome、每支約 15s）",
]
addopts = "-m 'not gateway and not hyperframes'"
```

- [ ] **Step 2: 寫測試（快的兩個 + 慢的一個）**

`tests/test_render_fancytext.py` 追加：

```python
import subprocess

import pytest

from backend.config import get_settings
from backend.render.fancytext import make_fancy_renderer, render_fancy_title


def test_unknown_template_renderer_returns_none_without_browser(monkeypatch, tmp_path):
    """未知模板 → 直接 None，不可呼叫 npx（不開 Chrome）。"""
    def boom(*a, **k):
        raise AssertionError("不該呼叫 subprocess")
    monkeypatch.setattr(subprocess, "run", boom)
    settings = get_settings()
    render = make_fancy_renderer(settings)
    assert render("fx-nope", "字") is None


def test_cache_hit_skips_render(monkeypatch, tmp_path):
    """快取已有 MOV → 直接回，不呼叫 npx。"""
    settings = get_settings()
    from backend.render.fancytext import fancy_cache_path
    cached = fancy_cache_path(settings.fancy_cache_dir, "biaoti-01-namecard", "快取命中")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_bytes(b"stub")
    def boom(*a, **k):
        raise AssertionError("快取命中不該 render")
    monkeypatch.setattr(subprocess, "run", boom)
    render = make_fancy_renderer(settings)
    assert render("biaoti-01-namecard", "快取命中") == cached
    cached.unlink()


@pytest.mark.hyperframes
def test_real_render_produces_alpha_mov(tmp_path):
    """真跑 HyperFrames：qtrle/argb、90 幀、3s。慢、需 Chrome，預設 deselect。"""
    from backend.render.fancytext import resolve_template_dir
    out = tmp_path / "fx.mov"
    render_fancy_title(resolve_template_dir("biaoti-01-namecard"), "測試花字", out)
    assert out.exists()
    info = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=codec_name,pix_fmt,nb_frames", "-of", "csv=p=0", str(out)],
        capture_output=True, text=True,
    ).stdout.strip()
    assert "qtrle" in info and "argb" in info and "90" in info
```

- [ ] **Step 3: 跑快測試確認失敗** → `ImportError`（`render_fancy_title` / `make_fancy_renderer` 未定義）

Run: `uv run pytest tests/test_render_fancytext.py -q`

- [ ] **Step 4: 實作 render_fancy_title + make_fancy_renderer**

`backend/render/fancytext.py` 追加（import 已在 Task 1 備妥）：

```python
def render_fancy_title(template_dir: Path, text: str, out_path: Path, *, fps: int = FANCY_FPS) -> Path:
    """複製模板→temp、填字、npx render → png-seq、ffmpeg qtrle → alpha MOV。失敗丟例外。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        work = Path(td) / "proj"
        shutil.copytree(template_dir, work)
        idx = work / "index.html"
        idx.write_text(fill_template(idx.read_text(encoding="utf-8"), text), encoding="utf-8")
        frames = work / "frames"
        subprocess.run(
            ["npx", "--yes", HYPERFRAMES_VERSION, "render", ".",
             "-q", "draft", "--format", "png-sequence", "-o", str(frames)],
            cwd=str(work), check=True, capture_output=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-framerate", str(fps), "-start_number", "1",
             "-i", str(frames / "frame_%06d.png"), "-c:v", "qtrle", str(out_path.resolve())],
            check=True, capture_output=True,
        )
    return out_path


def make_fancy_renderer(settings: Settings) -> FancyRenderer:
    """(template_id, text) → 快取 MOV 路徑；未命中就 render 並存快取；任何失敗回 None。"""
    def render(template_id: str, text: str) -> Path | None:
        out = fancy_cache_path(settings.fancy_cache_dir, template_id, text)
        if out.exists():
            return out
        template_dir = resolve_template_dir(template_id)
        if template_dir is None:
            return None
        try:
            return render_fancy_title(template_dir, text, out)
        except (subprocess.CalledProcessError, OSError):
            return None

    return render
```

- [ ] **Step 5: 跑快測試確認通過**（marker 生效，慢測試被 deselect）

Run: `uv run pytest tests/test_render_fancytext.py -q`
Expected: `5 passed, 1 deselected`（Task 1 的 4 個 + 本 task 2 個快的；真 render deselect）

- [ ] **Step 6: 真的驗證一次（marked test 手動跑）**

Run: `uv run pytest tests/test_render_fancytext.py -m hyperframes -q`
Expected: 1 passed（約 15s，真開 Chrome）

- [ ] **Step 7: Commit**

```bash
git add backend/render/fancytext.py pyproject.toml tests/test_render_fancytext.py
git commit -m "feat(render): HyperFrames fancy-title renderer + cache

npx hyperframes render → png-seq（-start_number 1）→ qtrle alpha MOV，內容 hash 快取。
失敗回 None 供降級。真 render 掛 @pytest.mark.hyperframes 預設 deselect。"
```

---

### Task 3: filtergraph 花字 overlay 層

**Files:**
- Modify: `backend/render/filtergraph.py`
- Modify: `tests/test_render_filtergraph.py`

**Interfaces:**
- Consumes: `backend.domain.clip.TextItem`
- Produces:
  - `FancyTitleInput`（`item: TextItem`、`path: Path`）
  - `build_style_filtergraph(clip, canvas_wh, ass_path, sticker_inputs, fancy_inputs, fonts_dir)` —（新增 `fancy_inputs: list[FancyTitleInput]` 參數，位置在 `sticker_inputs` 之後、`fonts_dir` 之前）

- [ ] **Step 1: 寫測試**

`tests/test_render_filtergraph.py` 追加（檔首 import 補 `TextItem, TextStyle`）：

```python
from backend.domain.clip import TextItem, TextStyle
from backend.render.filtergraph import FancyTitleInput


def _title(start=0.5, end=3.5, x=50.0, y=15.0, scale=100.0):
    return TextItem(id="t", kind="text", start=start, end=end, text="標題",
                    x=x, y=y, style=TextStyle(template_id="biaoti-01-namecard", scale=scale))


def test_fancy_title_overlays_as_alpha_input():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fi = FancyTitleInput(item=_title(), path=Path("fx.mov"))
    fc, v, a, warns = build_style_filtergraph(
        clip, (1080, 1920), None, [], [fi], Path("assets/fonts"))
    assert "eof_action=pass" in fc                     # 花字放完底片通過
    assert "setpts=PTS+0.5/TB" in fc                   # 動畫對齊 start
    assert "enable='between(t,0.5,3.5)'" in fc


def test_fancy_title_input_index_follows_stickers():
    """一個 sticker（idx 1）+ 一個花字 → 花字用 idx 2。"""
    item = StickerItem(id="s", kind="sticker", start=0.1, end=0.3, asset_id="laugh_tears",
                       x=50.0, y=40.0, scale=100.0)
    clip = _clip([
        Track(id="st", kind="sticker", items=[item]),
        Track(id="f", kind="filter", items=[]),
    ])
    si = StickerInput(item=item, path=Path("s.png"))
    fi = FancyTitleInput(item=_title(), path=Path("fx.mov"))
    fc, *_ = build_style_filtergraph(clip, (1080, 1920), None, [si], [fi], Path("assets/fonts"))
    assert "[2:v]scale=" in fc                          # 花字接在 sticker（idx 1）之後


def test_fancy_title_is_layered_above_subtitles():
    clip = _clip([Track(id="f", kind="filter", items=[])])
    fi = FancyTitleInput(item=_title(), path=Path("fx.mov"))
    fc, *_ = build_style_filtergraph(
        clip, (1080, 1920), Path("/tmp/x.ass"), [], [fi], Path("assets/fonts"))
    assert fc.index("subtitles=") < fc.index("eof_action=pass")  # 字幕先、花字疊其上
```

（`StickerItem`、`StickerInput`、`Track` 已在檔首既有 import。）

- [ ] **Step 2: 跑測試確認失敗** → `ImportError: FancyTitleInput` / 參數數量不符

Run: `uv run pytest tests/test_render_filtergraph.py -q`

- [ ] **Step 3: 加 FancyTitleInput dataclass**

`backend/render/filtergraph.py`，在 `StickerInput` dataclass 之後加：

```python
@dataclass(frozen=True)
class FancyTitleInput:
    item: TextItem
    path: Path
```

檔首 import 補 `TextItem`：把 `from backend.domain.clip import Clip, FilterItem, StickerItem, VfxItem` 改為
`from backend.domain.clip import Clip, FilterItem, StickerItem, TextItem, VfxItem`。

- [ ] **Step 4: 改簽名 + 加花字層**

把 `build_style_filtergraph` 的簽名從

```python
def build_style_filtergraph(
    clip: Clip,
    canvas_wh: tuple[int, int],
    ass_path: Path | None,
    sticker_inputs: list[StickerInput],
    fonts_dir: Path,
) -> tuple[str, str, str, list[str]]:
```

改為（在 `sticker_inputs` 之後插入 `fancy_inputs`）：

```python
def build_style_filtergraph(
    clip: Clip,
    canvas_wh: tuple[int, int],
    ass_path: Path | None,
    sticker_inputs: list[StickerInput],
    fancy_inputs: list[FancyTitleInput],
    fonts_dir: Path,
) -> tuple[str, str, str, list[str]]:
```

然後在「# ── 5. 字幕（ASS burn）」區塊之後、「# ── 6. 音訊 loudnorm」之前，插入花字層：

```python
    # ── 5.5 花字標題（額外輸入，接在 sticker 之後；疊在字幕之上）──────────
    for idx, fi in enumerate(fancy_inputs, start=1 + len(sticker_inputs)):
        item = fi.item
        fx_lbl, out = nxt(), nxt()
        w = round(CANVAS_W * item.style.scale / 100)  # 1920×1080 花字縮到直式寬度
        xexpr = f"{CANVAS_W}*{item.x / 100:.4f}-w/2"
        yexpr = f"{CANVAS_H}*{item.y / 100:.4f}-h/2"
        fc.append(
            f"[{idx}:v]scale={w}:-1,setpts=PTS+{item.start}/TB[{fx_lbl}];"
            f"[{cur}][{fx_lbl}]overlay=x={xexpr}:y={yexpr}:eof_action=pass"
            f":enable='between(t,{item.start},{item.end})'[{out}]"
        )
        cur = out
```

- [ ] **Step 5: 跑測試確認通過**（含既有 filtergraph 測試 —— 既有呼叫是 5 個位置引數，新簽名多一個，需檢查）

**注意**：既有測試的 `_fc` helper 呼叫 `build_style_filtergraph(clip, canvas, ass, list(stickers), Path("assets/fonts"))`（5 個引數）。新簽名有 6 個位置引數，會壞。把 `tests/test_render_filtergraph.py` 的 `_fc` helper 改成：

```python
def _fc(clip, canvas=(1080, 1920), ass=None, stickers=(), fancy=()):
    return build_style_filtergraph(clip, canvas, ass, list(stickers), list(fancy), Path("assets/fonts"))
```

Run: `uv run pytest tests/test_render_filtergraph.py -q`
Expected: 全過（既有 8 + 新 3 = 11 passed）

- [ ] **Step 6: Commit**

```bash
git add backend/render/filtergraph.py tests/test_render_filtergraph.py
git commit -m "feat(render): fancy-title alpha overlay layer in pass 2

FancyTitleInput 當額外輸入，接在 sticker 索引之後、疊在字幕之上：縮到直式寬度、
setpts 對齊 start、eof_action=pass、enable 閘住標題視窗（設計 §5.2）。"
```

---

### Task 4: compiler 分流 + 注入 fancy_renderer

**Files:**
- Modify: `backend/render/compiler.py`
- Modify: `tests/test_render_compiler.py`

**Interfaces:**
- Consumes: Task 2 `make_fancy_renderer` / `FancyRenderer`、Task 3 `FancyTitleInput` / 新 `build_style_filtergraph` 簽名
- Produces: `compile_clip(clip, source_video, out_path, workdir, *, fancy_renderer: FancyRenderer | None = None) -> RenderResult`

- [ ] **Step 1: 寫測試（注入假 renderer，不開 Chrome）**

`tests/test_render_compiler.py` 追加（用既有 `_rich_clip` 之外新增花字情境）：

```python
import subprocess as _sp


def _stub_mov(path):
    """產一支極小的透明 qtrle MOV 當假花字（<0.2s，不開 Chrome）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    _sp.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
             "-i", "color=c=red@0.5:s=64x36:d=0.3,format=rgba",
             "-c:v", "qtrle", str(path)], check=True)
    return path


def _title_clip():
    segs = [VideoSegment(id="s0", src_start=0.1, src_end=0.9)]
    return Clip(id="ct", session_id="s", title="測試",
                segments=segs,
                tracks=[Track(id="text", kind="text", items=[
                    TextItem(id="ti", kind="text", start=0.0, end=0.7, text="大標題",
                             x=50.0, y=15.0,
                             style=TextStyle(template_id="biaoti-01-namecard"),
                             spans=[TextSpan(start=0, length=2, color="#ffd93d")])])])


def test_fancy_title_renders_as_overlay_not_ass(tmp_path):
    stub = _stub_mov(tmp_path / "fx.mov")
    render = lambda tid, text: stub          # 假 renderer：永遠成功
    out = tmp_path / "out.mp4"
    result = compile_clip(_title_clip(), TINY, out, tmp_path / "work", fancy_renderer=render)
    assert out.exists()
    # 有 spans + 花字 → spans 失效 warning（設計 §8.2）
    assert any("spans" in w or "重點字" in w for w in result.warnings)
    # ASS 檔要嘛不存在、要嘛不含標題（標題走花字）
    ass = tmp_path / "work" / "subs.ass"
    assert not ass.exists() or "大標題" not in ass.read_text(encoding="utf-8")


def test_fancy_render_failure_degrades_to_ass_title(tmp_path):
    render = lambda tid, text: None          # 假 renderer：永遠失敗
    out = tmp_path / "out.mp4"
    result = compile_clip(_title_clip(), TINY, out, tmp_path / "work", fancy_renderer=render)
    assert out.exists()                       # 仍出片
    assert any("render 失敗" in w or "純文字標題" in w for w in result.warnings)
    ass = tmp_path / "work" / "subs.ass"
    assert ass.exists() and "大標題" in ass.read_text(encoding="utf-8")  # 退回 ASS
```

- [ ] **Step 2: 跑測試確認失敗** → `TypeError`（`compile_clip` 無 `fancy_renderer`）

Run: `uv run pytest tests/test_render_compiler.py -q`

- [ ] **Step 3: 改 compiler.py**

檔首 import 補：

```python
from backend.render.fancytext import FancyRenderer, make_fancy_renderer
from backend.render.filtergraph import FancyTitleInput, StickerInput, build_style_filtergraph
```

（`build_style_filtergraph` / `StickerInput` 原本就有 import，補上 `FancyTitleInput`；`FancyRenderer` / `make_fancy_renderer` 為新增。）

把 `compile_clip` 從

```python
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
```

改為（新增 `fancy_renderer` 參數、文字軌分流、額外 -i 花字輸入）：

```python
def compile_clip(
    clip: Clip, source_video: Path, out_path: Path, workdir: Path,
    *, fancy_renderer: FancyRenderer | None = None,
) -> RenderResult:
    workdir.mkdir(parents=True, exist_ok=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    settings = get_settings()
    fancy_renderer = fancy_renderer or make_fancy_renderer(settings)
    warnings: list[str] = []

    # Pass 1：切拼
    master, concat_warns = cut_and_concat(str(source_video), clip.segments, workdir)
    warnings += concat_warns

    # 文字軌分流：templateId=null → ASS 字幕；templateId!=null → 花字 overlay（失敗退 ASS）
    ass_items, fancy_inputs = [], []
    for it in _text_items(clip):
        if it.style.template_id is None:
            ass_items.append(it)
            continue
        mov = fancy_renderer(it.style.template_id, it.text)
        if mov is None:
            ass_items.append(it)
            warnings.append(f"花字模板 {it.style.template_id} render 失敗，已改用純文字標題")
        else:
            fancy_inputs.append(FancyTitleInput(item=it, path=mov))
            if it.spans:
                warnings.append("花字模板整段套用，重點字換色（spans）在此路徑失效")

    # ASS 字幕（只含純文字字幕 + 降級的標題）
    ass_path, ass_warns = build_ass_text(ass_items, workdir / "subs.ass")
    warnings += ass_warns

    # 貼圖輸入
    stickers = _sticker_inputs(clip, warnings)

    # Pass 2：風格化
    canvas = probe_dimensions(master)
    fonts_dir = settings.assets_dir / "fonts"
    fc, vlabel, alabel, fc_warns = build_style_filtergraph(
        clip, canvas, ass_path, stickers, fancy_inputs, fonts_dir
    )
    warnings += fc_warns

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(master)]
    for si in stickers:
        cmd += ["-i", str(si.path)]
    for fi in fancy_inputs:
        cmd += ["-i", str(fi.path)]
    cmd += ["-filter_complex", fc, "-map", f"[{vlabel}]", "-map", f"[{alabel}]",
            *V_ARGS, "-movflags", "+faststart", str(out_path)]
```

（`try/except subprocess.run` 之後的 Pass 2 失敗降級與 `return RenderResult(...)` 不變。）

- [ ] **Step 4: 跑測試確認通過**（含既有 compiler 測試）

Run: `uv run pytest tests/test_render_compiler.py -q`
Expected: 全過（既有 2 + 新 2 = 4 passed；既有 `_rich_clip` 的 text item 是 templateId=null，走 ASS 不受影響）

- [ ] **Step 5: 全套回歸**

Run: `uv run pytest -q`
Expected: `全過, 1 deselected`（3a 的 285 + 3b 快測試；hyperframes 慢測試 deselect）

- [ ] **Step 6: Commit**

```bash
git add backend/render/compiler.py tests/test_render_compiler.py
git commit -m "feat(render): compiler routes titles to fancy overlay, subtitles to ASS

文字軌分流：templateId!=null → fancy_renderer（可注入）→ alpha overlay；失敗退回 ASS Title
+ warning；spans 在花字路徑失效 → warning。額外 -i 花字輸入接在 sticker 之後。"
```

---

### Task 5: 真實驗收（真 render 花字 → 疊上成品）

**Files:** 無新程式。用真實素材驗收整條花字鏈。

- [ ] **Step 1: 用 Phase 2a 的真實 clips 重 render（真開 Chrome）**

```bash
uv run python scripts/render.py \
  --clips .local/out/clips.json \
  --source .local/testdata/clip8min.mp4 \
  --out-dir .local/out/renders-3b
```

Expected：三支都成功；輸出**不再有**「指定了花字模板…以純文字呈現」的 warning（改成真花字）。第一次會各花約 15s render 花字，之後快取。

- [ ] **Step 2: 抽標題視窗的幀，確認花字動畫出現、透明正確、疊在字幕之上**

```bash
# 標題在 program 0.5–3.5s；抽 t=2.0 的幀
for f in .local/out/renders-3b/*.mp4; do
  ffmpeg -y -v error -ss 2.0 -i "$f" -frames:v 1 ".local/out/$(basename "$f" .mp4)-title.png"
done
ffprobe -v error -select_streams v:0 -show_entries stream=width,height -of csv=p=0 .local/out/renders-3b/sess1-clip0.mp4
```

**檢查點**：
- [ ] 每支仍是 **1080×1920 / h264**、時長 ≈ programDuration。
- [ ] 抽出的幀：**花字標題動畫可見**（namecard 樣式，非純文字）、透明區正確露出底片、標題疊在字幕之上、位置在畫面上方（y=15%）。
- [ ] 快取生效：`ls .local/data/fx-cache/` 有 `biaoti-01-namecard-*.mov`；重跑 script 花字步驟秒回。

- [ ] **Step 3: 真 render 單元測試（marked）**

Run: `uv run pytest -m hyperframes -q`
Expected: 1 passed（Task 2 的真 render 測試）

- [ ] **Step 4: 全套 + 契約無回歸**

Run: `uv run pytest -q`
Expected: 全過, 1 deselected

- [ ] **Step 5: Commit（若驗收有修正）**

```bash
git add -A && git commit -m "test(render): real-clip fancy-title acceptance"
```

---

## 完成後的狀態

Phase 3b 完成時，`templateId != null` 的標題會以真 HyperFrames 動畫花字（alpha overlay）呈現，疊在字幕之上：

- render job 內懶 render + 內容快取（`data_dir/fx-cache/<id>-<hash>.mov`）。
- render 失敗（Chrome 掛/逾時/未知模板）→ 退回 ASS「Title」純文字 + warning，成品照出。
- `spans` 在花字路徑失效 → warning（設計 §8.2）。
- 純文字字幕維持 3a 的 ASS 路徑不變。

**還沒有的（Phase 4）：** `POST /api/clips/{id}/recut`。

## 已知的風險與限制

- **花字 render 需 node + headless Chrome**：本機已驗證；無瀏覽器環境自動走降級（ASS Title）。
- **首次帶花字的 clip render +約 15s/標題**；快取後秒回。
- **花字快取 MOV 大（~150MB/支，qtrle 無損）**：demo 規模可接受，本階段不做 fps 縮壓（YAGNI）。
- **花字模板固定 3s@1920×1080**：目前 AI 標題恰為 3s@(50%,15%) 吻合；時長 ≠ 3s 時 `eof_action=pass` 讓花字播完後底片通過（花字不循環）。
