# PRISM 後端重做：整合 Clark 與 Anri，並讓前端接得上

日期：2026-07-15

狀態：設計待複核

範圍：後端重寫。前端 `web/` 不做任何改動，但其資料模型是本次契約的基礎。

## 1. 為什麼重做

現有 `backend/`（約 6000 行）有完整的工程骨架 —— clean architecture 分層、PostgreSQL、Alembic、outbox、durable job queue、SSE 重播、OpenAPI 契約匯出、樂觀版本鎖 —— 但**真正的能力是空的**。`backend/README.md` 自己記載：worker 只產生 deterministic fixture artifact，ASR、語者辨識、Vision、OCR、LLM 選段、花字、貼圖、render、publish 全部未接入。`pyproject.toml` 裡沒有任何 LLM SDK，也沒有 ffmpeg。

同時，上層目錄的兩個 hackathon 專案各自有**真的能跑**的能力，而且互補：

| 能力 | PRISM（本 repo） | Clark `dcut` | Anri |
|---|---|---|---|
| 工程骨架 | ✅ 唯一完整 | ❌ stdlib `http.server` + 全域單例 | ❌ FastAPI + JSON 檔 + 行程內 Queue |
| 前端 | ✅ React 剪輯台 v2 | 單檔 HTML | 無框架 ES modules |
| Lang Live log 解析 | ✅ **唯一能讀 Kibana CSV** | ❌ | ❌（只吃自訂 JSON） |
| ASR | ❌ | ✅ faster-whisper | ✅ faster-whisper + 標點優先中文斷句 |
| LLM 選段 | ❌（只有 z-score 規則） | ✅ Gemini planner | ✅ 5 支調過多輪的 agent |
| 特效字 / 濾鏡目錄 | ❌ | ✅ **100 支 HTML 模板 + 100 支濾鏡** | ❌（只有 2 個內建特效） |
| 貼圖 / 字型 | ❌ | ❌ | ✅ 12 貼圖 + 中文字型 |
| 影片實際輸出 | ❌ | ✅ 直式合成 filter graph | ✅ 兩段式渲染 + ASS 花字 + loudnorm |

三個動機：**對齊前端剪輯台模型**、**簡化過重的架構**、**整合 Clark 與 Anri 的能力**。

決策：**現有 `backend/` 的 domain / application / adapters / api / workers 全部捨棄**，新後端從 Clark + Anri 的真實能力長出來，以「前端接得上」為第一優先。唯一保留的是 `adapters/chat_log.py`（見 §6）。

## 2. 契約的真相與本次的處理

`CONTRIBUTING.md` 宣告 contract-first，正式契約是 `contracts/openapi/prism-backend-v1.json`。但實際情況是：

- `contracts/openapi/prism-backend-v1.json` 由 **Nero** 撰寫，內容是舊後端匯出的 batch / job / variant / SSE 模型。
- `web/src/types/index.ts` 由 **Anri** 撰寫，內容是 Clip / Track / TrackItem 多軌時間軸模型。
- 兩者**毫無交集，從未對齊**。`web/` 沒有任何一行 API 呼叫，只有 5 個 `TODO(api)` 註解，內容是「contract not defined yet」。

也就是說，這個 repo 的 contract-first 從未真正發生 —— 雙方各做各的，中間那份共同契約始終是空的。

**本次處理**：以 Anri 的 TS 型別為基礎，正式化成雙方契約寫進 `contracts/`；舊的 `prism-backend-v1.json` 廢棄。

**前端型別是三邊裡最泛化的超集，後端實作它的子集即可。因此本次後端重做不需要前端改動任何一行。** 後端能力不足時的正確反應是「給少一點」（目錄不提供做不到的項目）或「降級」（渲染不出來的組合退回可行的做法並回 warning），而不是要求前端修改型別。詳見 §8。

## 3. 架構

```
backend/
  api/       FastAPI routes（薄殼：驗證 → service → DTO）
  domain/    canonical model：Clip / VideoSegment / Track / TrackItem
             ＋ source ↔ program 時間座標換算
  ingest/    來源影片探測 ＋ Lang Live Kibana CSV 解析
  pipeline/  分析管線：ASR → signals → agents → 產出初始 Clip
  render/    ★ compiler：多軌 Clip → ffmpeg filter graph → mp4
  catalog/   素材目錄：花字模板 / 濾鏡 / 貼圖 / 畫面特效 ＋ 縮圖
  llm/       LiteLLM gateway adapter ＋ agent prompt
  store/     SQLite（session / clip / job）＋ 檔案存媒體
  worker/    job runner（輪詢 job 表）
assets/      vendor 進來的素材（Clark 的花字模板 + Anri 的貼圖/字型）
```

**服務形態**：FastAPI + SQLite + 持久 job 表 + 輪詢 worker。不用 Docker、不用 Alembic、不做 SSE（前端輪詢 job 即可）。

比 Anri 重一點是有理由的：他的 job queue 是行程內的 `threading.Queue`，重啟就掉 job —— 而 ASR 一支 75 分鐘的影片要跑 30–60 分鐘，掉一次就是重跑一小時。比舊 PRISM 輕很多則是因為 outbox、SSE 重播、9-variants fan-out、樂觀鎖這些都不需要。

**Clark 與 Anri 的程式碼一律「搬進來、去耦合」，不當外部依賴。** 兩邊都寫死 cwd-relative 路徑（Clark 的 `Path("dcut/fx_catalog.json")`、Anri 的 `StaticFiles(directory="assets")`），當依賴用會持續出問題。搬進來時統一改成可注入的 base path。

## 4. Domain：canonical model

**前端的 `Clip` 直接就是後端的 canonical model。** 舊 PRISM 的 `EditableHighlightProject`、Clark 的 EDL、Anri 的 `ClipPlan` 三者一併收斂到它。

```
Clip = segments: VideoSegment[]   影片軌（srcStart/srcEnd = 來源時間）
     + tracks:   Track[]          text / sticker / vfx / filter 四種軌
                                  每個 item 的 start/end = 成品時間軸秒數
```

Clark 的 EDL（一段配一個 `effect_id` + 一個 `filter_id`）與 Anri 的模型（clip 層級一個 style + overlay cues）都是這個多軌模型的特例。

### 兩個時間座標系

- `VideoSegment.srcStart/srcEnd` → **來源時間**（原片秒數）。ASR 逐字稿、聊天 log、AI 選段證據都活在這裡。
- 所有 `TrackItem.start/end` → **成品時間軸秒數**。字幕、花字、貼圖、濾鏡都活在這裡。

換算是純函式（累加前面 segments 的長度），放在 `domain/`，**後端是唯一真相來源**，前端送什麼都以後端重算為準。

好處：前端刪掉一個 segment 時，所有 overlay 的 `start/end` 不需要改動 —— 它們本來就掛在成品時間軸上，後端只要重算一次對應表。

### 硬不變量

**`program_duration = Σ(srcEnd - srcStart)`，永遠成立。**

任何會改變成品總長的操作都不允許，否則所有 overlay 的座標會整體漂移。這條不變量直接排除了兩件事：xfade 型轉場（§5.1）與 retime 濾鏡（§5.3）。

## 5. Render compiler

這是整個後端唯一沒人做過的部分。Clark 和 Anri 的 render 都是**固定結構**（一段配一個特效），前端要的是**自由多軌 + 任意重疊**。

### 5.0 來源影片已是直式 —— 畫布步驟可以省掉

實測 `~/langlive-hackathon-data/` 的兩支來源：**1080×1920、h264、30fps、74–75 分鐘**。來源本身就是 9:16 直式。

因此**不需要** Anri 的「等比 fit 置中 + 模糊補邊」（他的來源是橫式），也**不需要** Clark 的「先 crop 直播面板再 scale 成直式」（他的來源是側錄橫式畫面）。直接 pass through，畫質更好、filter graph 更短。

但 compiler 仍應保留「非 1080×1920 來源 → fit + 模糊補邊」的分支（沿用 Anri 的實作），以免日後餵進橫式素材時直接壞掉。

### 5.1 Pass 1 — 切段拼接（建立成品時間軸）

逐段 `-ss srcStart -t dur` 切出，統一編碼（`libx264` / `yuv420p` / 30fps / `aac` 48k），再以 concat demuxer `-c copy` 無損拼接。規格統一是 `-c copy` 可用的前提。

**轉場不吃時間。** `transitionOut` 只在段落邊界內做（前段尾 fade out + 後段頭 fade in），不消耗時間。若用 `xfade` 實作「推移」「縮放」，會吃掉兩段的重疊時間，破壞 §4 的硬不變量。

- 可做：硬切、淡入淡出、白閃
- 做不到：推移、縮放 → **降級為淡入淡出並回 warning**（§8.2）

### 5.2 Pass 2 — 風格化（單一 filter_complex）

**疊加順序**：前端型別註解 `tracks: Track[] // every other track, top-to-bottom as they stack on screen` 定義了 `tracks[0]` 是螢幕**最上層**。因此 compiler 疊圖時必須**反向遍歷** `tracks`（由陣列尾端往前），最後疊上去的才會在最上面。

**濾鏡塊重疊**：濾鏡不是 overlay，是 in-place 變換。重疊時**採鏈式套用** —— 依 track 由下而上依序套 vf，兩個濾鏡都生效。這是 ffmpeg filter chain 的自然行為。

由下而上依序：

1. **畫布**：來源為 1080×1920 時直接 pass through；否則 fit + 模糊補邊（見 §5.0）
2. **filter 軌**：見 §5.3 可行性分類
3. **vfx 軌**：Clark 的 `rhythm` 家族 remap 而來；`intensity`(40–150) 映射進 vf 參數（Clark 原本是寫死的常數，需參數化成 template）
4. **sticker 軌**：PNG overlay，`x/y`(0–100%) → `overlay=x=W*x/100-w/2`，`scale` → `scale=iw*s/100`，配 `enable='between(t,s,e)'`
5. **text 軌**：二分
   - `templateId == null` → ASS 字幕（Anri 的 `subtitle_builder`）。`x/y` → `\pos()`；`spans` → inline `{\c&HBBGGRR&}`。前端的 `spans` 是 `{start, length}` 字元索引，比 Anri 原本的詞級比對更精確，實作上更單純。
   - `templateId != null` → Clark 的 HTML 模板 render 成 alpha MOV 後 overlay。**`spans` 在這條路上失效** → 忽略並回 warning（§8.2）
6. **音訊**：`loudnorm=I=-16:TP=-1.5:LRA=11`（原音正規化到短影音平台標準）。**本版不做 BGM 混音**（§13）
7. **失敗降級**：Pass 2 失敗即以 Pass 1 的 master 作為成品輸出，並記錄 warning。demo 永遠有片可播。

### 5.3 濾鏡可行性（實測 Clark 的 100 支）

濾鏡要成為「有起訖時間的塊」，取決於該 ffmpeg filter 是否支援 timeline `enable=`。已用 `ffmpeg -filters` 的 `T` flag 逐一實測。分類依據是 catalog 自帶的 `needs_face` / `retime` flag，加上 vf 字串中是否含不支援 timeline 或會改變時長的 filter：

| 類別 | 支數 | 家族 | 真正的 blocker | 處理方式 |
|---|---|---|---|---|
| **A：可直接當時間塊** | **48** | color 40 + rhythm 8 | 無 | `enable='between(t,s,e)'` 直接生效 |
| **B：需 split+overlay 繞道** | **10** | rhythm 10 | `crop`/`scale` 不支援 timeline | `split → 套 vf → overlay(enable=)`，技術上可解 |
| **C：retime，排除** | **12** | rhythm 12 | 會改變時長 | 違反 §4 硬不變量，不進 catalog |
| **D：缺人臉偵測，排除** | **30** | face 30 | **無人臉座標可填** | 不進 catalog |

**支援 timeline enable（實測）**：`eq`、`hue`、`curves`、`negate`、`colorbalance`、`colorchannelmixer`、`noise`、`gblur`、`vignette`、`lenscorrection`、`hflip`、`rotate`、`tblend`、`tmix`、`lagfun`、`pixelize`、`geq`。

**不支援**：`crop`、`scale`、`setpts`、`reverse`、`minterpolate`、`select`、`tpad`。

**只有真正改變時長的 filter 才屬 C 類**：`setpts` / `reverse` / `minterpolate` / `select` / `tpad`。`tblend` / `tmix` / `lagfun` 是 frame blending，**不改變時長且支援 timeline** —— 鬼影殘留、亮部殘影、拖影軌跡、時間回聲這四支屬於 A 類，可直接使用。

**D 類與 B 類的 blocker 不同，不可混為一談。** `face` 家族的 vf 形如 `crop={fw}:{fh}:{fx}:{fy},scale=1920:1080` —— `{fx}{fy}{fw}{fh}` 是**人臉座標的佔位符**。即使解決了 timeline enable 的技術問題，沒有人臉偵測就填不出這些值；它缺的是一整個能力，不是繞道就能用。Clark 自己也卡在這裡（`render_angle` 從未傳入 `face_box`）。前端的 filter family 也沒有 `face` 分類。

### 5.4 畫面特效（vfx）的來源

Clark 的 `rhythm` 家族本質上就是前端要的畫面特效：

| 前端 vfx | 來源 |
|---|---|
| 震屏、推鏡衝擊、閃光、故障雜訊 | Clark `rhythm-11/12`、`rhythm-26`、`rhythm-14`、`rhythm-19` |
| 光暈、馬賽克、掃描線 | 純 ffmpeg filter 自製（`gblur`+blend、`pixelize`、`geq`） |
| 速度線、漏光、粒子、彩帶、閃亮碎片 | **無素材，兩邊都沒有** → 不進 catalog |

前端 mock 的 12 支 vfx 中，**7 支可實作，5 支不進 catalog**。

## 6. 能力層：從哪裡搬什麼

**從 Clark 搬**：100 支特效字模板（`videos/fx/` + `fx_catalog.json`，最貴且最難重做的資產）、100 支濾鏡 catalog、`build_ffmpeg_cmd` 的直式合成層序、`snap_to_sentences` 句界不變量、EDL 純函式的設計思路。

**從 Anri 搬**：`ffmpeg_renderer.py`（兩段式渲染、loudnorm、失敗降級）、`subtitle_builder.py`（ASS 引擎 + 詞級花字換色）、`whisper_asr.py`（含標點優先中文斷句）、`clip_planning.py`（LLM 輸出的規則驗證層）、agent prompt、12 貼圖 + 中文字型。

**從舊 PRISM 保留**：`web/`、`CONTRIBUTING.md` 的 contract-first 紀律，以及 —— **`backend/adapters/chat_log.py`（353 行）**。

### 6.1 chat_log.py 必須保留

`~/langlive-hackathon-data/` 的 log 是 **Lang Live 的 Kibana 匯出 CSV**，不是乾淨的聊天記錄：欄位是 `@timestamp` / `message` / `msg`，`message` 是一坨 JSON 字串，裡面混雜大量系統事件（如 `relation_pfid_notmatch`）。

`chat_log.py` 是**三個專案裡唯一讀得懂這個格式的程式碼**：

- 只挑出 `payload["msg"] == "msg"` 的 display chat，忽略其餘系統 log（並記錄 ignored count）
- 抓 `owner_leave` 事件，以 **`owner_leave` − 影片 duration** 把絕對 UTC 時間推回影片的 0ms
- 解析禮物的 `gift_count` / `value` / `gift_name`
- 把對齊方式與 offset 寫進 provenance

Clark 吃的是自己的 `commentlog` JSONL，Anri 吃的是自訂 JSON —— **兩邊都讀不懂這個 CSV**。沒有這支 parser，那兩組真實 log 完全無法使用。

### 6.2 選段訊號：真實資料的實際狀況

Anri 的三路反應型訊號（chat velocity / gift burst / keyword density）在他的 repo 裡**從未在真實爆點資料上驗證過** —— 他手上只有均勻合成的假 log，過不了 `MIN_PEAK_EVENTS=5` 門檻。

本 repo 有真實素材，parser（§6.1）也確認可用。但實際跑過兩支真實 log 之後，發現**資料的限制比預期嚴重**：

| | `3654414` | `6910008` |
|---|---|---|
| CSV 總列數 | 7938 | 5334 |
| 解析出的 display chat | **530 則** | **577 則** |
| 影片長度 | 74.0 分 | 74.8 分 |
| 平均留言密度 | **7.2 則/分** | 7.7 則/分 |
| **gift 事件** | **0** | **0** |

log 裡的事件類型只有 `join`(2975)、`duration`(2974)、`msg_join`(1434)、`msg`(530)、`onRoomCreated`、`owner_leave`。**沒有任何禮物事件** —— 這份 Kibana log 只匯出了 chat worker 的 log，禮物服務的 log 不在其中。

### 6.2.1 實測 Anri 的峰值門檻（結論：門檻有效，不必改）

把 Anri 的 `signals.py` 門檻（10 秒 bucket、基線＝中位數、`PEAK_RATIO=3.0`、`MIN_PEAK_EVENTS=5`）直接套在真實 log 上：

| | `3654414` | `6910008` |
|---|---|---|
| bucket 中位數（＝基線） | 1.0 | 1.0 |
| **Anri 門檻抓到的峰值** | **20 個** | **18 個** |
| 只看 `ratio>=3`（拿掉絕對量門檻） | 69 個 | 78 個 |
| 笑聲關鍵字 bucket（>=2 則） | 5 個 | **0 個** |

**門檻是有效的，不需要重新校準。** 關鍵在於 bucket 中位數只有 1.0（一半的 bucket 是 0–1 則），所以 5 則留言就已經是基線的 5 倍。`MIN_PEAK_EVENTS=5` 精確地發揮了它設計時的作用 —— 把 69 個雜訊候選收斂成 20 個真候選。

（先前基於「平均密度 7.2 則/分」推論「門檻過不了」是錯的：平均值在這裡沒有意義，因為分佈極度不均。）

### 6.2.2 三路訊號的實際強度

| 訊號 | 狀態 |
|---|---|
| **chat_velocity** | ✅ 有效，18–20 個峰值 |
| **keyword_density** | ⚠️ 很弱。笑聲關鍵字（哈哈/笑死/666…）一支只有 5 個 bucket、一支掛零 —— 浪 Live 的觀眾不用這些詞 |
| **gift_burst** | ❌ 無資料來源 |

因此 Phase 2 的反應型訊號實質上只有 **chat_velocity** 一路可靠。內容型訊號（LLM Analyst 讀逐字稿）與唱歌偵測（SongScout）將是主力，反應型訊號作為輔助與交叉驗證。

前端 `Session` 型別的 `giftCount` 欄位無法從這份 log 填出來。

另外兩點待 Phase 2 驗證：

- 峰值集中在開場（`3654414` 的前 5 名有 4 個落在 4:00–5:00）—— 可能是「打招呼潮」而非真爆點，需人工核對。
- `join`（觀眾進場，2975 筆）是 log 裡量最大的有意義事件，可考慮作為一路新的熱度訊號。

### 6.3 Anri 的 Director agent 會輸出 BGM 欄位

Anri 的 Director prompt 會產出 `bgm` 欄位（從素材清單挑一首）。本版不做 BGM（§13），因此需要**從 prompt 與素材清單中移除 BGM**，而不是產出後忽略 —— 讓 LLM 為一個不會被使用的欄位做決策，只是浪費 token 並增加它出錯的機會。

## 7. API 契約

以 Anri 的前端型別為基礎正式化。不做 SSE，前端輪詢 job。

```
GET  /api/catalogs                   → {textTemplates, filters, stickers, vfx}  含 thumbnailUrl
GET  /api/streamers                  → Streamer[]
GET  /api/streamers/{id}/sessions    → Session[]
POST /api/sessions                   → {sessionId}          multipart: video, log?
POST /api/sessions/{id}/process      → {jobId}
GET  /api/sessions/{id}/source       → mp4 (Range)          前端剪輯台預覽原片
GET  /api/sessions/{id}/clips        → Clip[]               AI 產出的多軌 Clip
PUT  /api/clips/{id}                 → 存前端編輯後的 Clip
POST /api/clips/{id}/render          → {jobId}
GET  /api/clips/{id}/video           → mp4 成品
POST /api/clips/{id}/recut {prompt}  → {jobId}
GET  /api/jobs/{id}                  → {status, progress, detail}
```

## 8. 能力邊界：前端零改動

前端的資料模型是最泛化的超集，後端只實作它的子集。**本次後端重做不要求前端修改任何一行。**

### 8.1 目錄類：後端不提供做不到的項目

`FILTER_ASSETS`、`VFX_ASSETS`、`STICKER_ASSETS`、`TEXT_TEMPLATES` 目前都是前端 mock，將來一律由 `GET /api/catalogs` 提供。**後端不把做不到的項目放進 catalog，前端就看不到它們。**

| 目錄 | 前端 mock | 後端實際提供 | 說明 |
|---|---|---|---|
| 花字模板 | 18 支 | **100 支** | Clark 的完整 catalog；需補標 `colorTag`（Clark 沒有這個欄位）。**前端 mock 的 18 支 id 只有 7 支是真的**，其餘 11 支是切版時憑印象編的（mock 的 `jingxia-01-zoom` 實際叫 `jingxia-01-zoompunch`、mock 的 `retie-02-flame` 實際是 `retie-04-flame`），接 API 後一律作廢。縮圖需以 `npx hyperframes` 預先烤成動圖，這是 Phase 1 的一次性成本 |
| 濾鏡 | 10 支 | **58 支** | A 類 48 + B 類 10。C 類 12（retime）與 D 類 30（face）不提供。縮圖可用一張樣本幀套 `vf` 產生 |
| 畫面特效 | 12 支 | **7 支** | 5 支無素材（速度線／漏光／粒子／彩帶／閃亮碎片） |
| 貼圖 | 12 支 | **12 支** | 沿用 Anri 的 12 支 OpenMoji（PNG 本身即縮圖）。前端 mock 的 `st-heart` 等 id 作廢，改用實際 OpenMoji id。前端 mock 中 Anri 沒有的（禮物盒／金幣／皇冠／箭頭／鈴鐺）可用 Anri 的 `tools/fetch_assets.py` 補下載（OpenMoji，CC BY-SA 4.0） |

### 8.2 降級類：後端渲染不出來的組合，退回可行做法並回 warning

前端型別允許、但後端渲染不出來的組合，由後端降級處理，型別不動。

| 組合 | 降級行為 |
|---|---|
| `templateId != null` 且 `spans` 非空 | 忽略 `spans`（花字模板是整段文字塞進 HTML，做不到字元換色），回 warning |
| `transitionOut` = 推移／縮放 | 降級為淡入淡出（xfade 會吃時間，違反 §4），回 warning |
| 多個濾鏡塊時間重疊 | 鏈式套用，兩者皆生效 |

### 8.3 知會前端（不影響契約，前端自行決定）

以下兩點會造成「UI 上做得到、成品看不到」的落差。前端要不要在 UI 防呆是 Anri 自己的決定，與契約無關：

- 選了花字模板時，重點字不會出現在成品
- 選了推移／縮放轉場時，成品會是淡入淡出

## 9. 錯誤處理與降級原則

**demo 永遠有片可播** 是最高原則（沿用 Anri 的設計）：

- Pass 2（風格化）失敗 → 直接輸出 Pass 1 的 master，記錄 warning
- 未知的 catalog id → 回退安全預設（沿用 Clark 的 `render_safe_filter`），不讓 `next()` 拋 `StopIteration` 變成 500
- LLM gateway 斷線／回傳格式錯誤 → 單次重試（沿用 Anri 的 `Agent.ask`），仍失敗則 job 標記 error，可重跑
- ASR 快取（sidecar transcript）命中時跳過轉錄 —— 重跑 job 不必重付 30–60 分鐘的代價
- 所有降級都必須是 **machine-readable warning**，隨 Clip / job 回傳，不可靜默

## 10. 測試策略

Anri 的專案**完全沒有自動化測試**（他自己在 README 記載「以實跑方式驗證功能」）。Clark 有 61 個測試檔，但只測純函式。本次重做應該建立起碼的防線：

**單元測試（純函式，不碰 ffmpeg／LLM／DB）**
- `domain/`：source ↔ program 時間換算、`program_duration = Σ(srcEnd - srcStart)` 不變量
- `render/`：filter graph 組字串（`build_ffmpeg_cmd` 是純函式，這是 Clark 最好的設計決定，必須沿用）
- `catalog/`：catalog 載入與過濾（C/D 類濾鏡確實不出現在輸出中）
- `ingest/`：Kibana CSV parser（用真實 log 的片段當 fixture）
- `clip_planning`：LLM 輸出的規則驗證與 clamp

**整合測試**
- 端到端：短片段影片 + log → Clip → render → 產出可播的 mp4

**開發測試素材**：來源影片是 74–75 分鐘、4GB。**開發時務必先用 ffmpeg 切出 5–15 分鐘的片段**，否則每次 ASR 都要等 30–60 分鐘，迭代速度會崩潰。完整長度只在最終驗證時跑。

## 11. 環境前置

- **ffmpeg 必須含 libass 與 libfreetype**。目前 Homebrew core 的 ffmpeg 8.1.2 **兩者皆無**（實測 `drawtext` filter 根本不存在），ASS 字幕與 drawtext 字幕路徑都會失效。需 `brew install homebrew-ffmpeg/ffmpeg/ffmpeg`。
- **LLM 走公司 LiteLLM gateway**，**不需要 kubectl port-forward**（Anri 的 README 用 port-forward + IPv6 是因為未發現有對外 URL）：
  ```
  OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
  OPENAI_API_KEY=<virtual key>
  OPENAI_MODEL=gpt-5.4
  ```
  這是 **development** 環境（`gke_xlab-435802_asia-east1_gke-development`）。production cluster 另有一個 `litellm-proxy`，上線時切 base_url 即可。Key 可用 cmoney.com.tw 帳號在 `https://xlab-test.cmoney.tw/litellm/` SSO 登入後自行產生。實測 16 個模型可用（GPT-5 系列、GPT-4 系列、Gemini 系列；**無 Claude**）。
- **Python 釘 3.12**（`faster-whisper` / `ctranslate2` 對本機的 3.14 支援未驗證）。
- Node + npx 可用（Clark 的 HyperFrames 花字模板 render 需要）。

## 12. 實作順序

每個 Phase 結束時，前端都能真的接上一塊。

1. **契約 + 目錄**：以前端型別正式化 OpenAPI；vendor Clark/Anri 素材；產縮圖；`GET /api/catalogs` 上線。前端可把四個灰方塊目錄換成真圖。
2. **分析管線**：上傳 → Kibana CSV 解析 → ASR → 訊號 → LLM 選段 → 產出多軌 `Clip`。前端可載入真的 AI 剪輯結果。三路反應型訊號以真實 log 驗證（§6.2）。
3. **Render compiler**：收前端整份 `Clip` → 輸出 9:16 mp4。最重、風險最高。
4. **AI 重新剪輯**：`POST /api/clips/{id}/recut`。

## 13. 本次不做

- **BGM**。Anri 有 4 首，但 `Clip` 型別沒有欄位承接，且那些曲目是 Kevin MacLeod 的 **CC BY 4.0（非 CC0）**，對外發布需標示作者。本版不做，連帶 Director 的 prompt 也要移除 BGM 決策（§6.3）。
- 9 variants fan-out（3 切角 × 3 平台）、品質閘門、對外發布。
- SSE（前端輪詢 job 即可）。
- 登入、RBAC、多租戶。
- AWS 部署。
- 人臉偵測（連帶 face 家族 30 支濾鏡不提供）。
- 前端 `web/` 的任何改動。
