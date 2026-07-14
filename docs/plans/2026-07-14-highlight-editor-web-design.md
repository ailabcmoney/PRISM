# 高光剪輯台 Web 前端切版 — 設計文件

日期：2026-07-14
範圍：`web/`（純前端切版，不接後端）

## 目標

把 `AWS-hackthon/docs/design/highlight-editor-handoff/高光剪輯台.dc.html` 的 hifi 設計稿，
與 `ailab-hackathon/web` 的資料結構（主播 → 場次 → 精華片）整合成一版 React 實作。
本階段全部使用假資料與佔位圖，不接 API；所有未來需要接 API 的資料源在程式碼中以註解標註。

## 決策紀錄

| 決策 | 結果 |
|---|---|
| 畫面範圍 | 入口頁（主播/場次/備選片）＋ 剪輯台，共兩個 route |
| 進入剪輯台的路徑 | 主播 → 場次（直播原檔）→ 已生成的備選影片 → 剪輯台 |
| 設計稿的「三切角」 | 拿掉。頂欄切換器改為「這場的 N 支備選片」，標籤用 AI 生成標題 |
| 色系 | 單一固定紫色 `#a855f7`，取代設計稿的 per-角色多色系 |
| Stack | Vite + React + TypeScript + React Router + CSS Modules |
| 字型 | Google Fonts（Noto Sans TC、JetBrains Mono）—— 外部 CDN，已取得同意 |

## Stack 與檔案結構

```
web/
├── index.html
├── package.json
├── vite.config.ts
└── src/
    ├── main.tsx
    ├── App.tsx                     # route 掛載
    ├── styles/tokens.css           # 設計 token；唯一色值來源
    ├── mock/
    │   ├── streamers.ts            # 主播（含 7 位數 ID 生成）
    │   ├── sessions.ts             # 場次＝直播原檔
    │   ├── clips.ts                # 備選片 + 段落
    │   └── assets.ts               # 素材庫：特效字 / 濾鏡 / 貼圖 / BGM
    ├── types/index.ts              # Streamer / Session / Clip / Segment
    ├── components/
    │   ├── Avatar.tsx              # 灰階預設貼圖頭像
    │   └── VideoPlaceholder.tsx    # 條紋 div + 播放鍵 icon
    ├── pages/Browse/               # 入口頁
    └── pages/Editor/               # 剪輯台（5 個區塊 component + useEditorState）
```

四支 mock 檔各自標註未來的 API endpoint，註解以英文撰寫：

```ts
// TODO(api): replace with GET /api/streamers — mock data until the contract lands
```

## 路由

- `/` — 入口頁
- `/editor/:sessionId/:clipId` — 剪輯台

## 資料模型

```ts
type Streamer = {
  id: string;          // 7-digit numeric, per 浪 live rule: str(uuid.int)[:7]
  name: string;
  contract: "簽約" | "非簽約";
  rookie: boolean;
  skills: string[];
};

type Session = {           // 直播原檔
  id: string;
  streamerId: string;
  title: string;
  durationSec: number;
  commentCount: number;
  giftCount: number;
  highlightCount: number;
};

type Clip = {              // 備選片
  id: string;
  sessionId: string;
  title: string;           // AI 生成標題（假文）
  segments: Segment[];
};

type Segment = {
  id: string;
  tag: string;
  punch: string;           // 特效大字內容
  dur: number;             // 秒
  subtitle: string;
  effect: string;          // 特效字模板名
  filter: string;          // 濾鏡名
  dx: number; dy: number; scale: number;   // 特效字位置與大小
  score: number;           // AI 高光分數
  signalLabel: string;     // 主導訊號
  trigUser: string; trigText: string;      // 觸發此高光的留言
};
```

假資料規模：6 位主播、每位 2–3 場、每場 3 支備選片、每支 3–5 段。
文字全部使用中文假文（沿用設計稿語感），不用 lorem ipsum。

## 入口頁 `/`

頂欄 58px，其下三欄。

**左欄・主播（288px）**：搜尋框 ＋ 主播卡列表。每張卡含
40×40 灰階預設貼圖頭像（`#1c2133` 底 ＋ `#4c5468` 人形 SVG，不外連圖檔）、
名字、7 位數 ID（等寬字 `#7c8598`）、標籤 chips（簽約／萌新／技能）。

**中欄・場次（320px）**：選中主播的直播原檔列表。每張卡含
16:9 佔位（`#171a24` 底 ＋ 45° 條紋 `repeating-linear-gradient` ＋ 正中播放鍵 icon）、
標題、時長、留言數、打賞數。

**右欄・備選片（flex:1）**：選中場次的 3 支備選片，格狀排列。每張卡含
9:16 佔位（同上）、AI 標題、時長、段數、高光分數。點擊 → `/editor/:sessionId/:clipId`。

未選主播／場次時，中欄與右欄顯示空狀態文字。

## 剪輯台 `/editor/:sessionId/:clipId`

版面照設計稿還原：頂欄 58px、左 236px、中央 flex、右 344px、底部時間軸 250px。
各區的尺寸、間距、圓角、陰影、動畫依 handoff README 的規格，僅以下三處變更。

### 變更 1：切角 → 備選片

頂欄中央分段切換器與左側 bin 都改為「這場的 3 支備選片」，顯示 AI 生成標題，
emoji 統一為 ✨。切換備選片時 `selId` 重設為該片首段、`playhead` 歸零。
左側 bin 卡片結構不變（方塊 icon、標題、「N 段 · 約 mm:ss」、勾勾、進度條）。

左側下半的「來源直播」四列數據（時長／留言／打賞／高光段）改讀當前 `Session`。

### 變更 2：全域紫色

設計稿所有 `hexA(切角色, α)` 的衍生色改吃單一 accent `#a855f7`。
`tokens.css` 預先算好透明度階：`--accent-07 / -10 / -16 / -24 / -28 / -40 / -55`，
component 直接引用，不在 runtime 計算 rgba。
主要按鈕（完成·輸出）與播放鈕的文字色由 `#04121a` 改為 `#fff`（正紫上的對比）。

### 變更 3：影像佔位

中央 9:16 預覽框不是 `<video>`，而是 `VideoPlaceholder`（條紋 div ＋ 播放鍵 icon），
與入口頁共用同一個 component。濾鏡的 CSS filter 與 tint overlay 照樣套用在此 div 上，
切換濾鏡仍可見畫面變化。

### 保留的互動（純前端狀態，無 API）

- 播放：`setInterval` 80ms，`playhead += 0.08`；播放頭掃過哪段即選中該段；到總長歸零循環；unmount 時清除。
- 選段：點時間軸 clip。
- 即時編輯（僅影響當前段）：字幕 input、特效字 select、濾鏡 select、dx/dy/scale 三滑桿。
  特效字與濾鏡清單來自 `mock/assets.ts`。
- 刪段：至少保留一段；刪除後選中前一段。
- 重骰：重新指派當前備選片所有段的特效字與濾鏡。
- 動畫：LIVE 紅點 `blink`、彈幕 `floatUp`、特效字 `popIn`、播放頭 `phPulse`、濾鏡 `transition .25s`。

### 狀態

集中在 `pages/Editor/useEditorState.ts`：`clipId` / `selId` / `playing` / `playhead` / `data`。
衍生值（總長、每段 left%/width%、播放頭%、時間碼、ruler ticks）每次 render 計算。

## 不做（YAGNI）

- 「完成 · 輸出 9:16」按鈕存在但不接行為
- 發布中心、上傳流程
- 時間軸拖拉調整段落長度
- 任何 API 串接

## 品質門檻

依專案規範：宣稱完成前必須在瀏覽器實際開啟兩個畫面確認渲染結果。
