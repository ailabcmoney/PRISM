# 剪輯台 v2：可調版面、五分頁右欄、素材化軌道 — 設計文件

日期：2026-07-14
範圍：`web/src/pages/Editor/`（純前端，不接 API）
前置：`docs/plans/2026-07-14-editor-multitrack-design.md`（四軌版，已實作）

## 這次改什麼

使用者實際操作四軌版後的回饋。核心是三件事：

1. **分類重整**：疊加物只有四類 —— **文字 / 貼圖 / 特效 / 濾鏡**。文字不再分「字幕／花字」，
   任何文字都能自由定位；濾鏡從「段落的屬性」升格成「時間軸上的塊」。
2. **版面可調**：左右欄寬、時間軸高度、軌道列高都能拖；各解析度下不爆寬。
3. **右欄成為唯一的素材與屬性面板**：五個分頁（文字／樣式／貼圖／濾鏡／特效），素材庫從左欄搬過來。
   左欄改放備選片切換與 AI 重新剪輯的 prompt。

## 使用者草圖的語意（決定了資料模型）

一支 9:16 成品上會出現：
- **文字**：可以是底部字幕（「今天天氣很好」）、頂部大字幕（「POV: 當狗的一天」）、或飄在任意位置的花字
  （「我是小白」）。這三者**不是不同型別**，只是位置與樣式不同的同一種東西。
- **重點字**：一句文字裡的某幾個字換樣式（「今天**天氣**很好」的「天氣」是紫色）。
  它只作用於**這一句**，不是全片的關鍵字比對。
- **貼圖**：圖片素材，飄在任意位置。
- **特效（VFX）**：畫面特效（震屏、閃光、粒子、光暈…），與文字無關。
- **濾鏡**：一段時間內的畫面調色。
- **轉場**：兩個影片段落之間的效果，只能存在於接縫。

## 決策紀錄

| 決策 | 結果 |
|---|---|
| 文字分類 | 取消。所有文字同一型別，帶 `x`/`y` 位置 |
| 重點字 | 存成字元範圍 `spans: [{start, length, color}]`，只屬於該句 |
| 花字模板（特殊字體） | 是文字的**樣式屬性**（`style.templateId`），在「樣式」分頁選，附搜尋與顏色分類 |
| 濾鏡 | 升格為時間軸上的塊（自己一條軌），不再是段落屬性 |
| 轉場 | 留在段落接縫（點菱形標記換類型） |
| VFX 軌 | 只放畫面特效（新的假素材目錄） |
| 軌道左側 | 剪映式控制鈕：👁 顯示／隱藏、🔒 鎖定、＋ 新增同類軌；video 軌另有「設為封面」 |
| 花字／貼圖定位 | 預覽區可直接拖動，右欄另有數值微調 |
| 左欄 | 備選片切換器 ＋ prompt textarea ＋「AI 重新剪輯」鈕（UI 佔位，標註契約） |
| 右欄 | 五分頁：文字／樣式／貼圖／濾鏡／特效 |
| 頂欄 | 移除 icon 與「高光剪輯台」字樣，改為「編輯影片 · {備選片標題}」；移除重骰 |
| 素材縮圖 | 灰階 CSS 佔位（不用 emoji），標註 `TODO(api)`：縮圖 URL 由素材庫契約提供 |

## 資料模型

```ts
export type Clip = {
  id: string;
  sessionId: string;
  title: string;
  coverAt: number | null;      // 封面時間點（成品時間軸秒數）
  segments: VideoSegment[];    // video 軌
  tracks: Track[];             // 其餘所有軌（文字／貼圖／特效／濾鏡），依畫面由上到下排序
};

export type VideoSegment = {
  id: string;
  srcStart: number;
  srcEnd: number;
  transitionOut: string | null;   // 與下一段之間的轉場；最後一段為 null
  score: number;                  // AI 選段的來歷（目前不顯示，保留給之後）
  signalLabel: string;
  trigUser: string;
  trigText: string;
};

export type TrackKind = "text" | "sticker" | "vfx" | "filter";

export type Track = {
  id: string;
  kind: TrackKind;
  hidden: boolean;   // 眼睛：預覽不畫它的內容（資料保留）
  locked: boolean;   // 鎖頭：塊不可選取／拖曳／刪除
  items: TrackItem[];
};

export type TrackItem = TextItem | StickerItem | VfxItem | FilterItem;

type ItemBase = { id: string; start: number; end: number };   // 成品時間軸秒數

export type TextItem = ItemBase & {
  kind: "text";
  text: string;
  x: number;              // 0..100，畫面寬度百分比（中心點）
  y: number;              // 0..100，畫面高度百分比（中心點）
  style: TextStyle;
  spans: TextSpan[];      // 重點字：這一句裡的字元範圍覆寫
};

export type TextStyle = {
  templateId: string | null;   // 花字模板（TEXT_TEMPLATES 的 id）；null = 純文字
  fontFamily: string;
  fontSize: number;
  color: string;
  strokeWidth: number;
  strokeColor: string;
  shadow: boolean;
  align: "left" | "center" | "right";
  scale: number;               // 40..150
};

export type TextSpan = {
  start: number;    // 字元起始索引（0-based）
  length: number;
  color: string;
};

export type StickerItem = ItemBase & { kind: "sticker"; assetId: string; x: number; y: number; scale: number };
export type VfxItem     = ItemBase & { kind: "vfx"; effectId: string; intensity: number };  // 40..150
export type FilterItem  = ItemBase & { kind: "filter"; filterId: string };
```

**移除**：`VideoSegment.filter`（濾鏡改成 `FilterItem`）、`TextTrack.kind`、`TextItem.style.dx/dy`（改成 `x`/`y`）。

### 素材目錄（mock，皆標註 `TODO(api)`）

```ts
export type StickerAsset  = { id: string; name: string; category: string };
export type VfxAsset      = { id: string; name: string; category: string };  // 新增：畫面特效
export type FilterAsset   = { id: string; family: string; name: string; vf: string; cssFilter: string; tint: string };
export type TextTemplate  = { id: string; name: string; family: string; colorTag: string };  // 花字模板
```

- `VFX_ASSETS`：畫面特效（震屏、閃光、粒子、光暈、漏光、故障、速度線…）—— **dcut 與 ailab 都沒有這個目錄**，
  之後需要後端補契約（寫成需求，不改 `backend/`）。
- `TEXT_TEMPLATES`：花字模板，沿用 dcut 的特效字目錄（10 家族），另補一個 `colorTag`（顏色分類：
  暖色／冷色／螢光／黑白）供右欄篩選。
- 素材縮圖：目前全部是灰階 CSS 佔位。契約需補「縮圖 URL」欄位。

## 版面

```
┌─────────── Top Bar (58px)：編輯影片 · {備選片標題}          完成 · 輸出 9:16 › ┐
├──────────────┬────────────────────────────┬──────────────────────────────────┤
│ 左欄（可拉寬） │        9:16 預覽            │ 右欄（可拉寬）                     │
│ 備選片切換    │   （文字／貼圖可直接拖動）    │ nav：文字 樣式 貼圖 濾鏡 特效       │
│ prompt 輸入   │        transport           │ 分頁內容（含搜尋框）                │
│ AI 重新剪輯   │                            │                                  │
├──────────────┴────────────────────────────┴──────────────────────────────────┤
│ ══ 可拖曳的水平分隔線（調整時間軸高度）══                                        │
│ 時間軸（軌道列高可拖）                                                          │
│  [👁🔒] video   ▓▓▓│▓▓▓▓▓  ← 接縫上的轉場標記；video 軌左側另有「設為封面」        │
│  [👁🔒＋] 文字   ▪▪  ▪   ▪▪                                                     │
│  [👁🔒＋] 貼圖     ▬▬   ▬▬                                                      │
│  [👁🔒＋] 特效   ▬▬▬    ▬▬                                                      │
│  [👁🔒＋] 濾鏡   ▬▬▬▬▬▬▬▬                                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

- **可拖曳分隔線**：左欄／中央、中央／右欄、工作區／時間軸。寬高存在 state，不落地儲存（重整回預設）。
  左欄 200–420px、右欄 280–520px、時間軸 180–520px，皆有最小值以免拖爛。
- **軌道列高**：時間軸內一個全域的「軌道高度」，可拖（36–96px），四類軌道共用。
- **RWD**：`EditorPage` 用 `minmax()` 與 `min-width: 0`，任何欄位都不得撐爆容器；
  視窗 < 1100px 時左欄自動收合成一條可展開的側邊（保留切換與 prompt 入口）。

## 左欄

1. **備選片切換器**（原本在頂欄中央）：這場的 N 支備選片，直向清單，每支顯示標題與段數。
2. **prompt 輸入框**：`<textarea>`，placeholder「描述你想要的剪法，例如：多留抖內爆點、節奏再快一點」。
3. **「AI 重新剪輯」按鈕**：取代原本的「🎲 重骰」。按下顯示「等待後端」狀態，不假造 AI 行為。
   程式碼標註：
   ```ts
   // TODO(api): POST /api/clips/{id}/recut { prompt } — contract not defined yet; button is a placeholder
   ```

## 右欄（五分頁）

| 分頁 | 內容 |
|---|---|
| 文字 | 所有文字由上到下（時間碼 ＋ 內容），可直接改字；選取一段字元後可「設為重點字」並選色（寫入 `spans`） |
| 樣式 | 選中文字的樣式：花字模板（**搜尋框 ＋ 顏色分類**）、字型、字級、顏色、描邊、陰影、對齊、`x`/`y`、大小 |
| 貼圖 | 素材 grid ＋ **搜尋框**；拖進貼圖軌 |
| 濾鏡 | 素材 grid ＋ 家族下拉；拖進濾鏡軌（也可點選中的濾鏡塊直接換） |
| 特效 | 畫面特效 grid ＋ **搜尋框**；拖進特效軌 |

選中的塊是哪一類，右欄自動切到對應分頁（選中貼圖 → 跳「貼圖」分頁並顯示它的屬性）。

## 樣式修正（來自截圖）

1. **下拉選單**：原生 `<select>` 的箭頭與選單無法套樣式 → 自製 `Select` component
   （按鈕 ＋ 彈出清單，樣式與現有輸入框一致，箭頭 icon 貼右緣）。
2. **播放頭沒有貫穿到底**：播放頭要從 ruler 一路畫到最後一條軌的底部。
3. **頂欄**：移除 🎬 icon 與「高光剪輯台」，改為「編輯影片 · {備選片標題}」。
4. **軌道名**：文字改成 icon ＋ tooltip（🎬 影片／🅣 文字／🖼 貼圖／✨ 特效／🎨 濾鏡）。
5. **素材縮圖**：不用 emoji（會變破圖），改灰階 CSS 佔位方塊。

## 拖曳手感

- 塊的拉伸 handle 由 6px 加寬到 8px，hover 時整條高亮。
- 拖曳中：顯示吸附輔助線（吸到播放頭／段落邊界時），以及跟著游標的時間 tooltip。
- 鎖定的軌道不回應任何 pointer 事件。

## 不做（YAGNI）

- 「完成 · 輸出」的實際行為、AI 重新剪輯的實際行為（等契約）。
- 波形圖、縮圖條、關鍵影格、音軌。
- 版面尺寸的持久化（localStorage）。
- 重點字的樣式除了顏色以外的覆寫（粗體、字級）—— 先只做顏色。

## 需要後端補的契約（寫成需求，不改 `backend/`）

1. `POST /api/clips/{id}/recut` — prompt 重新剪輯。
2. 素材庫需回傳**縮圖 URL**（貼圖、花字模板、畫面特效）。
3. **畫面特效目錄**（`VFX_ASSETS`）在 dcut 與 ailab 都不存在，需新增。
4. 濾鏡若要成為「有起訖時間的塊」，dcut 現有的 EDL（濾鏡掛在段落上）需要調整。

## 品質門檻

宣稱完成前必須在瀏覽器實際操作：拖分隔線、拖軌道高度、五個分頁、搜尋、拖素材進軌、
預覽拖動文字／貼圖、重點字上色、播放頭貫穿、1280/1440/1680 三個寬度不爆版。
