# 花字漂浮軌 + 編輯台文字軌拆分（AI recut templates）

日期：2026-07-15
分支：`feat/ai-recut-templates`
狀態：設計已核可，待實作

## 背景與問題

前端編輯台（`web/src/pages/Editor/`）已經在打真 API（`useEditorState` 走
`GET /api/sessions/{id}/clips`，非 mock）。前端 timeline 與後端 render compiler
都是**泛型**的：

- 前端依 `track.kind`（文字／貼圖／特效／濾鏡）渲染，支援同一 kind 多條軌道。
- render compiler 走遍所有 `clip.tracks`，靠每個 text item 的 `style.templateId`
  決定「花字 vs 純字幕」。

因此「串接」不是改前端或 render，而是讓後端 `plan_to_clip` 產出的軌道結構對齊
前端設計基準（`web/src/mock/clips.ts` 記錄的三條獨立文字軌）。

### 軌道概念對照（現況）

| 前端軌道 | kind | 後端概念 | 現況 | 落差 |
|---|---|---|---|---|
| `headlineItems` | text | ✅ 有 | `title` TextItem（y=15，帶 `STYLE_TO_TEMPLATE[style]`） | 從共用 `tr-text` 拆到 `tr-headline` |
| `captionItems` | text | ✅ 有 | `derive_subtitle_items()`（y=85，純字+重點色） | 拆到 `tr-caption` |
| `fancyItems` | text | ❌ 無 | Director 不產漂浮花字 | **新建**：Director + ClipPlan + to_clip |
| `stickerItems` | sticker | ✅ 有 | `overlay_cues` kind=sticker，已獨立軌 | 不動 |
| `vfxItems` | vfx | ✅ 有 | `overlay_cues` kind=effect，已獨立軌 | 不動 |
| `filterItems` | filter | ✅ 有 | `STYLE_TO_FILTER[style]`，已獨立軌 | 不動 |

**結論**：sticker/vfx/filter 三軌不動；text 目前擠成一條 `tr-text`，拆成三條，
其中 headline/caption 是搬家（資料現成），fancy 要從 Director 生資料。

`highlight_words` ≠ 花字：前者只是字幕內字元上色（spans），後者是畫面中央蹦出的
獨立浮動大字、各自帶花字模板。兩者並存、互不取代。

## 設計決策（已核可）

1. **fancy 資料源**：擴充 Director 讓 LLM 直接產花字（動 ClipPlan 契約 + prompt）。
2. **模板粒度**：LLM 逐字挑「家族」（情緒風格），code 從該家族選具體模板。
   位置不交給 LLM，用 deterministic 飄移（比照 mock）。

貫穿原則（沿用 to_clip.py 開宗明義）：**LLM 決定內容語意，deterministic code
決定機制**；任何 LLM／目錄失敗一律降級，不擋出片；契約 additive 不破壞舊資料。

## 實作範圍

### 1. ClipPlan 契約（`backend/planning/models.py`）

新增 `FancyCue`，`ClipPlan` 加預設空的 `fancy_cues`（additive）：

```python
class FancyCue(BaseModel):
    t: float                 # 成品時間（相對成品開頭秒數），同 overlay_cues 座標系
    text: str                # 漂浮花字詞（2~6 字）
    family: Literal[
        "baofxiao", "baochong", "biaoti", "chaofeng", "ganga",
        "jingxia", "jinju", "ktv", "retie", "xuannian",
    ]
    duration: float = 1.8

class ClipPlan(BaseModel):
    ...
    fancy_cues: list[FancyCue] = []
```

### 2. Director prompt（`backend/llm/agents/director.py`）

`SYSTEM` 增加規則 8 與回傳 JSON key：

```
8. fancy_cues：0~6 個「漂浮花字」cue —— 跟字幕不同，是畫面中央蹦出的大字花招。
   t 為相對成品開頭的秒數（落在成品總長內）；text 是 2~6 字短爆點詞；
   family 依情緒語意十選一：
   baofxiao(爆笑)/baochong(數字暴衝)/jingxia(驚嚇)/jinju(金句)/ktv(歌詞)/
   retie(熱血)/chaofeng(嘲諷)/ganga(尷尬)/biaoti(標題感)/xuannian(懸念)。寧缺勿濫。
```
回傳 JSON 增加 `"fancy_cues": [{"t": 秒, "text": "...", "family": "..."}]`。

`REGEN_SYSTEM`（單欄位重生）的花字支援**列為選配**，本次不做。

### 3. 驗證／夾界（`backend/planning/validate.py` `parse_style_plan`）

比照 `overlay_cues` 的防呆解析 `fancy_cues`（import `FancyCue`）：

```python
_FANCY_FAMILIES = {"baofxiao","baochong","biaoti","chaofeng","ganga",
                   "jingxia","jinju","ktv","retie","xuannian"}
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
掛到回傳 `ClipPlan(..., fancy_cues=fancies)`。

### 4. 組三條文字軌（`backend/planning/to_clip.py` `plan_to_clip`）

家族→代表模板的執行期解析（不 hardcode id，目錄缺該家族則降級跳過）＋ 花字樣式：

```python
FANCY_Y_BASE, FANCY_FONT_SIZE, FANCY_DURATION = 40.0, 60, 1.8

@lru_cache
def _family_template(family: str) -> str | None:
    for tpl in load_templates():
        if tpl.family == family:
            return tpl.id
    return None

def _fancy_items(cues, total):
    items = []
    for i, c in enumerate(cues):
        tid = _family_template(c.family)
        if tid is None:                       # 目錄無此家族 → 跳過，不弄壞 clip
            continue
        items.append(TextItem(
            id=f"fan{i}", kind="text",
            start=round(c.t, 2), end=round(min(c.t + FANCY_DURATION, total), 2),
            text=c.text,
            x=15.0 + (i * 29) % 65,           # deterministic 飄移，同 mock
            y=FANCY_Y_BASE + (i * 19) % 30,
            style=TextStyle(template_id=tid, font_size=FANCY_FONT_SIZE, scale=110.0),
            spans=[],
        ))
    return items
```

`tracks` 拆成 6 條（文字三軌在上層，順序比照 mock）：

```python
tracks=[
    Track(id="tr-caption",  kind="text",    items=subtitles),
    Track(id="tr-headline", kind="text",    items=[title]),
    Track(id="tr-fancy",    kind="text",    items=_fancy_items(plan.fancy_cues, total)),
    Track(id="tr-sticker",  kind="sticker", items=stickers),
    Track(id="tr-vfx",      kind="vfx",     items=vfx),
    Track(id="tr-filter",   kind="filter",  items=filters),
]
```

邊界：`c.t + FANCY_DURATION` 夾到 `total`；若夾後 `end <= start`（cue 落在片尾
0.x 秒內）則跳過該 cue，避免 domain `TextItem` 的 `end > start` 驗證失敗。

### 5. 測試

- `tests/test_planning_validate.py`：假 LLM dict 含合法/非法 `fancy_cues` →
  斷言 t 超界、家族亂填、text 空白都被濾掉；合法保留、text 截到 12 字。
- `tests/test_to_clip.py`：帶 `fancy_cues` 的 ClipPlan → 斷言輸出恰 6 條軌、
  軌 id 正確、`tr-fancy` item 數符合、每個 fancy item 的 `style.templateId`
  屬該家族、x/y 落在 0..100、start/end 合法。
- 邊界：`fancy_cues=[]` → `tr-fancy` 空軌但軌道仍在；家族查無 → 該 cue 跳過；
  cue 落片尾致零長度 → 跳過。

## 不變量／非目標

- **不變量**：契約 additive（舊 session 反序列化正常）；render 對 text 拆軌無感；
  sticker/vfx/filter 完全不動；LLM／目錄失敗一律降級不擋出片。
- **非目標**：花字智慧版位（vision LLM，比照 placement.py）本次不做，用 deterministic
  飄移；編輯台單獨重生花字軌（REGEN）本次不做。

## 影響檔案

- `backend/planning/models.py`（+FancyCue, +ClipPlan.fancy_cues）
- `backend/llm/agents/director.py`（SYSTEM prompt）
- `backend/planning/validate.py`（parse_style_plan 解析 fancy_cues）
- `backend/planning/to_clip.py`（三文字軌 + _fancy_items + _family_template）
- `tests/test_planning_validate.py`、`tests/test_to_clip.py`（新增案例）
