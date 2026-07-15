# 成品品質優化實作計畫（字幕斷行 + 貼圖智慧版位）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修掉字幕超出畫面（render 層斷行）與貼圖擋臉（process 層用 gpt-5.4 vision 挑安全九宮格）。

**Architecture:** 階段 1 只改 `subtitles_ass.py`，把長句斷成多行、與重點字上色共存。階段 2 新增 `placement.py`：process handler 在 `analyse()` 產出 clip 後、存 DB 前，對每個貼圖抽對應來源幀 → LLM 挑格 → 寫回 x/y；失敗一律降級保留原位。純 LLM，不引入 opencv。

**Tech Stack:** Python + FastAPI + pytest；ffmpeg 抽幀；公司 LiteLLM gateway（OpenAI 相容，gpt-5.4，已驗證支援圖片輸入）。

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-render-quality-design.md`
**分支：** `feat/render-quality`（已建、spec 已提交）。

## Global Constraints

- **純 LLM 版位**：不引入 opencv / YuNet / 任何本地視覺模型。
- **降級不弄壞 clip**：抽幀失敗 / LLM 例外 / 回傳無效格 → 保留貼圖原位 + warning。
- **貼圖候選 7 格**：`中上`（標題）、`正下`（字幕）為保留區，貼圖不可放。
- **不動前端、不動標題/字幕位置**：只調貼圖 x/y。
- **真 gateway 呼叫測試掛 `gateway` marker**（`pyproject.toml` 已設 `addopts = "-m 'not gateway and not hyperframes'"`，預設不跑）。
- `analyse()` 簽名不變（placement 放在 process handler，不放進 analyse）。

---

### Task 1: 字幕斷行（render 層）

**Files:**
- Modify: `backend/render/subtitles_ass.py`
- Test: `tests/test_render_subtitles_ass.py`

**Interfaces:**
- Produces:
  - `_wrap_breaks(text: str, budget: float) -> set[int]`（要插 `\N` 的字元索引）
  - `_render_runs(text: str, spans: list, breaks: set[int]) -> str`（逐字驅動，支援斷行 + 上色）
  - `build_ass_text` 對外簽名不變

- [ ] **Step 1: 寫斷行測試**

`tests/test_render_subtitles_ass.py` 追加（沿用檔頭現有的 `_sub` helper 與 imports）：

```python
def test_long_subtitle_wraps_within_width(tmp_path):
    # 30 個全形字、Sub 字級 60 → 每行約 15 字 → 斷成兩行
    path, _ = build_ass_text([_sub("a", 0.0, 2.0, "扯" * 30)], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "\\N" in body
    assert "扯" * 16 not in body  # 沒有任何一行超過 ~15 個全形字


def test_spans_survive_wrapping(tmp_path):
    text = "超" * 20 + "扯" * 10  # 30 字
    item = _sub("a", 0.0, 2.0, text, spans=[TextSpan(start=0, length=2, color="#ffd93d")])
    path, _ = build_ass_text([item], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "\\N" in body
    assert "&H3dd9ff" in body and "{\\r}" in body  # 上色沒被斷行破壞


def test_short_subtitle_does_not_wrap(tmp_path):
    path, _ = build_ass_text([_sub("a", 0.0, 2.0, "哈囉超扯")], tmp_path / "s.ass")
    assert "\\N" not in path.read_text(encoding="utf-8")
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_render_subtitles_ass.py -k "wraps or wrapping or does_not_wrap" -q`
Expected: FAIL（`_render_runs` 目前只收兩個參數 / 沒有斷行）

- [ ] **Step 3: 實作斷行**

`backend/render/subtitles_ass.py`：

檔頭 import 加 `import unicodedata`（放在 `from pathlib import Path` 之後）。

`PLAY_W, PLAY_H` 常數之後加：

```python
SAFE_MARGIN_FRAC = 0.06
SUB_FONT_PX, TITLE_FONT_PX = 60, 84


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
```

把現有的 `_render_runs(text, spans)` 整個換成逐字驅動版：

```python
def _render_runs(text: str, spans: list, breaks: set[int]) -> str:
    """逐字掃描：遇顏色變化或斷點就 flush；斷點插 \\N。上色段包 {\\c..\\b1}…{\\r}。"""
    color_at: dict[int, str] = {}
    for sp in spans:
        for i in range(sp.start, min(sp.start + sp.length, len(text))):
            color_at[i] = hex_to_ass_color(sp.color)

    out: list[str] = []
    buf: list[str] = []
    cur: str | None = None

    def flush() -> None:
        if not buf:
            return
        seg = _esc("".join(buf))
        out.append(f"{{\\c{cur}\\b1}}{seg}{{\\r}}" if cur else seg)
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
```

`build_ass_text` 裡組 `body` 的那行前後改成（用 style 決定字級、算斷點）：

```python
        font_px = SUB_FONT_PX if style == "Sub" else TITLE_FONT_PX
        breaks = _wrap_breaks(item.text, _budget(font_px))
        body = f"{{\\pos({x},{y})\\fad(80,80)}}" + _render_runs(item.text, item.spans, breaks)
```

（`style` 變數在上方已依 `template_id` 決定為 `"Sub"` 或 `"Title"`；`x`/`y` 計算不變。）

- [ ] **Step 4: 跑全部字幕測試確認通過（含既有測試）**

Run: `uv run pytest tests/test_render_subtitles_ass.py -q`
Expected: 全過（既有的 pos/spans/控制碼轉義/花字降級/空清單都要保持綠燈）

- [ ] **Step 5: Commit**

```bash
git add backend/render/subtitles_ass.py tests/test_render_subtitles_ass.py
git commit -m "fix(render): wrap long subtitles to stay within frame

依顯示寬度預算插 \\N 斷行（中文字 1.0/半形 0.55），_render_runs 改逐字驅動
讓斷行與重點字上色共存。修字幕超出畫面。"
```

---

### Task 2: GatewayLLM 加 vision 呼叫

**Files:**
- Modify: `backend/llm/client.py`
- Test: `tests/test_llm_client.py`

**Interfaces:**
- Produces: `GatewayLLM.complete_json_vision(self, system: str, user: str, image: bytes) -> dict`

- [ ] **Step 1: 寫 gateway 實測（預設不跑）**

`tests/test_llm_client.py` 追加：

```python
@pytest.mark.gateway
def test_gateway_vision_reads_image(tmp_path):
    """真打 gateway 的 vision。用 -m gateway 才會跑。"""
    import subprocess

    from backend.llm.client import GatewayLLM

    jpg = tmp_path / "x.jpg"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1",
         "-frames:v", "1", str(jpg)],
        check=True,
    )
    out = GatewayLLM().complete_json_vision(
        "你只回 JSON。", '這張圖主要是什麼顏色？回 {"color":"..."}', jpg.read_bytes()
    )
    assert isinstance(out, dict) and out
```

- [ ] **Step 2: 確認預設不跑、標記存在**

Run: `uv run pytest tests/test_llm_client.py -q`
Expected: PASS（既有 FakeLLM 測試綠燈；新的 gateway 測試被 deselect）
Run: `uv run pytest tests/test_llm_client.py -k vision -m gateway --collect-only -q`
Expected: 收集到 `test_gateway_vision_reads_image`（證明標記正確）

- [ ] **Step 3: 實作 vision 方法**

`backend/llm/client.py`：檔頭 import 加 `import base64`（`import json` 附近）。`GatewayLLM` 類別內、`complete_json` 之後加：

```python
    def complete_json_vision(self, system: str, user: str, image: bytes) -> dict:
        b64 = base64.b64encode(image).decode()
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": [
                    {"type": "text", "text": user},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ]},
            ],
            response_format={"type": "json_object"},
        )
        return json.loads(resp.choices[0].message.content or "{}")
```

- [ ] **Step 4: 全套仍綠 + 手動驗一次 gateway vision（可選）**

Run: `uv run pytest tests/test_llm_client.py -q`
Expected: PASS
（可選）Run: `uv run pytest tests/test_llm_client.py -k vision -m gateway -q` → 真打 gateway 應 PASS。

- [ ] **Step 5: Commit**

```bash
git add backend/llm/client.py tests/test_llm_client.py
git commit -m "feat(llm): GatewayLLM.complete_json_vision (image input)

送圖片(base64 data URL)給 gateway，回 JSON。貼圖版位判斷用。gateway 實測掛 marker。"
```

---

### Task 3: placement 核心（抽幀 → LLM 挑格 → 寫回 x/y）

**Files:**
- Create: `backend/planning/placement.py`
- Test: `tests/test_placement.py`

**Interfaces:**
- Consumes: `build_spans` / `program_to_source`（`backend/domain/timeline.py`，皆已存在）；`load_stickers`（`backend/catalog/stickers.py`，回 `StickerAsset` 有 `.id/.name/.category`）；Task 2 的 `GatewayLLM.complete_json_vision`
- Produces:
  - `PlaceLLM = Callable[[bytes, str], str]`（`(jpg_bytes, sticker_desc) -> 九宮格名稱`）
  - `STICKER_ZONES: set[str]`（7 格）、`ZONE_XY: dict[str, tuple[float, float]]`（9 格座標）
  - `place_stickers(clip: Clip, video: Path, place: PlaceLLM) -> list[str]`（就地改貼圖 x/y，回 warnings）
  - `make_gateway_placer(model: str | None = None) -> PlaceLLM`（production 用，lazy 建 GatewayLLM）

- [ ] **Step 1: 寫 placement 測試（用 fake place + tiny.mp4）**

`tests/test_placement.py`（新檔）：

```python
from pathlib import Path

from backend.domain.clip import Clip, StickerItem, Track, VideoSegment
from backend.planning.placement import ZONE_XY, place_stickers

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def _clip_with_sticker(start=0.2):
    return Clip(
        id="c", session_id="s", title="t",
        segments=[VideoSegment(id="v", src_start=0.0, src_end=1.0)],
        tracks=[Track(id="stk", kind="sticker", items=[
            StickerItem(id="s0", kind="sticker", start=start, end=start + 0.3,
                        asset_id="laugh_tears", x=50.0, y=40.0, scale=100.0)])],
    )


def test_places_sticker_to_zone():
    clip = _clip_with_sticker()
    warns = place_stickers(clip, TINY, place=lambda jpg, desc: "右下")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) == ZONE_XY["右下"]
    assert warns == []


def test_invalid_zone_keeps_position():
    clip = _clip_with_sticker()
    warns = place_stickers(clip, TINY, place=lambda jpg, desc: "外太空")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) == (50.0, 40.0)  # 維持原位
    assert any("無效" in w for w in warns)


def test_out_of_range_time_keeps_position():
    clip = _clip_with_sticker(start=5.0)  # 成品只有 1s，5.0 超出範圍
    warns = place_stickers(clip, TINY, place=lambda jpg, desc: "右下")
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) == (50.0, 40.0)
    assert any("超出範圍" in w for w in warns)


def test_no_sticker_track_is_noop():
    clip = Clip(id="c", session_id="s", title="t",
                segments=[VideoSegment(id="v", src_start=0.0, src_end=1.0)],
                tracks=[Track(id="f", kind="filter", items=[])])
    assert place_stickers(clip, TINY, place=lambda jpg, desc: "右下") == []
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_placement.py -q`
Expected: FAIL（`backend.planning.placement` 尚不存在）

- [ ] **Step 3: 實作 placement.py**

`backend/planning/placement.py`（新檔）：

```python
"""貼圖智慧版位：抽該貼圖對應的來源幀 → LLM 挑九宮格 → 寫回 x/y。

任何一步失敗一律降級（保留原位 + warning），不弄壞 clip。
中上（標題）、正下（字幕）為保留區，貼圖不放。
"""
from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

from backend.catalog.stickers import load_stickers
from backend.domain.clip import Clip, StickerItem
from backend.domain.timeline import build_spans, program_to_source

PlaceLLM = Callable[[bytes, str], str]  # (jpg_bytes, sticker_desc) -> 九宮格名稱

STICKER_ZONES = {"左上", "右上", "左中", "正中", "右中", "左下", "右下"}
ZONE_XY: dict[str, tuple[float, float]] = {
    "左上": (22.0, 18.0), "中上": (50.0, 14.0), "右上": (74.0, 18.0),
    "左中": (20.0, 50.0), "正中": (50.0, 50.0), "右中": (74.0, 50.0),
    "左下": (22.0, 80.0), "正下": (50.0, 84.0), "右下": (74.0, 80.0),
}

PLACE_SYSTEM = "你是短影音版面助手，替直式(9:16)畫面決定貼圖位置。"
PLACE_USER = (
    "這是一張 9:16 直式影片畫面(1080x1920)。要放一個貼圖：{desc}。\n"
    "用九宮格思考，從這 7 格挑一格（避開人臉、構圖自然）："
    "左上/右上/左中/正中/右中/左下/右下。\n"
    "注意：中上已有標題、正下已有字幕，兩處都不要放。\n"
    '只回 JSON：{{"zone":"...","reason":"..."}}'
)


def _extract_frame(video: Path, src_t: float, out: Path) -> Path | None:
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-ss", f"{src_t:.3f}", "-i", str(video),
             "-frames:v", "1", "-vf", "scale=512:-1", "-q:v", "3", str(out)],
            check=True, capture_output=True,
        )
    except (subprocess.CalledProcessError, OSError):
        return None
    return out if out.exists() else None


def _sticker_items(clip: Clip):
    for t in clip.tracks:
        if t.kind == "sticker":
            return t.items
    return []


def place_stickers(clip: Clip, video: Path, place: PlaceLLM) -> list[str]:
    """就地調整 clip 內貼圖 x/y。回 warnings。任何一步失敗 → 保留原位。"""
    items = _sticker_items(clip)
    if not items:
        return []
    spans = build_spans(clip.segments)
    catalog = {s.id: (s.name, s.category) for s in load_stickers()}
    warnings: list[str] = []

    with tempfile.TemporaryDirectory() as td:
        for i, item in enumerate(items):
            assert isinstance(item, StickerItem)
            src_t = program_to_source(spans, item.start)
            if src_t is None:
                warnings.append(f"貼圖 {item.asset_id} 的時間點超出範圍，維持原位")
                continue
            frame = _extract_frame(video, src_t, Path(td) / f"f{i}.jpg")
            if frame is None:
                warnings.append(f"貼圖 {item.asset_id} 抽幀失敗，維持原位")
                continue
            name, category = catalog.get(item.asset_id, (item.asset_id, "貼圖"))
            try:
                zone = place(frame.read_bytes(), f"{name}（{category}）").strip()
            except Exception as exc:  # LLM 失敗不擋出片
                warnings.append(
                    f"貼圖 {item.asset_id} 版位判斷失敗（{type(exc).__name__}），維持原位"
                )
                continue
            if zone not in STICKER_ZONES:
                warnings.append(f"貼圖 {item.asset_id} 版位回傳無效值「{zone}」，維持原位")
                continue
            item.x, item.y = ZONE_XY[zone]
    return warnings


def make_gateway_placer(model: str | None = None) -> PlaceLLM:
    """production 用：包 GatewayLLM.complete_json_vision，回傳 zone 字串。lazy 建 client。"""
    llm = None

    def place(jpg: bytes, desc: str) -> str:
        nonlocal llm
        if llm is None:
            from backend.llm.client import GatewayLLM

            llm = GatewayLLM(model=model)
        result = llm.complete_json_vision(PLACE_SYSTEM, PLACE_USER.format(desc=desc), jpg)
        return str(result.get("zone", "")).strip()

    return place
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_placement.py -q`
Expected: 全過（`test_places_sticker_to_zone` 會真的用 ffmpeg 對 tiny.mp4 抽幀，但 place 是 fake、不打 gateway）

- [ ] **Step 5: （可選）加 gateway 實測**

`tests/test_placement.py` 追加：

```python
import pytest


@pytest.mark.gateway
def test_gateway_placer_assigns_valid_zone():
    from backend.planning.placement import make_gateway_placer

    clip = _clip_with_sticker()
    place_stickers(clip, TINY, make_gateway_placer())
    item = clip.tracks[0].items[0]
    assert (item.x, item.y) in ZONE_XY.values()
```

Run: `uv run pytest tests/test_placement.py -q`（預設仍全過、gateway 測試被 deselect）

- [ ] **Step 6: Commit**

```bash
git add backend/planning/placement.py tests/test_placement.py
git commit -m "feat(planning): LLM sticker placement into safe zones

抽貼圖對應來源幀 → gpt-5.4 vision 從 7 個安全格挑一格 → 寫回 x/y；
中上/正下 保留給標題/字幕。失敗降級保留原位。"
```

---

### Task 4: 接進 process handler + 組裝根

**Files:**
- Modify: `backend/jobs/process.py`（`make_process_handler` 加 `place_llm`，在存 DB 前跑 placement）
- Modify: `backend/api/app.py:22`、`scripts/seed_demo.py:40`（傳入 `make_gateway_placer()`）
- Test: `tests/test_process_job.py`

**Interfaces:**
- Consumes: Task 3 `place_stickers` / `make_gateway_placer` / `PlaceLLM`
- Produces: `make_process_handler(repo, settings, llm=None, asr=None, place_llm: PlaceLLM | None = None)`；`place_llm` 為 None 時跳過 placement（測試預設路徑）

- [ ] **Step 1: 寫 handler 接線測試**

`tests/test_process_job.py` 追加。此測試的 `ctx` video 是**假檔**（`b"fake-video"`），所以 placement 抽幀會失敗 → 降級保留原位 + `抽幀失敗` warning —— 正好驗證「placement 有接上、且降級不弄壞出片」，完全不需要真影片或 gateway。導演回應複製 `_director_reply` 並塞一個貼圖 cue：

```python
def test_process_wires_sticker_placement(ctx):
    """placement 有接進 process job：貼圖會被送進 place_stickers。
    假 video → 抽幀失敗 → 降級保留原位 + warning（同時驗接線與降級）。"""
    settings, repo, transcript = ctx
    director = _director_reply(transcript)
    director["overlay_cues"] = [
        {"t": 0.1, "kind": "sticker", "asset": "laugh_tears", "duration": 0.5}
    ]
    llm = FakeLLM([
        *_analyst_and_scout(transcript),
        director,
        {"passed": True, "issues": [], "notes": ""},
    ])
    handler = make_process_handler(
        repo, settings, llm=llm, asr=_ExplodingASR(),
        place_llm=lambda jpg, desc: "右下",
    )
    repo.create_job("j1", "sess1", "process")

    warnings = handler(repo.claim_next_job())

    # 假 video 抽幀失敗 → placement 降級（證明 place_stickers 有被呼叫到這支貼圖）
    assert any("抽幀失敗" in w for w in warnings)
    # 出片不受影響、貼圖降級保留原位 (50, 40)
    clips = repo.get_clips("sess1")
    assert len(clips) == 1
    stickers = [it for tr in clips[0]["tracks"] if tr["kind"] == "sticker" for it in tr["items"]]
    assert stickers and (stickers[0]["x"], stickers[0]["y"]) == (50.0, 40.0)
```

> 註：貼圖真的「被移動」的行為已由 Task 3 的 `test_places_sticker_to_zone`（用真 tiny.mp4）證明；本步專門驗「接線 + 降級」。

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_process_job.py -k placement -q`
Expected: FAIL（`make_process_handler` 還沒有 `place_llm` 參數 → `TypeError`）

- [ ] **Step 3: 改 process handler**

`backend/jobs/process.py`：

檔頭 import 加：

```python
from backend.planning.placement import PlaceLLM, place_stickers
```

`make_process_handler` 簽名加參數：

```python
def make_process_handler(
    repo: Repo,
    settings: Settings,
    llm: LLMProvider | None = None,
    asr: ASRProvider | None = None,
    place_llm: PlaceLLM | None = None,
) -> JobHandler:
```

在 `clips = analyse(...)` 之後、**寫入 DB 之前**（現有的 `repo.clear_clips` 前）插入 placement，並把 warning 併進最後回傳：

```python
        # 2.5 貼圖智慧版位（可注入；失敗降級保留原位）
        place_warnings: list[str] = []
        if place_llm is not None:
            for clip in clips:
                place_warnings += place_stickers(clip, video, place_llm)
```

把結尾的回傳改成帶上 placement warnings：

```python
        if not clips:
            return ["這支直播沒有產出任何精華片段（可能候選過稀或全被審片閘門退件）"]
        return place_warnings
```

（原本 `return []` 改成 `return place_warnings`；`video` 變數在 handle 開頭已有。）

- [ ] **Step 4: 跑 process 測試確認通過**

Run: `uv run pytest tests/test_process_job.py -q`
Expected: 全過（新測試綠燈；既有測試不傳 `place_llm` → 跳過 placement → 行為不變）

- [ ] **Step 5: 接組裝根（production 開啟 placement）**

`backend/api/app.py`：檔頭 import 加 `from backend.planning.placement import make_gateway_placer`；把第 22 行

```python
        "process": make_process_handler(repo, settings),
```

改成

```python
        "process": make_process_handler(repo, settings, place_llm=make_gateway_placer()),
```

`scripts/seed_demo.py`：檔頭 import 加 `from backend.planning.placement import make_gateway_placer`；把

```python
        "process": make_process_handler(repo, settings),
```

改成

```python
        "process": make_process_handler(repo, settings, place_llm=make_gateway_placer()),
```

（`make_gateway_placer()` 只回一個 closure、lazy 建 GatewayLLM，import/啟動時不會連 gateway。）

- [ ] **Step 6: 全套測試 + 型別確認**

Run: `uv run pytest -q`
Expected: 全過（既有 298 + 新增測試；gateway/hyperframes 仍 deselect）

- [ ] **Step 7: Commit**

```bash
git add backend/jobs/process.py backend/api/app.py scripts/seed_demo.py tests/test_process_job.py
git commit -m "feat(process): wire LLM sticker placement into the process job

analyse 產出 clip 後、存 DB 前跑 place_stickers；warning 併入 job.warnings。
app/seed 傳入 make_gateway_placer()（lazy）。測試預設不注入 → 不打 gateway。"
```

---

## 完成後的狀態

- **字幕**：長句自動斷成多行、不超框，重點字上色照舊。
- **貼圖**：process 時由 gpt-5.4 看該幀，從 7 個安全格挑一格避開人臉；標題/字幕位置不動。
- **降級**：抽幀/LLM 任何失敗 → 貼圖保留原位 + warning，clip 照樣產出。
- **測試**：gateway-free 全綠；真 gateway vision 掛 `gateway` marker 手動驗。

## 已知風險與限制

- **vision 成本/延遲**：每貼圖一次 gateway 呼叫（`overlay_cues ≤ 6` 封頂），process 慢幾秒。
- **LLM 偶爾挑歪**：影響有限（貼圖稍偏，壓臉機率大降），無效輸出降級保留原位。若真實 clip 上不夠穩，後續可加 YuNet 硬約束（設計保留此後路）。
- **抽幀時間一致性**：`place_stickers` 與 render 共用同一份 `build_spans`/`program_to_source`，確保抽到正確的幀；測試涵蓋超出範圍情形。
- **字幕超長單句**：極長 ASR 單句只靠 render 斷行成多行（罕見），不動 planning 的切句。
