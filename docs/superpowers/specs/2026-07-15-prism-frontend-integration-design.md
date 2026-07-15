# PRISM 前端整合：資料層接上後端 — 設計

**目標：** 把 web 剪輯台從純 mock 改成吃真後端資料，跑通 **編輯 → render → 下載** 的 demo 流程。**只動前端資料層，不動版面**（版面／樣式／元件外觀全部不變，只改「抓資料」的邏輯與接上那顆既有的輸出按鈕）。「分析」這一段由後端 seed（不加前端按鈕）。

**範圍界線（使用者拍板）：**
- 改前端資料層，**不動版面**。
- 「分析」後端 seed，不做前端觸發按鈕。
- **存檔時機**：按輸出時才 `PUT`，不做逐次編輯自動存。

**前置：** 後端 Phase 2b/3a 端點都在（streamers / sessions / process / clips PUT / render / video / catalogs）。前端 `web/src/types/index.ts` 已是 camelCase，與後端契約對齊。

---

## 1. 現況（Explore 已測繪）

- 兩條路由：`/`（BrowsePage：主播→直播→備選影片）、`/editor/:sessionId/:clipId`（EditorPage）。
- **全 mock、零 fetch、無狀態庫、無 vite proxy**。mock barrel 是 `web/src/mock/index.ts`。
- 編輯狀態在 `useEditorState.ts`（in-memory history，seed 自 `clipsOf(sessionId)`），**目前沒有存檔**。
- 兩個接點：`TopBar.tsx` 那顆 inert 的「完成 · 輸出 9:16」（render+下載的家）、`LeftPanel.tsx` 的 recut placeholder（Phase 4，不碰）。
- 素材目錄由各 inspector 分頁**直接 import** mock 陣列；縮圖是佔位（無圖）。

**重要對齊事實：** mock 的素材 id（`st-heart`、`color-01-cyber`…）是切版時憑印象編的、**與後端真 id 不同**。真 clip（`GET /api/sessions/{id}/clips`）與真目錄（`GET /api/catalogs`）用的都是**後端真 id**（`laugh_tears`、`color-01-vivid`、`biaoti-01-namecard`…），兩邊一致 —— 換成真資料後 mock id 整組作廢，不會有對不到的問題。

---

## 2. 需要的後端小補（唯一後端改動）

編輯台需要單支 session 的中繼資料（title / durationSec），但目前**沒有** `GET /api/sessions/{id}`。補一個：

- **`GET /api/sessions/{session_id}` → `Session`**（公開欄位，不含 video_path/log_path），不存在回 404。
- `repo` 已有 `get_session`（回 `SessionRow`）；路由把它映射成公開的 `Session` model（同 `list_sessions` 的每筆映射）。
- 契約（OpenAPI）同步重匯出、加契約測試。

其餘端點皆已存在，前端直接用。

---

## 3. 前端資料層設計

### 3.1 fetch client — `web/src/lib/api.ts`（新）
極小的 JSON fetch 包裝，走**相對路徑**（由 vite proxy 轉發）：
- `getJSON<T>(path): Promise<T>`
- `putJSON<T>(path, body): Promise<T>`
- `postJSON<T>(path, body?): Promise<T>`
- `videoUrl(clipId): string` → `/api/clips/${clipId}/video`（給 `<a download>` / 下載用）
- 非 2xx 丟 `Error`（含 status + detail）。

### 3.2 vite dev proxy — `web/vite.config.ts`（改）
`server.proxy`：`/api` 與 `/assets` → `http://localhost:8000`。後端本來就開放 :5173 CORS，proxy 讓前端一律用相對路徑、與正式同源部署一致。

### 3.3 Browse 資料 hooks — `web/src/data/useBrowse.ts`（新）
非同步 hooks，取代 mock 的同步陣列/helper；**JSX 不動**，只是改吃 state（載入中顯示現有空狀態）：
- `useStreamers(): { data: Streamer[]; loading; error }` → `GET /api/streamers`
- `useSessions(streamerId): {...}` → `GET /api/streamers/{id}/sessions`
- `useClips(sessionId): {...}` → `GET /api/sessions/{id}/clips`

`BrowsePage.tsx` / `StreamerList.tsx` 改用這些 hooks（移除 `MOCK_STREAMERS` / `sessionsOf` / `clipsOf` import），其餘 props 傳遞不變。

### 3.4 Editor 資料
- **clip 來源**：`useEditorState(sessionId, clipId)` 改成先 `GET /api/sessions/{id}/clips` + `GET /api/sessions/{id}`，載入後再 seed history（`clips.map(structuredClone)`）。載入中回一個 `loading` 旗標，`EditorView` 沿用既有「找不到」的容器顯示 loading/empty（不新增版面）。
- **素材目錄**：`web/src/data/catalogs.tsx`（新）提供 `CatalogsProvider` + `useCatalogs()`，在 EditorPage 掛載時 `GET /api/catalogs` 抓一次，提供 `{ textTemplates, filters, stickers, vfx }` 與 `findTemplate/findFilter/findSticker/findVfx`（載入前 finder 回 `undefined`，現有 `?.` optional chaining 已容忍）。各 inspector 分頁與 `PreviewStage`/`TrackLane` 改用 `useCatalogs()` 取代直接 import mock 陣列。
- **靜態 UI 常數保留**：`TEMPLATE_COLOR_TAGS`、`FILTER_FAMILY_LABEL`、`TRANSITIONS` 不是後端資料（是 UI 分組標籤／轉場選項），搬到 `web/src/data/uiConstants.ts`（新）維持原值，import 路徑改指這裡。

### 3.5 存檔 + 輸出（render → 下載）
接上 `TopBar` 既有的「完成 · 輸出 9:16」按鈕（加 `onExport` prop，由 `EditorView` 傳入 `e.clip`）：
1. `PUT /api/clips/{clip.id}`（存目前編輯後的 clip）。
2. `POST /api/clips/{clip.id}/render` → `{ jobId }`。
3. 輪詢 `GET /api/jobs/{jobId}` 每 ~1.5s，直到 `status === "done"`（或 `"error"`）。
4. 觸發瀏覽器下載：建一個 `<a href={videoUrl(clipId)} download>` 並 click。
5. **只改按鈕自己的文字/disabled** 反映進度（「輸出中…」→「下載完成」或錯誤），沿用 recut 按鈕同款樣式，**不加新 UI**。

輪詢邏輯抽成 `web/src/data/useRenderExport.ts`（新）：`exportClip(clip) → 走完 1–4，回進度/狀態`，供 `TopBar`/`EditorView` 呼叫。

---

## 4. 資料流

```
Browse:  GET /streamers → GET /streamers/{id}/sessions → GET /sessions/{id}/clips
Editor:  GET /sessions/{id} + GET /sessions/{id}/clips + GET /catalogs → 編輯(in-memory)
輸出:    PUT /clips/{id} → POST /clips/{id}/render → 輪詢 /jobs/{jobId} → 下載 /clips/{id}/video
分析:    後端 seed（不在前端）
```

## 5. 錯誤處理（不加版面）
- fetch 失敗 → 沿用現有空狀態／既有 hint 文案；不新增錯誤元件。
- render job `error` → 輸出按鈕顯示錯誤 label（如「輸出失敗，請重試」），與 recut 的「後端尚未提供…」同模式。
- 目錄載入前 → finder 回 undefined，`?.` 已容忍，畫面照常（素材名暫空）。

## 6. Demo 準備（後端 seed，非前端）
`scripts/seed_demo.py`（新，後端側）：建一支 streamer + session（指向 `.local/testdata/clip8min.mp4` + 既有快取逐字稿），排 process job、`run_next()` 跑完，讓 DB 有真主播/直播/精華片段可瀏覽。有快取逐字稿時約幾秒完成。demo 前跑一次即可。

## 7. 測試策略
- 前端**目前無測試框架**，加一套算動到工具鏈、不在範圍 —— 不加。
- 後端新端點 `GET /api/sessions/{id}` 走既有 pytest（單元 + 契約測試）。
- 整合驗收：起 `uvicorn`（:8000）+ `vite`（:5173），用 **Claude-in-Chrome** 實走一遍 瀏覽→開編輯→改一個東西→輸出→下載，確認下載的 mp4 反映編輯。

## 8. 範圍與非目標
**做：**
- 前端資料層換成真 fetch（Browse + Editor + 目錄），存檔 on 輸出，輸出按鈕 render+下載。
- 後端補 `GET /api/sessions/{id}` + seed 腳本。

**不做（YAGNI / 明確排除）：**
- **不動版面／樣式／元件外觀**；不加新 UI 元件（含分析按鈕、進度條、真縮圖、內嵌 `<video>` 預覽）。
- **不做前端「分析」觸發**（後端 seed）。
- **不做逐次編輯自動存**（只在輸出時存）。
- **不碰 recut**（Phase 4）。
- 不加前端測試框架。

## 9. 風險與限制
- **demo 需先起後端 + seed**：忘了 seed，Browse 會是空的（現有空狀態，不會壞）。
- **render 耗時（~1–2 分，含花字約再 +15s/標題）**：輸出按鈕會卡在「輸出中…」較久 —— 這是預期，靠既有 job 持久化與花字快取縮短重跑。
- **載入中的空窗**：async 取代 sync 會有短暫無資料期，用現有空狀態呈現；不做骨架屏（避免動版面）。
- **mock 檔的去留**：`web/src/mock/*` 換掉後可留可刪；本階段改成不再被 import 即可（實際刪除與否留給前端團隊）。
- **素材 family 標籤**：`FILTER_FAMILY_LABEL` 的 key 若對不到後端 family，該濾鏡分組標籤會落空（顯示原始 family），非阻斷。
