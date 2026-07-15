# Export 頁 AI 文案生成（Copywriter）設計

日期：2026-07-16
狀態：已與使用者確認設計方向

## 背景

Export 頁（`web/src/pages/Export/ExportPage.tsx`）的「AI 文案」目前是寫死的
`MOCK_COPY` 示意字串，「重新生成」按鈕 disabled，`TODO(SP4)` 註記後端未接。
本輪把文案生成一條龍接起來：進頁自動生成真文案、可重新生成、可手改、皆持久化。

「發布」按鈕**不在本輪範圍**（社群平台 OAuth 整合是另一個量級），維持 disabled。

## 產品決策（已確認）

1. **通用一份文案 + 平台語氣提示**：不做分平台多份。頁面上已勾選的發布平台
   （IG/FB/Threads/YT Shorts）作為語氣提示丟進 prompt；換勾選後可按「重新生成」。
   平台勾選本身不持久化。
2. **進頁自動生成 + 存 DB**：首次進頁自動呼叫 LLM 生成（刪除 `MOCK_COPY`，
   不再有任何寫死文案）；生成結果落地。之後進頁直接讀存檔，不重花 LLM 錢。
3. **「重新生成」覆寫存檔**。
4. **手改也自動存**：textarea 停止輸入後 debounce 存回 DB。

## 架構決策：文案是獨立資源，不進 Clip model

render hash（`clip_hash`）以整份 clip JSON 計算；editor 的 autosave/undo/restyle
也都搬運整份 Clip。文案若加進 Clip model，改文案會觸發影片重新輸出、攪進
undo 歷史。因此：

- 文案存 `clips` 表的**獨立欄位** `copy TEXT`（不進 `data` JSON）。
- 以獨立端點 `/api/clips/{clip_id}/copy` 讀寫，Clip model、OpenAPI 的 Clip
  schema、前端 `types.Clip` 全部不動。

## 資料流

```
進頁 ─▶ GET /copy ─▶ 非 null ─▶ 顯示
              └ null ─▶ POST /copy {platforms} ─▶ LLM 生成 ─▶ 存 DB ─▶ 顯示
[重新生成] ─▶ POST /copy {platforms（當下勾選）} ─▶ 覆寫存檔 ─▶ 顯示
手改 textarea ─▶ debounce 800ms ─▶ PUT /copy {copy} ─▶ 存 DB
```

## 後端

### Copywriter agent（`backend/llm/agents/copywriter.py`，新檔）

照 `Stylist` 的既有 pattern（`Agent` 基底、`self.ask` 回 JSON、失敗不甩例外）。

輸入（全部來自 DB 的 clip data + session transcript，不需要 clip body）：

- clip 的 `title`、`tags`、`reason`
- 逐字稿 excerpt：`transcript.excerpt(src_start, src_end)` 逐段串接，
  截 `EXCERPT_CHARS = 2000`（同 Stylist）
- 觸發訊息：segments 的 `trigText`（聊天室高光證據，已存在 clip JSON 裡）
- 平台語氣提示：`PLATFORM_HINTS` 對照表
  - `instagram` → Instagram Reels：hashtag 可多、可帶 emoji
  - `facebook` → Facebook：口語親切、句子可稍長
  - `threads` → Threads：對話感、像跟朋友聊天
  - `youtube` → YouTube Shorts：鉤子要強、前三秒抓人
  - 未勾任何平台 → 提示「通用短影音平台」

LLM 回 JSON：`{"hook": "...", "body": "...", "hashtags": ["#...", ...]}`。

組稿（與 `MOCK_COPY` 同構的三行文案）：

```
{hook}\n{body}\n{hashtags 以空白串接}
```

守門：hook 截 30 字、body 截 60 字、hashtags 至多 5 個且逐一補 `#` 前綴。

介面：`Copywriter(llm).write(title, tags, reason, excerpt, trig_texts, platforms) -> str | None`
（LLM 例外、缺 hook、空結果一律回 `None`，由呼叫端 fallback。）

### Fallback（demo 不開天窗）

`write` 回 `None` 時，端點以既有素材拼保底文案：

```
{title}\n{reason 或「精華片段完整收錄，追蹤開通知不錯過！」}\n{tags 補 # 串接}
```

端點永遠回 200 + 非空 copy（clip 不存在的 404 除外）。

### DB 與 repo

- `backend/store/db.py`：`_SCHEMA_STATEMENTS` 追加
  `"ALTER TABLE clips ADD COLUMN IF NOT EXISTS copy TEXT"`（沿用 jobs.payload
  的 idempotent 慣例，無 migration 工具）。
- `backend/store/repo.py`：
  - `get_clip_copy(clip_id) -> str | None`
  - `set_clip_copy(clip_id, copy: str | None) -> None`（`None` 清空欄位）

### API（`backend/api/routes/clips.py`）

| 方法 | 路徑 | body | 回應 | 語意 |
|---|---|---|---|---|
| GET | `/api/clips/{id}/copy` | — | `{"copy": string \| null}` | 讀存檔；沒生成過回 null |
| POST | `/api/clips/{id}/copy` | `{"platforms": ["instagram", ...]}` | `{"copy": string}` | 生成（同步，數秒）→ 覆寫存檔 → 回傳；LLM 失敗走 fallback |
| PUT | `/api/clips/{id}/copy` | `{"copy": "..."}` | `{"status": "saved"}` | 手改存檔；**空白字串視為清空（存 NULL）**，下次進頁會自動重新生成；長度上限 2000 字 |

三條共通：clip 不存在 → 404。POST 讀 DB 的 clip data（export 頁顯示的本來就是
DB 版本）與 session transcript（`load_session_transcript`；讀不到就 excerpt 留空，
照樣生成）。路由內直接 `Copywriter()`（同 restyle 端點建 `Stylist()` 的慣例）。

`platforms` 只認 `instagram/facebook/threads/youtube`，未知值忽略（不 422，
前端 id 就是這四個，防禦即可）。

## 前端

### `useClipCopy` hook（`web/src/data/useClipCopy.ts`，新檔）

```
useClipCopy(clipId, platforms) -> {
  copy: string          // textarea 受控值
  setCopy: (s) => void  // 手改：更新 state + debounce 800ms PUT
  regenerate: () => void// POST（帶當下 platforms）
  phase: "loading" | "generating" | "ready" | "error"
}
```

- mount：GET → 非 null 進 `ready`；null → 自動 `regenerate()`。
- `regenerate`：先取消 pending 的 debounce PUT（避免舊手改蓋掉新生成），
  `phase = "generating"`，成功寫入 copy、失敗進 `error`。
- 手改：立即更新受控值，debounce 後 PUT；PUT 失敗不擋輸入（介面提示即可）。
- unmount：清 timer、`alive` guard（沿用 LeftPanel 慣例）。

### `ExportPage.tsx` 改動

- 刪 `MOCK_COPY` 與兩個 `TODO(SP4)`（發布按鈕的 TODO 留著）。
- badge：「AI 生成（示意，後端未接）」→「AI 生成」。
- textarea：`generating` 期間 disabled + placeholder「AI 文案生成中…」；
  `error` 時顯示「生成失敗，請按重新生成再試」。
- 「重新生成」按鈕：啟用，`generating` 期間 disabled + 轉圈；點擊呼叫
  `regenerate()`（帶當下勾選平台）。
- API helper（`web/src/lib/api.ts`）：`getClipCopy` / `generateClipCopy` /
  `saveClipCopy`。

## 錯誤處理總表

| 情境 | 行為 |
|---|---|
| LLM 掛掉 / 回壞 JSON | 後端 fallback 拼保底文案，前端無感 |
| POST 網路失敗 | 前端 `error` 相位，textarea 顯示提示，可再按重新生成 |
| PUT 失敗 | 不擋輸入，顯示「存檔失敗」提示 |
| 逐字稿讀不到 | excerpt 留空照樣生成（title/tags 還在） |
| clip 不存在 | 404（export 頁本來就擋掉找不到的 clip） |

## 測試計畫

- `tests/test_copywriter.py`：FakeLLM 成功組稿（三行結構、hashtag 補 #、
  截長）；LLM 例外回 None；缺 hook 回 None。
- `tests/test_api_copy.py`：GET null → POST 生成落庫（monkeypatch route 的
  `Copywriter`）→ GET 讀回；PUT roundtrip；PUT 空字串存 NULL；
  fallback 路徑（agent 回 None 仍 200 非空）；三端點 404。
- `tests/test_store_repo.py`：copy 欄位 get/set roundtrip 追加一條。
- contract：`scripts/export_openapi.py` 重輸出。
- 前端：`tsc` + `vite build` 過（repo 無前端單元測試慣例）。
- merge 後 prod 驗證：真 clip 首次 GET null → POST 生出繁中三行文案 →
  再 GET 讀回;手改 PUT 後再 GET。

## 明確不做

- 「發布」按鈕與任何社群平台整合（維持 disabled）。
- 分平台多份文案 / textarea 分頁。
- 平台勾選狀態持久化。
- 文案版本歷史 / undo。
