# 剪輯台改版：四軌時間軸編輯器 — 設計文件

日期：2026-07-14
範圍：`web/src/pages/Editor/`（純前端，不接 API）
前置：`docs/plans/2026-07-14-highlight-editor-web-design.md`（第一版切版，已實作）

## 目標

依手繪草圖把剪輯台從「單軌 clip ＋ 訊號軌 ＋ 屬性面板」改成一個真正的多軌剪輯器：
左欄素材庫、中央 9:16 預覽、右欄濾鏡快選 ＋ 文字分頁面板、底部四軌可縮放時間軸
（`video` / `word` / `sticker` / `VFX`），支援拖拉編輯、多選、undo/redo。

資料仍全部是假的（`src/mock/`），不接後端；但資料模型與編輯操作對齊 AWS-hackthon
`dcut` 的 EDL 設計，之後接 API 時 UI 不必重寫。

## 參考來源

- 手繪草圖（使用者提供）：四軌時間軸、左欄素材縮圖、右欄 chips ＋ 文字清單。
- `AWS-hackthon/dcut/edl.py`：EDL 六個純函式操作（`set_subtitle_text` / `shift_subtitle_time` /
  `resize_segment` / `swap_effect` / `set_fx_transform` / `delete_segment`），每次回新 EDL，
  只把被改的段標 `_dirty`，後端只重算該段。
- `AWS-hackthon/dcut/webedit/server.py` 的 `GET /catalog`：一次回 `effects`（100 支特效字，
  10 家族，`{id, family, name, motion}`）、`filters`（100 支濾鏡，`{id, family, name, vf}`）、`angles`。
- `AWS-hackthon/dcut/fx_catalog.json`：每支特效有 `stickers: []` 欄位（目前全空）。
- `ailab-hackathon/web/js/editor.js`：可縮放時間軸的既有實作（`setView` / `zoomAt` / `pxPerSec` /
  拖拉 handle），本次沿用其邏輯。
- `ailab-hackathon` 的 `/api/assets`（`kind: sticker/effect/bgm`）與段落上的 `overlay_cues`：
  貼圖概念的來源。

## 決策紀錄

| 決策 | 結果 |
|---|---|
| 時間基準 | 統一為「成品時間軸秒數」；文字／貼圖／特效可橫跨段落 |
| 濾鏡 | 是影片段落的屬性，不進軌道；用右欄 chips 套用 |
| 轉場 | 段落的 `transitionOut`；畫在接縫上，可點選更換 |
| 左欄 | 素材庫（貼圖／特效字），可拖進軌道 |
| 右欄 | 上：濾鏡家族下拉 ＋ 快選 chips；下：分頁「清單／樣式」 |
| 文字樣式 | 套在選中的那一句；另有「套用到整軌」 |
| 時間軸互動 | 完整剪輯器：縮放、拖拉、跨軌、多選、undo/redo、吸附、快捷鍵 |
| 交付方式 | 一次做完，使用者最後一起看成果 |
| `ClipBin` / `Inspector` | 刪除（已取得同意）；`Timeline` / `useEditorState` 整檔重寫 |

## 資料模型

```ts
type Clip = {
  id: string;
  sessionId: string;
  title: string;
  segments: VideoSegment[];   // video 軌；依序相接，成品時間軸由它們定義
  textTracks: TextTrack[];    // word 軌；可多條，可新增／刪除
  stickers: StickerItem[];    // sticker 軌
  vfx: VfxItem[];             // VFX 軌
};

type VideoSegment = {
  id: string;
  srcStart: number;           // 來源直播的入點（秒）
  srcEnd: number;             // 來源直播的出點（秒）
  filter: string;             // filter catalog 的 id
  transitionOut: string | null; // 與下一段之間的轉場；最後一段為 null
  score: number;              // AI 選段分數
  signalLabel: string;        // 主導訊號
  trigUser: string;
  trigText: string;
};

type TextTrack = {
  id: string;
  kind: "subtitle" | "fancy"; // 一般字幕 / 花字
  items: TextItem[];
};

type TextItem = {
  id: string;
  text: string;
  start: number;              // 成品時間軸秒數
  end: number;
  style: TextStyle;
};

type TextStyle = {
  fontFamily: string;
  fontSize: number;
  color: string;
  strokeWidth: number;
  strokeColor: string;
  shadow: boolean;
  align: "left" | "center" | "right";
  dx: number;                 // -400..400
  dy: number;                 // -400..400
  scale: number;              // 40..150
};

type StickerItem = {
  id: string;
  assetId: string;
  start: number;
  end: number;
  x: number;                  // 0..100，畫面百分比
  y: number;
  scale: number;
};

type VfxItem = {
  id: string;
  effectId: string;           // dcut fx catalog 的 id
  start: number;
  end: number;
  text: string;               // 特效字的內容
};
```

段落長度 `dur = srcEnd - srcStart`；成品總長 = 各段 `dur` 相加。
段落在成品時間軸上的起點 = 前面所有段的 `dur` 累計。

### 素材庫（mock，形狀對齊 dcut `/catalog`）

```ts
type FxAsset     = { id: string; family: string; name: string; motion: string[] };
type FilterAsset = { id: string; family: string; name: string; vf: string; cssFilter: string };
type StickerAsset = { id: string; name: string; category: string };
```

- `FxAsset`：至少涵蓋 dcut 的 10 個家族，每家族數支（不必湊滿 100）。
- `FilterAsset`：`vf` 是 ffmpeg 字串（給後端），`cssFilter` 是前端預覽用的 CSS filter。
- `StickerAsset`：AWS 端沒有貼圖目錄，本專案自行 mock；縮圖一律用灰階佔位（不用圖檔）。

## 版面

```
┌────────────────────── Top Bar (58px) ──────────────────────┐
│ 品牌+場次 |  [備選片切換器]  |  🎲 重骰   完成·輸出 9:16 ›  │
├──────────┬──────────────────────────┬───────────────────────┤
│ 素材庫    │      9:16 預覽            │  濾鏡快選 chips        │
│ 280px    │      (flex:1, 置中)       │  ───────────────────  │
│          │      transport（置中）     │  分頁：清單 / 樣式     │
│          │                          │  344px                │
├──────────┴──────────────────────────┴───────────────────────┤
│  四軌時間軸（可縮放、可捲動；軌道數多時整區內部捲動）           │
└─────────────────────────────────────────────────────────────┘
```

- **左欄 280px**：分類 tab（貼圖 / 特效字）＋ 縮圖 grid（每格灰階佔位 ＋ 名稱 label）。
  格子是拖曳來源，可拖進 `sticker` / `VFX` 軌。
- **中央**：9:16 預覽框（條紋佔位，不用 `<video>`），下方置中 transport（播放鈕、時間碼、scrub bar）。
- **右欄 344px**：
  - 上：濾鏡家族下拉 ＋ 該家族的濾鏡 chips；點 chip 套用到當前選中的影片段落。
  - 下：分頁面板
    - 「清單」：全部文字由上到下（時間碼 ＋ 內容 ＋ 一般字幕／花字），點列即選中對應塊，可直接改字。
    - 「樣式」：字型、字級、顏色、描邊（粗細＋顏色）、陰影、對齊、dx/dy/scale；底部「套用到整軌」。
- **底部時間軸**：左側固定的軌道名欄（`video` / `word` / `sticker` / `VFX`），右側是共用同一視窗與
  `pxPerSec` 的軌道區，四軌永遠對齊。時間軸區高度固定，軌道數超過時內部捲動，不壓縮預覽區。

## 預覽如何反映四軌

播放頭在成品時間軸上的位置決定畫面：

- 落在哪個段落 → 用該段落的 `filter`（CSS filter ＋ tint）。
- 與播放頭時間重疊的 `TextItem` → 依 `style` 畫在預覽上（`subtitle` 走底部字幕條、`fancy` 走大特效字位置）。
- 與播放頭重疊的 `StickerItem` → 依 `x/y/scale` 畫一個灰階貼圖佔位。
- 與播放頭重疊的 `VfxItem` → 畫其 `text`，套用該特效的視覺（本版只呈現靜態樣式，不做逐支動態）。

## 時間軸互動

### 縮放與捲動（沿用 `ailab-hackathon/web/js/editor.js` 的邏輯）

- 視窗 `{start, end}` 決定可見時間範圍；`pxPerSec = 可用寬度 / 視窗長度`。
- ⌘/Ctrl ＋ 滾輪：以游標所在時間為錨點縮放（該時間點的畫面位置不變）。
- Shift ＋ 滾輪、觸控板左右滑、底部捲軸：水平捲動。
- `＋` / `－` 鈕；「符合片段」（縮放到成品全長）與「全片」按鈕。
- 最小視窗 2 秒；視窗永遠夾在 `[0, 成品總長]` 內。
- 四條軌共用同一個視窗與 `pxPerSec`。

### 拖拉編輯

| 軌道 | 操作 |
|---|---|
| `video` | 拖左右邊界改段長（改 `srcStart` / `srcEnd`）；拖塊左右移動改順序；刪段（至少留一段）；接縫上的轉場標記可點選更換 |
| `word` | 拖塊移動／拉伸（改 `start` / `end`）；點塊選中、在右欄改文字與樣式；可新增／刪除文字軌 |
| `sticker` / `VFX` | 從左欄拖進軌道（放下的 x 座標即 `start`，預設長度 2 秒）；塊可移動／拉伸／刪除 |

### B 級功能

- **跨軌拖曳**：文字塊可在多條文字軌之間搬移（`subtitle` ↔ `fancy`）。貼圖與特效只能留在自己的軌。
- **多選**：框選（在軌道區空白處拖曳）或 ⌘ ＋ 點選；多選後可一起移動／刪除。
- **Undo / Redo**：⌘Z / ⌘⇧Z。history stack 存整份 `Clip` 的快照（資料量小，快照比 diff 簡單且不易出錯）。
  上限 50 步。
- **吸附**：拖拉時吸附到播放頭、段落邊界、相鄰塊邊緣；吸附閾值 8px（換算成秒隨縮放變動）。
- **快捷鍵**：空白鍵播放／暫停、Delete／Backspace 刪除選中、⌘Z／⌘⇧Z。

### 邊界規則

- 塊的 `end` 不得小於 `start + 0.2s`（最短長度）。
- 塊不得被拖出 `[0, 成品總長]`。
- 同一條軌上的塊不得重疊：拖到重疊時吸附到相鄰塊的邊緣；仍重疊則取消該次拖曳。
- 段落刪到剩一段時，刪段操作無效（不報錯）。
- 刪除段落後，成品變短：超出新總長的文字／貼圖／特效塊，其 `end` 夾到新總長；`start` 已超出者一併刪除。

## 元件拆分

```
src/pages/Editor/
├── EditorPage.tsx                 # 版面骨架
├── TopBar.tsx                     # 保留（不改）
├── Preview.tsx                    # 保留，改讀新模型
├── state/
│   ├── useEditorState.ts          # 資料 + 選取 + 播放 + undo/redo 的對外介面
│   ├── editorReducer.ts           # 所有編輯操作（純函式，對齊 dcut EDL ops）
│   └── history.ts                 # undo/redo stack
├── library/
│   └── AssetLibrary.tsx           # 左欄：分類 tab + 縮圖 grid + 拖曳來源
├── inspector/
│   ├── FilterChips.tsx            # 右欄上
│   ├── TextPanel.tsx              # 右欄下：分頁容器
│   ├── TextList.tsx               # 分頁一
│   └── TextStyle.tsx              # 分頁二
└── timeline/
    ├── Timeline.tsx               # 容器：軌道名欄 + 軌道區 + 播放頭 + 工具列
    ├── useTimelineView.ts         # 縮放/捲動
    ├── useDragEdit.ts             # 拖拉/吸附/多選
    ├── VideoTrack.tsx
    ├── TextTrack.tsx
    ├── StickerTrack.tsx
    └── VfxTrack.tsx
```

**刪除**（已取得同意）：`ClipBin.tsx` / `ClipBin.module.css` / `Inspector.tsx` / `Inspector.module.css`。
**重寫**：`Timeline.tsx`（含 CSS）、`useEditorState.ts`。
**沿用**：`tokens.css`（紫色 accent 不變）、`VideoPlaceholder`、`Avatar`、`lib/format.ts`、入口頁不動。

`editorReducer.ts` 的每個操作都是純函式 `(clip, payload) => clip`，與 dcut 的 EDL 函式一一對應：

| reducer action | 對應 dcut EDL |
|---|---|
| `setTextContent` | `set_subtitle_text` |
| `moveTextItem` | `shift_subtitle_time` |
| `resizeSegment` | `resize_segment` |
| `setSegmentFilter` | `swap_effect`（同語意：換段落上掛的素材） |
| `setTextStyle` | `set_fx_transform`（擴充版：位置/大小之外還有字型/顏色/描邊） |
| `deleteSegment` | `delete_segment` |
| `addSticker` / `addVfx` / `moveItem` / `resizeItem` / `deleteItems` | 新增（dcut 尚未有對應，接 API 時需要新契約） |

最後一列是需要後端配合的部分：**這幾個操作在 dcut 現有的 EDL 沒有對應函式**，之後接 API 時必須先補契約。
依協作規範，這寫成需求提出，不在本專案動 `backend/`。

## 不做（YAGNI）

- 特效字的逐支動態（100 支各自的 motion）：本版只呈現靜態樣式。
- 「完成 · 輸出 9:16」的實際行為。
- 波形圖、縮圖條（thumbnail strip）。
- 貼圖在預覽上的直接拖拉定位（只能用屬性面板的數值）。
- 任何 API 串接。

## 品質門檻

依專案規範：宣稱完成前必須在瀏覽器實際開啟剪輯台，走完
「縮放 → 選段 → 換濾鏡 → 拖文字塊 → 拖素材進軌 → 多選刪除 → undo → 播放」
整條流程確認渲染與互動正確。
