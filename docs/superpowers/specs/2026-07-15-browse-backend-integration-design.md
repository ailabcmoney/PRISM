# 串接 Browse／後台管理頁 — 後端需求設計

**目標：** 讓「瀏覽／後台管理」頁（`web/src/pages/Browse/*`）的每一塊都吃到真後端資料，補齊目前仍是 mock 或後端未產出的缺口。做完後 Browse 頁的「主播 → 直播場次 → 備選影片 → 查看來源 → 候選片預覽」整條動線都是真資料。

**範圍界定：** 本 spec 只處理 Browse 頁的後端缺口。編輯台、輸出頁、AI 生成（LeftPanel 生成片段／AI 模版、Export AI 文案）不在範圍內。

---

## 1. 現況測繪

Browse 頁的資料存取（前端已寫好）：

| Browse 元件 | 呼叫 | 後端現況 |
|---|---|---|
| `StreamerList` | `GET /api/streamers` | ✅ 有，真 DB。但 `contract`/`rookie`/`skills` 永遠是預設值——無任何路徑寫入 |
| `SessionList` | `GET /api/streamers/{id}/sessions` | ✅ 有，真 DB。`giftCount` 恆 0（無禮物資料），`highlightCount` 跑完 process 才有 |
| `ClipList` | `GET /api/sessions/{id}/clips` | ✅ 有。但 `tags`／`reason` 未產出，卡片標籤與「選擇原因」是空的 |
| `ClipActionModal` 預覽 | `GET /api/clips/{id}/video` | ⚠️ 只在 render 後存在；候選片未 render → 404 |
| `SourceDrawer`（逐字稿） | `GET /api/sessions/{id}/transcript` | ❌ 端點不存在，前端 `useSourceViews.ts` 仍是 mock |
| `SourceDrawer`（留言） | `GET /api/sessions/{id}/comments` | ❌ 端點不存在，前端仍是 mock |
| `FullStreamModal` | `GET /api/sessions/{id}/source` | ✅ 有，真的（presigned／Range 支援） |

**資料落地位置（已確認）：**

- 逐字稿：ASR 產 `AnnotatedTranscript`（`segments=[{start,end,speaker,text}]`，秒），process 時存 content-hash 快取 blob `transcripts/{sha256(影片)}.json`。
- 留言：chat log 存 blob `sessions/{id}/log.csv`，`AutoDetectChatLogReader` 已能解析成 `AudienceEvent[]`。
- Clip 理由／標籤：`ClipPlan` **已含** `reason`（導演剪輯理由）與 `hashtags`（3–5 個），但 `plan_to_clip` 丟棄了它們。
- 候選片預覽：只有 `renders/{id}.mp4`（render job 產物），候選片預設沒有。

---

## 2. 決策（使用者已拍板）

| 項目 | 決策 |
|---|---|
| 候選片預覽 | **process 時預先 render 每支候選**（`inline`，見 §6.D1） |
| 主播 metadata 來源 | **內部手動維護／種子資料**（新增 upsert 端點 + 種子腳本） |
| 逐字稿定位 | **session-scoped blob**（零 schema 變更） |

---

## 3. 契約與型別（contract-first）

依 CONTRIBUTING：先改契約再實作，契約基準是前端型別，JSON 一律 camelCase。

**新增 response 型別**（對齊 `web/src/data/useSourceViews.ts` 現有 TS 型別，欄位已是 camel/lower）：

```
Sentence      = { start: float, end: float, text: str }
CommentEvent  = { t: float, type: "chat" | "gift", user: str, text: str, value?: float }
```

**Clip 型別擴充**（`web/src/types/index.ts` 已宣告 `tags?`/`reason?`，後端補齊即可）：
- domain `Clip` 加 `tags: list[str] = []`、`reason: str = ""`。

**契約流程**（每次改完 route/schema）：

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
uv run pytest tests/test_contract_export.py -v
```

---

## 4. A. 逐字稿端點

- **持久化**：process job 產出／載入 transcript 後，**額外**寫 session-scoped 副本
  `sessions/{id}/transcript.json`（在 `backend/jobs/process.py` 現有 `save_transcript` 旁多一個 `storage.put`）。content-hash 快取照舊保留。
- **端點**：`GET /api/sessions/{session_id}/transcript` → `list[Sentence]`
  - session 不存在 → 404。
  - session-scoped blob 不存在（未跑過 process）→ 回空陣列 `[]`。
  - 讀 blob → `AnnotatedTranscript` → 映射 `{start, end, text}`（丟棄 speaker）。
- **前端**：`useSourceViews.ts` 的 `useTranscript` 由 mock 改為 `getJSON`。

## 5. B. 留言端點

- **做法**：parse-on-read，不加表、不快取（log 小）。
- **端點**：`GET /api/sessions/{session_id}/comments` → `list[CommentEvent]`
  - session 不存在 → 404；`log_path` 為 null → 回 `[]`。
  - materialize `log.csv` → `AutoDetectChatLogReader().read(path, video_duration_ms=int(duration_sec*1000))`。
  - 映射 `AudienceEvent` → `CommentEvent`：
    - `kind=CHAT` → `{t: at_ms/1000, type: "chat", user: author or "", text: text or ""}`
    - `kind=GIFT` → `{..., type: "gift", text: "{gift_name} ×{gift_units}", value: gift_value}`
    - 其他 kind（viewers／sticker／system）濾掉。
  - log 解析失敗（`ChatLogFormatError`）→ 回 `[]`（比照上片時 log 壞掉不擋的降級原則）。
- **注意**：真實浪Live CSV 只產 CHAT 事件（故 `giftCount` 恆 0），留言串會全是聊天、無禮物；JSON/JSONL 格式才有 gift。前端兩種都能顯示。
- **前端**：`useComments` 改真 fetch。

## 6. C. Clip tags + reason（純接線）

- domain `Clip`（`backend/domain/clip.py`）加 `tags: list[str] = []`、`reason: str = ""`。
- `backend/planning/to_clip.py` 的 `plan_to_clip` 回傳 `Clip` 時帶入
  `tags=plan.hashtags`、`reason=plan.reason`。
- 標籤保留原樣（含 `#`），前端 chip 直接顯示。
- **附帶修正**：`Clip` 是 `extra="forbid"`。GET 回 tags/reason 後，前端編輯 → PUT 會送回這兩欄；
  沒有欄位會被 forbid 擋掉。加欄同時解掉這個 round-trip 問題（render job 的
  `Clip.model_validate` 也一併受惠）。
- **不動 LLM**。

## 7. D. 候選片預先 render（決策 D1：inline）

在 `backend/jobs/process.py` 的 process handler：影片仍 materialize 著時，對每支 clip 直接 `compile_clip`。

- **位置**：現有 `with storage.materialize(session.video_path) as video:` 區塊內、貼圖／花字版位之後，對每支 clip：
  - `compile_clip(clip, Path(video), out, work_dir)` → `storage.put(f"renders/{clip.id}.mp4", out)`。
  - 複用 `backend/render/compiler.py` 的 `compile_clip`（與 `backend/jobs/render.py` 相同呼叫），source 用**已 materialize 的本機影片**（只下載一次）。
- **失敗降級**：每支 render 包 try/except；單支失敗 → 收集 warning（`clipXX 預覽 render 失敗：...`）、繼續下一支。該支 browse 預覽維持 404（可日後重 render），不影響其餘與整個 process job。
- **進度**：render 階段落在 process 進度 0.9→1.0 之間逐支回報。
- **理由**：影片只下載一次（S3 省流量）；process「done」時所有候選預覽就緒。
- **不改**：`ClipActionModal` 維持打 `videoUrl(clip.id)`；`GET /api/clips/{id}/video` 不改。

## 8. E. 主播 metadata（決策：內部維護／種子）

- **保留** `repo.upsert_streamer(id, name)`（上片路徑呼叫）的 `ON CONFLICT DO UPDATE SET name`——
  這是對的，上片不該把 metadata 洗回預設。
- **新增** `repo.upsert_streamer_meta(id, name?, contract, rookie, skills)`：`ON CONFLICT` 更新 metadata 欄位（可在 streamer 尚未因上片存在時就先建列）。
- **端點** `PUT /api/streamers/{streamer_id}`，body `{name?, contract, rookie, skills}` → upsert（完整覆寫 metadata，非部分 patch）→ 回該 streamer。
- **種子**：`scripts/seed_streamers.py`，帶手寫清單打上述端點（或直接進 repo）。
- **認證**：後端目前無認證（假登入僅前端），此端點比照其餘端點暫不 gate，標注 internal。

---

## 9. 測試

- `transcript`：process 後有 session-scoped blob；端點映射正確；未 process → `[]`；session 不存在 → 404。
- `comments`：CSV（純 chat）與 JSON（含 gift）兩路映射；無 log → `[]`；壞 log → `[]`。
- `plan_to_clip`：產出的 `Clip` 帶 `tags`/`reason`（來自 plan.hashtags/reason）。
- `Clip` round-trip：帶 tags/reason 的 clip 能通過 PUT（`extra="forbid"` 不擋）。
- `process`：跑完後每支 clip 有 `renders/{id}.mp4`；單支 render 失敗 → warning + 其餘照常。
- `streamer meta`：`PUT` upsert；之後上片（`upsert_streamer`）不洗掉 metadata。
- 契約：`tests/test_contract_export.py` 通過（重新匯出後無 diff）。

## 10. 前端收尾（本 PR 一併）

- **唯一必改**：`web/src/data/useSourceViews.ts` —— `useTranscript(sessionId)`/`useComments(sessionId)` 由 mock 改真 fetch。**維持現有簽章**：仍直接回陣列（`Sentence[]`／`CommentEvent[]`），內部管理 loading、未載入時預設 `[]`。如此 `SourceDrawer` 的 `transcript.map(...)`／`comments.map(...)` 呼叫端**完全不用改**。
- **自動亮**：ClipList 的 tags/reason、ClipActionModal 的候選片預覽——資料一到即顯示，元件不用改。

## 11. 不做（YAGNI／out of scope）

- 留言事件持久化成表（parse-on-read 已足夠）。
- 逐字稿 `transcript_path` schema 欄（改用 session-scoped blob）。
- 候選片 lazy／proxy render（採 process 時 inline render）。
- 主播 metadata 自動同步浪Live（改內部維護）。
- 端點認證／權限（全站尚無）。
- 已 process 過的舊 session 之逐字稿 blob 回填——如需 demo，重跑 process 即可。

## 12. 風險與開放問題

- **process job 變長**：inline render 讓 process 佔用 worker（一次一支）更久；hackathon 併發低可接受。若日後需並行，再評估改 enqueue 模式。
- **舊 session 無 transcript blob**：本次改動前處理過的 session，逐字稿端點回 `[]`，需重跑 process 才有。
- **gift 資料**：真實浪Live CSV 無 gift，留言 gift 分支僅對 JSON/JSONL 生效——符合現況，非缺陷。
