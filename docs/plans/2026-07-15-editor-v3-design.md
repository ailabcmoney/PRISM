# 剪輯台 v3：回上一頁、左欄重建、樣式頁重寫、輸出頁 — 設計文件

日期：2026-07-15
範圍：`web/src/pages/Editor/` ＋ 新增 `web/src/pages/Export/`（純前端，不接 API）
前置：`docs/plans/2026-07-14-editor-v2-design.md`（v2，已實作）

## 這輪改什麼

使用者實測 v2 後的回饋，共 7 項。核心是三塊大的：資料模型擴充（文字樣式與 span）、樣式分頁重寫成四子分頁、以及一個全新的輸出頁。其餘四項是明確的修正。

## 決策紀錄

| 決策 | 結果 |
|---|---|
| 左欄 AI 動作 | 兩個獨立動作：生成更多片段 / AI 模版＋AI 重新編輯 |
| 輸出頁形式 | 新 route `/export/:sessionId/:clipId` |
| 樣式頁結構 | 四子分頁：快速 / 自訂 / 花字 / 位置 |
| 選取文字套樣式 | span 帶完整樣式覆寫（`Partial<TextStyle>`），未選＝改整塊 |
| AI 模版清單 | mock 一小組，標 `TODO(api)` |

## 資料模型變更

### `TextStyle` 新增欄位

```ts
export type TextStyle = {
  templateId: string | null;
  fontFamily: string;
  fontSize: number;
  color: string;
  strokeWidth: number;
  strokeColor: string;
  shadow: boolean;
  align: "left" | "center" | "right";
  scale: number;
  // v3 additions:
  bold: boolean;
  italic: boolean;
  strikethrough: boolean;
  background: string | null; // solid box behind the text; null = none
};
```

`DEFAULT_TEXT_STYLE` 補上 `bold:false, italic:false, strikethrough:false, background:null`。

### `TextSpan` 改成帶樣式覆寫

```ts
// before: { start, length, color }
export type TextSpan = { start: number; length: number; style: Partial<TextStyle> };
```

span 的 `style` 只覆寫**字元級**欄位：`color` / `bold` / `italic` / `strikethrough` /
`strokeWidth` / `strokeColor` / `background`。item 級欄位（`align` / `scale` / `templateId` /
`fontFamily` / `fontSize`）即使出現在 patch 也不套用在 span 上（渲染時忽略）。

### 字幕四預設（快速分頁的按鈕，套用一組欄位）

| 預設 | 套用的欄位組合 |
|---|---|
| 黑底白字 | `background:"#000000", color:"#ffffff", strokeWidth:0` |
| 白底黑字 | `background:"#ffffff", color:"#000000", strokeWidth:0` |
| 黑邊白字 | `strokeColor:"#000000", strokeWidth:3, color:"#ffffff", background:null` |
| 白邊黑字 | `strokeColor:"#ffffff", strokeWidth:3, color:"#000000", background:null` |

## 七項改動

### 1. 回上一頁

`TopBar.tsx`：左側加返回鍵（inline SVG 箭頭 ＋ `title="返回"`），點擊 `navigate(-1)`。
`TopBar` 需要 `useNavigate`（`react-router-dom`）。標題與「完成·輸出」維持現狀。

### 2. `+軌` 插在該軌下方

`editorReducer.ts` 的 `addTrack` action 由 `{ kind }` 改為 `{ kind; afterTrackId?: string }`：
- 有 `afterTrackId` → 新軌插在該軌 index 之後。
- 無 → 沿用舊行為（append）。
`TrackHead.tsx` 的 `+` 鈕呼叫時帶入自己的 `track.id`。

### 3. 左欄重建（`left/LeftPanel.tsx`）

由上到下：
- 小標「備選片段」＋ 備選片清單（不變）。
- **移除** textarea 與舊的「AI 重新剪輯」按鈕。
- **【生成更多片段】** 按鈕：`TODO(api): POST /api/clips/{id}/generate-more`；按下顯示「等待後端…」3 秒後還原並顯示「後端尚未提供」。
- **【AI 模版】** 縮圖庫（mock 一小組編輯風格模版，如「快節奏」「抒情慢剪」「迷因梗」「開箱介紹」），可選一個（選中高亮）。
- **【AI 重新編輯】** 按鈕：`TODO(api): POST /api/clips/{id}/recut { templateId }`；未選模版時 disabled；按下同樣顯示等待→未提供。

新增 `web/src/mock/aiTemplates.ts`：`AI_TEMPLATES: { id, name, desc }[]`，標 `TODO(api)`。

### 4. 輸出頁（新 route）

新增 `web/src/pages/Export/ExportPage.tsx` ＋ CSS，route `/export/:sessionId/:clipId`（加進 `App.tsx`）。
頂欄「完成·輸出 9:16 ›」改成 `navigate(/export/...)`。

版面（依草圖）：
- 頂欄：「輸出 · {clip.title}」＋「返回編輯」鍵（`navigate(-1)`）。
- 上方：大 16:9（或維持 9:16？依草圖是 16:9 橫幅）預覽區，用 `PreviewStage`（read-only）合成當前 clip；
  疊一層「渲染中」佔位（紫色邊框 ＋ Loading 指示 ＋ 播放鍵）——`TODO(api): render pipeline`。
- 下方「發布」：
  - 平台選擇 chips：IG / FB / Threads / YouTube（多選）。
  - AI 生成文案（假文）：標題輸入框 ＋ 內文 textarea ＋ hashtags；標「AI 生成」小標，`TODO(api): copy generation`。
  - 「發布」按鈕（disabled 或按下顯示「後端尚未提供」）。
- 全部 `TODO(api)`，不假造發布或渲染。

`ExportPage` 用 `findSession` / `findClip` 取 mock；找不到時顯示 not-found ＋ 回入口頁連結。

### 5. 放大框用 portal

`PreviewModal.tsx`：改用 `createPortal(<overlay/>, document.body)`，讓 modal 脫離編輯台的
stacking context / overflow，不被父層卡住。Esc 關閉與點外部關閉維持現狀。

### 6. 逐字稿只改錯字（`inspector/TextTab.tsx`）

移除全部「重點字」UI（顏色鈕、唯讀預覽、還原樣式）。每列＝時間碼 ＋ 可編輯 `<input>`（改錯字，
dispatch `setTextContent`）。點列仍 `onSelect` 選中該塊（讓樣式頁與預覽同步）。選中列有明顯標示。

### 7. 樣式頁四子分頁（`inspector/StyleTab.tsx` 重寫）

樣式分頁內部再切四個子分頁：**快速 / 自訂 / 花字 / 位置**。子分頁列在樣式分頁頂端。

未選取文字時，維持 v2 的「新增文字」入口（在快速子分頁頂端：文字框 ＋「新增到目前播放頭」，
可先挑好樣式再新增）。

選取一個文字塊時：

- **快速**（新增檔 `inspector/style/QuickStyle.tsx`）：
  - 樣式預覽框：一小塊示範，顯示套用當前樣式的文字。
  - 文字框（可選、可輸入）：`<input>` 或 `contenteditable` —— 輸入＝改文字內容（`setTextContent`）；
    在其中**選取字元**＝標記要套樣式的範圍（用 `selectionStart` / `selectionEnd`）。
  - 快速格式：粗體 / 斜體 / 刪除線（toggle）。
  - 字幕預設：黑底白字 / 白底黑字 / 黑邊白字 / 白邊黑字（四個樣本鈕，顯示為套該預設的「A」）。
  - 顏色：黑白 ＋ 基本彩色 ＋ 彩色選擇器。
  - 套用規則：**有選取字元 → 寫入該範圍的 span（`addSpan` 帶 style patch）；未選 → 改整個 item
    的 `style`；另有「套用到整軌」（`applyStyleToTrack`）。**
- **自訂**：現有 `TextStyleFields`（字型/字級/顏色/描邊/陰影/對齊/大小）。
- **花字**：現有 `TemplatePicker`。
- **位置**：現有 x/y 滑桿。

### reducer 對應的 action 調整

- `addSpan`：payload 由 `{ sel, span: {start,length,color} }` 改為 `{ sel, span: {start,length,style} }`。
  新 span 與既有 span 相交時，先移除相交的舊 span（沿用 v2 規則）。
- 新增 `setSpanOrItemStyle`？——不需要。快速分頁在 UI 端判斷「有無選取」後，分別 dispatch
  `addSpan`（有選取）或 `setTextStyle`（無選取），reducer 不需要新 action。
- `clearSpans` 保留（快速分頁提供「清除套色」）。

## 預覽合成變更（`PreviewStage.tsx` / `Preview.tsx`）

文字渲染改成支援新欄位與 span 的 style patch：
- 整塊套 `bold`（`font-weight`）、`italic`（`font-style`）、`strikethrough`（`text-decoration`）、
  `background`（在文字後放一層底色框）。
- 依 `spans` 把文字切成多段 `<span>`，每段先套 item `style`，再用該 span 的 `style` patch 覆寫
  字元級欄位。防呆：spans 未排序、超出字串長度、相互重疊都要處理。

## 檔案結構（新增／改寫）

```
web/src/
├── mock/aiTemplates.ts              # 新增：AI 模版假資料
├── pages/Export/
│   ├── ExportPage.tsx               # 新增：輸出頁
│   └── ExportPage.module.css        # 新增
└── pages/Editor/
    ├── TopBar.tsx                   # 加返回鍵
    ├── PreviewModal.tsx             # 改 createPortal
    ├── PreviewStage.tsx             # 文字渲染支援新欄位 + span patch
    ├── left/LeftPanel.tsx           # 重建
    ├── inspector/TextTab.tsx        # 只改錯字
    ├── inspector/StyleTab.tsx       # 重寫成四子分頁容器
    └── inspector/style/
        └── QuickStyle.tsx           # 新增：快速子分頁
```

`App.tsx` 加 `/export/:sessionId/:clipId` route。
`types/index.ts`、`state/editorReducer.ts`、`mock/clips.ts`（span 形狀）、`state/derive.ts`
（若有依賴 span 形狀）配合資料模型變更。

## 不做（YAGNI）

- 生成更多片段 / AI 重新編輯 / AI 文案 / 渲染 / 發布 的實際行為（皆等後端契約）。
- 逐字稿的批次操作、多選改字。
- span 的 item 級欄位覆寫（align/scale/位置只作用在整塊）。
- 輸出頁的縮圖、排程發布、預覽多比例切換。

## 需要後端補的契約（寫成需求，不改 `backend/`）

1. `POST /api/clips/{id}/generate-more` — 生成更多備選片段。
2. `POST /api/clips/{id}/recut { templateId }` — 依模版重新剪輯。
3. AI 模版目錄（編輯風格）—— 目前 mock。
4. 渲染管線（輸出頁的成品影片）。
5. 各平台發布 API ＋ AI 文案生成（標題/內文/hashtags）。

## 品質門檻

宣稱完成前必須在瀏覽器實際操作：返回鍵回入口頁、`+軌`插在正確位置、左欄兩動作、
放大框不被卡住、逐字稿改字、樣式頁四子分頁（快速套色/粗體、選取字元套 span、套整軌）、
預覽正確反映粗體/底色/span、輸出頁可達與返回；1280/1440/1680 三寬度不爆版。
