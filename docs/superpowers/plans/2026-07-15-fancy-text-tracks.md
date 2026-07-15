# 花字漂浮軌 + 編輯台文字軌拆分 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 讓後端 `plan_to_clip` 產出前端編輯台設計的三條獨立文字軌（headline / caption / fancy），並讓 Director LLM 直接產漂浮花字資料。

**Architecture:** 後端 `plan_to_clip` 目前把標題+字幕擠成一條 `tr-text` 軌。拆成 `tr-caption` / `tr-headline` / `tr-fancy` 三條（前兩者是既有資料搬家，fancy 為新增）。Director 輸出新增 `fancy_cues`（text + time + 情緒家族），驗證層比照 `overlay_cues` 防呆，`to_clip` 用 `load_templates()` 執行期把家族映射到代表模板、位置用 deterministic 飄移。前端 timeline 與 render compiler 都是泛型的（依 `track.kind` / `style.templateId`），不需改動。

**Tech Stack:** Python 3.12、Pydantic v2、pytest、uv。

## Global Constraints

- 契約 additive：`ClipPlan.fancy_cues` 預設 `[]`，舊 session 反序列化不得失敗。
- JSON 一律 camelCase（domain `_Model` 已設 `alias_generator=to_camel`），planning 層 `ClipPlan` 是 snake_case Pydantic（LLM 端）。
- 座標系：`FancyCue.t` 是成品時間（相對成品開頭秒數），同 `overlay_cues`。
- 降級不擋出片：LLM 亂填、目錄載入失敗、cue 落片尾致零長度 → 跳過該花字，clip 照出。
- 不 hardcode 模板 id：家族→模板一律走 `load_templates()`。
- 不動 sticker / vfx / filter 三軌，不動前端，不動 render。
- 花字家族固定十選一：`baofxiao baochong biaoti chaofeng ganga jingxia jinju ktv retie xuannian`。
- **前置條件**：測試依賴 `load_templates()`，執行前需 vendor 素材：
  `uv run python scripts/vendor_assets.py --hackathon-root /Users/a04-0214-0370/dev/cmoney/Hackathon`
  （本 worktree 已 vendor；乾淨環境需重跑。）
- 所有測試指令用 `uv run pytest`。

---

## File Structure

- `backend/planning/models.py` — 加 `FancyCue`，`ClipPlan` 加 `fancy_cues`（契約）。
- `backend/planning/validate.py` — `parse_style_plan` 解析/夾界 `fancy_cues`。
- `backend/planning/to_clip.py` — 三文字軌拆分 + `_family_template` + `_fancy_items`。
- `backend/llm/agents/director.py` — `SYSTEM` prompt 加規則 8 + 回傳 JSON key。
- `tests/test_planning_validate.py` — 契約 + 解析測試（既有檔）。
- `tests/test_to_clip.py` — 軌道結構測試（既有檔，需更新位置索引 + 新增花字案例）。
- `tests/test_director_prompt.py` — Director prompt 守門測試（新檔）。

---

## Task 1: ClipPlan 契約 — FancyCue + fancy_cues

**Files:**
- Modify: `backend/planning/models.py`（在 `ClipPlan` 前加 `FancyCue`；`ClipPlan` 加欄位）
- Test: `tests/test_planning_validate.py`

**Interfaces:**
- Produces: `FancyCue(t: float, text: str, family: Literal[...10 families], duration: float = 1.8)`；`ClipPlan.fancy_cues: list[FancyCue] = []`

- [ ] **Step 1: 寫失敗測試**

在 `tests/test_planning_validate.py` 末尾加入：

```python
def test_fancy_cue_rejects_unknown_family():
    from pydantic import ValidationError

    from backend.planning.models import FancyCue

    with pytest.raises(ValidationError):
        FancyCue(t=1.0, text="暴衝", family="nonsense")


def test_fancy_cue_defaults_duration():
    from backend.planning.models import FancyCue

    fc = FancyCue(t=1.0, text="暴衝", family="baochong")
    assert fc.duration == 1.8


def test_clip_plan_defaults_fancy_cues_empty():
    plan = parse_style_plan(_plan(), TRANSCRIPT, 48.0, "c1", WINDOW, ASSETS)
    assert plan.fancy_cues == []
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_planning_validate.py::test_fancy_cue_rejects_unknown_family tests/test_planning_validate.py::test_clip_plan_defaults_fancy_cues_empty -v`
Expected: FAIL（`ImportError: cannot import name 'FancyCue'` / `AttributeError: 'ClipPlan' object has no attribute 'fancy_cues'`）

- [ ] **Step 3: 實作最小程式**

在 `backend/planning/models.py`，`OverlayCue` 之後、`ClipPlan` 之前加入：

```python
class FancyCue(BaseModel):
    """漂浮花字：畫面中央蹦出的大字花招（跟字幕的 highlight 上色不同）。"""

    t: float  # 相對成品開頭的秒數（成品時間）
    text: str  # 2~6 字短爆點詞
    family: Literal[
        "baofxiao",
        "baochong",
        "biaoti",
        "chaofeng",
        "ganga",
        "jingxia",
        "jinju",
        "ktv",
        "retie",
        "xuannian",
    ]
    duration: float = 1.8
```

在 `ClipPlan` 的 `overlay_cues` 欄位之後加入一行：

```python
    fancy_cues: list[FancyCue] = []
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_planning_validate.py -v`
Expected: PASS（含既有測試全綠）

- [ ] **Step 5: Commit**

```bash
git add backend/planning/models.py tests/test_planning_validate.py
git commit -m "feat(planning): add FancyCue + ClipPlan.fancy_cues contract"
```

---

## Task 2: parse_style_plan 解析/夾界 fancy_cues

**Files:**
- Modify: `backend/planning/validate.py`（import `FancyCue`；`parse_style_plan` 解析迴圈 + 回傳欄位）
- Test: `tests/test_planning_validate.py`

**Interfaces:**
- Consumes: `FancyCue`（Task 1）；`parse_style_plan(result, transcript, duration_sec, clip_id, source_window, asset_ids) -> ClipPlan | None`
- Produces: 回傳的 `ClipPlan.fancy_cues` 為過濾後的合法 `FancyCue` list（≤6）

- [ ] **Step 1: 寫失敗測試**

在 `tests/test_planning_validate.py` 末尾加入：

```python
def test_fancy_cues_are_parsed_and_kept():
    plan = parse_style_plan(
        _plan(
            fancy_cues=[
                {"t": 2.0, "text": "暴衝", "family": "baochong"},
                {"t": 5.0, "text": "笑死", "family": "baofxiao"},
            ]
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert [(f.text, f.family) for f in plan.fancy_cues] == [
        ("暴衝", "baochong"),
        ("笑死", "baofxiao"),
    ]


def test_fancy_cue_with_bad_family_is_dropped():
    plan = parse_style_plan(
        _plan(
            fancy_cues=[
                {"t": 2.0, "text": "暴衝", "family": "baochong"},
                {"t": 3.0, "text": "亂填", "family": "not-a-family"},
            ]
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert [f.family for f in plan.fancy_cues] == ["baochong"]


def test_fancy_cue_outside_the_finished_timeline_is_dropped():
    plan = parse_style_plan(
        _plan(
            segments=[{"start": 5.0, "end": 40.0}],
            fancy_cues=[{"t": 999.0, "text": "暴衝", "family": "baochong"}],
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert plan.fancy_cues == []


def test_fancy_cue_with_empty_text_is_dropped():
    plan = parse_style_plan(
        _plan(fancy_cues=[{"t": 2.0, "text": "   ", "family": "baochong"}]),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert plan.fancy_cues == []


def test_fancy_cues_capped_at_six():
    plan = parse_style_plan(
        _plan(
            fancy_cues=[
                {"t": float(i), "text": f"詞{i}", "family": "baofxiao"} for i in range(10)
            ]
        ),
        TRANSCRIPT,
        48.0,
        "c1",
        WINDOW,
        ASSETS,
    )
    assert len(plan.fancy_cues) == 6
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_planning_validate.py::test_fancy_cues_are_parsed_and_kept -v`
Expected: FAIL（`assert [] == [("暴衝","baochong"),...]` — 目前 `fancy_cues` 永遠是空預設）

- [ ] **Step 3: 實作最小程式**

在 `backend/planning/validate.py` 頂部 import 改為（加 `FancyCue`）：

```python
from backend.planning.models import ClipPlan, ClipSegment, FancyCue, OverlayCue
```

在 `parse_style_plan` 內、`overlay_cues` 的 `for` 迴圈之後、`return ClipPlan(...)` 之前加入：

```python
    _FANCY_FAMILIES = {
        "baofxiao", "baochong", "biaoti", "chaofeng", "ganga",
        "jingxia", "jinju", "ktv", "retie", "xuannian",
    }
    fancies: list[FancyCue] = []
    for c in (result.get("fancy_cues") or [])[:6]:
        try:
            text = str(c["text"]).strip()
            fam = str(c["family"]).strip()
            t = float(c["t"])
        except (KeyError, ValueError, TypeError):
            continue
        if text and fam in _FANCY_FAMILIES and 0 <= t < total:
            fancies.append(FancyCue(t=round(t, 1), text=text[:12], family=fam))
```

在 `return ClipPlan(` 的 `overlay_cues=cues,` 之後加一行：

```python
        fancy_cues=fancies,
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_planning_validate.py -v`
Expected: PASS（全綠）

- [ ] **Step 5: Commit**

```bash
git add backend/planning/validate.py tests/test_planning_validate.py
git commit -m "feat(planning): parse and clamp fancy_cues in parse_style_plan"
```

---

## Task 3: to_clip 三文字軌拆分 + 漂浮花字 item

**Files:**
- Modify: `backend/planning/to_clip.py`（imports、常數、`_family_template`、`_fancy_items`、`plan_to_clip` 的 `tracks`）
- Test: `tests/test_to_clip.py`（更新 8 個位置索引測試 + 新增花字案例）

**Interfaces:**
- Consumes: `ClipPlan.fancy_cues`（Task 1）；`load_templates() -> tuple[TextTemplate, ...]`（`backend/catalog/templates.py`，`TextTemplate` 有 `.id` / `.family`）
- Produces: `plan_to_clip(...)` 回傳的 `Clip.tracks` 為 6 條，id 依序 `tr-caption`、`tr-headline`、`tr-fancy`、`tr-sticker`、`tr-vfx`、`tr-filter`；`_family_template(family: str) -> str | None`；`_fancy_items(cues, total: float) -> list[TextItem]`

- [ ] **Step 1: 寫失敗測試（更新既有 + 新增花字）**

在 `tests/test_to_clip.py`：

(a) 頂部 import 加入 `FancyCue`：

```python
from backend.planning.models import ClipPlan, ClipSegment, FancyCue, OverlayCue
```

(b) 在 `_clip()` 定義之後加入以 id 取軌的 helper：

```python
def _track(clip, track_id):
    return next(t for t in clip.tracks if t.id == track_id)
```

(c) 用下列版本**取代** `test_four_tracks_are_produced`、`test_title_uses_a_fancy_template`、`test_subtitles_are_plain_text_with_highlight_spans`、`test_sticker_cue_becomes_a_sticker_item`、`test_effect_cue_becomes_a_vfx_item`、`test_style_maps_to_a_filter_covering_the_whole_clip`、`test_theme_style_adds_no_filter`、`test_every_referenced_asset_exists_in_the_catalog` 這 8 個函式（`test_track_order_puts_text_on_top` 不變，仍成立）：

```python
def test_six_tracks_are_produced():
    clip = _clip()
    assert [t.id for t in clip.tracks] == [
        "tr-caption", "tr-headline", "tr-fancy", "tr-sticker", "tr-vfx", "tr-filter",
    ]
    assert [t.kind for t in clip.tracks] == [
        "text", "text", "text", "sticker", "vfx", "filter",
    ]


def test_title_uses_a_fancy_template():
    title = _track(_clip(), "tr-headline").items[0]
    assert title.text == "被國小同學搭訕"
    assert title.style.template_id == STYLE_TO_TEMPLATE["funny"]
    assert title.y < 30  # 標題在畫面上方


def test_subtitles_are_plain_text_with_highlight_spans():
    subs = _track(_clip(), "tr-caption").items
    assert [s.text for s in subs] == ["這句超扯的", "我當場笑出來"]
    assert subs[0].style.template_id is None
    assert subs[0].spans[0].length == 2  # 「超扯」
    assert subs[1].spans == []


def test_sticker_cue_becomes_a_sticker_item():
    stickers = _track(_clip(), "tr-sticker").items
    assert len(stickers) == 1
    assert stickers[0].asset_id == "laugh_tears"
    assert stickers[0].start == 2.0
    assert stickers[0].end == 4.0


def test_effect_cue_becomes_a_vfx_item():
    vfx = _track(_clip(), "tr-vfx").items
    assert len(vfx) == 1
    assert vfx[0].effect_id == "vfx-shake"
    assert vfx[0].start == 5.0
    assert vfx[0].end == 6.5


def test_style_maps_to_a_filter_covering_the_whole_clip():
    clip = _clip()
    filters = _track(clip, "tr-filter").items
    assert len(filters) == 1
    assert filters[0].filter_id == STYLE_TO_FILTER["funny"]
    assert filters[0].start == 0.0
    assert filters[0].end == pytest.approx(clip.program_duration())


def test_theme_style_adds_no_filter():
    """theme（知識、觀點）不套濾鏡 —— 自然的畫面比較可信。"""
    plan = PLAN.model_copy(update={"style": "theme"})
    clip = plan_to_clip(plan, TRANSCRIPT, clip_id="c", session_id="s")
    assert _track(clip, "tr-filter").items == []


def test_every_referenced_asset_exists_in_the_catalog():
    """產出的 Clip 引用的每一個 id 都必須在 catalog 裡，否則 render 時查不到。"""
    from backend.catalog.filters import load_filters
    from backend.catalog.templates import load_templates
    from backend.catalog.vfx import load_vfx

    template_ids = {t.id for t in load_templates()}
    filter_ids = {f.id for f in load_filters()}
    vfx_ids = {v.id for v in load_vfx()}

    assert set(STYLE_TO_TEMPLATE.values()) <= template_ids
    assert {f for f in STYLE_TO_FILTER.values() if f} <= filter_ids

    clip = _clip()
    for item in _track(clip, "tr-vfx").items:
        assert item.effect_id in vfx_ids
```

(d) 在檔案末尾**新增**花字測試：

```python
def _fancy_plan(cues):
    return PLAN.model_copy(update={"fancy_cues": cues})


def test_fancy_cues_become_a_fancy_track():
    clip = plan_to_clip(
        _fancy_plan(
            [
                FancyCue(t=1.0, text="暴衝", family="baochong"),
                FancyCue(t=4.0, text="笑死", family="baofxiao"),
            ]
        ),
        TRANSCRIPT,
        clip_id="clip1",
        session_id="sess1",
    )
    fancy = _track(clip, "tr-fancy").items
    assert [f.id for f in fancy] == ["fan0", "fan1"]
    assert [f.text for f in fancy] == ["暴衝", "笑死"]
    # 家族 → 代表模板（家族第一支）
    assert fancy[0].style.template_id == "baochong-01-count"
    assert fancy[1].style.template_id == "baofxiao-01-slam"
    # deterministic 位置，落在 0..100
    assert all(0.0 <= f.x <= 100.0 and 0.0 <= f.y <= 100.0 for f in fancy)
    assert fancy[0].start == 1.0
    assert fancy[0].end == pytest.approx(2.8)  # t + FANCY_DURATION(1.8)


def test_fancy_track_is_empty_when_no_cues():
    clip = _clip()  # PLAN 無 fancy_cues
    assert _track(clip, "tr-fancy").items == []


def test_fancy_cue_at_the_tail_is_skipped():
    """t 落在片尾致 end<=start（零長度）→ 跳過，避免 domain 驗證失敗。"""
    clip = plan_to_clip(
        _fancy_plan([FancyCue(t=8.0, text="尾", family="baofxiao")]),  # total=8.0
        TRANSCRIPT,
        clip_id="clip1",
        session_id="sess1",
    )
    assert _track(clip, "tr-fancy").items == []


def test_fancy_degrades_to_empty_when_template_missing(monkeypatch):
    """家族查無代表模板（目錄失敗）→ 跳過該花字，不弄壞 clip。"""
    monkeypatch.setattr("backend.planning.to_clip._family_template", lambda fam: None)
    clip = plan_to_clip(
        _fancy_plan([FancyCue(t=1.0, text="暴衝", family="baochong")]),
        TRANSCRIPT,
        clip_id="clip1",
        session_id="sess1",
    )
    assert _track(clip, "tr-fancy").items == []
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_to_clip.py -v`
Expected: FAIL（`test_six_tracks_are_produced` 斷言不符、`test_fancy_cues_become_a_fancy_track` 找不到 `tr-fancy` → `StopIteration`）

- [ ] **Step 3: 實作 to_clip 變更**

在 `backend/planning/to_clip.py` 頂部 import 區加入：

```python
from functools import lru_cache
```

並在既有 `from backend.planning.subtitles import derive_subtitle_items` 附近加入：

```python
from backend.catalog.templates import load_templates
```

在既有 `TITLE_*` 常數附近加入花字常數：

```python
FANCY_Y_BASE = 40.0
FANCY_FONT_SIZE = 60
FANCY_DURATION = 1.8
```

在 `_signal_label` 函式之後加入兩個 helper：

```python
@lru_cache
def _family_template(family: str) -> str | None:
    """該家族的代表模板 id（家族第一支）。目錄載入失敗或家族不存在 → None。"""
    try:
        for tpl in load_templates():
            if tpl.family == family:
                return tpl.id
    except Exception:
        return None
    return None


def _fancy_items(cues, total: float) -> list[TextItem]:
    """FancyCue → 漂浮花字 TextItem。位置 deterministic 飄移；
    家族查無或落片尾致零長度 → 跳過（降級不擋出片）。"""
    items: list[TextItem] = []
    for i, c in enumerate(cues):
        tid = _family_template(c.family)
        if tid is None:
            continue
        start = round(c.t, 2)
        end = round(min(c.t + FANCY_DURATION, total), 2)
        if end <= start:
            continue
        items.append(
            TextItem(
                id=f"fan{i}",
                kind="text",
                start=start,
                end=end,
                text=c.text,
                x=15.0 + (i * 29) % 65,
                y=FANCY_Y_BASE + (i * 19) % 30,
                style=TextStyle(template_id=tid, font_size=FANCY_FONT_SIZE, scale=110.0),
                spans=[],
            )
        )
    return items
```

把 `plan_to_clip` 結尾的 `return Clip(...)` 的 `tracks=[...]` 換成六軌（文字三軌在最上層）：

```python
    # tracks[0] 是螢幕最上層 → 文字三軌（字幕/標題/花字）在最上面
    return Clip(
        id=clip_id,
        session_id=session_id,
        title=plan.title,
        cover_at=min(1.0, total / 2),
        segments=segments,
        tracks=[
            Track(id="tr-caption", kind="text", items=subtitles),
            Track(id="tr-headline", kind="text", items=[title]),
            Track(id="tr-fancy", kind="text", items=_fancy_items(plan.fancy_cues, total)),
            Track(id="tr-sticker", kind="sticker", items=stickers),
            Track(id="tr-vfx", kind="vfx", items=vfx),
            Track(id="tr-filter", kind="filter", items=filters),
        ],
    )
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_to_clip.py -v`
Expected: PASS（全綠，含更新後的既有測試與新花字測試）

- [ ] **Step 5: 跑整個 planning 迴歸**

Run: `uv run pytest tests/test_to_clip.py tests/test_planning_validate.py tests/test_subtitles.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add backend/planning/to_clip.py tests/test_to_clip.py
git commit -m "feat(planning): split text into caption/headline/fancy tracks + fancy items"
```

---

## Task 4: Director prompt — 規則 8 產 fancy_cues

**Files:**
- Modify: `backend/llm/agents/director.py`（`SYSTEM` 常數）
- Test: `tests/test_director_prompt.py`（新檔）

**Interfaces:**
- Consumes: `Director.system`（`SYSTEM` 字串）
- Produces: 無新程式介面；prompt 指示 LLM 回傳 `fancy_cues`

- [ ] **Step 1: 寫失敗測試**

建立 `tests/test_director_prompt.py`：

```python
from backend.llm.agents.director import SYSTEM

FAMILIES = [
    "baofxiao", "baochong", "biaoti", "chaofeng", "ganga",
    "jingxia", "jinju", "ktv", "retie", "xuannian",
]


def test_system_prompt_documents_fancy_cues():
    assert "fancy_cues" in SYSTEM


def test_system_prompt_lists_all_fancy_families():
    for fam in FAMILIES:
        assert fam in SYSTEM, f"prompt 未列出花字家族 {fam}"
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_director_prompt.py -v`
Expected: FAIL（`assert "fancy_cues" in SYSTEM`）

- [ ] **Step 3: 實作 prompt 變更**

在 `backend/llm/agents/director.py` 的 `SYSTEM` 字串中，於規則 7（title/hashtags）之後、`回傳 JSON：` 之前插入規則 8：

```
8. fancy_cues：0~6 個「漂浮花字」cue —— 跟字幕不同，是畫面中央蹦出的大字花招。t 為相對成品開頭的秒數（必須落在成品總長內）；text 是 2~6 字短爆點詞；family 依情緒語意十選一：baofxiao(爆笑)/baochong(數字暴衝)/jingxia(驚嚇)/jinju(金句)/ktv(歌詞)/retie(熱血)/chaofeng(嘲諷)/ganga(尷尬)/biaoti(標題感)/xuannian(懸念)。寧缺勿濫。
```

並在 `SYSTEM` 回傳 JSON 範本中，`overlay_cues` 那行之後加入一行（注意結尾逗號放在前一行）：

```
 "fancy_cues": [{"t": 秒, "text": "...", "family": "家族id"}]}
```

即把原本結尾的
```
 "overlay_cues": [{"t": 秒, "kind": "sticker"或"effect", "asset": "素材id", "duration": 秒}]}
```
改成
```
 "overlay_cues": [{"t": 秒, "kind": "sticker"或"effect", "asset": "素材id", "duration": 秒}],
 "fancy_cues": [{"t": 秒, "text": "...", "family": "家族id"}]}
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_director_prompt.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/llm/agents/director.py tests/test_director_prompt.py
git commit -m "feat(director): prompt Director to emit fancy_cues"
```

---

## 最終驗證

- [ ] 跑四個相關測試檔全綠：

Run: `uv run pytest tests/test_planning_validate.py tests/test_to_clip.py tests/test_director_prompt.py tests/test_subtitles.py -q`
Expected: PASS

- [ ] （選配）端到端手動確認：`uv run python scripts/make_test_clip.py`（若該腳本走完整 Director→to_clip 流程）產出的 clip 應含 6 條軌，`tr-fancy` 有花字 item。

---

## Self-Review 紀錄

- **Spec coverage**：契約(Task1)/prompt(Task4)/驗證(Task2)/三軌+花字(Task3)/測試（各 Task 內含）皆對應 spec §實作範圍 1–5。非目標（智慧版位、REGEN 花字）未納入 — 正確。
- **Placeholder scan**：無 TBD/TODO；每個 code step 附完整程式與確切指令。
- **Type consistency**：`FancyCue` 欄位（t/text/family/duration）在 Task 1 定義，Task 2 建構、Task 3 讀取一致；`_family_template` / `_fancy_items` 簽章在 Task 3 Interfaces 與實作一致；家族第一支模板 id（baochong-01-count、baofxiao-01-slam）已用 `load_templates()` 實測確認。
