# P3 切角生成器 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 左側兩顆佔位按鈕做成真的——「生成更多片段」兩段式切角提案＋生成新候選片；「AI 重新編輯」以 dcut 30 支模板重包裝當前 clip（可 undo）。

**Architecture:** 單一包裝引擎 `TemplateStyler` 兩個入口。切角機材（`AngleScout`＋`Director.plan_angle`）建在互動路徑上，首輪 pipeline 不動。渲染器補一個 3 行改動讓同 kind 多軌串接（`tr-rhythm` 成立）。

**Tech Stack:** Python（FastAPI、pydantic、psycopg/Jsonb、既有 Agent 框架）、React + TypeScript。測試：pytest（testcontainers Postgres）、FakeLLM；前端只有 `tsc`/build。

**Spec:** `docs/superpowers/specs/2026-07-16-angle-generator-design.md`

## Global Constraints

- `style` 限定 5 個：`funny / touching / music / theme / hype`。
- 花字家族限定 10 個 id：`baofxiao / baochong / biaoti / chaofeng / ganga / jingxia / jinju / ktv / retie / xuannian`。
- 繁體中文；標題 ≤14 字（headline 經 `_fit_title` 截尾）。
- LLM 只給建議、規則層把關；`parse_style_plan` 常數（15–120s、≤4 段、單段 ≥8s）不改。
- 首輪 `analyse()`、`Director.plan` 一行不動。
- 一輪提案固定 3 個切角；切角片目標長 60–90 秒（prompt 要求）。
- 模板 30 支全上；face 運鏡不做；字型 v1 維持 `jf-openhuninn`；BGM 不做。
- 新增 clip 一律 append，不得觸發 `clear_clips`。
- 工作分支：`feat/angle-generator`（已存在，spec 已在其上）。
- 測試指令一律 `uv run pytest ...`（repo 根目錄執行）。

---

### Task 1: dcut 模板目錄 loader

**Files:**
- Create: `backend/catalog/template_catalog.json`（從 `~/dev/ai-templates/template_catalog.json` 複製；執行時修正——`assets/` 是 untracked＋prod 主機 bind-mount，放那裡會漏部署，改進版控隨 `COPY backend` 進 image）
- Create: `backend/catalog/ai_templates.py`
- Modify: `backend/config.py`（`Settings` 加 `template_catalog_path` 欄位，env 可覆寫）
- Test: `tests/test_ai_templates_catalog.py`

**Interfaces:**
- Consumes: `backend/catalog/filters.load_filters()`、`backend/catalog/templates.load_templates()`、`backend/config.get_settings()`
- Produces: `AiTemplate`（欄位 `id/name/tagline/angles/look_filter/look_rhythm/caption/copy_tone/pacing`，`caption: CaptionSpec` 欄位 `fx_family/fx_id/fill/stroke/position/size`）、`load_ai_templates() -> tuple[AiTemplate, ...]`、`get_ai_template(template_id: str) -> AiTemplate | None`

- [ ] **Step 1: 複製 catalog 進 assets**

```bash
cp ~/dev/ai-templates/template_catalog.json assets/template_catalog.json
```

- [ ] **Step 2: 寫失敗測試**

```python
# tests/test_ai_templates_catalog.py
"""dcut 模板目錄 loader:30 支全載、id 對照 filter/fx 目錄驗證與降級。"""
import json

import pytest

from backend.catalog.ai_templates import get_ai_template, load_ai_templates
from backend.catalog.filters import load_filters
from backend.catalog.templates import load_templates
from backend.config import get_settings


@pytest.fixture(autouse=True)
def _fresh_caches():
    """這組測試會動 PRISM_ASSETS_DIR,前後都把 settings/catalog 快取清乾淨。"""
    def clear():
        get_settings.cache_clear()
        for fn in (load_filters, load_templates, load_ai_templates):
            if hasattr(fn, "cache_clear"):
                fn.cache_clear()
    clear()
    yield
    clear()


def test_loads_all_30_templates():
    templates = load_ai_templates()
    assert len(templates) == 30
    ids = {t.id for t in templates}
    assert "reel-clean-lux" in ids and "highlight-burn" in ids


def test_every_id_resolves_against_catalogs():
    filter_ids = {f.id for f in load_filters()}
    fx_ids = {t.id for t in load_templates()}
    for t in load_ai_templates():
        assert t.look_filter in filter_ids, t.id
        assert t.look_rhythm is None or t.look_rhythm in filter_ids, t.id
        assert t.caption.fx_id in fx_ids, t.id


def test_copy_tone_extracted():
    for t in load_ai_templates():
        assert t.copy_tone.strip()
        assert "【" not in t.copy_tone  # 只取【文案語氣】段落內文,不含下一個標記


def test_get_ai_template():
    assert get_ai_template("meme-boom") is not None
    assert get_ai_template("nope") is None


def test_degrades_unknown_ids(tmp_path, monkeypatch):
    """濾鏡缺→filter_alt;節奏全缺→None;fx_id 缺→家族第一支。"""
    real_assets = get_settings().assets_dir
    (tmp_path / "filter_catalog.json").write_text(
        (real_assets / "filter_catalog.json").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "fx_catalog.json").write_text(
        (real_assets / "fx_catalog.json").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "template_catalog.json").write_text(json.dumps({
        "version": 1, "note": "", "templates": [{
            "id": "t1", "name": "測試", "tagline": "tag", "angles": ["高光"],
            "look": {"filter": "color-99-nope", "filter_alt": ["color-01-vivid"],
                     "rhythm": ["rhythm-24-speed-ramp"], "face": "face-01-bighead"},
            "caption": {"fx_family": "jinju", "fx_id": "jinju-99-nope", "font": "X",
                        "size": "M", "fill": "#FFFFFF", "stroke": "#000000",
                        "position": "lower-center", "case": "as-is"},
            "bgm_mood": "", "pacing": "慢", "prompt": "【文案語氣】溫柔。",
        }],
    }, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("PRISM_ASSETS_DIR", str(tmp_path))
    get_settings.cache_clear()
    load_ai_templates.cache_clear()

    t = load_ai_templates()[0]
    assert t.look_filter == "color-01-vivid"      # filter_alt 降級
    assert t.look_rhythm is None                   # rhythm-24 不在目錄(時間軸操作)
    assert t.caption.fx_id == "jinju-01-fade"      # 家族第一支
    assert t.copy_tone == "溫柔。"
```

- [ ] **Step 3: 跑測試確認失敗**

Run: `uv run pytest tests/test_ai_templates_catalog.py -v`
Expected: FAIL（`ModuleNotFoundError: backend.catalog.ai_templates`）

- [ ] **Step 4: 實作**

`backend/config.py` 的 `Settings` 加（放在 `filter_catalog_path` property 後面）：

```python
    @property
    def template_catalog_path(self) -> Path:
        return self.assets_dir / "template_catalog.json"
```

`backend/catalog/ai_templates.py`：

```python
"""dcut AI 風格模板目錄：載入 assets/template_catalog.json，對照 filter/fx 目錄驗證與降級。

face 運鏡與字型欄位本版一律忽略（PRISM 渲染器無人臉追蹤、assets 只有 jf-openhuninn）。
"""
from __future__ import annotations

from functools import lru_cache
import json
import re

from pydantic import BaseModel

from backend.catalog.filters import load_filters
from backend.catalog.templates import load_templates
from backend.config import get_settings


class CaptionSpec(BaseModel):
    fx_family: str
    fx_id: str
    fill: str
    stroke: str | None = None
    position: str
    size: str


class AiTemplate(BaseModel):
    id: str
    name: str
    tagline: str
    angles: list[str]
    look_filter: str
    look_rhythm: str | None
    caption: CaptionSpec
    copy_tone: str
    pacing: str


_TONE_RE = re.compile(r"【文案語氣】(.+?)(?:【|$)", re.S)


def _copy_tone(prompt: str, tagline: str) -> str:
    m = _TONE_RE.search(prompt)
    return m.group(1).strip() if m else tagline


@lru_cache
def load_ai_templates() -> tuple[AiTemplate, ...]:
    raw = json.loads(get_settings().template_catalog_path.read_text(encoding="utf-8"))
    filter_ids = {f.id for f in load_filters()}
    fx_ids = {t.id for t in load_templates()}
    family_first: dict[str, str] = {}
    for t in load_templates():
        family_first.setdefault(t.family, t.id)

    out: list[AiTemplate] = []
    for item in raw["templates"]:
        look = item["look"]
        flt = look["filter"]
        if flt not in filter_ids:  # 主濾鏡缺 → filter_alt 第一個存在的（實測 30 支全命中，純防禦）
            flt = next((f for f in look.get("filter_alt", []) if f in filter_ids), flt)
        rhythm = next((r for r in look.get("rhythm", []) if r in filter_ids), None)
        cap = item["caption"]
        fx_id = cap["fx_id"] if cap["fx_id"] in fx_ids else family_first.get(cap["fx_family"], cap["fx_id"])
        out.append(
            AiTemplate(
                id=item["id"],
                name=item["name"],
                tagline=item.get("tagline", ""),
                angles=item.get("angles", []),
                look_filter=flt,
                look_rhythm=rhythm,
                caption=CaptionSpec(
                    fx_family=cap["fx_family"],
                    fx_id=fx_id,
                    fill=cap.get("fill", "#ffffff"),
                    stroke=cap.get("stroke"),
                    position=cap.get("position", "lower-center"),
                    size=cap.get("size", "M"),
                ),
                copy_tone=_copy_tone(item.get("prompt", ""), item.get("tagline", "")),
                pacing=item.get("pacing", ""),
            )
        )
    return tuple(out)


def get_ai_template(template_id: str) -> AiTemplate | None:
    return next((t for t in load_ai_templates() if t.id == template_id), None)
```

- [ ] **Step 5: 跑測試確認通過**

Run: `uv run pytest tests/test_ai_templates_catalog.py -v`
Expected: 5 PASS

- [ ] **Step 6: Commit**

```bash
git add assets/template_catalog.json backend/catalog/ai_templates.py backend/config.py tests/test_ai_templates_catalog.py
git commit -m "feat(catalog): dcut AI 風格模板目錄 loader（30 支、id 驗證與降級）"
```

---

### Task 2: GET /api/ai-templates

**Files:**
- Create: `backend/api/routes/ai_templates.py`
- Modify: `backend/api/app.py`（掛 router）
- Test: `tests/test_api_ai_templates.py`

**Interfaces:**
- Consumes: `load_ai_templates()`（Task 1）
- Produces: `GET /api/ai-templates` → `[{id, name, tagline, angles}]`

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_api_ai_templates.py
"""GET /api/ai-templates：前端模板清單（取代 web mock）。"""


def test_lists_30_templates(client):
    resp = client.get("/api/ai-templates")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 30
    first = items[0]
    assert set(first) == {"id", "name", "tagline", "angles"}
```

（`client` fixture 已在 `tests/conftest.py`，不觸發 lifespan。）

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_ai_templates.py -v`
Expected: FAIL（404）

- [ ] **Step 3: 實作**

`backend/api/routes/ai_templates.py`：

```python
"""AI 風格模板目錄 API：前端 LeftPanel 的模板清單（取代 web/src/mock/aiTemplates.ts）。"""
from fastapi import APIRouter
from pydantic import BaseModel

from backend.catalog.ai_templates import load_ai_templates

router = APIRouter(prefix="/api", tags=["ai-templates"])


class AiTemplateOut(BaseModel):
    id: str
    name: str
    tagline: str
    angles: list[str]


@router.get("/ai-templates", response_model=list[AiTemplateOut])
def get_ai_templates() -> list[AiTemplateOut]:
    return [
        AiTemplateOut(id=t.id, name=t.name, tagline=t.tagline, angles=t.angles)
        for t in load_ai_templates()
    ]
```

`backend/api/app.py`：import 行改成

```python
from backend.api.routes import ai_templates, catalogs, clips, jobs, sessions, streamers
```

`include_router` 區塊加一行（放 `catalogs` 旁）：

```python
    app.include_router(ai_templates.router)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_ai_templates.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/api/routes/ai_templates.py backend/api/app.py tests/test_api_ai_templates.py
git commit -m "feat(api): GET /api/ai-templates 模板清單"
```

---

### Task 3: 渲染器同 kind 多軌串接

現況 `backend/render/filtergraph.py` 的 `_track()` 只回**第一條**同 kind 軌，第二條 filter 軌會被整條忽略——`tr-rhythm` 要成立必須先修這裡。改成串接所有同 kind 軌的 items（對 vfx 同理，行為更正確）。

**Files:**
- Modify: `backend/render/filtergraph.py:32-37`（`_track`）
- Test: `tests/test_filtergraph_multitrack.py`

**Interfaces:**
- Produces: `_track(clip, kind)` 回傳**所有**同 kind 軌的 items 串接（順序照 tracks 順序）。

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_filtergraph_multitrack.py
"""同 kind 多軌：第二條 filter 軌（tr-rhythm）的濾鏡必須進 filtergraph。"""
from pathlib import Path

from backend.catalog.registry import resolve_filter
from backend.domain.clip import Clip, FilterItem, Track, VideoSegment
from backend.render.filtergraph import build_style_filtergraph


def _clip_with_two_filter_tracks() -> Clip:
    return Clip(
        id="c1",
        session_id="s1",
        title="t",
        segments=[VideoSegment(id="seg0", src_start=0.0, src_end=10.0)],
        tracks=[
            Track(id="tr-filter", kind="filter", items=[
                FilterItem(id="flt0", kind="filter", start=0.0, end=10.0, filter_id="color-01-vivid"),
            ]),
            Track(id="tr-rhythm", kind="filter", items=[
                FilterItem(id="rhy0", kind="filter", start=0.0, end=10.0, filter_id="rhythm-15-pulse-zoom"),
            ]),
        ],
    )


def test_second_filter_track_reaches_filtergraph(tmp_path: Path):
    fc, _v, _a, warnings = build_style_filtergraph(
        _clip_with_two_filter_tracks(), (1080, 1920), None, [], [], tmp_path
    )
    color_vf, _ = resolve_filter("color-01-vivid")
    rhythm_vf, _ = resolve_filter("rhythm-15-pulse-zoom")
    assert color_vf in fc
    assert rhythm_vf in fc
    assert not warnings
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_filtergraph_multitrack.py -v`
Expected: FAIL（`rhythm_vf not in fc`——第二軌被 `_track` 丟掉）

（若 `resolve_filter` 回傳形狀不同（非 2-tuple），以 `backend/catalog/registry.py` 實際簽名修 test，不改產品碼。）

- [ ] **Step 3: 實作**

`backend/render/filtergraph.py` 的 `_track` 改成：

```python
def _track(clip: Clip, kind: str):
    """同 kind 的所有軌串接（照 tracks 順序）。多條 filter 軌 = 濾鏡依序疊加。"""
    return [item for t in clip.tracks if t.kind == kind for item in t.items]
```

- [ ] **Step 4: 跑新測試 + 既有 render 測試**

Run: `uv run pytest tests/test_filtergraph_multitrack.py tests/ -k "filtergraph or render or compile" -v`
Expected: 全 PASS（既有測試零回歸）

- [ ] **Step 5: Commit**

```bash
git add backend/render/filtergraph.py tests/test_filtergraph_multitrack.py
git commit -m "fix(render): 同 kind 多軌串接——第二條 filter/vfx 軌不再被忽略"
```

---

### Task 4: TemplateStyler（共用包裝引擎）

**Files:**
- Create: `backend/planning/template_styler.py`
- Test: `tests/test_template_styler.py`

**Interfaces:**
- Consumes: `AiTemplate`（Task 1）、`load_filters()`、`backend.planning.to_clip._fit_title`
- Produces: `apply_template(clip: Clip, template: AiTemplate) -> tuple[Clip, list[str]]`、`retitle(clip: Clip, title: str) -> Clip`

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_template_styler.py
"""模板重包裝：只換濾鏡/字幕樣式/標題花字，segments/貼圖/花字/spans 不動、冪等。"""
from backend.catalog.ai_templates import AiTemplate, CaptionSpec, get_ai_template
from backend.domain.clip import (
    Clip, FilterItem, StickerItem, TextItem, TextSpan, TextSpanStyle, TextStyle, Track, VideoSegment,
)
from backend.planning.template_styler import apply_template, retitle


def _clip() -> Clip:
    return Clip(
        id="c1", session_id="s1", title="原標題",
        segments=[VideoSegment(id="seg0", src_start=0.0, src_end=20.0)],
        tracks=[
            Track(id="tr-caption", kind="text", items=[
                TextItem(id="sub0", kind="text", start=0.0, end=3.0, text="哈囉大家好",
                         x=50.0, y=85.0, style=TextStyle(),
                         spans=[TextSpan(start=0, length=2, style=TextSpanStyle(color="#ff0000"))]),
            ]),
            Track(id="tr-headline", kind="text", items=[
                TextItem(id="title", kind="text", start=0.5, end=3.5, text="原標題",
                         x=50.0, y=15.0, style=TextStyle(template_id="biaoti-01-namecard"), spans=[]),
            ]),
            Track(id="tr-sticker", kind="sticker", items=[
                StickerItem(id="stk0", kind="sticker", start=1.0, end=3.0,
                            asset_id="stk-ok", x=50.0, y=40.0),
            ]),
            Track(id="tr-filter", kind="filter", items=[
                FilterItem(id="flt0", kind="filter", start=0.0, end=20.0, filter_id="color-05-hk-rich"),
            ]),
        ],
    )


def test_applies_template_look():
    tpl = get_ai_template("reel-clean-lux")  # filter=color-34-mist-fade / rhythm-15 / jinju-01-fade / lower-center / M
    styled, warnings = apply_template(_clip(), tpl)
    assert warnings == []
    flt = next(t for t in styled.tracks if t.id == "tr-filter")
    assert flt.items[0].filter_id == "color-34-mist-fade"
    rhy = next(t for t in styled.tracks if t.id == "tr-rhythm")
    assert rhy.items[0].filter_id == "rhythm-15-pulse-zoom"
    head = next(t for t in styled.tracks if t.id == "tr-headline")
    assert head.items[0].style.template_id == "jinju-01-fade"
    sub = next(t for t in styled.tracks if t.id == "tr-caption").items[0]
    assert sub.style.color == tpl.caption.fill
    assert sub.style.font_size == 52 and sub.y == 85.0     # M / lower-center
    assert sub.style.template_id is None                    # 不套花字模板
    assert sub.spans and sub.spans[0].style.color == "#ff0000"  # highlight spans 保留
    stk = next(t for t in styled.tracks if t.id == "tr-sticker")
    assert stk.items[0].asset_id == "stk-ok"                # 內容軌不動


def test_idempotent():
    tpl = get_ai_template("meme-boom")
    once, _ = apply_template(_clip(), tpl)
    twice, _ = apply_template(once, tpl)
    assert once.model_dump() == twice.model_dump()


def test_missing_tracks_are_tolerated():
    bare = Clip(id="c2", session_id="s1", title="無軌",
                segments=[VideoSegment(id="seg0", src_start=0.0, src_end=10.0)], tracks=[])
    tpl = get_ai_template("highlight-burn")
    styled, _ = apply_template(bare, tpl)
    flt = next(t for t in styled.tracks if t.id == "tr-filter")   # 沒有濾鏡軌 → 建一條
    assert flt.items[0].filter_id == tpl.look_filter
    assert not any(t.id == "tr-headline" for t in styled.tracks)  # 標題不存在 → 跳過不補建


def test_unknown_filter_warns_and_keeps_original():
    tpl = AiTemplate(id="x", name="x", tagline="", angles=[],
                     look_filter="color-99-nope", look_rhythm=None,
                     caption=CaptionSpec(fx_family="jinju", fx_id="jinju-01-fade",
                                         fill="#ffffff", stroke=None, position="lower-center", size="M"),
                     copy_tone="", pacing="")
    styled, warnings = apply_template(_clip(), tpl)
    assert any("不在目錄" in w for w in warnings)
    flt = next(t for t in styled.tracks if t.id == "tr-filter")
    assert flt.items[0].filter_id == "color-05-hk-rich"  # 保留原濾鏡


def test_retitle_updates_title_and_headline():
    clip = retitle(_clip(), "這是一個非常非常長的新標題超過十四個字")
    assert clip.title.startswith("這是一個")
    head = next(t for t in clip.tracks if t.id == "tr-headline")
    assert head.items[0].text.endswith("…") and len(head.items[0].text) == 14
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_template_styler.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作**

`backend/planning/template_styler.py`：

```python
"""模板重包裝引擎：dcut 模板 → clip 的濾鏡/字幕樣式/標題花字。純函式、冪等。

只重包裝：segments / 貼圖 / 特效 / 漂浮花字 / highlight spans 一律不動——
那些是內容驅動的。標題「文字」的語氣重寫由 Stylist agent 負責（retitle 收尾）。
"""
from __future__ import annotations

import re

from backend.catalog.ai_templates import AiTemplate
from backend.catalog.filters import load_filters
from backend.domain.clip import Clip, FilterItem, Track
from backend.planning.to_clip import _fit_title

SIZE_TO_FONT = {"S": 44, "M": 52, "L": 64, "XL": 76}
STROKE_WIDTH = 3
TITLE_MAX = 20  # clip.title 的上限（headline 另經 _fit_title 截 14）

_HEX6 = re.compile(r"^#[0-9a-fA-F]{6}$")
_RGBA = re.compile(r"^rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")


def _stroke_hex(stroke: str | None) -> str | None:
    """hex 直接用；rgba 捨 alpha 轉 hex；解析不出 → None（不套描邊）。"""
    if not stroke:
        return None
    s = stroke.strip()
    if _HEX6.match(s):
        return s.lower()
    m = _RGBA.match(s)
    if m:
        r, g, b = (min(255, int(x)) for x in m.groups())
        return f"#{r:02x}{g:02x}{b:02x}"
    return None


def _caption_y(position: str) -> float:
    """dcut position → 字幕中心 y（0..100）。值域見 spec §3.1。"""
    if "lower" in position:
        return 85.0
    if "upper" in position:
        return 25.0
    if "center" in position:
        return 55.0
    return 85.0


def apply_template(clip: Clip, template: AiTemplate) -> tuple[Clip, list[str]]:
    warnings: list[str] = []
    total = clip.program_duration()
    tracks = [t.model_copy(deep=True) for t in clip.tracks]

    # 1. 色調濾鏡：換第一條非 rhythm 的 filter 軌；沒有就建 tr-filter
    if template.look_filter in {f.id for f in load_filters()}:
        item = FilterItem(id="flt0", kind="filter", start=0.0, end=total, filter_id=template.look_filter)
        color = next((t for t in tracks if t.kind == "filter" and t.id != "tr-rhythm"), None)
        if color is None:
            tracks.append(Track(id="tr-filter", kind="filter", items=[item]))
        else:
            color.items = [item]
    else:
        warnings.append(f"模板濾鏡 {template.look_filter} 不在目錄，保留原濾鏡")

    # 2. 節奏濾鏡：獨立 tr-rhythm 軌（渲染端同 kind 多軌已串接，見 filtergraph._track）
    if template.look_rhythm:
        item = FilterItem(id="rhy0", kind="filter", start=0.0, end=total, filter_id=template.look_rhythm)
        rhythm = next((t for t in tracks if t.id == "tr-rhythm"), None)
        if rhythm is None:
            tracks.append(Track(id="tr-rhythm", kind="filter", items=[item]))
        else:
            rhythm.items = [item]

    # 3. 標題花字模板（軌或 item 不存在 → 跳過，不補建）
    headline = next((t for t in tracks if t.id == "tr-headline"), None)
    if headline is not None and headline.items and headline.items[0].kind == "text":
        h = headline.items[0]
        h.style = h.style.model_copy(update={"template_id": template.caption.fx_id})

    # 4. 字幕純樣式：不動 template_id（套了花字模板 highlight spans 會失效）
    caption = next((t for t in tracks if t.id == "tr-caption"), None)
    if caption is not None:
        stroke = _stroke_hex(template.caption.stroke)
        y = _caption_y(template.caption.position)
        size = SIZE_TO_FONT.get(template.caption.size, 52)
        for it in caption.items:
            if it.kind != "text":
                continue
            it.y = y
            it.style = it.style.model_copy(update={
                "color": template.caption.fill,
                "stroke_color": stroke if stroke else it.style.stroke_color,
                "stroke_width": STROKE_WIDTH if stroke else 0,
                "font_size": size,
            })

    return clip.model_copy(update={"tracks": tracks}), warnings


def retitle(clip: Clip, title: str) -> Clip:
    """換 clip.title 並同步 tr-headline 標題文字（_fit_title 截 14 字）。"""
    tracks = []
    for t in clip.tracks:
        if t.id == "tr-headline" and t.items and t.items[0].kind == "text":
            first = t.items[0].model_copy(update={"text": _fit_title(title)})
            tracks.append(t.model_copy(update={"items": [first, *t.items[1:]]}))
        else:
            tracks.append(t)
    return clip.model_copy(update={"title": title[:TITLE_MAX], "tracks": tracks})
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_template_styler.py -v`
Expected: 5 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/planning/template_styler.py tests/test_template_styler.py
git commit -m "feat(planning): TemplateStyler 模板重包裝引擎（濾鏡/字幕樣式/標題花字）"
```

---

### Task 5: Stylist agent（標題語氣重寫）

**Files:**
- Create: `backend/llm/agents/stylist.py`
- Test: `tests/test_stylist.py`

**Interfaces:**
- Consumes: `Agent`（`backend/llm/agents/base.py`）、`AiTemplate.copy_tone`
- Produces: `Stylist(llm).restyle_title(template: AiTemplate, current_title: str, excerpt: str) -> str | None`（None = 不換標題）

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_stylist.py
"""Stylist：依模板文案語氣重寫標題；任何失敗回 None、不擋包裝。"""
from backend.catalog.ai_templates import AiTemplate, CaptionSpec
from backend.llm.agents.stylist import Stylist
from backend.llm.client import FakeLLM

TPL = AiTemplate(id="x", name="x", tagline="", angles=[],
                 look_filter="color-01-vivid", look_rhythm=None,
                 caption=CaptionSpec(fx_family="jinju", fx_id="jinju-01-fade",
                                     fill="#fff", stroke=None, position="lower-center", size="M"),
                 copy_tone="溫柔、留白", pacing="慢")


class _Boom:
    def complete_json(self, system, user):
        raise RuntimeError("gateway down")


def test_returns_new_title():
    llm = FakeLLM([{"title": "深夜的一句真心話"}])
    assert Stylist(llm).restyle_title(TPL, "原標題", "逐字稿…") == "深夜的一句真心話"
    system, user = llm.calls[0]
    assert "溫柔、留白" in user and "原標題" in user


def test_same_or_empty_title_returns_none():
    assert Stylist(FakeLLM([{"title": "原標題"}])).restyle_title(TPL, "原標題", "") is None
    assert Stylist(FakeLLM([{"title": "  "}])).restyle_title(TPL, "原標題", "") is None


def test_llm_error_returns_none():
    assert Stylist(_Boom()).restyle_title(TPL, "原標題", "") is None
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_stylist.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作**

`backend/llm/agents/stylist.py`：

```python
"""包裝文案 agent：依 dcut 模板的文案語氣重寫標題。失敗一律回 None——不擋包裝。"""
from __future__ import annotations

from backend.catalog.ai_templates import AiTemplate
from backend.llm.agents.base import Agent

SYSTEM = """你是短影音文案編輯。你會收到：一支精華片的目前標題、成品逐字稿摘要、目標風格的「文案語氣」描述。
依該語氣重寫標題：繁體中文、14 字以內、必須與目前標題不同、要貼片子實際內容；語氣描述有要求 emoji 才加 emoji，不要加 hashtag。
回傳 JSON：{"title": "..."}"""

EXCERPT_CHARS = 2000
TITLE_MAX = 20


class Stylist(Agent):
    system = SYSTEM

    def restyle_title(self, template: AiTemplate, current_title: str, excerpt: str) -> str | None:
        user = (
            f"目前標題：{current_title}\n"
            f"目標文案語氣：{template.copy_tone}\n\n"
            f"成品逐字稿摘要：\n{excerpt[:EXCERPT_CHARS]}"
        )
        try:
            result = self.ask(user)
        except Exception:  # noqa: BLE001 — 標題重寫是加分項，LLM 掛不擋包裝
            return None
        title = str(result.get("title", "")).strip()
        if not title or title == current_title:
            return None
        return title[:TITLE_MAX]
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_stylist.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/llm/agents/stylist.py tests/test_stylist.py
git commit -m "feat(llm): Stylist agent——依模板文案語氣重寫標題"
```

---

### Task 6: POST /api/clips/{clip_id}/restyle

**Files:**
- Modify: `backend/api/routes/clips.py`
- Test: `tests/test_api_restyle.py`

**Interfaces:**
- Consumes: `get_ai_template`、`apply_template`、`retitle`、`Stylist`、`load_session_transcript`
- Produces: `POST /api/clips/{clip_id}/restyle` body `{"templateId": str, "clip": <Clip JSON>}` → `{"clip": <Clip JSON>, "warnings": [str]}`（不落 DB）

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_api_restyle.py
"""restyle：吃前端當前 clip、重包裝後原樣回傳，不落 DB。"""
import pytest

import backend.api.routes.clips as clips_routes


@pytest.fixture
def styled_session(api, create_session):
    """一個 session + 一支存好的 clip，回 (client, repo, clip_json)。"""
    client, repo, _worker = api
    r = create_session(client, with_log=False)
    sid = r.json()["id"]
    clip = {
        "id": "c1", "sessionId": sid, "title": "原標題", "coverAt": None, "tags": [],
        "reason": "", "segments": [{"id": "seg0", "srcStart": 0.0, "srcEnd": 10.0,
                                    "transitionOut": None, "score": 0.0, "signalLabel": "",
                                    "trigUser": "", "trigText": ""}],
        "tracks": [],
    }
    return client, repo, clip


class _FakeStylist:
    def __init__(self, *a, **k): ...
    def restyle_title(self, template, current_title, excerpt):
        return "重寫後標題"


def test_restyle_returns_styled_clip(styled_session, monkeypatch):
    client, repo, clip = styled_session
    monkeypatch.setattr(clips_routes, "Stylist", _FakeStylist)
    resp = client.post("/api/clips/c1/restyle", json={"templateId": "reel-clean-lux", "clip": clip})
    assert resp.status_code == 200
    body = resp.json()
    assert body["clip"]["title"] == "重寫後標題"
    kinds = {t["id"]: t for t in body["clip"]["tracks"]}
    assert kinds["tr-filter"]["items"][0]["filterId"] == "color-34-mist-fade"
    assert repo.get_clip("c1") is None  # 不落 DB


def test_restyle_unknown_template_404(styled_session):
    client, _repo, clip = styled_session
    resp = client.post("/api/clips/c1/restyle", json={"templateId": "nope", "clip": clip})
    assert resp.status_code == 404


def test_restyle_id_mismatch_422(styled_session):
    client, _repo, clip = styled_session
    resp = client.post("/api/clips/other/restyle", json={"templateId": "meme-boom", "clip": clip})
    assert resp.status_code == 422
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_restyle.py -v`
Expected: FAIL（404/405——路由不存在）

- [ ] **Step 3: 實作**

`backend/api/routes/clips.py` 補 import：

```python
import json

from pydantic import BaseModel, Field, ValidationError

from backend.api.deps import get_storage
from backend.asr.cache import load_session_transcript
from backend.catalog.ai_templates import get_ai_template
from backend.llm.agents.stylist import Stylist
from backend.planning.template_styler import apply_template, retitle
from backend.store.blobs import Storage
```

（既有 import 保留；重複的合併。）路由檔尾端加：

```python
class RestyleBody(BaseModel):
    template_id: str = Field(alias="templateId")
    clip: dict


@router.post("/{clip_id}/restyle")
def restyle_clip(
    clip_id: str,
    body: RestyleBody,
    storage: Storage = Depends(get_storage),
) -> dict:
    """依 dcut 模板重包裝「前端當前 clip」（可能剛剪過未存，所以吃 body 不讀 DB）。
    不落 DB——落地交給前端既有的 30s 自動存/播放前存檔；前端把回傳 clip 推進 undo 歷史。"""
    template = get_ai_template(body.template_id)
    if template is None:
        raise HTTPException(status_code=404, detail=f"模板不存在：{body.template_id}")
    try:
        clip = Clip.model_validate(body.clip)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if clip.id != clip_id:
        raise HTTPException(status_code=422, detail="clip.id 與路徑不符")

    styled, warnings = apply_template(clip, template)
    excerpt = ""
    transcript = load_session_transcript(storage, clip.session_id)
    if transcript is not None:
        excerpt = "\n".join(transcript.excerpt(s.src_start, s.src_end) for s in styled.segments)
    new_title = Stylist().restyle_title(template, styled.title, excerpt)
    if new_title:
        styled = retitle(styled, new_title)
    else:
        warnings.append("標題語氣重寫未成功，保留原標題")
    return {"clip": json.loads(styled.model_dump_json(by_alias=True)), "warnings": warnings}
```

（`Clip`、`HTTPException`、`Depends` 已在該檔 import。）

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_restyle.py -v`
Expected: 3 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/api/routes/clips.py tests/test_api_restyle.py
git commit -m "feat(api): POST /clips/{id}/restyle——模板重包裝當前 clip（不落 DB）"
```

---

### Task 7: Angle 模型與 parse_angles

**Files:**
- Create: `backend/planning/angles.py`
- Test: `tests/test_angles.py`

**Interfaces:**
- Consumes: `load_ai_templates()`
- Produces: `Angle`（pydantic：`id/name/brief/style/template_id`）、`STYLES`、`STYLE_DEFAULT_TEMPLATE`、`preset_angles() -> list[Angle]`、`parse_angles(result: dict, exclude: set[str] | None) -> list[Angle]`、`clamp_transcript(text: str) -> str`

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_angles.py
"""Angle 驗證層：非法收斂、exclude 過濾、不足補預設、超長截斷。"""
from backend.planning.angles import Angle, clamp_transcript, parse_angles, preset_angles


def _raw(name="南北粽戰爭", style="funny", template_id="meme-boom"):
    return {"name": name, "brief": "挑立場衝突的段落", "style": style, "template_id": template_id}


def test_parses_three_angles():
    out = parse_angles({"angles": [_raw("A"), _raw("B"), _raw("C"), _raw("D")]})
    assert [a.name for a in out] == ["A", "B", "C"]
    assert all(a.id.startswith("angle-") for a in out)


def test_illegal_style_and_template_fall_back():
    out = parse_angles({"angles": [_raw(style="dramatic", template_id="nope")]})
    a = out[0]
    assert a.style == "theme"
    assert a.template_id == "knowledge-editorial"  # theme 的預設模板


def test_exclude_and_shortfall_fill_with_presets():
    out = parse_angles({"angles": [_raw("已看過")]}, exclude={"已看過"})
    assert len(out) == 3
    assert {a.name for a in out} <= {p.name for p in preset_angles()}


def test_garbage_returns_presets():
    assert len(parse_angles({})) == 3
    assert len(parse_angles({"angles": "not-a-list"})) == 3


def test_name_brief_truncated():
    out = parse_angles({"angles": [_raw(name="超" * 30)]})
    assert len(out[0].name) == 20


def test_clamp_transcript_keeps_head_and_tail():
    text = "頭" * 5000 + "尾" * 5000
    clamped = clamp_transcript(text)
    assert len(clamped) < 9000
    assert clamped.startswith("頭") and clamped.endswith("尾") and "（中略）" in clamped
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_angles.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作**

`backend/planning/angles.py`：

```python
"""切角：LLM 提案的「這場最值得剪的看法」。style 給選段調性與審核分流，template_id 給包裝。"""
from __future__ import annotations

import uuid

from pydantic import BaseModel

from backend.catalog.ai_templates import load_ai_templates

STYLES = ("funny", "touching", "music", "theme", "hype")
NAME_MAX = 20
BRIEF_MAX = 80
TRANSCRIPT_CHARS = 8000

STYLE_DEFAULT_TEMPLATE = {
    "funny": "meme-boom",
    "touching": "warm-essay",
    "music": "music-ktv",
    "theme": "knowledge-editorial",
    "hype": "highlight-burn",
}


class Angle(BaseModel):
    id: str
    name: str
    brief: str
    style: str
    template_id: str


def _new_id() -> str:
    return f"angle-{uuid.uuid4().hex[:6]}"


def preset_angles() -> list[Angle]:
    """LLM 掛掉時的固定三角（名場面/玩梗/圈粉）。函式而非常數：每次呼叫產新 id。"""
    return [
        Angle(id=_new_id(), name="名場面", style="hype", template_id="highlight-burn",
              brief="挑整場情緒最高、聊天室最炸的完整事件，呈現這場的高光時刻"),
        Angle(id=_new_id(), name="玩梗", style="funny", template_id="meme-boom",
              brief="挑好笑、能做成梗的段落：口誤、吐槽、誇張反應，節奏要快"),
        Angle(id=_new_id(), name="圈粉", style="touching", template_id="creator-brand",
              brief="挑展現主播魅力與真誠的段落：暖心互動、金句、才藝，讓陌生人想追蹤"),
    ]


def parse_angles(result: dict, exclude: set[str] | None = None) -> list[Angle]:
    """LLM 回應 → 驗證/收斂/補齊，恆回 1~3 個合法 Angle（垃圾輸入 → 純預設）。"""
    exclude = exclude or set()
    template_ids = {t.id for t in load_ai_templates()}
    out: list[Angle] = []
    items = result.get("angles")
    for item in items if isinstance(items, list) else []:
        if len(out) >= 3 or not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()[:NAME_MAX]
        brief = str(item.get("brief", "")).strip()[:BRIEF_MAX]
        style = str(item.get("style", "")).strip()
        template_id = str(item.get("template_id", "")).strip()
        if not name or not brief or name in exclude:
            continue
        if style not in STYLES:
            style = "theme"
        if template_id not in template_ids:
            template_id = STYLE_DEFAULT_TEMPLATE[style]
        out.append(Angle(id=_new_id(), name=name, brief=brief, style=style, template_id=template_id))
    for p in preset_angles():  # 不足 3 → 用預設補（跳過 exclude 與同名）
        if len(out) >= 3:
            break
        if p.name in exclude or any(a.name == p.name for a in out):
            continue
        out.append(p)
    return out


def clamp_transcript(text: str) -> str:
    """全稿超過上限 → 取頭尾各半（AngleScout 與 plan_angle 共用的長稿策略）。"""
    if len(text) <= TRANSCRIPT_CHARS:
        return text
    half = TRANSCRIPT_CHARS // 2
    return f"{text[:half]}\n…（中略）…\n{text[-half:]}"
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_angles.py -v`
Expected: 6 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/planning/angles.py tests/test_angles.py
git commit -m "feat(planning): Angle 模型與 parse_angles 驗證層（預設三角降級）"
```

---

### Task 8: AngleScout agent

**Files:**
- Create: `backend/llm/agents/angle_scout.py`
- Test: `tests/test_angle_scout.py`

**Interfaces:**
- Consumes: `Agent`、`parse_angles`、`preset_angles`、`clamp_transcript`、`load_ai_templates`、`AnnotatedTranscript.excerpt`
- Produces: `AngleScout(llm).suggest(transcript, duration_sec: float, existing_titles: list[str], hotspots: list[str], exclude: set[str]) -> list[Angle]`

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_angle_scout.py
"""AngleScout：讀全稿+熱點提案 3 切角；LLM 掛 → 預設三角。"""
from pathlib import Path

import pytest

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.angle_scout import AngleScout
from backend.llm.client import FakeLLM

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


@pytest.fixture
def transcript() -> AnnotatedTranscript:
    return AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


class _Boom:
    def complete_json(self, system, user):
        raise RuntimeError("down")


def test_suggests_three_angles(transcript):
    llm = FakeLLM([{"angles": [
        {"name": "南北大戰", "brief": "挑衝突", "style": "funny", "template_id": "meme-boom"},
        {"name": "深夜電台", "brief": "挑真心話", "style": "touching", "template_id": "night-radio"},
        {"name": "神操作", "brief": "挑高能", "style": "hype", "template_id": "highlight-burn"},
    ]}])
    duration = transcript.segments[-1].end
    out = AngleScout(llm).suggest(transcript, duration, ["舊主題"], ["[10-20s] 聊天爆量"], set())
    assert [a.name for a in out] == ["南北大戰", "深夜電台", "神操作"]
    _system, user = llm.calls[0]
    assert "舊主題" in user and "[10-20s] 聊天爆量" in user
    assert "meme-boom" in user  # 模板選單有進 prompt


def test_llm_failure_returns_presets(transcript):
    duration = transcript.segments[-1].end
    out = AngleScout(_Boom()).suggest(transcript, duration, [], [], {"玩梗"})
    assert len(out) == 2  # 預設三角剔掉 exclude 的「玩梗」
    assert {a.name for a in out} == {"名場面", "圈粉"}
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_angle_scout.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作**

`backend/llm/agents/angle_scout.py`：

```python
"""切角建議 agent：讀全稿＋聊天熱點，提案 3 個互斥切角，各綁一支 dcut 模板。

驗證與降級在 planning/angles.parse_angles（LLM 只給建議、規則層把關）。
"""
from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.catalog.ai_templates import load_ai_templates
from backend.llm.agents.base import Agent
from backend.planning.angles import Angle, clamp_transcript, parse_angles, preset_angles

SYSTEM = """你是短影音選題企劃。你會收到一場直播的逐字稿（帶時間戳）、聊天室熱點區間、已生成過的精華片主題、排除清單、以及可用的風格模板清單。
提案 3 個「切角」——這場最值得剪成短影音的三種不同看法。規則：
1. 三個切角必須互斥：各自回答「這場哪裡最值得看」的不同答案，主題不可重疊。
2. 避開「已生成主題」與「排除清單」，提出新的看法。
3. name：切角名，2~10 字，像企劃標題（例：南北粽戰爭、深夜真心話）。
4. brief：一句「這個切角要挑什麼段落」的選段準則（不是劇情總結），40 字以內。
5. style 五選一：funny（好笑）/touching（溫馨感人）/music（唱歌音樂）/theme（主題閒聊、知識、觀點）/hype（高能、誇張、不可思議）。
6. template_id：從模板清單挑一支最貼這個切角氛圍的。
回傳 JSON：{"angles":[{"name":"...","brief":"...","style":"...","template_id":"..."},{...},{...}]}"""


def _template_menu() -> str:
    return "\n".join(
        f"- {t.id}｜{t.name}｜切角：{'/'.join(t.angles)}｜{t.tagline}" for t in load_ai_templates()
    )


class AngleScout(Agent):
    system = SYSTEM

    def suggest(
        self,
        transcript: AnnotatedTranscript,
        duration_sec: float,
        existing_titles: list[str],
        hotspots: list[str],
        exclude: set[str],
    ) -> list[Angle]:
        full = clamp_transcript(transcript.excerpt(0.0, duration_sec))
        user = (
            f"已生成主題：{'、'.join(t for t in existing_titles if t) or '（無）'}\n"
            f"排除清單：{'、'.join(sorted(exclude)) or '（無）'}\n"
            f"聊天室熱點：\n{chr(10).join(hotspots) or '（無）'}\n\n"
            f"可用模板：\n{_template_menu()}\n\n"
            f"逐字稿：\n{full}"
        )
        try:
            result = self.ask(user)
        except Exception:  # noqa: BLE001 — 提案失敗降級預設三角，流程照走
            return [a for a in preset_angles() if a.name not in exclude][:3]
        return parse_angles(result, exclude)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_angle_scout.py -v`
Expected: 2 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/llm/agents/angle_scout.py tests/test_angle_scout.py
git commit -m "feat(llm): AngleScout——全稿切角提案（互斥三角+模板綁定）"
```

---

### Task 9: Director.plan_angle 與 _signal_label

**Files:**
- Modify: `backend/llm/agents/director.py`（加 `ANGLE_DIRECTOR_SYSTEM` 與 `plan_angle`；`plan`/`revise`/`regen_field` 不動）
- Modify: `backend/planning/to_clip.py`（`_signal_label` 補 `"angle"` 分支）
- Test: `tests/test_director_angle.py`

**Interfaces:**
- Consumes: `Angle`、`clamp_transcript`、`parse_style_plan`、`asset_menu`、`CandidateWindow`/`SignalEvidence`
- Produces: `Director(llm).plan_angle(transcript, duration_sec: float, assets: set[str], angle: Angle, hotspots: list[str] | None) -> ClipPlan | None`；`_signal_label`：evidence 有 `signal="angle"` → 回切角名截 6 字（空則「切角」）

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_director_angle.py
"""plan_angle：跨全場選段、style 由切角鎖定、synth_window 不觸發唱歌夾界。"""
from pathlib import Path

import pytest

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.director import Director
from backend.llm.client import FakeLLM
from backend.planning.angles import Angle
from backend.planning.models import ClipPlan
from backend.planning.to_clip import _signal_label
from backend.signals.models import CandidateWindow, SignalEvidence

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"

ANGLE = Angle(id="angle-abc123", name="南北粽戰爭", brief="挑立場衝突段落",
              style="hype", template_id="highlight-burn")


@pytest.fixture
def transcript() -> AnnotatedTranscript:
    return AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


def _director_reply(transcript, style="funny"):
    lo, hi = transcript.segments[20], transcript.segments[30]
    return {"usable": True, "segments": [{"start": lo.start, "end": hi.end}],
            "clip_type": "retention", "style": style, "title": "測試標題",
            "hashtags": ["#t"], "reason": "r", "highlight_words": [], "overlay_cues": []}


def test_plan_angle_locks_style(transcript):
    duration = transcript.segments[-1].end
    llm = FakeLLM([_director_reply(transcript, style="funny")])  # LLM 不聽話回 funny
    plan = Director(llm).plan_angle(transcript, duration, set(), ANGLE, ["[10-20s] 聊天爆量"])
    assert plan is not None
    assert plan.style == "hype"          # 收斂到切角的 style
    assert plan.clip_id == "angle-abc123"
    _system, user = llm.calls[0]
    assert "南北粽戰爭" in user and "挑立場衝突段落" in user


def test_plan_angle_unusable_returns_none(transcript):
    duration = transcript.segments[-1].end
    plan = Director(FakeLLM([{"usable": False}])).plan_angle(transcript, duration, set(), ANGLE, None)
    assert plan is None


def test_signal_label_shows_angle_name():
    window = CandidateWindow(start=0, end=100, score=0,
                             evidence=[SignalEvidence(signal="angle", detail="南北粽戰爭大亂鬥")])
    plan = ClipPlan(clip_id="x", segments=[], clip_type="retention", style="hype",
                    title="t", hashtags=[], reason="", source_window=window)
    assert _signal_label(plan) == "南北粽戰爭大"  # 截 6 字
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_director_angle.py -v`
Expected: FAIL（`plan_angle` 不存在）

- [ ] **Step 3: 實作**

`backend/llm/agents/director.py` 補 import：

```python
from backend.planning.angles import Angle, clamp_transcript
from backend.signals.models import SignalEvidence
```

（`CandidateWindow` 已 import。）加 prompt 常數（放 `REGEN_SYSTEM` 後面）：

```python
ANGLE_DIRECTOR_SYSTEM = """你是短影音導演。你會收到：一場直播的完整逐字稿（帶時間戳）、聊天室熱點區間、可用素材清單（貼圖、特效）、以及【本次切角】——這支片要呈現的看法與選段準則。
你的任務是產出一份「導演腳本」，規則：
1. segments 2~4 段：跨全場挑「最貼本次切角」的高光段落，串成一支 60~90 秒的濃縮精華。每段對齊語句邊界（開頭不可從話講到一半開始，結尾把話收完），段與段串起來必須敘事連貫，每一段都要推進敘事——內容重複的段落只保留講得最好的那段。只挑真的貼切角的段落，湊不出 60 秒就給短一點，完全湊不出就 usable=false。
2. 單段至少 8 秒，總長以 60~90 秒為目標（上限 120 秒）。
3. style 已由切角決定，回傳時照抄切角的 style。
4. highlight_words：從逐字稿挑 3~8 個重點詞（爆點詞、笑點詞、情緒詞），字幕遇到會以花字強調。必須是逐字稿實際出現的詞。
5. overlay_cues：跟著爆點/高能/轉折鋪 2~5 個貼圖/特效 cue，t 為相對成品開頭的秒數、必須落在成品總長內；asset 只能從素材清單選 id。情緒峰值放貼圖、「不可思議/奇蹟」時刻放 bloom(提亮光暈)、高能/爆笑時刻放 shake(震動)、命中/轉折瞬間放 flash(白色閃光)。每個 cue 都要對到畫面上真的發生的事，不要硬塞。
6. clip_type 二選一：retention（照粉絲口味、可用內梗）或 acquisition（陌生人零前提可懂）。依賴直播脈絡就選 retention。
7. title 要貼切角的角度、有吸引力（繁體中文，短影音風格，14 字以內），hashtags 3–5 個。
8. fancy_cues：跟著爆點鋪「漂浮花字」cue——60 秒以上的片給 5~8 個，每個都要對到一句真的金句/爆點。t 為相對成品開頭的秒數（必須落在成品總長內）；text 是 2~6 字短爆點詞；family 依情緒語意十選一：baofxiao(爆笑)/baochong(數字暴衝)/jingxia(驚嚇)/jinju(金句)/ktv(歌詞)/retie(熱血)/chaofeng(嘲諷)/ganga(尷尬)/biaoti(標題感)/xuannian(懸念)。
回傳 JSON：
{"usable": true/false,
 "segments": [{"start": 秒, "end": 秒}],
 "clip_type": "retention"或"acquisition", "style": "funny/touching/music/theme/hype",
 "title": "...", "hashtags": ["..."], "reason": "剪輯與素材配置的理由",
 "highlight_words": ["..."],
 "overlay_cues": [{"t": 秒, "kind": "sticker"或"effect", "asset": "素材id", "duration": 秒}],
 "fancy_cues": [{"t": 秒, "text": "...", "family": "家族id"}]}"""
```

`Director` class 加方法（放 `plan` 後面）：

```python
    def plan_angle(
        self,
        transcript: AnnotatedTranscript,
        duration_sec: float,
        assets: set[str],
        angle: Angle,
        hotspots: list[str] | None = None,
    ) -> ClipPlan | None:
        """帶切角跨全場出片：與 plan（單一候選視窗 ±60s）不同，餵整份逐字稿讓它任選位置。"""
        full = clamp_transcript(transcript.excerpt(0.0, duration_sec))
        user = (
            f"【本次切角】{angle.name}：{angle.brief}\n"
            f"聊天室熱點：\n{chr(10).join(hotspots or []) or '（無）'}\n\n"
            f"可用素材清單：\n{asset_menu()}\n\n"
            f"逐字稿（全場）：\n{full}"
        )
        result = self.ask(user, system=ANGLE_DIRECTOR_SYSTEM)
        # 涵蓋全片的合成視窗：singing_bounds 對非 singing evidence 回 None，唱歌夾界自動略過
        synth = CandidateWindow(
            start=0.0, end=duration_sec, score=0.0,
            evidence=[SignalEvidence(signal="angle", detail=angle.name)],
        )
        plan = parse_style_plan(result, transcript, duration_sec, angle.id, synth, assets)
        if plan is None:
            return None
        return plan.model_copy(update={"style": angle.style})  # LLM 可能不聽話，強制收斂
```

`backend/planning/to_clip.py` 的 `_signal_label` 開頭加分支：

```python
def _signal_label(plan: ClipPlan) -> str:
    """把訊號證據濃縮成前端時間軸上顯示的短標籤。"""
    signals = {e.signal for e in plan.source_window.evidence}
    if "angle" in signals:
        detail = next(e.detail for e in plan.source_window.evidence if e.signal == "angle")
        return detail[:6] or "切角"
    if "singing" in signals:
        ...
```

（其餘分支不動。）

- [ ] **Step 4: 跑測試確認通過（含既有 director 測試零回歸）**

Run: `uv run pytest tests/test_director_angle.py tests/ -k "director or to_clip or pipeline" -v`
Expected: 全 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/llm/agents/director.py backend/planning/to_clip.py tests/test_director_angle.py
git commit -m "feat(llm): Director.plan_angle 跨全場切角出片 + 時間軸切角標籤"
```

---

### Task 10: jobs.payload 欄位與 create_angle_job

**Files:**
- Modify: `backend/store/db.py`（`_SCHEMA_STATEMENTS` 加 ALTER）
- Modify: `backend/store/models.py`（`JobKind` + `Job.payload`）
- Modify: `backend/store/repo.py`（`create_angle_job` + `_job` 帶 payload）
- Test: `tests/test_store_repo.py`（追加）

**Interfaces:**
- Produces: `JobKind = Literal["process", "render", "angle"]`、`Job.payload: dict | None`、`repo.create_angle_job(id: str, session_id: str, payload: dict) -> None`

- [ ] **Step 1: 寫失敗測試（追加到 `tests/test_store_repo.py` 檔尾）**

```python
def test_angle_job_roundtrips_payload(repo):
    repo.upsert_streamer("st1", "主播")
    from backend.store.repo import SessionRow
    repo.create_session(SessionRow(id="s1", streamer_id="st1", title="t", duration_sec=10.0,
                                   comment_count=0, gift_count=0, highlight_count=0,
                                   video_path="v.mp4", log_path=None,
                                   created_at="2026-01-01T00:00:00Z"))
    payload = {"id": "angle-abc123", "name": "名場面", "brief": "b", "style": "hype",
               "template_id": "highlight-burn"}
    repo.create_angle_job("aj1", "s1", payload)

    job = repo.claim_next_job()
    assert job.kind == "angle"
    assert job.payload == payload
```

（若檔內已有等價的 streamer/session 建立 helper，沿用之；斷言不變。）

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_store_repo.py::test_angle_job_roundtrips_payload -v`
Expected: FAIL（`create_angle_job` 不存在）

- [ ] **Step 3: 實作**

`backend/store/db.py` 的 `_SCHEMA_STATEMENTS` 清單尾端（index 語句之前或之後皆可）加：

```python
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS payload JSONB",
```

`backend/store/models.py`：

```python
JobKind = Literal["process", "render", "angle"]
```

`Job` 加欄位：

```python
    payload: dict | None = None  # angle job 的 Angle JSON；其他 kind 為 None
```

`backend/store/repo.py`：`create_render_job` 後面加（`Jsonb` 該檔已 import）：

```python
    def create_angle_job(self, id: str, session_id: str, payload: dict) -> None:
        now = _now()
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO jobs (id, session_id, kind, status, payload, created_at, updated_at)"
                " VALUES (%s,%s,'angle','queued',%s,%s,%s)",
                (id, session_id, Jsonb(payload), now, now),
            )
```

`_job(self, r)` 加一行：

```python
            payload=r.get("payload"),
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_store_repo.py -v`
Expected: 全 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/store/db.py backend/store/models.py backend/store/repo.py tests/test_store_repo.py
git commit -m "feat(store): angle job kind + jobs.payload JSONB 欄位"
```

---

### Task 11: angle job handler

**Files:**
- Create: `backend/jobs/angle.py`
- Modify: `backend/api/app.py`（註冊 handler）
- Test: `tests/test_angle_job.py`

**Interfaces:**
- Consumes: Task 1/4/5/7/9/10 全部、`detect_silences`、`plan_to_clip`、`compile_clip`、`clip_hash`/`render_key`、`make_poster`、`place_stickers`/`place_fancy_texts`、`AutoDetectChatLogReader`、`detect_reaction_windows`
- Produces: `make_angle_handler(repo, settings, storage, llm=None, place_llm=None) -> JobHandler`、`chat_events(session, storage) -> list[AudienceEvent]`、`hotspot_lines(events, duration_sec) -> list[str]`（Task 12 的 suggest 端點會 import 這兩個 helper）

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_angle_job.py
"""angle job e2e（FakeLLM 全鏈）：append 不清舊片、模板包裝生效、撐不出片走 warning。"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

import backend.jobs.angle as angle_mod
from backend.asr.cache import save_session_transcript
from backend.asr.models import AnnotatedTranscript
from backend.catalog.ai_templates import get_ai_template
from backend.config import Settings
from backend.jobs.angle import make_angle_handler
from backend.llm.client import FakeLLM
from backend.store.blobs import LocalStorage
from backend.store.repo import Repo, SessionRow

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"

ANGLE_PAYLOAD = {"id": "angle-abc123", "name": "名場面", "brief": "挑最高光的事件",
                 "style": "hype", "template_id": "highlight-burn"}


@pytest.fixture
def ctx(tmp_path: Path, pool, monkeypatch):
    """session + 逐字稿 + 一支既有 clip；ffmpeg 類全部假掉。"""
    settings = Settings(data_dir=tmp_path)
    storage = LocalStorage(tmp_path / "blobs")
    repo = Repo(pool)
    repo.upsert_streamer("st1", "主播")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"fake-video")
    storage.put("sessions/sess1/source.mp4", video)
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    save_session_transcript(storage, "sess1", transcript)
    repo.create_session(SessionRow(id="sess1", streamer_id="st1", title="測試",
                                   duration_sec=transcript.segments[-1].end,
                                   comment_count=0, gift_count=0, highlight_count=1,
                                   video_path="sessions/sess1/source.mp4", log_path=None,
                                   created_at="2026-01-01T00:00:00Z"))
    repo.save_clip("old1", "sess1", json.dumps(
        {"id": "old1", "sessionId": "sess1", "title": "既有片", "coverAt": None, "tags": [],
         "reason": "", "segments": [{"id": "seg0", "srcStart": 0.0, "srcEnd": 10.0,
                                     "transitionOut": None, "score": 0.0, "signalLabel": "",
                                     "trigUser": "", "trigText": ""}], "tracks": []},
        ensure_ascii=False))

    monkeypatch.setattr(angle_mod, "detect_silences", lambda video: [])
    def _fake_compile(clip, source, out, workdir):
        Path(out).write_bytes(b"mp4")
        return SimpleNamespace(warnings=[])
    monkeypatch.setattr(angle_mod, "compile_clip", _fake_compile)
    monkeypatch.setattr(angle_mod, "make_poster", lambda *a, **k: None)
    return settings, storage, repo, transcript


def _director_reply(transcript):
    lo, hi = transcript.segments[20], transcript.segments[30]
    return {"usable": True, "segments": [{"start": lo.start, "end": hi.end}],
            "clip_type": "retention", "style": "hype", "title": "導演標題",
            "hashtags": ["#t"], "reason": "r", "highlight_words": [], "overlay_cues": []}


def test_angle_job_appends_new_clip(ctx):
    settings, storage, repo, transcript = ctx
    llm = FakeLLM([
        _director_reply(transcript),                # plan_angle
        {"passed": True, "issues": [], "notes": ""},  # Reviewer
        {"title": "風格化標題"},                     # Stylist
    ])
    handler = make_angle_handler(repo, settings, storage, llm=llm)
    repo.create_angle_job("aj1", "sess1", ANGLE_PAYLOAD)
    job = repo.claim_next_job()

    warnings = handler(job)

    clips = repo.get_clips("sess1")
    assert len(clips) == 2                                   # append，舊片還在
    assert any(c["id"] == "old1" for c in clips)
    new = next(c for c in clips if c["id"] != "old1")
    assert new["id"].startswith("sess1-angle-")
    assert new["title"] == "風格化標題"
    tpl = get_ai_template("highlight-burn")
    flt = next(t for t in new["tracks"] if t["id"] == "tr-filter")
    assert flt["items"][0]["filterId"] == tpl.look_filter    # 模板包裝生效
    assert new["segments"][0]["signalLabel"] == "名場面"
    assert repo.get_session("sess1").highlight_count == 2
    assert storage.exists(f"renders/{new['id']}.mp4")
    assert isinstance(warnings, list)


def test_angle_job_unusable_plan_reports_warning(ctx):
    settings, storage, repo, _transcript = ctx
    handler = make_angle_handler(repo, settings, storage, llm=FakeLLM([{"usable": False}]))
    repo.create_angle_job("aj2", "sess1", ANGLE_PAYLOAD)
    job = repo.claim_next_job()

    warnings = handler(job)

    assert any("未產出新片" in w for w in warnings)
    assert len(repo.get_clips("sess1")) == 1  # 沒有新片
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_angle_job.py -v`
Expected: FAIL（module 不存在）

- [ ] **Step 3: 實作**

`backend/jobs/angle.py`：

```python
"""angle job：切角 → 一支新候選片。append 進 clips，絕不觸發 clear_clips。

流程：payload(Angle) → 熱點/靜音 → plan_angle → 審片（退則 revise 一次）
     → plan_to_clip → TemplateStyler + Stylist → 擺位 → render(hash key) → 落 DB。
「撐不出片」不是 error：job 以 done 結束、warnings 帶「未產出新片」訊息。
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import uuid

from backend.asr.cache import load_session_transcript
from backend.catalog.ai_templates import get_ai_template
from backend.config import Settings
from backend.ingest.chat_log import AutoDetectChatLogReader
from backend.ingest.events import AudienceEvent
from backend.jobs.worker import JobHandler
from backend.llm.agents.assets import asset_ids
from backend.llm.agents.director import Director
from backend.llm.agents.reviewer import Reviewer
from backend.llm.agents.stylist import Stylist
from backend.llm.client import LLMProvider
from backend.planning.angles import Angle
from backend.planning.fancy_placement import place_fancy_texts
from backend.planning.placement import PlaceLLM, place_stickers
from backend.planning.template_styler import apply_template, retitle
from backend.planning.tighten import detect_silences
from backend.planning.to_clip import plan_to_clip
from backend.render.cliphash import clip_hash, render_key
from backend.render.compiler import compile_clip
from backend.render.poster import make_poster
from backend.signals.reaction import detect_reaction_windows
from backend.store.blobs import Storage
from backend.store.models import Job
from backend.store.repo import Repo


def chat_events(session, storage: Storage) -> list[AudienceEvent]:
    """有 log 才 materialize 來讀；任何失敗回空（熱點是加分訊號，不擋流程）。"""
    if not session.log_path:
        return []
    try:
        with storage.materialize(session.log_path) as log:
            return list(
                AutoDetectChatLogReader()
                .read(str(log), video_duration_ms=int(session.duration_sec * 1000))
                .events
            )
    except Exception:  # noqa: BLE001
        return []


def hotspot_lines(events: list[AudienceEvent], duration_sec: float) -> list[str]:
    return [
        f"[{w.start:.0f}-{w.end:.0f}s] 聊天爆量"
        for w in detect_reaction_windows(events, duration_sec)
    ]


def make_angle_handler(
    repo: Repo,
    settings: Settings,
    storage: Storage,
    llm: LLMProvider | None = None,
    place_llm: PlaceLLM | None = None,
) -> JobHandler:
    def handle(job: Job) -> list[str]:
        session = repo.get_session(job.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{job.session_id}")
        if not job.payload:
            raise ValueError("angle job 沒有 payload")
        angle = Angle.model_validate(job.payload)
        template = get_ai_template(angle.template_id)
        if template is None:
            raise ValueError(f"模板不存在：{angle.template_id}")
        transcript = load_session_transcript(storage, job.session_id)
        if transcript is None:
            raise ValueError("逐字稿尚未就緒，請先完成處理")

        repo.set_job_progress(job.id, 0.05, "讀取素材與聊天熱點")
        events = chat_events(session, storage)
        hotspots = hotspot_lines(events, session.duration_sec)
        warnings: list[str] = []
        director = Director(llm)
        reviewer = Reviewer(llm)

        with storage.materialize(session.video_path) as video:
            repo.set_job_progress(job.id, 0.15, "偵測靜音")
            silences = detect_silences(Path(video))

            repo.set_job_progress(job.id, 0.25, "導演跨場選段")
            plan = director.plan_angle(
                transcript, session.duration_sec, asset_ids(), angle, hotspots
            )
            if plan is None:
                repo.set_job_progress(job.id, 0.95, "切角撐不出片")
                return [f"切角「{angle.name}」撐不出完整片段，未產出新片"]

            repo.set_job_progress(job.id, 0.5, "審片")
            verdict = reviewer.review(plan, transcript)
            if not verdict.passed:
                plan = director.revise(
                    transcript, plan, verdict, session.duration_sec, asset_ids()
                )
                if plan is None or not reviewer.review(plan, transcript).passed:
                    repo.set_job_progress(job.id, 0.95, "審片未過")
                    return [f"切角「{angle.name}」審片未過，未產出新片"]
                plan = plan.model_copy(update={"style": angle.style})  # revise 後重新收斂

            clip_id = f"{job.session_id}-angle-{uuid.uuid4().hex[:6]}"
            repo.set_job_progress(job.id, 0.6, "組多軌時間軸")
            clip = plan_to_clip(
                plan, transcript, clip_id=clip_id, session_id=job.session_id,
                silences=silences, events=events, duration_sec=session.duration_sec,
            )

            repo.set_job_progress(job.id, 0.65, "套用風格模板")
            clip, style_warns = apply_template(clip, template)
            warnings += style_warns
            excerpt = "\n".join(
                transcript.excerpt(s.src_start, s.src_end) for s in clip.segments
            )
            new_title = Stylist(llm).restyle_title(template, clip.title, excerpt)
            if new_title:
                clip = retitle(clip, new_title)

            if place_llm is not None:
                repo.set_job_progress(job.id, 0.7, "貼圖與花字版位")
                warnings += place_stickers(clip, video, place_llm)
                warnings += place_fancy_texts(clip, video, place_llm)

            repo.set_job_progress(job.id, 0.75, "render")
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / f"{clip.id}.mp4"
                result = compile_clip(clip, Path(video), out, Path(td) / f"work-{clip.id}")
                warnings += result.warnings
                data = json.loads(clip.model_dump_json(by_alias=True))
                storage.put(render_key(clip.id, clip_hash(data)), out, content_type="video/mp4")
                storage.put(f"renders/{clip.id}.mp4", out, content_type="video/mp4")
                try:
                    make_poster(out, storage, f"posters/{clip.id}.jpg", seed=clip.id)
                except Exception as exc:  # noqa: BLE001 — 縮圖失敗不擋成品
                    warnings.append(f"{clip.id} 縮圖產生失敗：{type(exc).__name__}: {exc}")

        repo.set_job_progress(job.id, 0.95, "寫入結果")
        repo.save_clip(clip.id, job.session_id, clip.model_dump_json(by_alias=True))
        repo.set_session_counts(
            job.session_id, highlight_count=len(repo.get_clips(job.session_id))
        )
        return warnings

    return handle
```

`backend/api/app.py`：import 加 `from backend.jobs.angle import make_angle_handler`，worker 建構改成：

```python
    placer = make_gateway_placer()
    worker = JobWorker(repo, {
        "process": make_process_handler(repo, settings, storage, place_llm=placer),
        "render": make_render_handler(repo, settings, storage),
        "angle": make_angle_handler(repo, settings, storage, place_llm=placer),
    })
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_angle_job.py -v`
Expected: 2 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/jobs/angle.py backend/api/app.py tests/test_angle_job.py
git commit -m "feat(jobs): angle job——切角生成新候選片（append 不清舊）"
```

---

### Task 12: suggest / generate API

**Files:**
- Modify: `backend/api/routes/sessions.py`
- Test: `tests/test_api_angles.py`

**Interfaces:**
- Consumes: `AngleScout`、`load_session_transcript`、`chat_events`/`hotspot_lines`（Task 11）、`STYLES`、`get_ai_template`、`load_ai_templates`、`repo.get_clips`、`repo.create_angle_job`
- Produces:
  - `POST /api/sessions/{id}/angles/suggest` body `{"exclude": [str]}` → `{"angles": [{id,name,brief,style,templateId,templateName}]}`；404 session 不存在、409 逐字稿未就緒
  - `POST /api/sessions/{id}/angles/generate` body `{"angle": {id,name,brief,style,templateId}}` → 202 `{"jobId": str}`；422 驗證失敗

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_api_angles.py
"""切角兩段式 API：suggest（同步提案）與 generate（202 + angle job）。"""
from pathlib import Path

import backend.api.routes.sessions as sessions_routes
from backend.asr.cache import save_session_transcript
from backend.asr.models import AnnotatedTranscript
from backend.planning.angles import Angle

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"

ANGLE_JSON = {"id": "angle-abc123", "name": "名場面", "brief": "挑高光",
              "style": "hype", "templateId": "highlight-burn"}


def _session_with_transcript(api, create_session):
    client, repo, worker = api
    sid = create_session(client, with_log=False).json()["id"]
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    save_session_transcript(client.app.state.storage, sid, transcript)
    return client, repo, sid


def test_suggest_409_before_transcript(api, create_session):
    client, _repo, _worker = api
    sid = create_session(client, with_log=False).json()["id"]
    resp = client.post(f"/api/sessions/{sid}/angles/suggest", json={})
    assert resp.status_code == 409


def test_suggest_returns_angles(api, create_session, monkeypatch):
    client, _repo, sid = _session_with_transcript(api, create_session)

    class _FakeScout:
        def __init__(self, *a, **k): ...
        def suggest(self, transcript, duration_sec, existing_titles, hotspots, exclude):
            assert exclude == {"看過"}
            return [Angle(id="angle-x1", name="測試切角", brief="挑測試段",
                          style="hype", template_id="highlight-burn")]

    monkeypatch.setattr(sessions_routes, "AngleScout", _FakeScout)
    resp = client.post(f"/api/sessions/{sid}/angles/suggest", json={"exclude": ["看過"]})
    assert resp.status_code == 200
    a = resp.json()["angles"][0]
    assert a == {"id": "angle-x1", "name": "測試切角", "brief": "挑測試段",
                 "style": "hype", "templateId": "highlight-burn", "templateName": "高光・熱血燃"}


def test_generate_creates_angle_job(api, create_session):
    client, repo, sid = _session_with_transcript(api, create_session)
    resp = client.post(f"/api/sessions/{sid}/angles/generate", json={"angle": ANGLE_JSON})
    assert resp.status_code == 202
    job = repo.get_job(resp.json()["jobId"])
    assert job.kind == "angle"
    assert job.payload["name"] == "名場面" and job.payload["template_id"] == "highlight-burn"


def test_generate_validates(api, create_session):
    client, _repo, sid = _session_with_transcript(api, create_session)
    bad_style = {**ANGLE_JSON, "style": "dramatic"}
    assert client.post(f"/api/sessions/{sid}/angles/generate",
                       json={"angle": bad_style}).status_code == 422
    bad_tpl = {**ANGLE_JSON, "templateId": "nope"}
    assert client.post(f"/api/sessions/{sid}/angles/generate",
                       json={"angle": bad_tpl}).status_code == 422
    assert client.post("/api/sessions/ghost/angles/generate",
                       json={"angle": ANGLE_JSON}).status_code == 404
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_angles.py -v`
Expected: FAIL（404/405）

- [ ] **Step 3: 實作**

`backend/api/routes/sessions.py` 補 import：

```python
from pydantic import Field

from backend.catalog.ai_templates import get_ai_template, load_ai_templates
from backend.jobs.angle import chat_events, hotspot_lines
from backend.llm.agents.angle_scout import AngleScout
from backend.planning.angles import STYLES
```

（`load_session_transcript`、`uuid`、`BaseModel`、`HTTPException`、`Depends`、`get_repo`、`get_storage` 該檔已有；缺的補上。）檔尾加：

```python
class SuggestBody(BaseModel):
    exclude: list[str] = []


class AngleIn(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    name: str
    brief: str
    style: str
    template_id: str = Field(alias="templateId")


class GenerateBody(BaseModel):
    angle: AngleIn


@router.post("/{session_id}/angles/suggest")
def suggest_angles(
    session_id: str,
    body: SuggestBody | None = None,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> dict:
    """兩段式生成的第一段：同步回 3 個切角提案（名稱＋選段原因＋推薦模板）。"""
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    transcript = load_session_transcript(storage, session_id)
    if transcript is None:
        raise HTTPException(status_code=409, detail="逐字稿尚未就緒，請先完成處理")
    exclude = set((body.exclude if body else []) or [])
    existing = [c.get("title", "") for c in repo.get_clips(session_id)]
    hotspots = hotspot_lines(chat_events(session, storage), session.duration_sec)
    angles = AngleScout().suggest(
        transcript, session.duration_sec, existing, hotspots, exclude
    )
    names = {t.id: t.name for t in load_ai_templates()}
    return {
        "angles": [
            {"id": a.id, "name": a.name, "brief": a.brief, "style": a.style,
             "templateId": a.template_id, "templateName": names.get(a.template_id, "")}
            for a in angles
        ]
    }


@router.post("/{session_id}/angles/generate", status_code=202)
def generate_angle(
    session_id: str,
    body: GenerateBody,
    repo: Repo = Depends(get_repo),
) -> dict[str, str]:
    """第二段：把選定的切角丟進 angle job（append 新片，不清舊片）。"""
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    a = body.angle
    if a.style not in STYLES:
        raise HTTPException(status_code=422, detail=f"style 不合法：{a.style}")
    if get_ai_template(a.template_id) is None:
        raise HTTPException(status_code=422, detail=f"模板不存在：{a.template_id}")
    if not a.name.strip() or not a.brief.strip():
        raise HTTPException(status_code=422, detail="name/brief 不可為空")
    job_id = uuid.uuid4().hex
    repo.create_angle_job(job_id, session_id, a.model_dump())
    return {"jobId": job_id}
```

（`ConfigDict` 從 pydantic import；若該檔的 BaseModel 們已有慣例寫法，跟著慣例。）

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_angles.py tests/test_api_sessions.py -v`
Expected: 全 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/api/routes/sessions.py tests/test_api_angles.py
git commit -m "feat(api): 切角兩段式端點 suggest（同步提案）/ generate（202+job）"
```

---

### Task 13: 前端資料層（api.ts / reducer / state）

**Files:**
- Modify: `web/src/lib/api.ts`
- Modify: `web/src/pages/Editor/state/editorReducer.ts`
- Modify: `web/src/pages/Editor/state/useEditorState.ts`

**Interfaces:**
- Produces:
  - `api.ts`：`AiTemplateMeta`、`AngleSuggestion` 型別；`getAiTemplates()`、`suggestAngles(sessionId, exclude)`、`generateAngle(sessionId, angle)`、`restyleClip(clipId, templateId, clip)`
  - reducer action `{ type: "replaceClip"; clip: Clip }`
  - `useEditorState` 回傳新增 `applyClip(next: Clip)`、`refreshClips(): Promise<void>`

- [ ] **Step 1: api.ts 加型別與呼叫（檔尾 append）**

```typescript
import type { Clip } from "../types";

export type AiTemplateMeta = { id: string; name: string; tagline: string; angles: string[] };

export type AngleSuggestion = {
  id: string;
  name: string;
  brief: string;
  style: string;
  templateId: string;
  templateName: string;
};

export const getAiTemplates = () => getJSON<AiTemplateMeta[]>("/api/ai-templates");

export const suggestAngles = (sessionId: string, exclude: string[]) =>
  postJSON<{ angles: AngleSuggestion[] }>(`/api/sessions/${sessionId}/angles/suggest`, { exclude });

export const generateAngle = (sessionId: string, a: AngleSuggestion) =>
  postJSON<{ jobId: string }>(`/api/sessions/${sessionId}/angles/generate`, {
    angle: { id: a.id, name: a.name, brief: a.brief, style: a.style, templateId: a.templateId },
  });

export const restyleClip = (clipId: string, templateId: string, clip: Clip) =>
  postJSON<{ clip: Clip; warnings: string[] }>(`/api/clips/${clipId}/restyle`, { templateId, clip });
```

（import 放檔頭。）

- [ ] **Step 2: editorReducer 加 replaceClip**

`EditorAction` union 尾端加：

```typescript
  // whole-clip replacement（AI 重新編輯的回傳結果，一步進 undo 歷史）
  | { type: "replaceClip"; clip: Clip };
```

reducer 的 switch 加 case（放最前面）：

```typescript
    case "replaceClip":
      return action.clip.id === clip.id ? action.clip : clip;
```

- [ ] **Step 3: useEditorState 加 applyClip 與 refreshClips**

在 `saveClip` 定義後面加：

```typescript
  // AI 重新編輯的結果：整支替換、一步進 undo 歷史（Cmd+Z 可復原）。
  // 不動 savedRef —— 讓 30s 自動存/播放前存檔把它 PUT 上去。
  const applyClip = useCallback(
    (next: Clip) => dispatch({ type: "replaceClip", clip: next }),
    [dispatch],
  );

  // 切角生成完成後重撈：既有 clip 保留現值（不丟未存編輯），只 append 新 id。
  const refreshClips = useCallback(async () => {
    const fresh = await getJSON<Clip[]>(`/api/sessions/${sessionId}/clips`);
    for (const c of fresh) {
      if (!(c.id in savedRef.current)) savedRef.current[c.id] = JSON.stringify(c);
    }
    setHistory((h) => {
      const have = new Set(h.present.clips.map((c) => c.id));
      const added = fresh.filter((c) => !have.has(c.id)).map((c) => structuredClone(c));
      if (!added.length) return h;
      return pushHistory(h, { clips: [...h.present.clips, ...added] });
    });
  }, [sessionId]);
```

return 物件加 `applyClip,` 與 `refreshClips,`。

- [ ] **Step 4: 型別檢查**

Run: `cd web && npx tsc -b --noEmit 2>/dev/null || npx tsc --noEmit`
Expected: 0 errors（LeftPanel 還沒接新 props，此時不該有錯——props 是下一個 task 才加）

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/api.ts web/src/pages/Editor/state/editorReducer.ts web/src/pages/Editor/state/useEditorState.ts
git commit -m "feat(web): 切角/重編 API 呼叫 + replaceClip action + refreshClips"
```

---

### Task 14: LeftPanel 重寫與接線

**Files:**
- Modify: `web/src/pages/Editor/left/LeftPanel.tsx`（整檔重寫）
- Modify: `web/src/pages/Editor/left/LeftPanel.module.css`（append 新 class）
- Modify: `web/src/pages/Editor/EditorPage.tsx`（LeftPanel 新 props）
- Delete: `web/src/mock/aiTemplates.ts`；Modify: `web/src/mock/index.ts`（移除兩行 export）

- [ ] **Step 1: 重寫 LeftPanel.tsx（整檔取代）**

```tsx
import { useEffect, useRef, useState } from "react";
import type { Clip } from "../../../types";
import {
  getAiTemplates,
  suggestAngles,
  generateAngle,
  restyleClip,
  getJSON,
  type AiTemplateMeta,
  type AngleSuggestion,
} from "../../../lib/api";
import { AssetThumb } from "../../../components/AssetThumb";
import { totalDur } from "../state/derive";
import { fmtClock } from "../../../lib/format";
import styles from "./LeftPanel.module.css";

const POLL_MS = 1500;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

type Props = {
  sessionId: string;
  clips: Clip[];
  clipId: string;
  clip: Clip;
  onSelectClip: (id: string) => void;
  applyClip: (clip: Clip) => void;
  refreshClips: () => Promise<void>;
};

type TabId = "clips" | "ai";

const TABS: { id: TabId; label: string }[] = [
  { id: "clips", label: "備選片段" },
  { id: "ai", label: "AI 模版" },
];

/** 每張切角提案卡的生成狀態。failed 的卡留在原位顯示原因。 */
type AngleState = { phase: "generating" | "failed"; note?: string };

export function LeftPanel({ sessionId, clips, clipId, clip, onSelectClip, applyClip, refreshClips }: Props) {
  const [tab, setTab] = useState<TabId>("clips");
  const alive = useRef(true);
  useEffect(() => () => { alive.current = false; }, []);

  // ── 切角提案（備選片段 tab）──
  const [proposals, setProposals] = useState<AngleSuggestion[]>([]);
  const [suggesting, setSuggesting] = useState(false);
  const [angleStates, setAngleStates] = useState<Record<string, AngleState>>({});
  const [clipsNote, setClipsNote] = useState("");
  const seenNames = useRef<string[]>([]);

  // ── AI 模版 tab ──
  const [templates, setTemplates] = useState<AiTemplateMeta[]>([]);
  const [templateId, setTemplateId] = useState<string | null>(null);
  const [restyling, setRestyling] = useState(false);
  const [aiNote, setAiNote] = useState("");

  useEffect(() => {
    getAiTemplates()
      .then((t) => alive.current && setTemplates(t))
      .catch(() => alive.current && setAiNote("模板清單載入失敗"));
  }, []);

  async function onSuggest() {
    setSuggesting(true);
    setClipsNote("");
    try {
      const { angles } = await suggestAngles(sessionId, seenNames.current);
      if (!alive.current) return;
      seenNames.current = [...seenNames.current, ...angles.map((a) => a.name)];
      setProposals(angles);
      setAngleStates({});
    } catch (e) {
      console.error(e);
      if (alive.current) setClipsNote("切角提案失敗，請重試（處理完成後才可提案）");
    } finally {
      if (alive.current) setSuggesting(false);
    }
  }

  async function onGenerate(a: AngleSuggestion) {
    setAngleStates((s) => ({ ...s, [a.id]: { phase: "generating" } }));
    try {
      const { jobId } = await generateAngle(sessionId, a);
      for (;;) {
        const job = await getJSON<{ status: string; warnings: string[] }>(`/api/jobs/${jobId}`);
        if (!alive.current) return;
        if (job.status === "done") {
          const blocked = job.warnings.find((w) => w.includes("未產出新片"));
          if (blocked) {
            setAngleStates((s) => ({ ...s, [a.id]: { phase: "failed", note: blocked } }));
          } else {
            await refreshClips();
            if (!alive.current) return;
            setProposals((p) => p.filter((x) => x.id !== a.id));
            setClipsNote(`「${a.name}」已加入備選片段`);
          }
          return;
        }
        if (job.status === "error") {
          setAngleStates((s) => ({ ...s, [a.id]: { phase: "failed", note: "生成失敗，請重試" } }));
          return;
        }
        await sleep(POLL_MS);
      }
    } catch (e) {
      console.error(e);
      if (alive.current) {
        setAngleStates((s) => ({ ...s, [a.id]: { phase: "failed", note: "生成失敗，請重試" } }));
      }
    }
  }

  async function onRestyle() {
    if (!templateId) return;
    setRestyling(true);
    setAiNote("");
    try {
      const { clip: styled } = await restyleClip(clip.id, templateId, clip);
      if (!alive.current) return;
      applyClip(styled);
      setAiNote("已套用，Cmd+Z 可復原");
    } catch (e) {
      console.error(e);
      if (alive.current) setAiNote("套用失敗，請重試");
    } finally {
      if (alive.current) setRestyling(false);
    }
  }

  return (
    <div className={styles.panel}>
      <div className={styles.tabs}>
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`${styles.tab} ${tab === t.id ? styles.on : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className={styles.tabBody}>
        {tab === "clips" && (
          <div className={styles.list}>
            <div className={styles.head}>備選片段</div>
            <div className={styles.items}>
              {clips.map((c) => {
                const on = c.id === clipId;
                return (
                  <button
                    key={c.id}
                    type="button"
                    className={`${styles.card} ${on ? styles.on : ""}`}
                    onClick={() => onSelectClip(c.id)}
                  >
                    <span className={styles.dot}>
                      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                        <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
                      </svg>
                    </span>
                    <span className={styles.meta}>
                      <span className={styles.name}>{c.title}</span>
                      <span className={styles.sub}>{c.segments.length} 段 · 約 {fmtClock(totalDur(c))}</span>
                    </span>
                  </button>
                );
              })}
            </div>

            {proposals.length > 0 && (
              <div className={styles.items}>
                <div className={styles.head}>切角提案</div>
                {proposals.map((a) => {
                  const st = angleStates[a.id];
                  return (
                    <button
                      key={a.id}
                      type="button"
                      className={styles.angleCard}
                      disabled={st?.phase === "generating"}
                      title={`推薦模板：${a.templateName}`}
                      onClick={() => onGenerate(a)}
                    >
                      <span className={styles.angleName}>{a.name}</span>
                      <span className={styles.angleBrief}>{a.brief}</span>
                      <span className={styles.angleTpl}>
                        {st?.phase === "generating"
                          ? "生成中…（約 1~3 分鐘）"
                          : st?.phase === "failed"
                            ? st.note
                            : `模板：${a.templateName} · 點擊生成`}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}

            <div className={styles.actions}>
              <button type="button" className={styles.ghostBtn} disabled={suggesting} onClick={onSuggest}>
                {suggesting ? "提案中…" : proposals.length ? "換一批切角" : "生成更多片段"}
              </button>
              {clipsNote && <div className={styles.hint}>{clipsNote}</div>}
            </div>
          </div>
        )}

        {tab === "ai" && (
          <div className={styles.actions}>
            <div className={styles.head}>AI 模版</div>
            <div className={styles.templates}>
              {templates.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`${styles.tpl} ${templateId === t.id ? styles.tplOn : ""}`}
                  title={t.tagline}
                  onClick={() => setTemplateId(t.id)}
                >
                  <AssetThumb label={t.name} selected={templateId === t.id} />
                </button>
              ))}
            </div>

            <button
              type="button"
              className={styles.primaryBtn}
              disabled={!templateId || restyling}
              onClick={onRestyle}
            >
              {restyling ? "套用中…" : "AI 重新編輯"}
            </button>

            {aiNote && <div className={styles.hint}>{aiNote}</div>}
          </div>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: LeftPanel.module.css 檔尾 append**

```css
/* ── 切角提案卡 ── */
.angleCard {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.04);
  text-align: left;
  cursor: pointer;
  color: inherit;
}
.angleCard:hover { border-color: rgba(255, 255, 255, 0.28); }
.angleCard:disabled { opacity: 0.55; cursor: default; }
.angleName { font-size: 13px; font-weight: 600; }
.angleBrief { font-size: 12px; opacity: 0.75; line-height: 1.5; }
.angleTpl { font-size: 11px; opacity: 0.55; }
```

- [ ] **Step 3: EditorPage 接線**

`EditorPage.tsx` 的 `<LeftPanel …>` 改成：

```tsx
              <LeftPanel
                sessionId={sessionId}
                clips={e.clips}
                clipId={e.clip.id}
                clip={e.clip}
                onSelectClip={e.selectClip}
                applyClip={e.applyClip}
                refreshClips={e.refreshClips}
              />
```

- [ ] **Step 4: 刪 mock**

```bash
rm web/src/mock/aiTemplates.ts
```

`web/src/mock/index.ts` 刪這兩行：

```typescript
export { AI_TEMPLATES } from "./aiTemplates";
export type { AiTemplate } from "./aiTemplates";
```

- [ ] **Step 5: build 驗證**

Run: `cd web && npm run build`
Expected: tsc + vite build 成功、0 errors（若還有檔案 import `AI_TEMPLATES`，跟著錯誤訊息移除引用）

- [ ] **Step 6: Commit**

```bash
git add -A web/src
git commit -m "feat(web): LeftPanel 切角提案卡 + AI 模板重編（刪 mock，接真 API）"
```

---

### Task 15: 全套驗證與 OpenAPI

**Files:**
- Modify: `contracts/openapi/prism-backend-v1.json`（重新輸出）

- [ ] **Step 1: 後端全套測試**

Run: `uv run pytest -q`
Expected: 全 PASS（0 failed）

- [ ] **Step 2: 重新輸出 OpenAPI 契約**

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
git diff --stat contracts/
```

Expected: diff 含 `/api/ai-templates`、`/angles/suggest`、`/angles/generate`、`/restyle`

- [ ] **Step 3: 前端 build 再確認**

Run: `cd web && npm run build`
Expected: 成功

- [ ] **Step 4: Commit**

```bash
git add contracts/openapi/prism-backend-v1.json
git commit -m "docs(contracts): OpenAPI 補切角與模板端點"
```

- [ ] **Step 5: 完成開發**

REQUIRED SUB-SKILL：superpowers:finishing-a-development-branch（驗測試 → 選項 → 收尾）。
