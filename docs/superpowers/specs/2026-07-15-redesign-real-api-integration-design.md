# 整合基座：redesign 編輯器接上真 API + durable-storage 後端 — 設計

**目標：** 把 `feat/web-redesign-01`（編輯器 v3/v4 大改版，純 mock）與 `main`（真 API 資料層 + durable-storage 後端）合併，並把重寫過的編輯器/瀏覽頁**從 mock 改吃真 API**。做完後 redesign 的新 UI 能在真後端上跑通「瀏覽 → 編輯 → 輸出」。

**這是四塊拆解裡的子專案 1（基座）**，其餘三塊靠它：
- 子專案 2：影片預覽（已設計，`feat/editor-source-video-preview`，之後套上來）
- 子專案 3：AI 範本（依風格重新生成候選剪輯 ≈ recut）— 另開 spec
- 子專案 4：Export AI 文案 — 另開 spec

本子專案**只做整合**；兩個 AI 面（LeftPanel 的 `AI_TEMPLATES`／generate-more、ExportPage 的 `MOCK_COPY`）**維持 placeholder**（像 recut 那樣顯示但不接），留給子專案 3／4。

---

## 1. 現況（Explore 已測繪）

- **redesign 落後 main 71 commits**（25 ahead / 71 behind），merge-base `edb667f`。它**沒有** main 的：
  - 資料層檔：`web/src/lib/api.ts`、`web/src/data/{useBrowse,catalogs,useRenderExport,uiConstants}.*` —— **redesign 完全缺**（merge 進來是乾淨新增、不衝突）。
  - durable-storage 後端（Postgres + S3/presigned）—— 後端檔 redesign 沒動，merge 乾淨帶入。
- **乾跑合併（`git merge-tree`）：只有 5 個檔衝突**，全在編輯器：
  `EditorPage.tsx`、`PreviewStage.tsx`、`TopBar.tsx`、`inspector/StickerTab.tsx`、`inspector/VfxTab.tsx`。
  另外**自動合併但混了 mock/API 語意、須人工驗證**：`Browse/BrowsePage.tsx`、`Editor/state/useEditorState.ts`、`types/index.ts`。
- **redesign 用 mock 的所有點**（下節逐一改真 API）。

---

## 2. 整合策略（使用者拍板：merge main 進 redesign）

在本 worktree（branch 從 redesign 開）執行 `git merge origin/main`：
- **後端 + 資料層**（`backend/*`、`web/src/lib/api.ts`、`web/src/data/*`）：redesign 沒有 → 乾淨帶入，不動。
- **5 個衝突檔 + 3 個可疑自動合併檔**：一律**以 redesign 的 UI 版本為準**（`checkout --theirs`／保留 redesign 段），因為我們要新編輯器；main 當初「在舊編輯器上接 API」的那些行會被丟掉 —— 沒關係，下一步在新編輯器上重接。
- merge 後先讓專案**能 build**（型別過），再逐一重接資料。

> 原則：merge 只負責「把後端＋資料層搬進來、保住 redesign UI」；**真正的活是重接資料**（下節），與 git 行級合併無關。

---

## 3. 重接資料：mock → 真 API（本子專案核心）

主要複製 main 那 6 個整合 commit 的模式，套到 redesign 的檔上。main 提供的資料層：
- `useStreamers()` / `useSessions(streamerId)` / `useClips(sessionId)`（`data/useBrowse.ts`）
- `CatalogsProvider` + `useCatalogs()` → `{ textTemplates, filters, stickers, vfx }` + `findTemplate/findFilter/findSticker/findVfx`（`data/catalogs.tsx`）
- `exportClip(clip)`：`PUT /clips/{id}` → `POST /clips/{id}/render` → 輪詢 `/jobs/{id}` → 下載（`data/useRenderExport.ts`）
- 靜態 UI 常數 `TEMPLATE_COLOR_TAGS`、`FILTER_FAMILY_LABEL`、`TRANSITIONS`（`data/uiConstants.ts`）

| # | redesign 檔 | 現在（mock） | 改成 |
|---|---|---|---|
| 1 | `Browse/StreamerList.tsx` | `MOCK_STREAMERS` | `useStreamers()`（載入中沿用空狀態）|
| 2 | `Browse/BrowsePage.tsx` | `sessionsOf`/`clipsOf` | `useSessions`/`useClips` |
| 3 | `Editor/state/useEditorState.ts` | `clipsOf`/`findSession`（同步 seed） | 先 `GET /sessions/{id}/clips` + `GET /sessions/{id}`，載入後 seed history；回 `loading` 旗標 |
| 4 | `Editor/EditorPage.tsx` | 直接 render | 掛 `CatalogsProvider`、處理 clip `loading`/`not-found`（沿用 redesign 既有容器）|
| 5 | `Editor/PreviewStage.tsx` | `findFilter/Sticker/Template/Vfx` from mock | `useCatalogs()` |
| 6 | `Editor/timeline/TrackLane.tsx` | mock finders | `useCatalogs()` |
| 7 | `inspector/FilterTab.tsx` | `FILTER_ASSETS`,`FILTER_FAMILY_LABEL`,`TRANSITIONS` | `useCatalogs().filters` + `uiConstants` |
| 8 | `inspector/StickerTab.tsx` | `STICKER_ASSETS` | `useCatalogs().stickers` |
| 9 | `inspector/VfxTab.tsx` | `VFX_ASSETS` | `useCatalogs().vfx` |
| 10 | `inspector/TemplatePicker.tsx` | `TEXT_TEMPLATES`,`TEMPLATE_COLOR_TAGS` | `useCatalogs().textTemplates` + `uiConstants` |
| 11 | `Export/ExportPage.tsx` | `findClip`/`findSession` | 真 clip/session（由路由參數載入）+ `exportClip`（真 render+下載）|

> 重接時**只改資料存取**，不動 redesign 的 UI/互動/reducer（track 重排、磁吸拖曳、樣式分頁那些是 redesign 的價值，保留）。`finder` 在 catalog 載入前回 `undefined`，redesign 既有 `?.` 應已容忍（實作時逐一確認）。

---

## 4. 兩個 AI 面：本子專案維持 placeholder

- **`Editor/left/LeftPanel.tsx` 的 `AI_TEMPLATES`（6 種風格）+ generate-more**：UI 照顯示,按鈕點下去顯示「後端尚未提供」（比照 recut）。真正的「依風格生成候選剪輯」= **子專案 3**。
- **`Export/ExportPage.tsx` 的 `MOCK_COPY`（AI 平台文案）**：文案區維持假資料/placeholder。真正的 AI 生成 = **子專案 4**。

這兩者**不在本子專案範圍**，只要不擋 build、不誤導（標示為未接）。

---

## 5. 資料流（整合後）

```
Browse:  useStreamers → useSessions(streamerId) → useClips(sessionId)   （真 API）
Editor:  GET /sessions/{id} + GET /sessions/{id}/clips + CatalogsProvider(GET /catalogs)
輸出:    ExportPage → exportClip(clip)：PUT /clips/{id} → POST render → 輪詢 jobs → 下載
AI 範本/文案: placeholder（SP3/SP4）
```

---

## 6. 測試策略
- 前端**無測試框架**，不加（同前批範圍）。
- **build 閘**：`cd web && npm run build`（tsc + vite build）必須綠 —— 這是整合正確性的第一道守門（型別會抓出沒接好的 mock 殘留）。
- **整合驗收**（起前端指向跑中的後端 `:8010`，走 vite proxy `PRISM_API_TARGET`）：
  1. Browse 顯示真主播 → 直播 → 真 clip（不再是 mock）。
  2. 進編輯台：clip、session、目錄都來自 API；四個 inspector 分頁顯示真素材(縮圖)。
  3. 各種編輯操作（redesign 的拖曳/樣式/軌道重排）正常。
  4. ExportPage：按輸出 → 真 render → 下載到反映編輯的 mp4。
  5. AI 範本 / export 文案：顯示為 placeholder，不誤導、不壞頁。

---

## 7. 範圍與非目標
**做：** merge、把既有資料（主播/直播/clip/目錄/render/session）在 redesign 新 UI 上接真 API、兩個 AI 面 placeholder、build 綠 + 實跑驗收。

**非目標（各自子專案）：**
- 影片預覽（SP2）、AI 範本後端（SP3）、Export AI 文案後端（SP4）。
- 不動後端實作（durable storage 由 merge 帶入，維持）。
- 不改 redesign 的 UI/互動/reducer（只換資料來源）。
- 不加前端測試框架。

---

## 8. 風險與限制
- **自動合併的假陽性**：`BrowsePage`/`useEditorState`/`types` git 說自動合併成功,但可能把「main 移除 mock」與「redesign 使用 mock」混成壞組合 → **每個 mock-using 檔都要人工過一遍**（反正都要重接),不信任行級合併。
- **redesign 編輯器結構與 main 不同**：async 載入要嵌進 redesign 版的 `useEditorState`/`EditorPage`,不能照抄 main 版 —— 只改「載入 clip 的來源」,保留 redesign 的 reducer/互動。
- **mock 檔去留**：重接後 `web/src/mock/*` 不再被 import 即可（留著當型別/種子參考,實刪與否本階段不強求）；但 `AI_TEMPLATES`、`MOCK_COPY` 仍被 placeholder 用,保留。
- **載入空窗**：async 取代 sync 會有短暫無資料期,用 redesign 既有空狀態呈現,不做骨架屏。
- **durable-storage 後端要跑**：本地驗收用相容的 `:8010`（SQLite）後端即可,不需在本機起 Postgres/S3。
