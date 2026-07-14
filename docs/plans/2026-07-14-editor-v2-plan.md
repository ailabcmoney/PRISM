# 剪輯台 v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 依 `docs/plans/2026-07-14-editor-v2-design.md` 改版剪輯台：疊加物收斂為文字／貼圖／特效／濾鏡四類、濾鏡升格為軌道上的塊、文字可自由定位並支援重點字、版面可拖曳調整、右欄五分頁、左欄放備選片與 AI 重新剪輯 prompt。

**Architecture:** `Clip` 改成 `segments`（video 軌）＋ `tracks[]`（泛型軌道，每條有 `kind` / `hidden` / `locked` / `items`）。所有編輯仍是純函式 reducer ＋ 快照式 undo。軌道渲染改成一支泛型 `TrackLane`，四類塊只差在塊內顯示什麼。

**Tech Stack:** 既有的 Vite + React 18 + TypeScript + CSS Modules。不新增任何套件。

## Global Constraints

- 依 `docs/plans/2026-07-14-editor-v2-design.md`；與 spec 衝突時以 spec 為準。
- 程式碼註解英文；commit message 英文、Conventional Commits。
- 不改 `backend/`、不接 API、不新增第三方套件、不寫自動化測試。
- 色值只能用 `web/src/styles/tokens.css` 的 CSS variables。accent 為紫色 `--accent`。
- 影像一律灰階 CSS 佔位，不得用 emoji 當素材縮圖、不得用 `<video>` 或外部圖檔。
- 假文中文。
- 每個 task 以 `cd web && npx tsc --noEmit && npm run build` 收尾，必須 0 error。
- 時間單位一律「成品時間軸秒數」。最短塊長 `MIN_DUR = 0.2`；吸附閾值 8px；undo 上限 50。
- 版面尺寸限制：左欄 200–420px、右欄 280–520px、時間軸 180–520px、軌道列高 36–96px。
- 需要後端契約的地方一律加註 `// TODO(api): ...`，不得假造 AI 行為。

---

### Task 1: 資料模型 v2 與假素材目錄

**Files:**
- Modify: `web/src/types/index.ts`
- Modify: `web/src/mock/assets.ts`, `web/src/mock/clips.ts`, `web/src/mock/index.ts`
- Modify: `web/src/pages/Browse/ClipList.tsx`（段落沒有 `filter` 了；總長算法不變）

**Interfaces:**
- Produces（types）：`Clip`、`VideoSegment`、`TrackKind`、`Track`、`TrackItem`、`TextItem`、`TextStyle`、`TextSpan`、`StickerItem`、`VfxItem`、`FilterItem`、`Selection`
- Produces（mock）：`STICKER_ASSETS`、`VFX_ASSETS`、`FILTER_ASSETS`、`TEXT_TEMPLATES`、`TRANSITIONS`、`FILTER_FAMILY_LABEL`、`TEMPLATE_COLOR_TAGS`、`findSticker` / `findVfx` / `findFilter` / `findTemplate`、`MOCK_CLIPS` / `clipsOf` / `findClip`

- [ ] **Step 1: 改寫 `web/src/types/index.ts`**

`Streamer` / `Session` 保留原樣，其餘全部換成：

```ts
export type Clip = {
  id: string;
  sessionId: string;
  title: string;
  coverAt: number | null; // cover frame, seconds on the finished timeline
  segments: VideoSegment[]; // the video track
  tracks: Track[]; // every other track, top-to-bottom as they stack on screen
};

export type VideoSegment = {
  id: string;
  srcStart: number;
  srcEnd: number;
  transitionOut: string | null; // transition into the next segment; null on the last
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
};

export type TrackKind = "text" | "sticker" | "vfx" | "filter";

export type Track = {
  id: string;
  kind: TrackKind;
  hidden: boolean; // eye toggle: preview skips it, data is kept
  locked: boolean; // lock toggle: its items cannot be selected, dragged or deleted
  items: TrackItem[];
};

type ItemBase = { id: string; start: number; end: number }; // finished-timeline seconds

export type TextItem = ItemBase & {
  kind: "text";
  text: string;
  x: number; // 0..100, percent of preview width (center point)
  y: number; // 0..100, percent of preview height (center point)
  style: TextStyle;
  spans: TextSpan[]; // per-sentence highlighted ranges (重點字)
};

export type TextStyle = {
  templateId: string | null; // fancy-word template; null = plain text
  fontFamily: string;
  fontSize: number;
  color: string;
  strokeWidth: number;
  strokeColor: string;
  shadow: boolean;
  align: "left" | "center" | "right";
  scale: number; // 40..150
};

export type TextSpan = { start: number; length: number; color: string };

export type StickerItem = ItemBase & {
  kind: "sticker";
  assetId: string;
  x: number;
  y: number;
  scale: number; // 40..150
};

export type VfxItem = ItemBase & { kind: "vfx"; effectId: string; intensity: number }; // 40..150
export type FilterItem = ItemBase & { kind: "filter"; filterId: string };

export type TrackItem = TextItem | StickerItem | VfxItem | FilterItem;

export type Selection = { trackId: string; itemId: string } | { trackId: "video"; itemId: string };

/** Asset catalogs. */
export type StickerAsset = { id: string; name: string; category: string };
export type VfxAsset = { id: string; name: string; category: string };
export type FilterAsset = {
  id: string;
  family: string;
  name: string;
  vf: string; // ffmpeg filter string, for the backend
  cssFilter: string; // preview approximation
  tint: string;
};
export type TextTemplate = { id: string; name: string; family: string; colorTag: string };
```

註：`Selection` 統一成 `{trackId, itemId}`；影片段落的 `trackId` 固定是字串 `"video"`。

- [ ] **Step 2: 改寫 `web/src/mock/assets.ts`**

保留現有的 `FILTER_ASSETS`（10 支，含 `vf` / `cssFilter` / `tint`）與 `FILTER_FAMILY_LABEL`、`TRANSITIONS`，
把原本的 `FX_ASSETS`（特效字）改名為 `TEXT_TEMPLATES` 並加上 `colorTag`，另新增 `VFX_ASSETS`（畫面特效）。

```ts
// TODO(api): replace with GET /catalog (dcut) — effects/filters; thumbnails are not in the contract yet

/** Fancy-word templates. Was dcut's "特效字" catalog — now a text style, not a track item. */
export const TEXT_TEMPLATES: TextTemplate[] = [
  { id: "baofxiao-01-slam", name: "爆笑大字報·砸落", family: "baofxiao", colorTag: "暖色" },
  { id: "baofxiao-02-bounce", name: "爆笑大字報·彈跳", family: "baofxiao", colorTag: "暖色" },
  { id: "baochong-01-count", name: "暴衝計數·連擊數字", family: "baochong", colorTag: "螢光" },
  { id: "baochong-03-rocket", name: "暴衝計數·火箭噴發", family: "baochong", colorTag: "螢光" },
  { id: "jingxia-01-zoom", name: "驚嚇衝擊·爆縮", family: "jingxia", colorTag: "冷色" },
  { id: "jingxia-05-glitch", name: "驚嚇衝擊·雜訊", family: "jingxia", colorTag: "冷色" },
  { id: "jinju-02-fadeout", name: "金句抽暗·壓暗", family: "jinju", colorTag: "黑白" },
  { id: "jinju-06-typewriter", name: "金句抽暗·打字機", family: "jinju", colorTag: "黑白" },
  { id: "chaofeng-03-strike", name: "嘲諷吐槽·刪除線", family: "chaofeng", colorTag: "黑白" },
  { id: "chaofeng-08-stamp", name: "嘲諷吐槽·蓋章", family: "chaofeng", colorTag: "暖色" },
  { id: "ktv-01-wipe", name: "KTV逐字·掃色", family: "ktv", colorTag: "螢光" },
  { id: "ktv-06-ktvball", name: "KTV逐字·卡拉球跳", family: "ktv", colorTag: "螢光" },
  { id: "retie-02-flame", name: "熱血賽事·火焰", family: "retie", colorTag: "暖色" },
  { id: "retie-05-speedline", name: "熱血賽事·速度線", family: "retie", colorTag: "冷色" },
  { id: "biaoti-01-slide", name: "開場標題·滑入", family: "biaoti", colorTag: "冷色" },
  { id: "biaoti-04-split", name: "開場標題·分割", family: "biaoti", colorTag: "黑白" },
  { id: "ganga-02-crow", name: "尷尬冷場·烏鴉飛過", family: "ganga", colorTag: "黑白" },
  { id: "xuannian-03-countdown", name: "懸念倒數·倒數", family: "xuannian", colorTag: "冷色" },
];

export const TEMPLATE_COLOR_TAGS = ["全部", "暖色", "冷色", "螢光", "黑白"];

// TODO(api): no screen-effect catalog exists in dcut or ailab — backend contract needed
export const VFX_ASSETS: VfxAsset[] = [
  { id: "vfx-shake", name: "震屏", category: "節奏" },
  { id: "vfx-zoompunch", name: "推鏡衝擊", category: "節奏" },
  { id: "vfx-speedline", name: "速度線", category: "節奏" },
  { id: "vfx-flash", name: "閃光", category: "光效" },
  { id: "vfx-lightleak", name: "漏光", category: "光效" },
  { id: "vfx-bloom", name: "光暈", category: "光效" },
  { id: "vfx-glitch", name: "故障雜訊", category: "數位" },
  { id: "vfx-scanline", name: "掃描線", category: "數位" },
  { id: "vfx-pixelate", name: "馬賽克", category: "數位" },
  { id: "vfx-particle", name: "粒子", category: "粒子" },
  { id: "vfx-confetti", name: "彩帶", category: "粒子" },
  { id: "vfx-sparkle", name: "閃亮碎片", category: "粒子" },
];

export const findTemplate = (id: string) => TEXT_TEMPLATES.find((t) => t.id === id);
export const findVfx = (id: string) => VFX_ASSETS.find((v) => v.id === id);
```

`STICKER_ASSETS` 沿用現有 12 筆。移除舊的 `FX_ASSETS` / `FX_FAMILY_LABEL` / `findFx`。

- [ ] **Step 3: 改寫 `web/src/mock/clips.ts`**

每支備選片產生：`segments`（3–5 段，帶 `transitionOut`）＋ 四條軌道（文字／貼圖／特效／濾鏡各一條）。
文字的 `x`/`y` 要讓三種語感都出現：底部字幕（`y ≈ 82`）、頂部大字幕（`y ≈ 12`，第一句）、
飄浮花字（`x`/`y` 隨段落變化，帶 `templateId`）。至少一句要有 `spans`（重點字）示範。
濾鏡軌的塊與段落對齊（每段一塊）。特效軌 2–3 塊。貼圖軌 2–3 塊。

段落不再有 `filter` 欄位；`coverAt` 預設 `null`。

- [ ] **Step 4: `web/src/mock/index.ts` 更新匯出面**

匯出：`MOCK_STREAMERS` / `genLiveId` / `MOCK_SESSIONS` / `sessionsOf` / `findSession` / `MOCK_CLIPS` / `clipsOf` / `findClip` / `STICKER_ASSETS` / `VFX_ASSETS` / `FILTER_ASSETS` / `TEXT_TEMPLATES` / `TEMPLATE_COLOR_TAGS` / `FILTER_FAMILY_LABEL` / `TRANSITIONS` / `findSticker` / `findVfx` / `findFilter` / `findTemplate`。

- [ ] **Step 5: `ClipList.tsx` 適配**

總長仍是 `segments.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0)`；`topScore` 不變。若有引用 `segment.filter` 則移除。

- [ ] **Step 6: 型別檢查**

Run: `cd web && npx tsc --noEmit`
Expected: 只剩 `src/pages/Editor/` 的 error（舊剪輯台仍用舊模型，後續 task 收拾）；`src/types` / `src/mock` / `src/pages/Browse` 必須 0 error。

- [ ] **Step 7: Commit**

```bash
git add web/src/types web/src/mock web/src/pages/Browse/ClipList.tsx
git commit -m "refactor(web): model overlays as generic tracks with filter items"
```

---

### Task 2: reducer v2 與衍生計算

**Files:**
- Modify: `web/src/pages/Editor/state/editorReducer.ts`, `web/src/pages/Editor/state/derive.ts`
- `web/src/pages/Editor/state/history.ts` 不動

**Interfaces:**
- Produces（derive）：`segDur` / `segLayout` / `totalDur` / `segAt`（不變）＋ `itemsAt(clip, t): {track: Track; item: TrackItem}[]`（略過 `hidden` 軌）、`activeFilter(clip, t): FilterItem | undefined`、`findItem(clip, sel): TrackItem | undefined`、`trackOf(clip, itemId): Track | undefined`
- Produces（reducer）：`editorReducer(clip, action)`、`EditorAction`、`MIN_DUR`

`EditorAction` 完整清單：

```ts
export type EditorAction =
  // items (generic across all four kinds)
  | { type: "moveItems"; selection: Selection[]; deltaSec: number }
  | { type: "resizeItem"; sel: Selection; edge: "start" | "end"; timeSec: number }
  | { type: "deleteSelection"; selection: Selection[] }
  | { type: "moveItemToTrack"; sel: Selection; toTrackId: string }
  | { type: "addItem"; trackKind: TrackKind; assetId: string; start: number }
  // text
  | { type: "setTextContent"; sel: Selection; text: string }
  | { type: "setTextStyle"; sel: Selection; patch: Partial<TextStyle> }
  | { type: "setTextPosition"; sel: Selection; x: number; y: number }
  | { type: "addSpan"; sel: Selection; span: TextSpan }
  | { type: "clearSpans"; sel: Selection }
  | { type: "applyStyleToTrack"; trackId: string; style: TextStyle }
  // sticker / vfx / filter
  | { type: "setStickerPosition"; sel: Selection; x: number; y: number }
  | { type: "setStickerScale"; sel: Selection; scale: number }
  | { type: "setVfxIntensity"; sel: Selection; intensity: number }
  | { type: "setFilterAsset"; sel: Selection; filterId: string }
  // video segments
  | { type: "resizeSegment"; segId: string; edge: "start" | "end"; deltaSec: number }
  | { type: "reorderSegment"; segId: string; toIndex: number }
  | { type: "setTransition"; segId: string; transition: string }
  | { type: "setCover"; at: number | null }
  // tracks
  | { type: "addTrack"; kind: TrackKind }
  | { type: "removeTrack"; trackId: string }
  | { type: "toggleTrackHidden"; trackId: string }
  | { type: "toggleTrackLocked"; trackId: string };
```

- [ ] **Step 1: 改寫 `derive.ts`**

```ts
import type { Clip, FilterItem, Selection, Track, TrackItem, VideoSegment } from "../../../types";

export const segDur = (s: VideoSegment) => s.srcEnd - s.srcStart;

export function segLayout(clip: Clip): { seg: VideoSegment; start: number; end: number }[] {
  let acc = 0;
  return clip.segments.map((seg) => {
    const start = acc;
    acc += segDur(seg);
    return { seg, start, end: acc };
  });
}

export const totalDur = (clip: Clip) => clip.segments.reduce((a, s) => a + segDur(s), 0);

export const segAt = (clip: Clip, t: number) =>
  segLayout(clip).find((l) => t >= l.start && t < l.end)?.seg;

const overlaps = (i: TrackItem, t: number) => t >= i.start && t < i.end;

/** Items visible at time t. Hidden tracks are skipped — that is what the eye toggle means. */
export function itemsAt(clip: Clip, t: number): { track: Track; item: TrackItem }[] {
  return clip.tracks
    .filter((tr) => !tr.hidden)
    .flatMap((tr) => tr.items.filter((i) => overlaps(i, t)).map((item) => ({ track: tr, item })));
}

/** The filter in force at time t. Later tracks win when two filter blocks overlap. */
export function activeFilter(clip: Clip, t: number): FilterItem | undefined {
  const hits = itemsAt(clip, t)
    .map((x) => x.item)
    .filter((i): i is FilterItem => i.kind === "filter");
  return hits[hits.length - 1];
}

export const trackOf = (clip: Clip, itemId: string) =>
  clip.tracks.find((tr) => tr.items.some((i) => i.id === itemId));

export function findItem(clip: Clip, sel: Selection): TrackItem | undefined {
  return clip.tracks.find((tr) => tr.id === sel.trackId)?.items.find((i) => i.id === sel.itemId);
}
```

- [ ] **Step 2: 改寫 `editorReducer.ts`**

規則（全部在 reducer 內處理，UI 不重複做）：
- 鎖定的軌道：`moveItems` / `resizeItem` / `deleteSelection` / `moveItemToTrack` 一律跳過其上的 item。
- 塊不得短於 `MIN_DUR`、不得超出 `[0, totalDur]`。
- `addItem`：依 `trackKind` 找**第一條**該類軌（沒有就先建一條），新塊預設長 2 秒，內容：
  `text` → `{text: "新文字", x: 50, y: 50, style: DEFAULT_TEXT_STYLE, spans: []}`；
  `sticker` → `{assetId, x: 50, y: 50, scale: 100}`；`vfx` → `{effectId: assetId, intensity: 100}`；
  `filter` → `{filterId: assetId}`。
- `moveItemToTrack`：只允許同 `kind` 的軌之間搬移。
- `deleteSelection`：`trackId === "video"` 的選取代表段落，至少保留一段；刪段後成品變短，
  超出新總長的塊 `end` 夾到新總長、`start` 已超出者刪除、短於 `MIN_DUR` 者刪除。
- `removeTrack`：同 `kind` 至少保留一條。
- `addSpan`：新 span 與既有 span 重疊時，先移除被覆蓋的部分（簡化：直接移除所有與新範圍相交的舊 span）。
- `setCover`：寫入 `clip.coverAt`。

- [ ] **Step 3: 型別檢查**

Run: `cd web && npx tsc --noEmit`
Expected: `src/pages/Editor/state/` 0 error（其餘 Editor 檔案仍報錯，屬預期）。

- [ ] **Step 4: Commit**

```bash
git add web/src/pages/Editor/state
git commit -m "feat(web): rewrite editor reducer for generic tracks, spans and cover"
```

---

### Task 3: 可調版面骨架、頂欄、RWD

**Files:**
- Create: `web/src/pages/Editor/layout/useResizableLayout.ts`, `web/src/pages/Editor/layout/Splitter.tsx`, `web/src/pages/Editor/layout/Splitter.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`, `web/src/pages/Editor/EditorPage.module.css`, `web/src/pages/Editor/TopBar.tsx`, `web/src/pages/Editor/TopBar.module.css`
- Modify: `web/src/pages/Editor/state/useEditorState.ts`（配合新 `Selection` / `dispatch`）

**Interfaces:**
- Produces：`useResizableLayout()` 回 `{ leftW, rightW, timelineH, onDragLeft, onDragRight, onDragTimeline }`；`<Splitter orientation="vertical"|"horizontal" onDrag={(deltaPx) => void} />`

- [ ] **Step 1: `useResizableLayout.ts`**

三個尺寸的 state 與夾取範圍：左欄 200–420（預設 280）、右欄 280–520（預設 344）、時間軸 180–520（預設 280）。
拖曳用 pointer 事件：`onPointerDown` 記錄起點與起始尺寸，`pointermove` 算 delta，`pointerup` 結束；
拖曳期間 `document.body.style.cursor` 設成對應游標，結束還原。

- [ ] **Step 2: `Splitter.tsx` / CSS**

垂直分隔線寬 6px（`cursor: col-resize`）、水平分隔線高 6px（`cursor: row-resize`），
hover / 拖曳中背景 `var(--accent-40)`，平時透明。

- [ ] **Step 3: `TopBar.tsx` 改寫**

移除 🎬 icon 與「高光剪輯台」與「🎲 重骰」與備選片切換器（切換器搬去左欄）。
剩下：左側「編輯影片 · {clip.title}」（`clip.title` 過長 ellipsis），右側「完成 · 輸出 9:16 ›」。
props 改成 `{ clipTitle: string }`。

- [ ] **Step 4: `EditorPage.tsx` / CSS 改寫**

版面：`.workspace` 用 `display: flex`，左欄寬 `leftW`、右欄寬 `rightW`，中間 `flex: 1; min-width: 0`；
左右欄與中央之間各放一個 `<Splitter orientation="vertical">`；工作區與時間軸之間放 `<Splitter orientation="horizontal">`。
時間軸高度 `timelineH`。

RWD：`.page` 設 `min-width: 0`；所有欄位加 `min-width: 0`；視窗寬 < 1100px 時（用 `matchMedia` 或 CSS
`@media (max-width: 1100px)`）左欄收合成 44px 的窄條，點一下展開為浮層（`position: absolute`，蓋在中央上方）。

- [ ] **Step 5: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/Editor
git commit -m "feat(web): make editor panes resizable and simplify top bar"
```

---

### Task 4: 左欄（備選片切換 ＋ AI 重新剪輯 prompt）

**Files:**
- Create: `web/src/pages/Editor/left/LeftPanel.tsx`, `web/src/pages/Editor/left/LeftPanel.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Produces：`<LeftPanel clips clipId onSelectClip />`

- [ ] **Step 1: `LeftPanel.tsx`**

三塊，由上到下：
1. 小標「備選影片」＋ 直向清單。每列：✨ ＋ 標題 ＋「N 段 · 約 mm:ss」；選中該列時紫底紫邊。
2. 小標「AI 重新剪輯」＋ `<textarea>`（4 行，placeholder：`描述你想要的剪法，例如：多留抖內爆點、節奏再快一點`）。
3. 主要按鈕「AI 重新剪輯」（紫底白字，滿寬）。按下後把按鈕改成 disabled ＋ 文字「等待後端…」，
   3 秒後還原，並在下方顯示灰字「後端尚未提供重新剪輯的 API」。**不得假造重新剪輯的結果。**

```tsx
// TODO(api): POST /api/clips/{id}/recut { prompt } — contract not defined yet; this button is a placeholder
```

- [ ] **Step 2: 接進 `EditorPage.tsx` 左欄**

- [ ] **Step 3: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add left panel with clip switcher and recut prompt"
```

---

### Task 5: 時間軸 v2（泛型軌道、控制鈕、播放頭貫穿、列高可拖）

**Files:**
- Rewrite: `web/src/pages/Editor/timeline/Timeline.tsx`, `Timeline.module.css`
- Create: `web/src/pages/Editor/timeline/TrackLane.tsx`, `web/src/pages/Editor/timeline/TrackHead.tsx`
- Delete: `web/src/pages/Editor/timeline/TextTrack.tsx`, `StickerTrack.tsx`, `VfxTrack.tsx`
- Keep: `VideoTrack.tsx`（改用新 `Selection`）、`geometry.ts`、`useTimelineView.ts`

**Interfaces:**
- Produces：`<TrackHead track|"video" … />`（左側控制鈕）、`<TrackLane track view width selection … />`（泛型軌道區）

- [ ] **Step 1: `TrackHead.tsx`**

左側每條軌一格，內容：軌道 icon（`video` 🎬 / `text` 🅣 / `sticker` 🖼 / `vfx` ✨ / `filter` 🎨）＋
控制鈕：👁（`toggleTrackHidden`）、🔒（`toggleTrackLocked`）、＋（`addTrack` 同 kind）、✕（`removeTrack`，同 kind 只剩一條時不顯示）。
`video` 軌的控制鈕改成：🎬 icon ＋「設為封面」鈕（`setCover(playhead)`），無眼睛／鎖／增刪。
每個 icon 都要有 `title` 屬性（tooltip）：`影片` / `文字` / `貼圖` / `特效` / `濾鏡` / `顯示或隱藏` / `鎖定` / `新增同類軌` / `刪除此軌` / `以目前畫面設為封面`。
隱藏的軌整列 `opacity: .45`；鎖定的軌顯示鎖頭為 accent 色。

- [ ] **Step 2: `TrackLane.tsx`**

一支泛型軌道：`track.items.map(item => <div className={block}>)`，塊內顯示：
- `text` → `item.text`
- `sticker` → 素材名（`findSticker`）
- `vfx` → 素材名（`findVfx`）
- `filter` → 濾鏡名（`findFilter`）

塊左右各一個 8px 的拉伸 handle。`track.locked` 時：整條軌 `pointer-events: none`、塊 `opacity: .6`。
drop target：接受 `ASSET_MIME` 的 drop，且 payload 的 `kind` 必須等於 `track.kind`，否則忽略。

- [ ] **Step 3: `Timeline.tsx` 重寫**

- 工具列：縮小／倍率／放大／全片、↺ ↻、🗑（刪除選中）、右側成品長度與視窗範圍、操作提示。
  另加一個「軌道高度」滑桿（36–96px）。
- 左欄（軌道名欄）固定寬 132px，逐列渲染 `<TrackHead>`：先 `video`，再 `clip.tracks` 依序。
- 右側 `.lanes`：ruler ＋ `<VideoTrack>` ＋ 每條 `<TrackLane>`；列高吃 `trackH` state。
- **播放頭**：`position: absolute; top: 0; bottom: 0` 於 `.lanes` 容器內，`z-index` 高於所有軌道，
  必須從 ruler 貫穿到最後一條軌的底部（目前的 bug 是它只覆蓋部分高度）。
- `.lanes` 內部垂直捲動時播放頭要跟著（放在同一個捲動容器內）。

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add -A web/src/pages/Editor/timeline
git commit -m "feat(web): rebuild timeline with generic lanes, track controls and full-height playhead"
```

---

### Task 6: 拖曳手感

**Files:**
- Modify: `web/src/pages/Editor/timeline/useDragEdit.ts`, `Track.module.css`, `Timeline.tsx`

- [ ] **Step 1: 吸附輔助線**

`useDragEdit` 回傳新增 `snapLineT: number | null` —— 拖曳中若當前吸附到某個時間點（播放頭或段落邊界），
回那個時間；`Timeline` 依它在 `.lanes` 畫一條 `1px` 的 accent 色虛線（貫穿全高）。

- [ ] **Step 2: 拖曳中的時間 tooltip**

拖曳中在游標上方顯示 `mm:ss.s`（該塊的新起點），用 `.lanes` 內的絕對定位小標籤。

- [ ] **Step 3: handle 加寬與 hover 高亮**

拉伸 handle 寬度 6px → 8px；`:hover` 時整條 handle 顯示 accent 半透明背景。

- [ ] **Step 4: 鎖定軌不回應**

`TrackLane` 在 `track.locked` 時不掛任何 pointer / drop handler。

- [ ] **Step 5: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/Editor/timeline
git commit -m "feat(web): add snap guides, drag tooltip and wider resize handles"
```

---

### Task 7: 自製 Select ＋ 搜尋框 ＋ 素材縮圖

**Files:**
- Create: `web/src/components/Select.tsx`, `web/src/components/Select.module.css`
- Create: `web/src/components/SearchInput.tsx`, `web/src/components/SearchInput.module.css`
- Create: `web/src/components/AssetThumb.tsx`, `web/src/components/AssetThumb.module.css`

**Interfaces:**
- Produces：
  - `<Select value options={{value,label}[]} onChange placeholder? />` — 按鈕 ＋ 彈出清單，箭頭貼右緣，
    清單樣式與輸入框一致（`--input-bg` 底、`--border-control` 邊、`--accent` 選中）。支援鍵盤上下與 Esc、
    點外部關閉。**不得使用原生 `<select>`**。
  - `<SearchInput value onChange placeholder />` — 帶放大鏡 icon 與清除鈕。
  - `<AssetThumb label />` — 灰階條紋佔位方塊（不用 emoji），`aspect-ratio: 1`，中央一個以 CSS 畫的抽象圖形。
    `// TODO(api): asset thumbnails are not in the catalog contract yet`

- [ ] **Step 1–3: 三支 component ＋ CSS**

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/components
git commit -m "feat(web): add custom select, search input and asset thumbnail"
```

---

### Task 8: 右欄五分頁

**Files:**
- Delete: `web/src/pages/Editor/inspector/InspectorPanel.tsx`（重寫）、`FilterChips.tsx`、`TextList.tsx`、`TextStyleForm.tsx`
- Delete: `web/src/pages/Editor/library/AssetLibrary.tsx` ＋ CSS（素材庫搬進右欄）
- Create: `web/src/pages/Editor/inspector/InspectorPanel.tsx` ＋ CSS、`TextTab.tsx`、`StyleTab.tsx`、`StickerTab.tsx`、`FilterTab.tsx`、`VfxTab.tsx`

**Interfaces:**
- Produces：`<InspectorPanel clip selection playhead onDispatch onSelect />`

- [ ] **Step 1: `InspectorPanel`**

頂部 nav：`文字 / 樣式 / 貼圖 / 濾鏡 / 特效` 五個小分頁（等寬、選中紫字紫底線）。
選取變化時自動切分頁：選中 `text` → 文字分頁；`sticker` → 貼圖；`vfx` → 特效；`filter` → 濾鏡。

- [ ] **Step 2: `TextTab`（文字）**

- 所有文字（跨所有文字軌）依 `start` 排序，每列：時間碼 ＋ 可編輯的 `<input>`。
- 選中的那一列展開「重點字」區：一個唯讀的文字預覽（把 `spans` 上色顯示）、
  一組顏色按鈕（6 色）、以及「把選取的字設為重點字」的按鈕 —— 使用 `<input>` 的 `selectionStart` /
  `selectionEnd` 取得字元範圍，`dispatch({type: "addSpan", sel, span: {start, length, color}})`；
  另有「清除重點字」（`clearSpans`）。

- [ ] **Step 3: `StyleTab`（樣式）**

選中文字的樣式。由上到下：
- **花字模板**：`<SearchInput>` ＋ 顏色分類 chips（`TEMPLATE_COLOR_TAGS`）＋ 模板 grid（`<AssetThumb>` ＋ 名稱）；
  點一下套用 `setTextStyle({templateId})`；另有「無模板」選項（`templateId: null`）。
- 字型（`<Select>`）、字級、顏色、描邊粗細＋顏色、陰影、對齊（`<Select>`）、大小。
- 位置 `x` / `y` 數值滑桿（0–100）。
- 「套用到整軌」。

- [ ] **Step 4: `StickerTab` / `VfxTab`**

各自：`<SearchInput>` ＋ 分類 chips ＋ 素材 grid（`<AssetThumb>`，`draggable`，`dataTransfer` 帶
`ASSET_MIME` = `{"kind":"sticker"|"vfx","id":"…"}`）。
若目前選中的是同類的塊，grid 上方多一區「選中的貼圖／特效」屬性：貼圖 → `x` / `y` / `scale`；
特效 → `intensity`。

- [ ] **Step 5: `FilterTab`**

家族 `<Select>` ＋ 濾鏡 grid（`draggable`，`ASSET_MIME` `{"kind":"filter","id":"…"}`）。
若選中的是濾鏡塊，點 grid 直接 `setFilterAsset`。另有轉場區：若選中影片段落且非最後一段，
顯示轉場 `<Select>`（`TRANSITIONS`）。

- [ ] **Step 6: `EditorPage` 接上（左欄不再有素材庫）**

- [ ] **Step 7: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add -A web/src/pages/Editor
git commit -m "feat(web): rebuild right panel as five asset and property tabs"
```

---

### Task 9: 預覽 v2（新模型 ＋ 直接拖動定位）

**Files:**
- Modify: `web/src/pages/Editor/Preview.tsx`, `Preview.module.css`

- [ ] **Step 1: 依新模型合成**

- 濾鏡：`activeFilter(clip, playhead)` → `cssFilter` ＋ `tint` 套在底層佔位（overlay 仍在濾鏡層之外）。
- 文字：`itemsAt` 取出 `text` 塊，依 `x`/`y` 絕對定位（`transform: translate(-50%,-50%)`），
  套 `style`（字型／字級／顏色／描邊／陰影／對齊／`scale`），並依 `spans` 把指定字元範圍換色
  （把 `text` 依 span 切成多段 `<span>`）。`templateId` 有值時加一個模板的視覺標記（描邊加粗 ＋ 名稱 tooltip）。
- 貼圖：`itemsAt` 的 `sticker` 塊 → `<AssetThumb>` 大小 `64px * scale/100`，依 `x`/`y` 定位。
- 特效：`itemsAt` 的 `vfx` 塊 → 畫面角落顯示一個小標籤（名稱 ＋ 強度），本版不做真實視覺特效。
- `hidden` 的軌一律不畫（`itemsAt` 已處理）。

- [ ] **Step 2: 預覽區直接拖動**

文字與貼圖塊可用 pointer 拖動：`onPointerDown` 記錄起點與該塊的 `x`/`y`，
`pointermove` 依預覽框的 `getBoundingClientRect()` 換算百分比，
dispatch `setTextPosition` / `setStickerPosition`（夾在 0–100）。拖曳時同步 `select` 該塊。
鎖定軌上的塊不可拖。

- [ ] **Step 3: 封面標記**

若 `clip.coverAt !== null` 且播放頭在該時間點附近（±0.1s），預覽右上顯示「封面」小標。

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/Editor/Preview.tsx web/src/pages/Editor/Preview.module.css
git commit -m "feat(web): compose preview from tracks and allow direct positioning"
```

---

### Task 10: 收尾

**Files:**
- Modify: `README.md`
- Create: `docs/plans/backend-requests.md`（後端需求清單）

- [ ] **Step 1: 後端需求清單**

`docs/plans/backend-requests.md`（此檔在 `.gitignore` 的 `docs/` 下，不會進版控 —— 只作為給後端的說明稿）：
1. `POST /api/clips/{id}/recut { prompt }`。
2. 素材目錄需回傳縮圖 URL（貼圖／花字模板／畫面特效）。
3. 畫面特效目錄（dcut／ailab 皆無）。
4. 濾鏡若為「有起訖時間的塊」，dcut 的 EDL（濾鏡掛段落）需調整。

- [ ] **Step 2: README 前端段落更新**

改寫剪輯台的描述：四類疊加物（文字／貼圖／特效／濾鏡）、可調版面、右欄五分頁、undo/redo。

- [ ] **Step 3: 全面型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: describe the v2 editor in the readme"
```

---

## 完成條件（使用者在瀏覽器手動驗證）

1. 拖左欄／右欄／時間軸的分隔線都能改尺寸，且有最小值不會拖爛。
2. 軌道高度滑桿有效；播放頭從 ruler 貫穿到最後一條軌底部。
3. 軌道左側：眼睛可隱藏（預覽不畫）、鎖頭可鎖（塊不可選不可拖）、＋可增軌、✕可刪軌；
   video 軌可「設為封面」。所有 icon 有 tooltip。
4. 右欄五分頁可切換；選中塊時自動跳到對應分頁。
5. 貼圖／特效／花字模板都有搜尋框；花字模板另有顏色分類。
6. 從右欄拖素材進對應軌道（拖錯軌無效）。
7. 文字分頁可改字、選取字元後可設為重點字（預覽上該幾個字變色）。
8. 預覽區可直接拖動文字與貼圖定位。
9. 所有下拉選單都是自製樣式（箭頭貼右緣、選單樣式一致），沒有原生 `<select>` 的預設外觀。
10. 1280 / 1440 / 1680 三個寬度下版面不爆、不出現水平捲軸。
11. undo/redo、快捷鍵、播放仍正常。
