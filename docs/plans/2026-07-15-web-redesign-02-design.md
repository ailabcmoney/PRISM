# Web Redesign 02：登入、備選片詳情、簡易編輯 — 設計文件

日期：2026-07-15
分支：`feat/web-redesign-02`（從 `main` 開）
範圍：`web/`（前端切版；API 尚未提供的部分以 `TODO(api)` 註解 ＋ 假資料佔位）

## 基準

從 `main`（已整合 UI 與後端 API）出發。現況：
- 資料走真 API：`useBrowse.ts` 的 `useStreamers` / `useSessions` / `useClips`（`/api/streamers`、
  `/api/streamers/{id}/sessions`、`/api/sessions/{id}/clips`），以 `useFetch` 包裝。
- 編輯器（專業）已有 `PreviewStage` / 時間軸 / `editorReducer` / 右欄五分頁（含「快速」QuickStyle）。
- 輸出頁（`ExportPage`）已接真 render / download。
- 預覽已用真 `<video>` 來源。

本版新增：假登入、後台三個 session 檢視器、備選片卡擴充（tags／選擇原因／下載）、
點卡的全畫面詳情 modal（發布／簡易編輯／專業編輯）、以及全新的「簡易編輯」畫面。

## 決策紀錄

| 決策 | 結果 |
|---|---|
| 登入 | 假驗證，任意輸入即登入；route guard ＋ 後台右上登出 icon |
| 點備選片 | 全畫面 modal：左預覽、右三動作（發布／簡易編輯／專業編輯） |
| session 檢視器 | 查看逐字稿／查看留言紀錄 → 右側 drawer；查看完整直播 → modal |
| 卡片擴充 | AI tags ＋ 選擇原因（預設 100 字、可展開收合）＋ 下載 icon |
| 簡易編輯 | 專業編輯瘦身版：左預覽｜右上「調整」（逐字稿常駐＋選塊精簡控制）｜右下時間軸（拖時間/拉伸/刪塊） |
| 簡易 timeline 能力 | 左右拖改時間、拉伸改長度、刪除選中塊；不加素材/不換軌/不排序/不縮放/不多選 |
| 資料共用 | 簡易與專業改同一份 Clip、同一個 `editorReducer` |

## 1. 假登入與登出

### `/login`（新）
- 置中卡片：品牌標題 ＋ 帳號 input ＋ 密碼 input ＋「登入」鈕。
- **不驗證**：按登入即視為成功。設一個登入旗標（`sessionStorage["prism-auth"]="1"`）→ `navigate("/")`。
- 沿用深色主題與 tokens。

### Route guard
- 一個 `RequireAuth` 包住需要登入的頁（`/`、`/editor/*`、`/export/*`、`/simple-editor/*`）：
  無旗標 → `Navigate to /login`。
- `App.tsx` 加 `/login` route（不受 guard）。

### 登出
- 後台（`BrowsePage`）頂欄右上加登出 icon（純 SVG）→ 清 `sessionStorage["prism-auth"]` → `/login`。

## 2. 後台備選影片區

### 2.1 session 檢視器（備選影片欄上方的專屬區塊）

在「備選影片」欄的**清單上方**新增一個工具列區塊，三顆按鈕（都作用於**當前選中的直播場次**）：

- **查看逐字稿** → 右側 drawer，顯示整場直播的完整逐字稿（可捲動、時間碼＋文字）。
- **查看留言紀錄** → 右側 drawer，顯示整場的留言／打賞紀錄（時間、使用者、內容、價值）。
- **查看完整直播** → modal，播放整場來源直播（`<video>` 或佔位）。

未選場次時三顆按鈕停用（顯示「先選一場直播」）。

資料（皆 `TODO(api)`，先 mock）：
```
// TODO(api): GET /api/sessions/{id}/transcript  → { sentences: {start, end, text}[] }
// TODO(api): GET /api/sessions/{id}/comments    → { events: {t, type, user, text, value}[] }
// TODO(api): 完整直播來源 URL（Session 加 sourceUrl，或另開 endpoint）
```
新增 `web/src/data/useBrowse.ts` 的 hook：`useTranscript(sessionId)`、`useComments(sessionId)`。

### 2.2 備選影片卡擴充

`Clip` 型別新增（`TODO(api)`：由 `/api/sessions/{id}/clips` 回傳，後端補欄位）：
```ts
tags: string[];   // AI 生成標籤
reason: string;   // AI 選擇原因
```
每張卡顯示：
- 既有：9:16 佔位/縮圖、標題、時長、段數、分數。
- **AI tags**：chips 一列（`tags`）。
- **選擇原因**：`reason` 預設截斷至 100 字，末端「查看全部」；展開後全文＋「隱藏」。
- **下載 icon**：卡片角落，`TODO(api)`（沿用 `useRenderExport` 的 download，或等成品 URL）。
- 點卡片主體 → 開詳情 modal（見 2.3）。

### 2.3 備選片詳情 modal（點卡片）

全畫面 modal（`ClipActionModal`）：
- 左：9:16 預覽（可播放，沿用 `PreviewStage` / 真 `<video>`）。
- 右：三個動作
  - **發布** → 進現有輸出/發布頁（`/export/:sessionId/:clipId`，已接真 render/download）。
  - **簡易編輯** → `/simple-editor/:sessionId/:clipId`（新）。
  - **專業編輯** → `/editor/:sessionId/:clipId`（現有）。
- Esc／點外部關閉。用 `createPortal` 掛 `document.body`。

## 3. 簡易編輯（`/simple-editor/:sessionId/:clipId`，新）

專業編輯的瘦身版，改同一份 Clip、同一個 `editorReducer`。三個區：

```
┌───────── Top Bar（返回／標題／輸出）─────────┐
├───────────────┬──────────────────────────────┤
│ 左：9:16 預覽  │  右上「調整」（左右分半）       │
│   + transport │  ┌──────────┬──────────────┐  │
│               │  │ 逐字稿    │ 選塊後的精簡   │  │
│               │  │ 常駐      │ 控制（空白時   │  │
│               │  │ 可改字    │ 提示點下方塊） │  │
│               │  └──────────┴──────────────┘  │
│               │  右下：時間軸（左右拖／拉伸／刪）│
└───────────────┴──────────────────────────────┘
```

- **左欄**：`PreviewStage` ＋ transport（播放/時間碼/scrub）。沿用現有元件。
- **右上「調整」**（左右分半）：
  - 左半：**逐字稿常駐**（所有文字塊列，改錯字；點列選中對應塊）。沿用 `TextTab` 的清單。
  - 右半：**選中塊才顯示**精簡控制（無選取時顯示「點下方軌道的塊來調整」）：
    - 文字塊 → 直接複用「**快速**」子分頁 `QuickStyle`（樣式預覽＋文字框＋粗體/斜體/刪除線＋
      字幕預設＋顏色）＋ x/y 拉條。
    - 貼圖 → 換素材（縮圖 grid）＋ x/y ＋ 縮放拉條。
    - 特效 → 換素材 ＋ 強度拉條。
    - 濾鏡 → 換濾鏡（grid）。
    （這些控制是專業右欄各分頁的精簡子集，複用既有的 dispatch actions。）
- **右下時間軸**：沿用時間軸算幾何與塊渲染，但**互動限縮**為：
  - 塊可左右拖改時間、拉伸改長度、刪除選中塊。
  - **不做**：拖素材進來、換軌、軌道排序、縮放視窗、多選、框選。
  - 播放頭：可點 ruler 跳、可拖（沿用）。

### 元件複用與新增
- 複用：`PreviewStage`、`Preview`（transport）、`QuickStyle`、`TextTab`（逐字稿清單）、
  時間軸的 `geometry` / 塊渲染、`useEditorState` / `editorReducer`。
- 新增：`SimpleEditorPage`（版面骨架）、`SimpleTimeline`（限縮互動的時間軸）、
  `SimpleInspector`（右半的精簡控制，依選中塊 kind 切換）。

## 4. 路由與檔案結構

```
web/src/
├── auth/                          # 新：假登入狀態
│   ├── auth.ts                    #   sessionStorage 旗標 + isAuthed/login/logout
│   └── RequireAuth.tsx            #   route guard
├── pages/
│   ├── Login/LoginPage.tsx        # 新
│   ├── Browse/
│   │   ├── BrowsePage.tsx         # 加登出 icon、session 檢視器區塊、卡片擴充、點卡 modal
│   │   ├── ClipList.tsx           # 卡片加 tags/reason/下載
│   │   ├── SourceDrawer.tsx       # 新：逐字稿／留言紀錄 drawer
│   │   ├── FullStreamModal.tsx    # 新：完整直播 modal
│   │   └── ClipActionModal.tsx    # 新：點卡的詳情 modal
│   ├── SimpleEditor/              # 新
│   │   ├── SimpleEditorPage.tsx
│   │   ├── SimpleTimeline.tsx
│   │   └── SimpleInspector.tsx
│   ├── Editor/ (現有專業編輯，不動)
│   └── Export/ (現有發布頁，不動)
├── data/useBrowse.ts              # 加 useTranscript / useComments
└── types/index.ts                 # Clip += tags/reason；Session += 來源（若需要）
```
`App.tsx`：加 `/login`、`/simple-editor/:sessionId/:clipId`，並用 `RequireAuth` 包受保護路由。

## 需要後端補的契約（`TODO(api)`）

1. `/api/sessions/{id}/clips` 的 `Clip` 加 `tags: string[]`、`reason: string`。
2. `GET /api/sessions/{id}/transcript`（整場逐字稿）。
3. `GET /api/sessions/{id}/comments`（整場留言／打賞紀錄）。
4. 完整直播來源 URL（Session 加欄位或另開 endpoint）。
5. 備選片下載（成品 URL；或沿用現有 render/download 流程）。

## 不做（YAGNI）

- 登入的真實驗證、記住我、多帳號。
- 簡易編輯的素材新增、軌道增減/排序、縮放、多選、undo 專屬 UI（undo 沿用既有快捷鍵）。
- tags 的編輯（本版只顯示 AI 產出的 tags）。
- 卡片 hover 爆版的修正（另一個小 bug，之後一起修）。

## 品質門檻

宣稱完成前在瀏覽器實測：假登入進出、登出、三個 session 檢視器（drawer×2＋modal）、
卡片 tags／選擇原因展開收合／下載、點卡 modal 三動作導向正確、簡易編輯（逐字稿改字、
選塊出現對應精簡控制、時間軸拖/拉/刪、預覽即時反映、與專業編輯共用資料）；
1280/1440/1680 三寬度不爆版。
