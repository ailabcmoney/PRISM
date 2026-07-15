# PRISM 後端 Phase 3b：花字標題（HyperFrames alpha overlay）— 設計

**目標：** 把 `templateId != null` 的標題文字，從 3a 的「純文字 ASS 降級」升級成 Clark 的 HyperFrames 動畫花字 —— render 成帶 alpha 的 MOV，overlay 進 Pass 2 的成品。純文字字幕（`templateId == null`）維持 3a 的 ASS 路徑不變。

**前置：** Phase 3a 已合併進 `main`。`backend/render/{compiler,filtergraph,subtitles_ass,assets,concat,probe}.py`、render job、`POST /render` / `GET /video` 都可用。

**設計文件關聯：** 總設計 `2026-07-15-prism-backend-rebuild-design.md` §5.2（疊加順序）、§8.2（`templateId != null` → HTML 模板 render 成 alpha MOV、`spans` 失效回 warning）、§9（失敗降級）。

---

## 1. 已驗證的可行性（spike 結論）

實際在本機跑過整條鏈，全數通過 —— 設計不是紙上談兵：

- **環境 render-ready**：`hyperframes doctor` 顯示 Chrome headless-shell 已快取（無需下載）、ffmpeg 8.1.2、24GB RAM。
- **真的 render 出花字**：`biaoti-01-namecard` 填入「南北粽大戰」→ `npx --yes hyperframes@0.7.37 render . -q draft --format png-sequence` → **90 幀 / 15.4s**（M5，3 workers，draft 品質）。CDN 字型（Noto Sans TC）headless 載入正常。
- **alpha 正確保留**：`ffmpeg -framerate 30 -start_number 1 -i frames/frame_%06d.png -c:v qtrle out.mov` → **qtrle / pix_fmt=argb / 1920×1080 / 90 幀 / 3.0s**。疊在灰底上，卡片外緣完全透明。

**兩個關鍵細節（與 Clark 的差異）：**
1. HyperFrames 0.7.37 產出的幀是 **1-indexed**（`frame_000001.png`），ffmpeg 需 `-start_number 1`（Clark 的程式假設 0-indexed，直接搬會少一幀 / 對不到檔）。
2. qtrle 是無損，一支 3s@30fps@1080p 花字 MOV **約 150MB**。它只是中間產物（overlay 後重編成 h264），但**快取會吃磁碟** —— 見 §5 快取策略。

---

## 2. 架構總覽

花字 render **慢（每支約 15s）且需 headless Chrome**。經確認採「**懶新式：render job 內現場 render + 內容快取**」：

```
render job（3a 既有）
  └─ compile_clip(clip, source, out, workdir, fancy_renderer=<真 HyperFrames>)
       Pass 1  切拼 → master（不變）
       解析文字軌：
         templateId == null  → 純文字字幕，走 ASS（3a 不變）
         templateId != null  → 標題花字：
              fancy_renderer(templateId, text)
                ├─ 快取命中（fx-cache/<id>-<sha1(text)>.mov）→ 直接回
                ├─ 未命中 → 複製模板→temp、填 __FX_TEXT__、npx render → qtrle MOV → 存快取 → 回
                └─ 失敗（Chrome 掛 / 逾時 / 模板不存在）→ 回 None
              None → 該標題退回 ASS「Title」樣式 + warning（demo 永遠有片可播）
       Pass 2  filter_complex（3a 疊加順序 + 花字層）：
              畫布 → filter → vfx → sticker → ASS 字幕 → 花字標題(alpha overlay) → loudnorm
```

**花字疊在最上層**（標題屬 `tracks[0]` 文字軌，前端型別註解為螢幕最上層；設計 §5.2），故排在 ASS 字幕之後。花字與字幕 y 座標本就分離（標題 15%、字幕 85%），不互相遮蔽。

**注入點**：`compile_clip` 新增可注入的 `fancy_renderer`，預設為真 HyperFrames renderer；測試注入假 renderer（產一支極小 stub qtrle MOV，不開 Chrome），如同 3a 的 `make_process_handler(llm=..., asr=...)`。

---

## 3. 元件設計

### 3.1 `backend/render/fancytext.py`（新）— 花字 render + 快取

搬 Clark `dcut/fxtext.py` 的 `_render_template`，修正 1-indexed 幀，改走 settings 路徑。

```
FANCY_FPS = 30

def resolve_template_dir(template_id: str) -> Path | None
    # assets_dir/fx/<template_id>，不存在回 None（未知 id 不炸）

def fill_template(html: str, text: str) -> str
    # 把所有 __FX_TEXT__ 換成 html.escape(text)（純函式）

def fancy_cache_path(cache_dir: Path, template_id: str, text: str) -> Path
    # cache_dir / f"{template_id}-{sha1(text)[:12]}.mov"（純函式）

def render_fancy_title(template_dir: Path, text: str, out_path: Path, *, fps=FANCY_FPS) -> Path
    # 複製 template_dir → temp、fill_template、npx render → png-seq、
    # ffmpeg -start_number 1 → qtrle MOV → out_path。失敗丟例外。

FancyRenderer = Callable[[str, str], Path | None]   # (template_id, text) -> mov | None

def make_fancy_renderer(settings) -> FancyRenderer
    # 回一個 closure：查快取 → resolve_template_dir → render_fancy_title → 存快取。
    # 任何失敗（resolve None / subprocess 例外）→ 回 None（呼叫端降級到 ASS）。
```

- `npx` 指令：`["npx", "--yes", "hyperframes@0.7.37", "render", ".", "-q", "draft", "--format", "png-sequence", "-o", str(frames)]`，`cwd=temp`。版本 pin 0.7.37（對齊模板 `package.json`）。
- ffmpeg：`["ffmpeg","-y","-v","error","-framerate",str(fps),"-start_number","1","-i",str(frames/"frame_%06d.png"),"-c:v","qtrle",str(out)]`。
- 例外訊息截尾記進 warning（同 3a Pass 2 失敗處理）。

### 3.2 `backend/render/filtergraph.py`（改）— 花字 overlay 層

新增 `FancyTitleInput`（`item: TextItem`、`path: Path`），與 `StickerInput` 平行。`build_style_filtergraph` 新增參數 `fancy_inputs: list[FancyTitleInput]`。這些是 Pass 2 的額外 `-i` 輸入，**輸入索引接在 sticker 之後**。

花字 overlay（每支）：
```
[<idx>:v]scale=<portrait_w>:-1,setpts=PTS+<start>/TB[fx_k];
[<cur>][fx_k]overlay=x=<x>:y=<y>:eof_action=pass:enable='between(t,<start>,<end>)'[<out>]
```
- **landscape→portrait**：花字 1920×1080，縮到直式寬度 `scale=round(1080*style.scale/100):-1`（`TextItem.style.scale` 預設 100 → 縮到 1080 寬 = 608 高；花字內容本身有透明留白，實際卡片只佔中段）。錨點用 `item.x/item.y`（0..100% 中心點換算左上角，同 sticker）。最終座標微調留待驗收（§6）。
- **動畫對齊 start**：`setpts=PTS+start/TB` 讓花字第 0 幀落在 `item.start`（實測 start=0.5，花字 3s → 視窗 0.5–3.5 完美吻合）。
- **eof_action=pass**：花字放完（3s）後底片原樣通過。
- **enable=between**：只在標題視窗內合成。

排在 ASS 字幕（`subtitles=`）之後、`loudnorm` 之前。

### 3.3 `backend/render/subtitles_ass.py`（改）— 只收純文字字幕

3a 的 `build_ass_text` 會把 `templateId != null` 的 item 降級成 Title 樣式。3b 起，**花字成功 render 的標題不進 ASS**；只有「純文字字幕」與「花字 render 失敗需降級的標題」進 ASS。分流邏輯在 compiler（見 3.4），`build_ass_text` 本身行為不變（仍支援 Title 樣式，供降級使用）。

### 3.4 `backend/render/compiler.py`（改）— 分流 + 注入

```
def compile_clip(clip, source_video, out_path, workdir, *, fancy_renderer=None) -> RenderResult
    fancy_renderer = fancy_renderer or make_fancy_renderer(get_settings())
    text_items = <text 軌 items>
    fancy_inputs, ass_items, warnings = [], [], []
    for it in text_items:
        if it.style.template_id is None:
            ass_items.append(it)                      # 純文字字幕
        else:
            mov = fancy_renderer(it.style.template_id, it.text)
            if mov is None:
                ass_items.append(it)                  # 降級：花字失敗 → ASS Title
                warnings.append(f"花字模板 {it.style.template_id} render 失敗，已改用純文字標題")
            else:
                fancy_inputs.append(FancyTitleInput(item=it, path=mov))
                if it.spans:
                    warnings.append("花字模板整段套用，重點字換色（spans）在此路徑失效")  # 設計 §8.2
    ass_path, _ = build_ass_text(ass_items, workdir/"subs.ass")
    ...
    fc, v, a, fc_warns = build_style_filtergraph(clip, canvas, ass_path, stickers, fancy_inputs, fonts_dir)
    # Pass 2 -i：master, *stickers, *fancy_inputs（索引順序需與 filtergraph 一致）
```

### 3.5 `backend/config.py`（改）
```
@property
def fancy_cache_dir(self) -> Path:
    return self.data_dir / "fx-cache"
```

### 3.6 `backend/jobs/render.py`（不改）
render job 呼叫 `compile_clip`，`fancy_renderer` 用預設（真 HyperFrames）。無需改動。

### 3.7 `pyproject.toml`（改）— 測試 marker
```
markers = ["gateway: 會真的打 LLM gateway（需要網路與 key）",
           "hyperframes: 會真的開 Chrome render 花字（需 node/chrome、每支約 15s）"]
addopts = "-m 'not gateway and not hyperframes'"
```
真 render 的整合測試掛 `@pytest.mark.hyperframes`，預設不跑。

---

## 4. 資料流

1. 前端 / process job 產出的 Clip：文字軌含標題（templateId=花字）+ 字幕（templateId=null）。
2. `POST /api/clips/{id}/render` → render job → `compile_clip`。
3. 標題逐支 `fancy_renderer(templateId, text)`：快取命中直接回；否則 render + 存快取。
4. Pass 2 把成功的花字當 alpha overlay 疊在最上層；字幕與降級標題走 ASS。
5. `GET /api/clips/{id}/video` 取回成品。

---

## 5. 錯誤處理與降級（設計 §9）

- **花字 render 失敗**（Chrome 掛、npx 逾時、模板不存在、node 不可用）→ 該標題退回 ASS「Title」純文字 + machine-readable warning。**其餘花字與整支成品照出。**
- **spans 在花字路徑失效** → 忽略並回 warning（花字是整段文字塞進 HTML，做不到字元換色；設計 §8.2）。
- **Pass 2 整段失敗**（3a 既有）→ 輸出 Pass 1 master + warning。
- 所有降級皆隨 render job 的 warnings 回傳，不靜默。

## 5.1 快取策略

- 位置：`data_dir/fx-cache/<templateId>-<sha1(text)[:12]>.mov`，跨 render 持久（內容 hash → 同標題重 render 秒回）。
- qtrle 無損約 150MB/支。demo 規模（每 clip 一標題、磁碟 700GB 空間）可接受，**本階段不做 fps 縮壓**（Clark 的 build-time `_shrink` 到 12fps 是 production 優化，YAGNI）。列為已知限制。

---

## 6. 測試策略

**快、不開 Chrome（預設跑）：**
- `fill_template`：所有 `__FX_TEXT__` 被換、HTML-escape。
- `fancy_cache_path`：`<id>-<hash>.mov` 格式；同文字同 key、不同文字不同 key。
- `resolve_template_dir`：已知 id → 存在路徑；未知 → None。
- filtergraph 花字 overlay 字串（純函式）：含 `scale`、`setpts=PTS+`、`overlay`、`eof_action=pass`、`enable='between'`；排在 `subtitles=` 之後。
- compiler 分流（注入假 renderer）：
  - templateId=null → 進 ASS，不進 fancy_inputs。
  - templateId 且 render 成功 → 進 fancy_inputs、不進 ASS。
  - templateId 且 render 回 None → 退回 ASS Title + warning。
  - templateId 且有 spans → warning。
- 假 renderer：`ffmpeg -f lavfi -i color=c=red@0.5:s=64x36:d=0.3,format=rgba -c:v qtrle` 產極小 stub MOV（<0.2s，無 Chrome）。

**慢、真 render（`@pytest.mark.hyperframes`，預設 deselect）：**
- 真跑 `render_fancy_title(biaoti-01-namecard, "測試")` → qtrle/argb、90 幀、3.0s。
- 快取命中：第二次呼叫不再開 Chrome（用 mtime 或 stub 偵測）。

**驗收（手動 / script）：** 用真實 clip render，抽標題視窗的幀，確認花字動畫出現、透明正確、疊在字幕之上；render 失敗時確認退回純文字 + warning。

---

## 7. 範圍與非目標

**做：**
- 標題（templateId != null）→ HyperFrames alpha 花字 overlay，懶 render + 快取。
- 失敗降級回 ASS Title；spans warning。

**不做（YAGNI / 後續）：**
- **不建 drawtext 靜態花字 fallback**（Clark 的 `DCUT_FX_FALLBACK`）—— 降級用既有 ASS Title 即可，少一條程式路徑。
- **不做 build-time prewarm / fps 縮壓** —— 懶 render + 快取已足；prewarm 是 production 優化。
- **不做 cloud/lambda render** —— 本機 headless Chrome 已驗證可行。
- **Phase 4** `POST /api/clips/{id}/recut` 仍在後續。

---

## 8. 風險與限制

- **花字 render 需 node + headless Chrome**：本機已驗證可行；CI / 無瀏覽器環境會走降級（ASS Title）—— 這正是降級存在的理由。
- **首次 render 帶花字的 clip +約 15s**（每標題）；快取後秒回。使用者已接受此時機（render job 內）。
- **花字快取 MOV 大（~150MB/支）**：demo 規模可接受；未做 fps 縮壓（已知限制）。
- **花字模板固定 3s@1920×1080**：目前 AI 產出的標題恰為 3s@(50%,15%)，吻合。若未來標題時長 ≠ 3s，`setpts+eof_action=pass` 會播完花字後定格底片（花字不循環）—— 可接受，需要時再處理。
- **B 類花字**（含影片/多資源的重模板）headless 載入可能逾時：`--browser-timeout` 可調；逾時即降級。
