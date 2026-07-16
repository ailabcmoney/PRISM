# web-redesign-08 · 保留入口頁選取狀態(Browse selection persistence)

## 問題

使用者在入口頁(`BrowsePage`)選好**主播 → 直播場**後,點備選影片進入剪輯/發布頁
(`/editor`、`/simple-editor`、`/export`)。從那些頁面按返回鍵(`navigate(-1)`)回到入口頁時,
先前的主播/場次選取被清空,必須重新選一次。

**Root cause**:`BrowsePage` 把 `streamer` / `session` 選取存在元件本地 `useState`。跳轉到
剪輯/發布頁是換 route → `BrowsePage` unmount → 本地 state 消失;返回時 `BrowsePage` 重新
mount,`streamer`/`session` 回到 `null`。選取狀態是短命的元件狀態,跳頁就沒了。

## 方案

把入口頁的選取狀態改由 **URL query** 驅動,URL 成為單一真相來源:
`/?streamer=<streamerId>&session=<sessionId>`。返回鍵會回到帶 query 的 URL、整頁重新整理
query 也還在 → 兩種情況都自動還原。

選這條而非「router 之上的 Context/全域 store」或「sessionStorage」的原因:URL 方案用最少的新
機制同時解掉「返回」與「重新整理」,且不會有 state 與外部儲存不同步的 bug;分析證實
streamer/session 只需存 **id**,反查成本極小。

## 還原範圍

- **納入**:主播(streamer)+ 直播場(session)。回來時自動選回同一位主播、同一場直播,
  直接看到同一批備選影片。
- **不納入**:檢視抽屜(逐字稿/留言/完整直播)與列表捲動位置 —— 維持短命狀態,使用者自行重開。

## 設計

### 資料流(單一真相來源 = URL)

`BrowsePage` 以 `useSearchParams`(react-router-dom)取代 streamer/session 的 `useState`:

- 讀:`streamerId = searchParams.get("streamer")`、`sessionId = searchParams.get("session")`。
- 選主播:寫入 `{ streamer: s.id }`,**不帶 session**(換主播即清掉舊場次)。
- 選場次:寫入 `{ streamer: streamerId, session: s.id }`。
- 寫入一律用 **`setSearchParams(next, { replace: true })`** —— 每次點選都用 replace 更新同一筆
  history entry,避免點選塞滿 history(否則從編輯頁按返回要按很多次才離開入口頁)。

### session 完整物件的取得

`SourceDrawer` / `FullStreamModal` 需要 `session.title`。不另存物件,一律由清單反查:

```ts
const sessions = useSessions(streamerId).data;        // 該主播的場次清單
const session = sessions.find((s) => s.id === sessionId) ?? null;
```

`useSessions` 載入前 `sessions` 為空 → `session` 暫時為 `null`(顯示載入/空狀態),載入後解析出物件。
`clips` 仍以 `session?.id` 抓取,沿用現有 `useClips`。

### 改動範圍

- **只動 `web/src/pages/Browse/BrowsePage.tsx`**:
  - 匯入 `useSearchParams`,移除 streamer/session 的 `useState`。
  - `streamerId`/`sessionId` 讀自 query;`session` 由清單反查;`streamer` 不需完整物件
    (現行只用到 `streamer.id` 與 truthiness → 改用 `streamerId`)。
  - `selectStreamer(s)` / session 的 `onSelect(s)` 改為寫 query(`replace: true`)。
  - `viewer` 維持本地 `useState`。
- **不動**:`StreamerList`、`SessionList`、`SourceDrawer`、`FullStreamModal`、`ClipList`。
  它們的 props 介面不變 —— `StreamerList`/`SessionList` 吃 `selectedId`(id)+ `onSelect`;
  `SessionList.onSelect(Session)` 由 `BrowsePage` 取 `.id` 寫進 query;抽屜/Modal 吃反查出的
  完整 `session` 物件。

### 邊界情況

- **過期/不存在的 session id**(場次被刪、或屬於別的主播):`find` 回 `undefined` →
  `session` 為 `null` → 顯示「選一場直播…」,不崩。
- **無效 streamer id**:`useSessions` 抓到空清單 → 場次欄顯示空;session 欄的顯示以
  `streamerId` truthiness 開關(取代原本的 `streamer` 物件 truthiness)。
- **換主播**:`selectStreamer` 只寫 `streamer`、不帶 `session` → 舊場次自動清掉。
- **返回鍵**:`navigate(-1)` 回到帶 query 的入口頁 URL → 還原。
- **整頁重新整理**:query 仍在 URL → 還原。

## 測試

專案無前端測試框架(`CONTRIBUTING.md` 目前無 lint/build/test 指令),以**瀏覽器實測**驗收
(依 CLAUDE.md 品質門檻,未實際看過畫面不得宣稱完成):

1. 選主播 A + 場次 X → 進專業/簡易編輯或發布頁 → 按返回 → 仍選著 A + X、備選影片清單還在。
2. 同上,但在編輯頁**整頁重新整理**再返回 → 一樣還原(或直接開 `/?streamer=A&session=X` → 還原)。
3. 選著 A + X 後改選主播 B → 場次選取被清掉(session 欄回到未選)。
4. 手動把 URL 的 session 改成不存在的 id → 不崩,顯示「選一場直播…」。

## 不做(YAGNI)

- 不還原檢視抽屜與捲動位置。
- 不加全域 store / context / sessionStorage。
- 不動剪輯/發布頁的路由或返回鍵邏輯(`navigate(-1)` 既有行為即可)。
