# PRISM 成品品質優化設計：字幕斷行 + 貼圖智慧版位

**日期：** 2026-07-15
**分支：** `feat/render-quality`

## 目標

修兩個直接影響成品觀感的問題：

1. **字幕超出畫面** —— 長句字幕往左右衝出 9:16 邊框。
2. **貼圖擋到人臉** —— 貼圖固定放在畫面正中偏上（正好是講話者的臉）。

兩階段各自獨立、可分開驗收。

## 根因

- **字幕**：`backend/planning/subtitles.py` 把每句 ASR 逐字稿**原封不動**變成一條字幕（無斷句、無長度上限）。`backend/render/subtitles_ass.py` 用 `\pos()` 定位 + `Alignment: 5`（置中）；**ASS 用 `\pos()` 就不自動換行** → 長句往兩側溢出。實際字級是 `Style: Sub` 的 **60px**（`subtitles.py` 的 `font_size=52` 在 ASS 這條路徑被忽略）。
- **貼圖**：`backend/planning/to_clip.py:119` 把貼圖寫死 `x=50, y=40`，無任何畫面內容感知。

## 前置驗證（已完成）

送一張真實畫面（5 人、臉集中中間橫帶）給公司 gateway 的 **gpt-5.4**，回傳：
`{"faces":["左中","正中","右中"],"sticker_zone":"正下","reason":"…下方大面積地板留白，距離人臉最遠"}`。

證明：(1) gateway 支援圖片輸入；(2) LLM 自己就能定位人臉；(3)「給九宮格、讓它挑一格」模式可行、回乾淨 JSON。因此**採純 LLM 版位、不引入 opencv/YuNet**。

---

## 階段 1：字幕斷行（render 層）

**只改 `backend/render/subtitles_ass.py`，純函式。**

### 斷行演算法

依**顯示寬度預算**貪婪斷行，插入 ASS 硬換行 `\N`：

- 每字顯示寬度：`unicodedata.east_asian_width(ch) in ("W","F","A")` → **1.0**，其餘（半形英數/標點/空白）→ **0.55**。
- 預算 `LINE_BUDGET`：`可用寬度 / 字級`。可用寬度 = `PLAY_W(1080) × (1 − 2×0.06 邊距) ≈ 950px`；Sub 字級 60 → 預算 ≈ `950/60 ≈ 15`（單位：全形字數）。Title 字級 84 → 預算 ≈ `950/84 ≈ 11`。
- 貪婪掃描：累計寬度超過預算就在該字**前**插斷點（`i > 0` 才斷，避免行首空斷）。
- 破圖保護：**不硬性截斷語意**；很長的句子會斷成多行（罕見，ASR 單句通常 1~2 行）。多行在 `y=85` 置中往兩側長，2~3 行仍在畫面內，不改錨點。

```python
def _wrap_breaks(text: str, budget: float) -> set[int]:
    """回傳要插 \\N 的字元索引（在該索引前換行）。"""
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

### 與重點字上色共存

現在 `_render_runs(text, spans)` 依 spans 切「一般/上色」段。改成**逐字驅動**，同時吃斷點：

```python
def _render_runs(text: str, spans: list, breaks: set[int]) -> str:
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
            out.append("\\N")          # \N 不經 _esc
        c = color_at.get(i)
        if c != cur:
            flush()
            cur = c
        buf.append(ch)
    flush()
    return "".join(out)
```

`build_ass_text` 依 style 算預算（Sub→15、Title→11），呼叫 `_wrap_breaks` 後把 `breaks` 傳進 `_render_runs`。其餘（`\pos`、`\fad`、時間戳）不變。

### 常數

```python
SAFE_MARGIN_FRAC = 0.06
SUB_FONT_PX, TITLE_FONT_PX = 60, 84
def _budget(font_px: int) -> float:
    return PLAY_W * (1 - 2 * SAFE_MARGIN_FRAC) / font_px
```

### 測試（`tests/test_render_subtitles_ass.py` 追加）

- 長純文字句 → 含 `\N`、且**每行**顯示寬度 ≤ 預算。
- 含 spans 的長句 → 有 `\N`、上色 run 正確（`{\c…\b1}…{\r}`）、斷點不破壞上色。
- 短句 → 無 `\N`（不過度斷行）。
- 既有測試（時間戳、控制碼轉義、inline 換色）全數保持綠燈。

---

## 階段 2：貼圖智慧版位（process 層，純 LLM）

**在 `analyse()` 建好 clip 後跑一輪版位調整，只動貼圖。**

### 資料流

```
每個貼圖 item:
  成品時間 item.start → 來源時間（build_spans 反查）
  ffmpeg 抽該來源時間的幀（縮 512 寬 JPG）
  送 gpt-5.4 vision：九宮格 + 安全區/red zone 規則 + 貼圖語意(名稱/類別)
  回 {"zone": "...", "reason": "..."}
  九宮格 → x/y（內縮安全邊的對照表）
  寫回 item.x / item.y
```

- **只調貼圖**。標題維持 `y=15`（上方 + 花字模板設計為上方名片）、字幕維持 `y=85`（下方）—— 兩者本來就在安全帶。
- **每支 clip ≤6 次 vision 呼叫**（每貼圖一次；`overlay_cues` 上限 6）。process 會多幾秒。

### 九宮格 → 座標對照（已內縮安全邊）

避開右側 app 按鈕帶（右欄 x 內縮到 ~74）、下方進度條（下列 y 到 ~80）：

```python
ZONE_XY: dict[str, tuple[float, float]] = {
    "左上": (22, 18), "中上": (50, 14), "右上": (74, 18),
    "左中": (20, 50), "正中": (50, 50), "右中": (74, 50),
    "左下": (22, 80), "正下": (50, 84), "右下": (74, 80),
}
```

**保留區（貼圖不可放）**：`中上` 已被**標題**佔用（y=15）、`正下` 已被**字幕**佔用（y=85）。貼圖候選格 = 九宮格扣掉這兩格 = **7 格**：

```python
STICKER_ZONES = {"左上", "右上", "左中", "正中", "右中", "左下", "右下"}
```

placement 的 prompt 明確告知「畫面中上有標題、正下有字幕，兩處都別放」，並要求只從這 7 格挑。LLM 若仍回 `中上`/`正下`/非九宮格值 → 視為無效 → 降級保留原位。

### 新模組 `backend/planning/placement.py`

```python
PlaceLLM = Callable[[bytes, str], str]  # (jpg_bytes, overlay_desc) -> zone 名稱

def program_to_source(segments, t) -> float | None: ...   # build_spans 反查
def extract_frame(video: Path, src_t: float, out: Path) -> Path | None: ...  # ffmpeg -ss，失敗回 None
def place_stickers(clip: Clip, video: Path, workdir: Path, place: PlaceLLM) -> list[str]:
    """就地調整貼圖 x/y；回 warnings。任何一步失敗 → 保留原位 + warning。"""
```

- 貼圖語意 `overlay_desc`：從 catalog 取貼圖 `name`/`category`（如「笑到噴淚（情緒）」），讓 LLM 挑「不擋臉又構圖合理」的格。
- **降級**：抽幀失敗、LLM 例外、或回傳的 zone 不在 `ZONE_XY` → 保留 item 原本 x/y，`warnings.append(...)`。**絕不弄壞 clip**（延續 pipeline「demo 永遠有片」原則）。
- zone 字串正規化：去空白、只認九宮格九個值，其餘視為無效 → 降級。

### `client.py` 加 vision 呼叫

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

`LLMProvider` Protocol 加上這個方法簽名；`FakeLLM` 補一個回傳預排 zone 的實作。

### 接進 pipeline

- `analyse(..., place_llm: PlaceLLM | None = None)`：預設 `None`。若提供，`plan_to_clip` 之後對每個 clip 呼叫 `place_stickers(clip, video, workdir, place_llm)`，收集 warnings。
- 真的 placer：一個閉包，內部呼叫 `GatewayLLM().complete_json_vision(PLACE_SYSTEM, desc, jpg)` 並取 `zone` 欄位。
- `backend/jobs/process.py`：建立真 placer 傳進 `analyse`（跟現有 `llm`/`asr` 注入同模式）。process 需要一個暫存 workdir 放抽出的幀。

### 測試

- `tests/test_placement.py`：
  - `program_to_source` 對照 `build_spans`（多段、跨段邊界）。
  - `place_stickers` 用 **fake place**（回固定 zone）+ 真 tiny.mp4 抽幀 → 驗貼圖 x/y 被改成對應 `ZONE_XY`；標題/字幕不動。
  - 無效 zone / 抽幀失敗 → 保留原位 + 有 warning。
- gateway vision 真呼叫測試掛 `gateway` marker（預設 deselect，與現有慣例一致）。

---

## 動到的檔案

```
backend/render/subtitles_ass.py   改：_wrap_breaks + 逐字上色的 _render_runs
backend/llm/client.py             改：complete_json_vision（+ Protocol/FakeLLM）
backend/planning/placement.py     新：抽幀 → LLM 挑格 → 寫回 x/y
backend/pipeline.py               改：analyse() 加 place_llm 注入 + placement 步驟
backend/jobs/process.py           改：建真 placer 傳入 analyse
tests/test_render_subtitles_ass.py 改：斷行測試
tests/test_placement.py           新：placement 測試
tests/test_client.py（若有）       改：FakeLLM vision
```

## 非目標

- 標題 / 字幕的智慧版位（維持上下安全帶）。
- opencv / YuNet / 任何本地視覺模型（純 LLM）。
- 前端變更（版位在後端決定；前端仍可手動微調 x/y）。
- 字幕依時間再切分（很長的 ASR 單句只靠 render 斷行處理，不動 planning 的切句）。
- 花字（HyperFrames）本身的排版。

## 風險與限制

- **vision 成本/延遲**：每貼圖一次呼叫，process 慢幾秒；`overlay_cues ≤ 6` 上限已封頂。
- **LLM 偶爾挑歪**：影響有限（貼圖稍偏，不會壓臉的機率大幅下降），且無效輸出會降級保留原位。若真實 clip 上發現不夠穩，再升級加 YuNet 硬約束（本設計刻意保留這條後路）。
- **抽幀時間對應**：`program_to_source` 必須跟 render 用的座標換算一致（同一份 `build_spans`），否則抽到錯的幀。測試涵蓋跨段邊界。
