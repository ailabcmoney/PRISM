# 剪輯台四軌時間軸編輯器 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `web/` 的剪輯台從「單軌 clip ＋ 訊號軌 ＋ 屬性面板」改成四軌（`video` / `word` / `sticker` / `VFX`）可縮放、可拖拉編輯的剪輯器，左欄素材庫、右欄濾鏡 chips ＋ 文字分頁面板。

**Architecture:** 資料模型改以「成品時間軸秒數」為基準。所有編輯操作寫成純函式 reducer（對齊 dcut 的 EDL ops），undo/redo 用整份 `Clip` 的快照堆疊。時間軸四軌共用同一個縮放視窗與 `pxPerSec`，拖拉互動集中在一支 hook。

**Tech Stack:** 既有的 Vite + React 18 + TypeScript + react-router-dom + CSS Modules。不新增任何套件。

## Global Constraints

- 依 `docs/plans/2026-07-14-editor-multitrack-design.md` 實作；與 spec 衝突時以 spec 為準。
- 程式碼註解一律英文。commit message 一律英文，Conventional Commits 格式。
- 不修改 `backend/`。不接任何 API。不新增第三方套件。
- 影像一律用 `VideoPlaceholder` / 灰階佔位，不得使用 `<video>` 或外部圖檔。
- 色值只能引用 `web/src/styles/tokens.css` 的 CSS variables，不得寫死色碼。accent 為紫色 `--accent`。
- 假文一律中文，不用 lorem ipsum。
- 不寫自動化測試（使用者手動測）。每個 task 以 `npx tsc --noEmit && npm run build` 收尾，必須 0 error。
- 入口頁（`src/pages/Browse/`）、`tokens.css`、`components/`、`lib/format.ts` 不動。
- 塊的最短長度 `MIN_DUR = 0.2` 秒；吸附閾值 8px；undo 上限 50 步；最小縮放視窗 2 秒。
- 不做：特效字逐支動態、「完成 · 輸出」的實際行為、波形圖／縮圖條、預覽上直接拖貼圖、API 串接。

---

### Task 1: 新資料模型與假資料重寫

**Files:**
- Modify: `web/src/types/index.ts`（`Clip` / `Segment` 整段換掉，`Streamer` / `Session` 不動）
- Modify: `web/src/mock/assets.ts`（改成 dcut catalog 形狀）
- Modify: `web/src/mock/clips.ts`（產生新的 `Clip`）
- Modify: `web/src/mock/index.ts`（匯出面調整）

**Interfaces:**
- Consumes: 無
- Produces:
  - types：`Clip`、`VideoSegment`、`TextTrack`、`TextItem`、`TextStyle`、`StickerItem`、`VfxItem`、`FxAsset`、`FilterAsset`、`StickerAsset`、`Selection`
  - mock：`FX_ASSETS: FxAsset[]`、`FILTER_ASSETS: FilterAsset[]`、`STICKER_ASSETS: StickerAsset[]`、`TRANSITIONS: string[]`、`findFilter(id)`、`findFx(id)`、`findSticker(id)`、`MOCK_CLIPS: Clip[]`、`clipsOf(sessionId)`、`findClip(id)`

- [ ] **Step 1: 改寫 `web/src/types/index.ts`**

`Streamer` 與 `Session` 保持原樣，把 `Clip` / `Segment` 換成：

```ts
export type Streamer = {
  id: string; // 7-digit numeric, per the 浪 live rule
  name: string;
  contract: "簽約" | "非簽約";
  rookie: boolean;
  skills: string[];
};

/** A raw live-stream recording. The editor's "來源直播" stats come from here. */
export type Session = {
  id: string;
  streamerId: string;
  title: string;
  durationSec: number;
  commentCount: number;
  giftCount: number;
  highlightCount: number;
};

/** One AI-generated candidate cut. All item times below are seconds on the FINISHED timeline. */
export type Clip = {
  id: string;
  sessionId: string;
  title: string;
  segments: VideoSegment[];
  textTracks: TextTrack[];
  stickers: StickerItem[];
  vfx: VfxItem[];
};

export type VideoSegment = {
  id: string;
  srcStart: number; // in-point in the source stream
  srcEnd: number; // out-point in the source stream
  filter: string; // FilterAsset id
  transitionOut: string | null; // transition to the next segment; null on the last one
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
};

export type TextTrack = {
  id: string;
  kind: "subtitle" | "fancy";
  items: TextItem[];
};

export type TextItem = {
  id: string;
  text: string;
  start: number;
  end: number;
  style: TextStyle;
};

export type TextStyle = {
  fontFamily: string;
  fontSize: number;
  color: string;
  strokeWidth: number;
  strokeColor: string;
  shadow: boolean;
  align: "left" | "center" | "right";
  dx: number; // -400..400
  dy: number; // -400..400
  scale: number; // 40..150
};

export type StickerItem = {
  id: string;
  assetId: string;
  start: number;
  end: number;
  x: number; // 0..100, percent of the preview width
  y: number; // 0..100, percent of the preview height
  scale: number; // 40..150
};

export type VfxItem = {
  id: string;
  effectId: string; // FxAsset id
  start: number;
  end: number;
  text: string;
};

/** Asset library, shaped after dcut's GET /catalog. */
export type FxAsset = { id: string; family: string; name: string; motion: string[] };
export type FilterAsset = {
  id: string;
  family: string;
  name: string;
  vf: string; // ffmpeg filter string, for the backend
  cssFilter: string; // preview-only approximation
  tint: string; // full-bleed overlay, mix-blend-mode: screen
};
export type StickerAsset = { id: string; name: string; category: string };

/** What is currently selected on the timeline. Multiple items may be selected at once. */
export type SelKind = "segment" | "text" | "sticker" | "vfx";
export type Selection = { kind: SelKind; id: string };
```

- [ ] **Step 2: 改寫 `web/src/mock/assets.ts`**

```ts
import type { FilterAsset, FxAsset, StickerAsset } from "../types";

// TODO(api): replace with GET /catalog (dcut) — effects + filters; stickers have no dcut catalog yet

/** dcut fx families (10). Each family here carries a few variants, not the full 100. */
export const FX_ASSETS: FxAsset[] = [
  { id: "baofxiao-01-slam", family: "baofxiao", name: "爆笑大字報·砸落", motion: ["slam"] },
  { id: "baofxiao-02-bounce", family: "baofxiao", name: "爆笑大字報·彈跳", motion: ["bounce"] },
  { id: "baofxiao-04-shake", family: "baofxiao", name: "爆笑大字報·抖動", motion: ["shake"] },
  { id: "baochong-01-count", family: "baochong", name: "暴衝計數·連擊數字", motion: ["count"] },
  { id: "baochong-03-rocket", family: "baochong", name: "暴衝計數·火箭噴發", motion: ["rocket"] },
  { id: "baochong-07-firework", family: "baochong", name: "暴衝計數·煙火", motion: ["firework"] },
  { id: "jingxia-01-zoom", family: "jingxia", name: "驚嚇衝擊·爆縮", motion: ["zoom"] },
  { id: "jingxia-05-glitch", family: "jingxia", name: "驚嚇衝擊·雜訊", motion: ["glitch"] },
  { id: "jinju-02-fadeout", family: "jinju", name: "金句抽暗·壓暗", motion: ["fadeout"] },
  { id: "jinju-06-typewriter", family: "jinju", name: "金句抽暗·打字機", motion: ["typewriter"] },
  { id: "chaofeng-03-strike", family: "chaofeng", name: "嘲諷吐槽·刪除線", motion: ["strike"] },
  { id: "chaofeng-08-stamp", family: "chaofeng", name: "嘲諷吐槽·蓋章", motion: ["stamp"] },
  { id: "ktv-01-wipe", family: "ktv", name: "KTV逐字·掃色", motion: ["wipe"] },
  { id: "ktv-06-ktvball", family: "ktv", name: "KTV逐字·卡拉球跳", motion: ["ktvball"] },
  { id: "retie-02-flame", family: "retie", name: "熱血賽事·火焰", motion: ["flame"] },
  { id: "retie-05-speedline", family: "retie", name: "熱血賽事·速度線", motion: ["speedline"] },
  { id: "biaoti-01-slide", family: "biaoti", name: "開場標題·滑入", motion: ["slide"] },
  { id: "biaoti-04-split", family: "biaoti", name: "開場標題·分割", motion: ["split"] },
  { id: "ganga-02-crow", family: "ganga", name: "尷尬冷場·烏鴉飛過", motion: ["crow"] },
  { id: "xuannian-03-countdown", family: "xuannian", name: "懸念倒數·倒數", motion: ["countdown"] },
];

export const FX_FAMILY_LABEL: Record<string, string> = {
  baofxiao: "爆笑大字報",
  baochong: "暴衝計數",
  jingxia: "驚嚇衝擊",
  jinju: "金句抽暗",
  chaofeng: "嘲諷吐槽",
  ktv: "KTV逐字",
  retie: "熱血賽事",
  biaoti: "開場標題",
  ganga: "尷尬冷場",
  xuannian: "懸念倒數",
};

/** vf = ffmpeg string (for the backend); cssFilter + tint = preview approximation. */
export const FILTER_ASSETS: FilterAsset[] = [
  { id: "color-01-cyber", family: "color", name: "賽博青橙", vf: "eq=saturation=1.5:contrast=1.08,hue=h=-8", cssFilter: "saturate(1.5) contrast(1.08) hue-rotate(-8deg)", tint: "linear-gradient(120deg,rgba(0,150,255,.30),rgba(255,130,40,.30))" },
  { id: "color-02-cinema", family: "color", name: "電影暗調", vf: "eq=contrast=1.15:brightness=-0.06:saturation=0.9", cssFilter: "contrast(1.15) brightness(.85) saturate(.9)", tint: "linear-gradient(0deg,rgba(20,20,55,.40),transparent)" },
  { id: "color-03-neon", family: "color", name: "夜店霓虹", vf: "eq=saturation=1.8:contrast=1.1", cssFilter: "saturate(1.8) contrast(1.1)", tint: "linear-gradient(120deg,rgba(255,0,170,.34),rgba(0,210,255,.30))" },
  { id: "color-04-warm", family: "color", name: "膠片暖", vf: "curves=preset=vintage,eq=saturation=1.2", cssFilter: "sepia(.35) saturate(1.2) brightness(1.03)", tint: "linear-gradient(0deg,rgba(255,160,70,.30),transparent)" },
  { id: "color-05-rainbow", family: "color", name: "彩虹", vf: "eq=saturation=1.7,hue=h=18", cssFilter: "saturate(1.7) hue-rotate(18deg)", tint: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(80,255,180,.20),rgba(120,120,255,.24))" },
  { id: "mono-01-bw", family: "mono", name: "黑白高反差", vf: "hue=s=0,eq=contrast=1.28", cssFilter: "grayscale(1) contrast(1.28)", tint: "linear-gradient(0deg,rgba(140,140,140,.30),transparent)" },
  { id: "mono-02-invert", family: "mono", name: "負片衝擊", vf: "negate", cssFilter: "invert(1) hue-rotate(180deg)", tint: "linear-gradient(0deg,rgba(120,0,120,.30),rgba(0,120,120,.22))" },
  { id: "mono-03-vhs", family: "mono", name: "復古VHS", vf: "curves=preset=vintage,noise=alls=8", cssFilter: "saturate(1.2) contrast(.95) sepia(.2)", tint: "linear-gradient(0deg,rgba(120,90,60,.30),transparent)" },
  { id: "beauty-01-soft", family: "beauty", name: "柔光美顏", vf: "eq=brightness=0.03:saturation=1.05", cssFilter: "brightness(1.08) saturate(1.05)", tint: "linear-gradient(0deg,rgba(255,200,210,.26),transparent)" },
  { id: "rhythm-01-shake", family: "rhythm", name: "震屏節奏", vf: "eq=contrast=1.2:saturation=1.3", cssFilter: "contrast(1.2) saturate(1.3)", tint: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(120,120,255,.24))" },
];

export const FILTER_FAMILY_LABEL: Record<string, string> = {
  color: "色調",
  mono: "黑白／反轉",
  beauty: "美顏",
  rhythm: "節奏",
};

// TODO(api): replace with GET /api/assets?kind=sticker (ailab) — dcut has no sticker catalog
export const STICKER_ASSETS: StickerAsset[] = [
  { id: "st-heart", name: "愛心", category: "情緒" },
  { id: "st-cry", name: "淚目", category: "情緒" },
  { id: "st-laugh", name: "笑到噴淚", category: "情緒" },
  { id: "st-shock", name: "震驚", category: "情緒" },
  { id: "st-gift", name: "禮物盒", category: "打賞" },
  { id: "st-rocket", name: "火箭", category: "打賞" },
  { id: "st-coin", name: "金幣", category: "打賞" },
  { id: "st-crown", name: "皇冠", category: "打賞" },
  { id: "st-arrow", name: "指向箭頭", category: "指引" },
  { id: "st-follow", name: "追蹤鈴鐺", category: "指引" },
  { id: "st-fire", name: "火焰", category: "氣氛" },
  { id: "st-sparkle", name: "閃亮", category: "氣氛" },
];

/** Transition between two adjacent video segments. */
export const TRANSITIONS = ["硬切", "淡入淡出", "白閃", "推移", "縮放"];

export const findFx = (id: string) => FX_ASSETS.find((a) => a.id === id);
export const findFilter = (id: string) => FILTER_ASSETS.find((a) => a.id === id);
export const findSticker = (id: string) => STICKER_ASSETS.find((a) => a.id === id);
```

- [ ] **Step 3: 改寫 `web/src/mock/clips.ts`**

段落先產生（決定成品總長），文字／貼圖／特效再依成品時間軸鋪上去。

```ts
import type { Clip, StickerItem, TextItem, TextTrack, VfxItem, VideoSegment } from "../types";
import { MOCK_SESSIONS } from "./sessions";

// TODO(api): replace with GET /api/sessions/{id} (EDL) — mock data until the contract lands

const CLIP_TITLES = [
  "抖內暴衝的那三分鐘",
  "全場笑到斷氣的翻車現場",
  "淚崩告白：謝謝你們還在",
];

const DEFAULT_SUBTITLE_STYLE = {
  fontFamily: "Noto Sans TC",
  fontSize: 15,
  color: "#ffffff",
  strokeWidth: 0,
  strokeColor: "#000000",
  shadow: true,
  align: "center" as const,
  dx: 0,
  dy: 0,
  scale: 100,
};

const DEFAULT_FANCY_STYLE = {
  fontFamily: "Noto Sans TC",
  fontSize: 46,
  color: "#ffffff",
  strokeWidth: 2,
  strokeColor: "#a855f7",
  shadow: true,
  align: "center" as const,
  dx: 0,
  dy: -60,
  scale: 110,
};

type SegSeed = {
  dur: number;
  filter: string;
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
  subtitles: string[]; // one line per ~1.5s of the segment
  fancy: string | null;
  fx: string | null; // FxAsset id
  sticker: string | null; // StickerAsset id
};

const SEG_POOL: SegSeed[] = [
  { dur: 4.2, filter: "color-01-cyber", score: 512, signalLabel: "打賞事件", trigUser: "阿哲_大戶", trigText: "火箭 ×10 送給主播！", subtitles: ["這什麼超巨額抖內啦？！", "我真的不敢相信"], fancy: "暴衝！！", fx: "baochong-03-rocket", sticker: "st-rocket" },
  { dur: 3.6, filter: "rhythm-01-shake", score: 388, signalLabel: "情緒尖峰", trigUser: "嵐嵐", trigText: "太真實了吧哈哈哈", subtitles: ["不是我真的手在抖你們看"], fancy: "手在抖", fx: "jingxia-01-zoom", sticker: "st-shock" },
  { dur: 4.0, filter: "color-02-cinema", score: 301, signalLabel: "留言暴衝", trigUser: "小綿羊", trigText: "主播最棒！！！", subtitles: ["今天就是要寵粉懂不懂", "全部都給我留下來"], fancy: "寵粉時間", fx: "jinju-02-fadeout", sticker: "st-crown" },
  { dur: 3.4, filter: "color-03-neon", score: 274, signalLabel: "留言洗版", trigUser: "路過的貓", trigText: "裝可愛實錘 www", subtitles: ["我沒有在裝可愛好嗎"], fancy: "笑死", fx: "baofxiao-01-slam", sticker: "st-laugh" },
  { dur: 3.8, filter: "mono-02-invert", score: 322, signalLabel: "互動高光", trigUser: "鍵盤俠退散", trigText: "這段太颯了吧", subtitles: ["黑粉都給我看好囉"], fancy: "嗆爆", fx: "chaofeng-08-stamp", sticker: null },
  { dur: 4.6, filter: "color-05-rainbow", score: 245, signalLabel: "合唱互動", trigUser: "K歌之王", trigText: "副歌來了！！", subtitles: ["來大家跟我一起唱起來", "副歌預備"], fancy: "一起唱", fx: "ktv-01-wipe", sticker: "st-sparkle" },
  { dur: 4.4, filter: "color-04-warm", score: 356, signalLabel: "情緒共鳴", trigUser: "老粉阿明", trigText: "跟你三年了嗚嗚", subtitles: ["謝謝你們一直都在陪我", "真的很謝謝"], fancy: "淚目", fx: "jinju-06-typewriter", sticker: "st-cry" },
  { dur: 3.8, filter: "beauty-01-soft", score: 210, signalLabel: "行動呼籲", trigUser: "新來的", trigText: "已追蹤＋開鈴鐺", subtitles: ["記得幫我追蹤開通知喔"], fancy: "追起來", fx: "biaoti-01-slide", sticker: "st-follow" },
  { dur: 4.1, filter: "color-01-cyber", score: 289, signalLabel: "同接飆升", trigUser: "電競魂", trigText: "這操作我服了", subtitles: ["我自己都不知道我怎麼過的"], fancy: "這也行？", fx: "retie-05-speedline", sticker: "st-fire" },
  { dur: 3.2, filter: "mono-03-vhs", score: 168, signalLabel: "留言驟降", trigUser: "沉默的大多數", trigText: "我在我在", subtitles: ["怎麼都沒人講話啦"], fancy: "尷尬…", fx: "ganga-02-crow", sticker: null },
];

const TRANSITION_CYCLE = ["硬切", "淡入淡出", "白閃", "推移"];

/** 3 candidate clips per session; 3-5 segments each, rotated out of SEG_POOL. */
export const MOCK_CLIPS: Clip[] = MOCK_SESSIONS.flatMap((session, si) =>
  CLIP_TITLES.map((title, ci) => {
    const clipId = `${session.id}-c${ci + 1}`;
    const segCount = 3 + ((si + ci) % 3); // 3, 4 or 5
    const seeds = Array.from({ length: segCount }, (_, k) => SEG_POOL[(ci * 3 + si + k) % SEG_POOL.length]);

    const segments: VideoSegment[] = seeds.map((seed, k) => ({
      id: `${clipId}-s${k + 1}`,
      srcStart: 120 + k * 90,
      srcEnd: 120 + k * 90 + seed.dur,
      filter: seed.filter,
      transitionOut: k === segCount - 1 ? null : TRANSITION_CYCLE[(k + ci) % TRANSITION_CYCLE.length],
      score: seed.score,
      signalLabel: seed.signalLabel,
      trigUser: seed.trigUser,
      trigText: seed.trigText,
    }));

    // Lay text / sticker / vfx items onto the FINISHED timeline, segment by segment.
    const subtitles: TextItem[] = [];
    const fancy: TextItem[] = [];
    const stickers: StickerItem[] = [];
    const vfx: VfxItem[] = [];
    let acc = 0;

    seeds.forEach((seed, k) => {
      const segStart = acc;
      const segDur = seed.dur;
      acc += segDur;

      const lineDur = segDur / seed.subtitles.length;
      seed.subtitles.forEach((text, li) => {
        subtitles.push({
          id: `${clipId}-sub${k + 1}-${li + 1}`,
          text,
          start: +(segStart + li * lineDur + 0.1).toFixed(2),
          end: +(segStart + (li + 1) * lineDur - 0.1).toFixed(2),
          style: { ...DEFAULT_SUBTITLE_STYLE },
        });
      });

      if (seed.fancy) {
        fancy.push({
          id: `${clipId}-fan${k + 1}`,
          text: seed.fancy,
          start: +(segStart + 0.3).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.3, 2.2)).toFixed(2),
          style: { ...DEFAULT_FANCY_STYLE },
        });
      }

      if (seed.fx) {
        vfx.push({
          id: `${clipId}-vfx${k + 1}`,
          effectId: seed.fx,
          start: +(segStart + 0.2).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.2, 2.5)).toFixed(2),
          text: seed.fancy ?? "高光",
        });
      }

      if (seed.sticker) {
        stickers.push({
          id: `${clipId}-stk${k + 1}`,
          assetId: seed.sticker,
          start: +(segStart + 0.5).toFixed(2),
          end: +(segStart + Math.min(segDur - 0.2, 2.0)).toFixed(2),
          x: 20 + ((k * 17) % 60),
          y: 25 + ((k * 23) % 40),
          scale: 100,
        });
      }
    });

    const textTracks: TextTrack[] = [
      { id: `${clipId}-tt1`, kind: "subtitle", items: subtitles },
      { id: `${clipId}-tt2`, kind: "fancy", items: fancy },
    ];

    return { id: clipId, sessionId: session.id, title, segments, textTracks, stickers, vfx };
  }),
);

export const clipsOf = (sessionId: string) => MOCK_CLIPS.filter((c) => c.sessionId === sessionId);

export const findClip = (id: string) => MOCK_CLIPS.find((c) => c.id === id);
```

- [ ] **Step 4: 改寫 `web/src/mock/index.ts`**

```ts
export { MOCK_STREAMERS, genLiveId } from "./streamers";
export { MOCK_SESSIONS, sessionsOf, findSession } from "./sessions";
export { MOCK_CLIPS, clipsOf, findClip } from "./clips";
export {
  FX_ASSETS,
  FX_FAMILY_LABEL,
  FILTER_ASSETS,
  FILTER_FAMILY_LABEL,
  STICKER_ASSETS,
  TRANSITIONS,
  findFx,
  findFilter,
  findSticker,
} from "./assets";
```

- [ ] **Step 5: 讓入口頁的 `ClipList` 適應新模型**

`web/src/pages/Browse/ClipList.tsx` 目前算 `c.segments.reduce((a, s) => a + s.dur, 0)` 與 `s.score`。新模型的段落沒有 `dur`，改用 `srcEnd - srcStart`：

```tsx
const total = c.segments.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0);
const topScore = Math.max(...c.segments.map((s) => s.score));
```

其餘不動。

- [ ] **Step 6: 型別檢查**

Run: `cd web && npx tsc --noEmit`
Expected: 只剩 `src/pages/Editor/` 底下的 error（舊剪輯台還在用舊模型），`src/pages/Browse/` 與 `src/mock/` 必須 0 error。
這是預期中的中間狀態 —— 舊剪輯台會在 Task 3 被換掉。

- [ ] **Step 7: Commit**

```bash
git add web/src/types web/src/mock web/src/pages/Browse/ClipList.tsx
git commit -m "refactor(web): move clip model to finished-timeline tracks"
```

---

### Task 2: 編輯操作 reducer 與 undo/redo stack

**Files:**
- Create: `web/src/pages/Editor/state/editorReducer.ts`
- Create: `web/src/pages/Editor/state/history.ts`
- Create: `web/src/pages/Editor/state/derive.ts`

**Interfaces:**
- Consumes: types from Task 1
- Produces:
  - `derive.ts`：`segLayout(clip): {seg: VideoSegment; start: number; end: number}[]`、`totalDur(clip): number`、`segAt(clip, t): VideoSegment | undefined`
  - `history.ts`：`createHistory<T>(initial: T)`、`pushHistory(h, next)`、`undo(h)`、`redo(h)`、`canUndo(h)`、`canRedo(h)`（皆為純函式，`History<T> = { past: T[]; present: T; future: T[] }`，`past` 上限 50）
  - `editorReducer.ts`：`editorReducer(clip: Clip, action: EditorAction): Clip` 與 `EditorAction` union

- [ ] **Step 1: 寫 `web/src/pages/Editor/state/derive.ts`**

```ts
import type { Clip, VideoSegment } from "../../../types";

export const segDur = (s: VideoSegment) => s.srcEnd - s.srcStart;

/** Segments laid end-to-end on the finished timeline. */
export function segLayout(clip: Clip): { seg: VideoSegment; start: number; end: number }[] {
  let acc = 0;
  return clip.segments.map((seg) => {
    const start = acc;
    acc += segDur(seg);
    return { seg, start, end: acc };
  });
}

export function totalDur(clip: Clip): number {
  return clip.segments.reduce((a, s) => a + segDur(s), 0);
}

/** Which segment is on screen at finished-timeline second `t`. */
export function segAt(clip: Clip, t: number): VideoSegment | undefined {
  return segLayout(clip).find((l) => t >= l.start && t < l.end)?.seg;
}
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/state/history.ts`**

```ts
const LIMIT = 50;

export type History<T> = { past: T[]; present: T; future: T[] };

export const createHistory = <T,>(initial: T): History<T> => ({ past: [], present: initial, future: [] });

/** Push a new present; drops the oldest entry past LIMIT and clears the redo stack. */
export function pushHistory<T>(h: History<T>, next: T): History<T> {
  const past = [...h.past, h.present].slice(-LIMIT);
  return { past, present: next, future: [] };
}

export function undo<T>(h: History<T>): History<T> {
  if (!h.past.length) return h;
  const previous = h.past[h.past.length - 1];
  return { past: h.past.slice(0, -1), present: previous, future: [h.present, ...h.future] };
}

export function redo<T>(h: History<T>): History<T> {
  if (!h.future.length) return h;
  const [next, ...rest] = h.future;
  return { past: [...h.past, h.present], present: next, future: rest };
}

export const canUndo = <T,>(h: History<T>) => h.past.length > 0;
export const canRedo = <T,>(h: History<T>) => h.future.length > 0;
```

- [ ] **Step 3: 寫 `web/src/pages/Editor/state/editorReducer.ts`**

每個 action 都是純函式：回傳新的 `Clip`，不改原物件。時間一律夾在 `[0, totalDur]`，最短長度 `MIN_DUR`。

```ts
import type { Clip, Selection, StickerItem, TextItem, TextStyle, VfxItem } from "../../../types";
import { segDur, totalDur } from "./derive";

export const MIN_DUR = 0.2;

export type EditorAction =
  | { type: "setTextContent"; itemId: string; text: string }
  | { type: "setTextStyle"; itemId: string; patch: Partial<TextStyle> }
  | { type: "applyStyleToTrack"; trackId: string; style: TextStyle }
  | { type: "moveItems"; selection: Selection[]; deltaSec: number }
  | { type: "moveTextToTrack"; itemId: string; trackId: string }
  | { type: "resizeItem"; sel: Selection; edge: "start" | "end"; timeSec: number }
  | { type: "resizeSegment"; segId: string; edge: "start" | "end"; deltaSec: number }
  | { type: "reorderSegment"; segId: string; toIndex: number }
  | { type: "setSegmentFilter"; segId: string; filterId: string }
  | { type: "setTransition"; segId: string; transition: string }
  | { type: "addTextTrack"; kind: "subtitle" | "fancy" }
  | { type: "removeTextTrack"; trackId: string }
  | { type: "addSticker"; assetId: string; start: number }
  | { type: "addVfx"; effectId: string; start: number }
  | { type: "deleteSelection"; selection: Selection[] };

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);
const uid = (prefix: string, taken: string[]) => {
  let n = taken.length + 1;
  while (taken.includes(`${prefix}${n}`)) n += 1;
  return `${prefix}${n}`;
};

const allTextItems = (clip: Clip) => clip.textTracks.flatMap((t) => t.items);

function mapTextItem(clip: Clip, itemId: string, fn: (item: TextItem) => TextItem): Clip {
  return {
    ...clip,
    textTracks: clip.textTracks.map((t) => ({
      ...t,
      items: t.items.map((i) => (i.id === itemId ? fn(i) : i)),
    })),
  };
}

/** Shift one item's start/end by delta, clamped to [0, total]; length is preserved. */
function shift<T extends { start: number; end: number }>(item: T, delta: number, total: number): T {
  const len = item.end - item.start;
  const start = clamp(item.start + delta, 0, Math.max(0, total - len));
  return { ...item, start, end: start + len };
}

export function editorReducer(clip: Clip, action: EditorAction): Clip {
  const total = totalDur(clip);

  switch (action.type) {
    case "setTextContent":
      return mapTextItem(clip, action.itemId, (i) => ({ ...i, text: action.text }));

    case "setTextStyle":
      return mapTextItem(clip, action.itemId, (i) => ({ ...i, style: { ...i.style, ...action.patch } }));

    case "applyStyleToTrack":
      return {
        ...clip,
        textTracks: clip.textTracks.map((t) =>
          t.id !== action.trackId ? t : { ...t, items: t.items.map((i) => ({ ...i, style: { ...action.style } })) },
        ),
      };

    case "moveItems": {
      const ids = (kind: Selection["kind"]) =>
        action.selection.filter((s) => s.kind === kind).map((s) => s.id);
      const textIds = ids("text");
      const stickerIds = ids("sticker");
      const vfxIds = ids("vfx");
      return {
        ...clip,
        textTracks: clip.textTracks.map((t) => ({
          ...t,
          items: t.items.map((i) => (textIds.includes(i.id) ? shift(i, action.deltaSec, total) : i)),
        })),
        stickers: clip.stickers.map((s) => (stickerIds.includes(s.id) ? shift(s, action.deltaSec, total) : s)),
        vfx: clip.vfx.map((v) => (vfxIds.includes(v.id) ? shift(v, action.deltaSec, total) : v)),
      };
    }

    case "moveTextToTrack": {
      const item = allTextItems(clip).find((i) => i.id === action.itemId);
      if (!item) return clip;
      return {
        ...clip,
        textTracks: clip.textTracks.map((t) => {
          if (t.id === action.trackId) return { ...t, items: [...t.items, item] };
          return { ...t, items: t.items.filter((i) => i.id !== action.itemId) };
        }),
      };
    }

    case "resizeItem": {
      const fit = <T extends { start: number; end: number }>(i: T): T => {
        if (action.edge === "start") {
          const start = clamp(action.timeSec, 0, i.end - MIN_DUR);
          return { ...i, start };
        }
        const end = clamp(action.timeSec, i.start + MIN_DUR, total);
        return { ...i, end };
      };
      const { kind, id } = action.sel;
      if (kind === "text") return mapTextItem(clip, id, fit);
      if (kind === "sticker")
        return { ...clip, stickers: clip.stickers.map((s) => (s.id === id ? fit(s) : s)) };
      if (kind === "vfx") return { ...clip, vfx: clip.vfx.map((v) => (v.id === id ? fit(v) : v)) };
      return clip;
    }

    case "resizeSegment":
      return {
        ...clip,
        segments: clip.segments.map((s) => {
          if (s.id !== action.segId) return s;
          if (action.edge === "start") {
            const srcStart = clamp(s.srcStart + action.deltaSec, 0, s.srcEnd - MIN_DUR);
            return { ...s, srcStart };
          }
          const srcEnd = Math.max(s.srcStart + MIN_DUR, s.srcEnd + action.deltaSec);
          return { ...s, srcEnd };
        }),
      };

    case "reorderSegment": {
      const from = clip.segments.findIndex((s) => s.id === action.segId);
      if (from < 0) return clip;
      const to = clamp(action.toIndex, 0, clip.segments.length - 1);
      if (to === from) return clip;
      const segments = [...clip.segments];
      const [moved] = segments.splice(from, 1);
      segments.splice(to, 0, moved);
      // The last segment never carries a transition.
      return {
        ...clip,
        segments: segments.map((s, i) =>
          i === segments.length - 1
            ? { ...s, transitionOut: null }
            : { ...s, transitionOut: s.transitionOut ?? "硬切" },
        ),
      };
    }

    case "setSegmentFilter":
      return {
        ...clip,
        segments: clip.segments.map((s) => (s.id === action.segId ? { ...s, filter: action.filterId } : s)),
      };

    case "setTransition":
      return {
        ...clip,
        segments: clip.segments.map((s, i) =>
          s.id === action.segId && i < clip.segments.length - 1
            ? { ...s, transitionOut: action.transition }
            : s,
        ),
      };

    case "addTextTrack": {
      const id = uid(`${clip.id}-tt`, clip.textTracks.map((t) => t.id));
      return { ...clip, textTracks: [...clip.textTracks, { id, kind: action.kind, items: [] }] };
    }

    case "removeTextTrack":
      if (clip.textTracks.length <= 1) return clip;
      return { ...clip, textTracks: clip.textTracks.filter((t) => t.id !== action.trackId) };

    case "addSticker": {
      const start = clamp(action.start, 0, Math.max(0, total - 2));
      const item: StickerItem = {
        id: uid(`${clip.id}-stk`, clip.stickers.map((s) => s.id)),
        assetId: action.assetId,
        start,
        end: Math.min(total, start + 2),
        x: 50,
        y: 50,
        scale: 100,
      };
      return { ...clip, stickers: [...clip.stickers, item] };
    }

    case "addVfx": {
      const start = clamp(action.start, 0, Math.max(0, total - 2));
      const item: VfxItem = {
        id: uid(`${clip.id}-vfx`, clip.vfx.map((v) => v.id)),
        effectId: action.effectId,
        start,
        end: Math.min(total, start + 2),
        text: "高光",
      };
      return { ...clip, vfx: [...clip.vfx, item] };
    }

    case "deleteSelection": {
      const ids = (kind: Selection["kind"]) =>
        action.selection.filter((s) => s.kind === kind).map((s) => s.id);
      const segIds = ids("segment");
      const textIds = ids("text");
      const stickerIds = ids("sticker");
      const vfxIds = ids("vfx");

      // Never delete the last remaining segment.
      const segments =
        segIds.length && clip.segments.length > segIds.length
          ? clip.segments.filter((s) => !segIds.includes(s.id))
          : clip.segments;

      const next: Clip = {
        ...clip,
        segments: segments.map((s, i) =>
          i === segments.length - 1 ? { ...s, transitionOut: null } : s,
        ),
        textTracks: clip.textTracks.map((t) => ({
          ...t,
          items: t.items.filter((i) => !textIds.includes(i.id)),
        })),
        stickers: clip.stickers.filter((s) => !stickerIds.includes(s.id)),
        vfx: clip.vfx.filter((v) => !vfxIds.includes(v.id)),
      };

      // Deleting segments shortens the cut: drop items that fell off the end, clamp the rest.
      const newTotal = next.segments.reduce((a, s) => a + segDur(s), 0);
      const fit = <T extends { start: number; end: number }>(items: T[]) =>
        items
          .filter((i) => i.start < newTotal)
          .map((i) => (i.end > newTotal ? { ...i, end: newTotal } : i))
          .filter((i) => i.end - i.start >= MIN_DUR);

      return {
        ...next,
        textTracks: next.textTracks.map((t) => ({ ...t, items: fit(t.items) })),
        stickers: fit(next.stickers),
        vfx: fit(next.vfx),
      };
    }
  }
}
```

- [ ] **Step 4: 型別檢查**

Run: `cd web && npx tsc --noEmit`
Expected: 只剩舊剪輯台（`Preview.tsx` / `Timeline.tsx` / `Inspector.tsx` / `ClipBin.tsx` / `useEditorState.ts`）的 error；`state/` 三支必須 0 error。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor/state
git commit -m "feat(web): add editor reducer, history stack and timeline derivations"
```

---

### Task 3: 狀態 hook 重寫、版面骨架、刪除舊面板

**Files:**
- Rewrite: `web/src/pages/Editor/useEditorState.ts` → 移到 `web/src/pages/Editor/state/useEditorState.ts`
- Delete: `web/src/pages/Editor/ClipBin.tsx`, `web/src/pages/Editor/ClipBin.module.css`
- Delete: `web/src/pages/Editor/Inspector.tsx`, `web/src/pages/Editor/Inspector.module.css`
- Delete: `web/src/pages/Editor/Timeline.tsx`, `web/src/pages/Editor/Timeline.module.css`（Task 4 會用新結構重建）
- Modify: `web/src/pages/Editor/EditorPage.tsx`, `web/src/pages/Editor/EditorPage.module.css`
- Modify: `web/src/pages/Editor/Preview.tsx`（暫時改成不依賴舊模型的最小版，Task 6 才完整改寫）

**Interfaces:**
- Consumes: `editorReducer` / `EditorAction` / `MIN_DUR`、`History` 系列、`segLayout` / `totalDur` / `segAt`、`clipsOf` / `findSession`
- Produces: `useEditorState(sessionId, clipId)` 回傳
  ```ts
  {
    session: Session | undefined;
    clips: Clip[];              // this session's candidate clips (editable copies)
    clip: Clip | undefined;     // currently edited candidate
    total: number;
    playing: boolean;
    playhead: number;
    selection: Selection[];
    canUndo: boolean;
    canRedo: boolean;
    selectClip(id: string): void;
    setPlayhead(t: number): void;
    togglePlay(): void;
    select(sel: Selection[], additive?: boolean): void;
    clearSelection(): void;
    dispatch(action: EditorAction): void;   // pushes onto the history stack
    undo(): void;
    redo(): void;
  }
  ```

- [ ] **Step 1: 刪除舊面板與舊時間軸**

```bash
cd /Users/anri_hsuan/WorkProject/git/Temp/PRISM
git rm web/src/pages/Editor/ClipBin.tsx web/src/pages/Editor/ClipBin.module.css \
       web/src/pages/Editor/Inspector.tsx web/src/pages/Editor/Inspector.module.css \
       web/src/pages/Editor/Timeline.tsx web/src/pages/Editor/Timeline.module.css \
       web/src/pages/Editor/useEditorState.ts
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/state/useEditorState.ts`**

```ts
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Clip, Selection } from "../../../types";
import { clipsOf, findSession } from "../../../mock";
import { editorReducer, type EditorAction } from "./editorReducer";
import { canRedo, canUndo, createHistory, pushHistory, redo, undo, type History } from "./history";
import { totalDur } from "./derive";

const TICK_MS = 80;
const TICK_SEC = 0.08;

/** All candidate clips of one session, edited in memory. History holds the whole set. */
type EditorData = { clips: Clip[] };

export function useEditorState(sessionId: string, initialClipId: string) {
  const session = findSession(sessionId);
  const [history, setHistory] = useState<History<EditorData>>(() =>
    createHistory({
      clips: clipsOf(sessionId).map((c) => structuredClone(c)),
    }),
  );
  const [clipId, setClipId] = useState(initialClipId);
  const [selection, setSelection] = useState<Selection[]>([]);
  const [playing, setPlaying] = useState(false);
  const [playhead, setPlayhead] = useState(0);

  const clips = history.present.clips;
  const clip = clips.find((c) => c.id === clipId) ?? clips[0];
  const total = useMemo(() => (clip ? totalDur(clip) : 0), [clip]);

  const totalRef = useRef(total);
  totalRef.current = total;

  useEffect(() => {
    if (!playing) return;
    const iv = setInterval(() => {
      setPlayhead((prev) => {
        const next = prev + TICK_SEC;
        return next >= totalRef.current ? 0 : next;
      });
    }, TICK_MS);
    return () => clearInterval(iv);
  }, [playing]);

  const dispatch = useCallback(
    (action: EditorAction) => {
      setHistory((h) => {
        const cur = h.present.clips.find((c) => c.id === clipId);
        if (!cur) return h;
        const nextClip = editorReducer(cur, action);
        if (nextClip === cur) return h;
        const clipsNext = h.present.clips.map((c) => (c.id === clipId ? nextClip : c));
        return pushHistory(h, { clips: clipsNext });
      });
    },
    [clipId],
  );

  const select = useCallback((sel: Selection[], additive = false) => {
    setSelection((prev) => {
      if (!additive) return sel;
      const merged = [...prev];
      for (const s of sel) {
        const at = merged.findIndex((m) => m.kind === s.kind && m.id === s.id);
        if (at >= 0) merged.splice(at, 1);
        else merged.push(s);
      }
      return merged;
    });
  }, []);

  const selectClip = useCallback((id: string) => {
    setClipId(id);
    setSelection([]);
    setPlayhead(0);
  }, []);

  return {
    session,
    clips,
    clip,
    total,
    playing,
    playhead,
    selection,
    canUndo: canUndo(history),
    canRedo: canRedo(history),
    selectClip,
    setPlayhead,
    togglePlay: () => setPlaying((p) => !p),
    select,
    clearSelection: () => setSelection([]),
    dispatch,
    undo: () => {
      setHistory((h) => undo(h));
      setSelection([]);
    },
    redo: () => {
      setHistory((h) => redo(h));
      setSelection([]);
    },
  };
}
```

- [ ] **Step 3: 改寫 `web/src/pages/Editor/EditorPage.module.css`**

```css
.page { height: 100vh; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); }
.workspace { flex: 1; display: flex; min-height: 0; }

.left {
  width: 280px;
  flex: none;
  border-right: 1px solid var(--line);
  background: var(--panel);
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.center {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  background: radial-gradient(120% 90% at 50% 0%, #111420, #0b0d13);
  padding: 22px 22px 16px;
}

.right {
  width: var(--editor-right-w);
  flex: none;
  border-left: 1px solid var(--line);
  background: var(--panel);
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.timeline {
  height: 280px;
  flex: none;
  border-top: 1px solid var(--line);
  background: var(--panel);
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.placeholder { padding: 16px; font-size: 12.5px; color: var(--text-3); }
.missing { padding: 24px; color: var(--text-2); }
```

- [ ] **Step 4: 改寫 `web/src/pages/Editor/EditorPage.tsx`（左／右／時間軸先放佔位，後續 task 逐一填入）**

```tsx
import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./state/useEditorState";
import { TopBar } from "./TopBar";
import { Preview } from "./Preview";
import styles from "./EditorPage.module.css";

export function EditorPage() {
  const { sessionId, clipId } = useParams();
  return <EditorView sessionId={sessionId!} clipId={clipId!} />;
}

function EditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const e = useEditorState(sessionId, clipId);

  if (!e.session || !e.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <TopBar
        session={e.session}
        clips={e.clips}
        clipId={e.clip.id}
        onSelectClip={e.selectClip}
        onReroll={() => {}}
      />
      <div className={styles.workspace}>
        <aside className={styles.left}>
          <div className={styles.placeholder}>素材庫</div>
        </aside>
        <main className={styles.center}>
          <Preview
            clip={e.clip}
            total={e.total}
            playhead={e.playhead}
            playing={e.playing}
            onTogglePlay={e.togglePlay}
          />
        </main>
        <aside className={styles.right}>
          <div className={styles.placeholder}>濾鏡 ＋ 文字面板</div>
        </aside>
      </div>
      <section className={styles.timeline}>
        <div className={styles.placeholder}>時間軸（總長 {e.total.toFixed(1)}s）</div>
      </section>
    </div>
  );
}
```

`TopBar` 的 `onReroll` 暫時傳空函式（重骰在新模型下的語意是「重新指派各段濾鏡與 VFX」，Task 8 會接上）。

- [ ] **Step 5: 把 `Preview.tsx` 改成新 props 的最小版**

Task 6 才做完整的四軌合成，這一步只讓它能編譯並顯示畫面：

```tsx
import type { Clip } from "../../types";
import { findFilter } from "../../mock";
import { segAt } from "./state/derive";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./Preview.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
};

export function Preview({ clip, total, playhead, playing, onTogglePlay }: Props) {
  const seg = segAt(clip, playhead) ?? clip.segments[0];
  const filter = findFilter(seg.filter);

  return (
    <>
      <div className={styles.frame}>
        <VideoPlaceholder
          ratio="fill"
          showPlay={false}
          className={styles.surface}
          filter={filter?.cssFilter}
          tint={filter?.tint}
        />
        <div className={styles.overlays}>
          <div className={styles.vignette} />
          <div className={styles.badge}>
            <span className={styles.dot} />
            LIVE 回放
          </div>
          <div className={styles.filterName}>{filter?.name ?? "無濾鏡"}</div>
        </div>
      </div>

      <div className={styles.transport}>
        <button type="button" className={styles.play} onClick={onTogglePlay}>
          {playing ? "⏸" : "▶"}
        </button>
        <div className={styles.time}>
          <span className={styles.cur}>{fmtClock(playhead)}</span>{" "}
          <span className={styles.tot}>/ {fmtClock(total)}</span>
        </div>
        <div className={styles.scrub}>
          <div className={styles.scrubFill} style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }} />
        </div>
      </div>
    </>
  );
}
```

`Preview.module.css` 保留現有內容即可（`.surface` / `.overlays` 兩個 class 在既有檔案裡已經有了；若沒有，補上 `.surface { position:absolute; inset:0; }` 與 `.overlays { position:absolute; inset:0; }`）。移除 `.segLabel` 相關的 JSX 用法即可，CSS 留著不影響。

- [ ] **Step 6: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。（舊模型的最後殘跡都已移除。）

- [ ] **Step 7: Commit**

```bash
git add -A web/src/pages/Editor
git commit -m "refactor(web): rewrite editor state on track model, drop old bin and inspector"
```

---

### Task 4: 時間軸容器、縮放捲動、`video` 軌

**Files:**
- Create: `web/src/pages/Editor/timeline/useTimelineView.ts`
- Create: `web/src/pages/Editor/timeline/geometry.ts`
- Create: `web/src/pages/Editor/timeline/Timeline.tsx`, `web/src/pages/Editor/timeline/Timeline.module.css`
- Create: `web/src/pages/Editor/timeline/VideoTrack.tsx`, `web/src/pages/Editor/timeline/Track.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `segLayout` / `totalDur`、`Selection`、`useEditorState`
- Produces:
  - `geometry.ts`：`TRACK_PAD = 8`、`t2x(t, view, width)`、`x2t(x, view, width)`、`pxPerSec(view, width)`、`type View = { start: number; end: number }`
  - `useTimelineView(total, width)` 回傳 `{ view, setView, zoomAt, fitAll, scrollBy, zoomIn, zoomOut }`
  - `<Timeline clip total playhead selection onSelect onSetPlayhead />` — 內含軌道名欄、工具列、ruler、四軌區、播放頭
  - `<VideoTrack clip view width selection onSelect />`

- [ ] **Step 1: 寫 `web/src/pages/Editor/timeline/geometry.ts`**

```ts
export type View = { start: number; end: number };

/** Horizontal padding inside a track, so the first/last block is not flush against the edge. */
export const TRACK_PAD = 8;

export const pxPerSec = (view: View, width: number) =>
  Math.max(1, width - 2 * TRACK_PAD) / Math.max(0.001, view.end - view.start);

export const t2x = (t: number, view: View, width: number) =>
  TRACK_PAD + (t - view.start) * pxPerSec(view, width);

export const x2t = (x: number, view: View, width: number) =>
  view.start + (x - TRACK_PAD) / pxPerSec(view, width);
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/timeline/useTimelineView.ts`**

縮放邏輯沿用 `ailab-hackathon/web/js/editor.js` 的 `setView` / `zoomAt`：以游標所在時間為錨點，該時間點在畫面上的相對位置保持不變。

```ts
import { useCallback, useState } from "react";
import type { View } from "./geometry";

const MIN_SPAN = 2; // seconds; below this, dragging gets absurdly sensitive

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

export function useTimelineView(total: number) {
  const full = Math.max(MIN_SPAN, total);
  const [view, setViewState] = useState<View>({ start: 0, end: full });

  const setView = useCallback(
    (start: number, span: number) => {
      const s = clamp(span, MIN_SPAN, full);
      const st = clamp(start, 0, Math.max(0, full - s));
      setViewState({ start: st, end: st + s });
    },
    [full],
  );

  /** Zoom around anchorT: the time under the cursor stays at the same screen position. */
  const zoomAt = useCallback(
    (factor: number, anchorT: number) => {
      setViewState((v) => {
        const span = v.end - v.start;
        const ratio = clamp((anchorT - v.start) / (span || 1), 0, 1);
        const next = clamp(span * factor, MIN_SPAN, full);
        const start = clamp(anchorT - ratio * next, 0, Math.max(0, full - next));
        return { start, end: start + next };
      });
    },
    [full],
  );

  const scrollBy = useCallback(
    (deltaSec: number) => {
      setViewState((v) => {
        const span = v.end - v.start;
        const start = clamp(v.start + deltaSec, 0, Math.max(0, full - span));
        return { start, end: start + span };
      });
    },
    [full],
  );

  const fitAll = useCallback(() => setViewState({ start: 0, end: full }), [full]);

  const zoomIn = useCallback(
    () => setViewState((v) => {
      const mid = (v.start + v.end) / 2;
      const next = clamp((v.end - v.start) / 1.4, MIN_SPAN, full);
      const start = clamp(mid - next / 2, 0, Math.max(0, full - next));
      return { start, end: start + next };
    }),
    [full],
  );

  const zoomOut = useCallback(
    () => setViewState((v) => {
      const mid = (v.start + v.end) / 2;
      const next = clamp((v.end - v.start) * 1.4, MIN_SPAN, full);
      const start = clamp(mid - next / 2, 0, Math.max(0, full - next));
      return { start, end: start + next };
    }),
    [full],
  );

  return { view, setView, zoomAt, scrollBy, fitAll, zoomIn, zoomOut };
}
```

- [ ] **Step 3: 寫 `web/src/pages/Editor/timeline/Track.module.css`（四條軌共用的塊樣式）**

```css
.track { position: relative; height: 100%; }

.block {
  position: absolute;
  top: 4px;
  bottom: 4px;
  border-radius: 7px;
  padding: 4px 7px;
  overflow: hidden;
  cursor: pointer;
  border: 1.5px solid transparent;
  background: var(--accent-11);
  color: var(--text);
  font-size: 11px;
  text-align: left;
  white-space: nowrap;
  text-overflow: ellipsis;
  transition: background .12s;
}
.block:hover { background: var(--accent-16); }
.block.on {
  background: var(--accent-24);
  border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent), 0 6px 18px -8px var(--accent-70);
}

.segBlock { background: var(--accent-18); }
.segBlock.on { background: var(--accent-28); }

.blockTitle { font-weight: 700; overflow: hidden; text-overflow: ellipsis; }
.blockSub { font-family: var(--font-mono); font-size: 9.5px; color: var(--text-2); opacity: .8; }

/** Transition marker sitting on the seam between two segments. */
.transition {
  position: absolute;
  top: 50%;
  width: 14px;
  height: 14px;
  margin-left: -7px;
  margin-top: -7px;
  border-radius: 4px;
  transform: rotate(45deg);
  background: var(--card);
  border: 1px solid var(--accent-45);
  cursor: pointer;
  z-index: 3;
}
.transition.on { background: var(--accent); border-color: var(--accent); }
```

- [ ] **Step 4: 寫 `web/src/pages/Editor/timeline/VideoTrack.tsx`**

```tsx
import type { Clip, Selection } from "../../../types";
import { segLayout } from "../state/derive";
import { t2x, type View } from "./geometry";
import { findFilter } from "../../../mock";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function VideoTrack({ clip, view, width, selection, onSelect }: Props) {
  const laid = segLayout(clip);
  const isOn = (id: string) => selection.some((s) => s.kind === "segment" && s.id === id);

  return (
    <div className={styles.track}>
      {laid.map(({ seg, start, end }) => {
        const left = t2x(start, view, width);
        const right = t2x(end, view, width);
        const filter = findFilter(seg.filter);
        return (
          <button
            key={seg.id}
            type="button"
            className={`${styles.block} ${styles.segBlock} ${isOn(seg.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "segment", id: seg.id }], ev.metaKey || ev.ctrlKey)}
          >
            <div className={styles.blockTitle}>{filter?.name ?? "無濾鏡"}</div>
            <div className={styles.blockSub}>{(end - start).toFixed(1)}s</div>
          </button>
        );
      })}
      {laid.slice(0, -1).map(({ seg, end }) => (
        <div
          key={`tr-${seg.id}`}
          className={styles.transition}
          style={{ left: t2x(end, view, width) }}
          title={`轉場：${seg.transitionOut ?? "硬切"}`}
        />
      ))}
    </div>
  );
}
```

- [ ] **Step 5: 寫 `web/src/pages/Editor/timeline/Timeline.module.css`**

```css
.wrap { display: flex; flex-direction: column; height: 100%; min-height: 0; }

.toolbar {
  height: 34px;
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 12px;
  border-bottom: 1px solid var(--line-thin);
  font-size: 11.5px;
  color: var(--text-3);
}
.toolBtn {
  background: var(--card);
  color: var(--text-2);
  border: 1px solid var(--border-control);
  border-radius: 7px;
  padding: 3px 8px;
  font-size: 11px;
  cursor: pointer;
}
.toolBtn:hover { border-color: var(--accent-45); color: var(--text); }
.zoomLabel { font-family: var(--font-mono); color: var(--text-2); min-width: 42px; }
.spacer { margin-left: auto; }

.body { flex: 1; display: flex; min-height: 0; overflow-y: auto; }

.names { width: 92px; flex: none; border-right: 1px solid var(--line-thin); background: var(--panel); }
.nameCell {
  height: 52px;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 0 10px;
  border-bottom: 1px solid var(--line-thin);
  font-size: 12px;
  color: var(--text-2);
}
.rulerCell { height: 22px; border-bottom: 1px solid var(--line-thin); }
.addTrack {
  background: transparent;
  border: 1px dashed var(--border-control);
  color: var(--text-4);
  border-radius: 6px;
  font-size: 10px;
  padding: 2px 6px;
  cursor: pointer;
}
.addTrack:hover { border-color: var(--accent-45); color: var(--accent); }

.lanes { flex: 1; min-width: 0; position: relative; }
.ruler { height: 22px; position: relative; border-bottom: 1px solid var(--line-thin); }
.tick { position: absolute; top: 4px; font-family: var(--font-mono); font-size: 10px; color: var(--text-5); }
.tickLine { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--line-thin); }

.lane { height: 52px; border-bottom: 1px solid var(--line-thin); position: relative; }

.playhead {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 2px;
  background: var(--accent);
  box-shadow: 0 0 8px var(--accent);
  z-index: 6;
  pointer-events: none;
  animation: phPulse 1.6s infinite;
}
.knob {
  position: absolute;
  top: 0;
  left: -4px;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--accent);
}
```

- [ ] **Step 6: 寫 `web/src/pages/Editor/timeline/Timeline.tsx`（先只掛 `video` 軌，其餘三軌 Task 5 填）**

```tsx
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Clip, Selection } from "../../../types";
import { fmtClock } from "../../../lib/format";
import { useTimelineView } from "./useTimelineView";
import { t2x, x2t } from "./geometry";
import { VideoTrack } from "./VideoTrack";
import styles from "./Timeline.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  onSetPlayhead: (t: number) => void;
};

const TICK_STEPS = [0.5, 1, 2, 5, 10, 15, 30, 60];

function tickStep(span: number, width: number) {
  for (const s of TICK_STEPS) if ((s / span) * width >= 64) return s;
  return TICK_STEPS[TICK_STEPS.length - 1];
}

export function Timeline({ clip, total, playhead, selection, onSelect, onSetPlayhead }: Props) {
  const lanesRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const { view, zoomAt, scrollBy, fitAll, zoomIn, zoomOut } = useTimelineView(total);

  useLayoutEffect(() => {
    const el = lanesRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  // Cmd/Ctrl + wheel zooms around the cursor; Shift + wheel (or trackpad X) scrolls.
  useEffect(() => {
    const el = lanesRef.current;
    if (!el) return;
    const onWheel = (ev: WheelEvent) => {
      if (ev.metaKey || ev.ctrlKey) {
        ev.preventDefault();
        const x = ev.clientX - el.getBoundingClientRect().left;
        zoomAt(ev.deltaY > 0 ? 1.15 : 0.87, x2t(x, view, width));
      } else if (ev.shiftKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) {
        ev.preventDefault();
        const span = view.end - view.start;
        const delta = ev.shiftKey ? ev.deltaY : ev.deltaX;
        scrollBy((delta / Math.max(1, width)) * span);
      }
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomAt, scrollBy, view, width]);

  const span = view.end - view.start;
  const step = tickStep(span, width);
  const firstTick = Math.ceil(view.start / step) * step;
  const ticks: number[] = [];
  for (let t = firstTick; t <= view.end + 1e-6; t += step) ticks.push(+t.toFixed(3));

  const phX = t2x(playhead, view, width);
  const zoomFactor = total > 0 ? total / span : 1;

  return (
    <div className={styles.wrap}>
      <div className={styles.toolbar}>
        <span>時間軸</span>
        <button type="button" className={styles.toolBtn} onClick={zoomOut} title="縮小">－</button>
        <span className={styles.zoomLabel}>{zoomFactor.toFixed(1)}×</span>
        <button type="button" className={styles.toolBtn} onClick={zoomIn} title="放大">＋</button>
        <button type="button" className={styles.toolBtn} onClick={fitAll}>全片</button>
        <span className={styles.spacer}>
          成品 {fmtClock(total)}　視窗 {fmtClock(view.start)}–{fmtClock(view.end)}
        </span>
        <span>⌘/Ctrl＋滾輪縮放，Shift＋滾輪捲動</span>
      </div>

      <div className={styles.body}>
        <div className={styles.names}>
          <div className={styles.rulerCell} />
          <div className={styles.nameCell}>video</div>
        </div>

        <div className={styles.lanes} ref={lanesRef}>
          <div
            className={styles.ruler}
            onClick={(ev) => {
              const x = ev.clientX - ev.currentTarget.getBoundingClientRect().left;
              onSetPlayhead(Math.max(0, Math.min(total, x2t(x, view, width))));
            }}
          >
            {ticks.map((t) => (
              <span key={t}>
                <i className={styles.tickLine} style={{ left: t2x(t, view, width) }} />
                <span className={styles.tick} style={{ left: t2x(t, view, width) + 3 }}>{fmtClock(t)}</span>
              </span>
            ))}
          </div>

          <div className={styles.lane}>
            <VideoTrack clip={clip} view={view} width={width} selection={selection} onSelect={onSelect} />
          </div>

          <div className={styles.playhead} style={{ left: phX }}>
            <div className={styles.knob} />
          </div>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 7: 接進 `EditorPage.tsx`**

把 `<section className={styles.timeline}>` 的內容換成：

```tsx
<section className={styles.timeline}>
  <Timeline
    clip={e.clip}
    total={e.total}
    playhead={e.playhead}
    selection={e.selection}
    onSelect={e.select}
    onSetPlayhead={e.setPlayhead}
  />
</section>
```

並 `import { Timeline } from "./timeline/Timeline";`。

- [ ] **Step 8: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 9: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add zoomable timeline shell with video track"
```

---

### Task 5: `word` / `sticker` / `VFX` 三軌與選取

**Files:**
- Create: `web/src/pages/Editor/timeline/TextTrack.tsx`, `web/src/pages/Editor/timeline/StickerTrack.tsx`, `web/src/pages/Editor/timeline/VfxTrack.tsx`
- Modify: `web/src/pages/Editor/timeline/Timeline.tsx`, `web/src/pages/Editor/timeline/Timeline.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `t2x` / `View`、`Selection`、`findSticker` / `findFx`、`EditorAction`
- Produces：
  - `<TextTrack track view width selection onSelect />`
  - `<StickerTrack clip view width selection onSelect />`
  - `<VfxTrack clip view width selection onSelect />`
  - `Timeline` 新增 props：`onAddTextTrack(kind)`、`onRemoveTextTrack(trackId)`

- [ ] **Step 1: 寫 `web/src/pages/Editor/timeline/TextTrack.tsx`**

```tsx
import type { Selection, TextTrack as TextTrackModel } from "../../../types";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  track: TextTrackModel;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function TextTrack({ track, view, width, selection, onSelect }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "text" && s.id === id);

  return (
    <div className={styles.track}>
      {track.items.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        return (
          <button
            key={item.id}
            type="button"
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "text", id: item.id }], ev.metaKey || ev.ctrlKey)}
            title={item.text}
          >
            <div className={styles.blockTitle}>{item.text}</div>
          </button>
        );
      })}
    </div>
  );
}
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/timeline/StickerTrack.tsx`**

```tsx
import type { Clip, Selection } from "../../../types";
import { findSticker } from "../../../mock";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function StickerTrack({ clip, view, width, selection, onSelect }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "sticker" && s.id === id);

  return (
    <div className={styles.track}>
      {clip.stickers.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        const asset = findSticker(item.assetId);
        return (
          <button
            key={item.id}
            type="button"
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "sticker", id: item.id }], ev.metaKey || ev.ctrlKey)}
            title={asset?.name ?? item.assetId}
          >
            <div className={styles.blockTitle}>{asset?.name ?? item.assetId}</div>
          </button>
        );
      })}
    </div>
  );
}
```

- [ ] **Step 3: 寫 `web/src/pages/Editor/timeline/VfxTrack.tsx`**

```tsx
import type { Clip, Selection } from "../../../types";
import { findFx } from "../../../mock";
import { t2x, type View } from "./geometry";
import styles from "./Track.module.css";

type Props = {
  clip: Clip;
  view: View;
  width: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function VfxTrack({ clip, view, width, selection, onSelect }: Props) {
  const isOn = (id: string) => selection.some((s) => s.kind === "vfx" && s.id === id);

  return (
    <div className={styles.track}>
      {clip.vfx.map((item) => {
        const left = t2x(item.start, view, width);
        const right = t2x(item.end, view, width);
        const asset = findFx(item.effectId);
        return (
          <button
            key={item.id}
            type="button"
            className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
            style={{ left, width: Math.max(2, right - left - 2) }}
            onClick={(ev) => onSelect([{ kind: "vfx", id: item.id }], ev.metaKey || ev.ctrlKey)}
            title={`${asset?.name ?? item.effectId}：${item.text}`}
          >
            <div className={styles.blockTitle}>{item.text}</div>
            <div className={styles.blockSub}>{asset?.name ?? item.effectId}</div>
          </button>
        );
      })}
    </div>
  );
}
```

- [ ] **Step 4: `Timeline.tsx` 掛上四軌**

新增 props 與軌道名欄／軌道區（文字軌可有多條，每條一列；名稱欄顯示 `word · 字幕` / `word · 花字` 與刪除鈕，最後一列有「＋ 字幕軌 / ＋ 花字軌」）：

```tsx
type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  onSetPlayhead: (t: number) => void;
  onAddTextTrack: (kind: "subtitle" | "fancy") => void;
  onRemoveTextTrack: (trackId: string) => void;
};
```

軌道名欄改成：

```tsx
<div className={styles.names}>
  <div className={styles.rulerCell} />
  <div className={styles.nameCell}>video</div>
  {clip.textTracks.map((t) => (
    <div key={t.id} className={styles.nameCell}>
      <span>word · {t.kind === "subtitle" ? "字幕" : "花字"}</span>
      {clip.textTracks.length > 1 && (
        <button
          type="button"
          className={styles.addTrack}
          onClick={() => onRemoveTextTrack(t.id)}
          title="刪除此文字軌"
        >
          ✕
        </button>
      )}
    </div>
  ))}
  <div className={styles.nameCell}>
    <button type="button" className={styles.addTrack} onClick={() => onAddTextTrack("subtitle")}>＋字幕軌</button>
    <button type="button" className={styles.addTrack} onClick={() => onAddTextTrack("fancy")}>＋花字軌</button>
  </div>
  <div className={styles.nameCell}>sticker</div>
  <div className={styles.nameCell}>VFX</div>
</div>
```

軌道區對應（順序必須與名稱欄一致，行高都是 52px）：

```tsx
<div className={styles.lane}>
  <VideoTrack clip={clip} view={view} width={width} selection={selection} onSelect={onSelect} />
</div>
{clip.textTracks.map((t) => (
  <div key={t.id} className={styles.lane}>
    <TextTrack track={t} view={view} width={width} selection={selection} onSelect={onSelect} />
  </div>
))}
<div className={styles.lane} />
<div className={styles.lane}>
  <StickerTrack clip={clip} view={view} width={width} selection={selection} onSelect={onSelect} />
</div>
<div className={styles.lane}>
  <VfxTrack clip={clip} view={view} width={width} selection={selection} onSelect={onSelect} />
</div>
```

（名稱欄的「＋字幕軌／＋花字軌」那一列，對應一條空的 `.lane` 佔位，維持左右對齊。）

- [ ] **Step 5: `EditorPage.tsx` 接上兩個新 handler**

```tsx
<Timeline
  clip={e.clip}
  total={e.total}
  playhead={e.playhead}
  selection={e.selection}
  onSelect={e.select}
  onSetPlayhead={e.setPlayhead}
  onAddTextTrack={(kind) => e.dispatch({ type: "addTextTrack", kind })}
  onRemoveTextTrack={(trackId) => e.dispatch({ type: "removeTextTrack", trackId })}
/>
```

- [ ] **Step 6: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 7: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add word, sticker and vfx tracks with selection"
```

---

### Task 6: 預覽改讀四軌

**Files:**
- Modify: `web/src/pages/Editor/Preview.tsx`, `web/src/pages/Editor/Preview.module.css`

**Interfaces:**
- Consumes: `Clip`、`segAt`、`findFilter` / `findFx` / `findSticker`
- Produces: `<Preview clip total playhead playing onTogglePlay />` — 依播放頭合成畫面

- [ ] **Step 1: 改寫 `Preview.tsx`**

播放頭決定：段落濾鏡、重疊的文字（`subtitle` 走底部字幕條、`fancy` 走大字）、重疊的貼圖、重疊的 VFX。

```tsx
import type { CSSProperties } from "react";
import type { Clip, TextItem, TextStyle } from "../../types";
import { findFilter, findFx, findSticker } from "../../mock";
import { segAt } from "./state/derive";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./Preview.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
};

/** Preview scale factor for the fx-text offset sliders, same as the handoff. */
const FX_SCALE = 0.16;

const overlaps = (i: { start: number; end: number }, t: number) => t >= i.start && t < i.end;

function textStyleToCss(style: TextStyle): CSSProperties {
  return {
    fontFamily: style.fontFamily,
    fontSize: style.fontSize,
    color: style.color,
    WebkitTextStroke: style.strokeWidth ? `${style.strokeWidth}px ${style.strokeColor}` : undefined,
    textShadow: style.shadow ? "0 2px 6px rgba(0,0,0,.6)" : undefined,
    textAlign: style.align,
    transform: `translate(${style.dx * FX_SCALE}px, ${style.dy * FX_SCALE}px) scale(${style.scale / 100})`,
  };
}

export function Preview({ clip, total, playhead, playing, onTogglePlay }: Props) {
  const seg = segAt(clip, playhead) ?? clip.segments[0];
  const filter = findFilter(seg.filter);

  const activeText = clip.textTracks.flatMap((t) =>
    t.items.filter((i) => overlaps(i, playhead)).map((i) => ({ item: i, kind: t.kind })),
  );
  const subtitles = activeText.filter((x) => x.kind === "subtitle").map((x) => x.item);
  const fancies = activeText.filter((x) => x.kind === "fancy").map((x) => x.item);
  const stickers = clip.stickers.filter((s) => overlaps(s, playhead));
  const vfxItems = clip.vfx.filter((v) => overlaps(v, playhead));

  const renderFancy = (item: TextItem) => (
    <div key={item.id} className={styles.fancy} style={textStyleToCss(item.style)}>
      {item.text}
    </div>
  );

  return (
    <>
      <div className={styles.frame}>
        <VideoPlaceholder
          ratio="fill"
          showPlay={false}
          className={styles.surface}
          filter={filter?.cssFilter}
          tint={filter?.tint}
        />

        <div className={styles.overlays}>
          <div className={styles.vignette} />

          <div className={styles.badge}>
            <span className={styles.dot} />
            LIVE 回放
          </div>
          <div className={styles.filterName}>{filter?.name ?? "無濾鏡"}</div>

          {stickers.map((s) => (
            <div
              key={s.id}
              className={styles.sticker}
              style={{ left: `${s.x}%`, top: `${s.y}%`, transform: `translate(-50%,-50%) scale(${s.scale / 100})` }}
            >
              {findSticker(s.assetId)?.name ?? s.assetId}
            </div>
          ))}

          <div className={styles.fancyWrap}>{fancies.map(renderFancy)}</div>

          {vfxItems.map((v) => (
            <div key={v.id} className={styles.vfx}>
              <span className={styles.vfxText}>{v.text}</span>
              <span className={styles.vfxName}>{findFx(v.effectId)?.name ?? v.effectId}</span>
            </div>
          ))}

          <div className={styles.subtitleWrap}>
            {subtitles.map((s) => (
              <div key={s.id} className={styles.subtitle} style={textStyleToCss(s.style)}>
                {s.text}
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className={styles.transport}>
        <button type="button" className={styles.play} onClick={onTogglePlay}>
          {playing ? "⏸" : "▶"}
        </button>
        <div className={styles.time}>
          <span className={styles.cur}>{fmtClock(playhead)}</span>{" "}
          <span className={styles.tot}>/ {fmtClock(total)}</span>
        </div>
        <div className={styles.scrub}>
          <div
            className={styles.scrubFill}
            style={{ width: `${total ? Math.min(100, (playhead / total) * 100) : 0}%` }}
          />
        </div>
      </div>
    </>
  );
}
```

- [ ] **Step 2: 補 `Preview.module.css` 需要的新 class**

保留既有的 `.frame` / `.surface` / `.overlays` / `.vignette` / `.badge` / `.dot` / `.filterName` / `.transport` / `.play` / `.time` / `.cur` / `.tot` / `.scrub` / `.scrubFill`，新增／取代：

```css
.fancyWrap { position: absolute; inset: 0; display: grid; place-items: center; pointer-events: none; padding: 0 18px; }
.fancy { font-weight: 900; letter-spacing: 2px; animation: popIn .25s; }

.subtitleWrap {
  position: absolute; left: 0; right: 0; bottom: 64px;
  display: flex; flex-direction: column; align-items: center; gap: 4px;
  padding: 0 18px; pointer-events: none;
}
.subtitle {
  background: rgba(0, 0, 0, .62);
  backdrop-filter: blur(3px);
  font-weight: 700;
  line-height: 1.4;
  padding: 6px 12px;
  border-radius: 9px;
  text-wrap: balance;
}

.sticker {
  position: absolute;
  display: grid;
  place-items: center;
  width: 64px;
  height: 64px;
  border-radius: 12px;
  background: var(--ph-stripe-a);
  border: 1px solid var(--line-soft);
  color: var(--text-3);
  font-size: 11px;
  pointer-events: none;
}

.vfx {
  position: absolute;
  top: 56px;
  left: 12px;
  display: flex;
  align-items: baseline;
  gap: 6px;
  pointer-events: none;
}
.vfxText {
  font-size: 26px;
  font-weight: 900;
  color: #fff;
  -webkit-text-stroke: 2px var(--accent);
  text-shadow: 0 3px 0 var(--accent-55);
}
.vfxName { font-size: 10px; color: var(--text-3); }
```

原本的 `.punchWrap` / `.punch` / `.subtitleText` / `.chat` / `.bubble` / `.segLabel` 已無人使用，一併刪掉。

- [ ] **Step 3: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 4: Commit**

```bash
git add web/src/pages/Editor/Preview.tsx web/src/pages/Editor/Preview.module.css
git commit -m "feat(web): compose preview from all four tracks"
```

---

### Task 7: 左欄素材庫與拖放進軌

**Files:**
- Create: `web/src/pages/Editor/library/AssetLibrary.tsx`, `web/src/pages/Editor/library/AssetLibrary.module.css`
- Modify: `web/src/pages/Editor/timeline/StickerTrack.tsx`, `web/src/pages/Editor/timeline/VfxTrack.tsx`（成為 drop target）
- Modify: `web/src/pages/Editor/timeline/Timeline.tsx`, `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `STICKER_ASSETS` / `FX_ASSETS` / `FX_FAMILY_LABEL`、`x2t`
- Produces:
  - `<AssetLibrary />` — 分類 tab（貼圖／特效字）＋ 縮圖 grid；每格 `draggable`，`dataTransfer` 帶 `application/x-prism-asset` = `{"kind":"sticker"|"vfx","id":"…"}`
  - `StickerTrack` / `VfxTrack` 新增 prop `onDropAsset(assetId: string, atSec: number)`
  - `Timeline` 新增 prop `onAddSticker(assetId, atSec)` / `onAddVfx(effectId, atSec)`

拖放用 HTML5 drag and drop（原生 API，不裝套件）。

- [ ] **Step 1: 寫 `web/src/pages/Editor/library/AssetLibrary.module.css`**

```css
.wrap { display: flex; flex-direction: column; height: 100%; min-height: 0; }

.tabs { display: flex; gap: 4px; padding: 12px 12px 8px; flex: none; }
.tab {
  flex: 1;
  background: var(--card);
  color: var(--text-3);
  border: 1px solid var(--line-soft);
  border-radius: 9px;
  padding: 7px 0;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
}
.tab.on { background: var(--accent-18); color: var(--accent); border-color: var(--accent-45); }

.hint { padding: 0 12px 8px; font-size: 11px; color: var(--text-4); flex: none; }

.grid {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 8px;
  padding: 0 12px 12px;
  align-content: start;
}

.cell {
  border-radius: 10px;
  overflow: hidden;
  background: var(--card);
  border: 1px solid var(--line-soft);
  cursor: grab;
  text-align: center;
}
.cell:hover { border-color: var(--accent-45); }
.cell:active { cursor: grabbing; }

.thumb {
  height: 54px;
  display: grid;
  place-items: center;
  background-color: var(--ph-bg);
  background-image: repeating-linear-gradient(135deg, var(--ph-stripe-a) 0 10px, var(--ph-stripe-b) 10px 20px);
  color: var(--text-3);
  font-size: 16px;
}
.label {
  padding: 5px 4px 6px;
  font-size: 10.5px;
  line-height: 1.25;
  color: var(--text-2);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.family { font-size: 9.5px; color: var(--text-4); }
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/library/AssetLibrary.tsx`**

```tsx
import { useState } from "react";
import { FX_ASSETS, FX_FAMILY_LABEL, STICKER_ASSETS } from "../../../mock";
import styles from "./AssetLibrary.module.css";

export const ASSET_MIME = "application/x-prism-asset";

export type AssetDrag = { kind: "sticker" | "vfx"; id: string };

export function AssetLibrary() {
  const [tab, setTab] = useState<"sticker" | "vfx">("sticker");

  const startDrag = (ev: React.DragEvent, payload: AssetDrag) => {
    ev.dataTransfer.setData(ASSET_MIME, JSON.stringify(payload));
    ev.dataTransfer.effectAllowed = "copy";
  };

  return (
    <div className={styles.wrap}>
      <div className={styles.tabs}>
        <button
          type="button"
          className={`${styles.tab} ${tab === "sticker" ? styles.on : ""}`}
          onClick={() => setTab("sticker")}
        >
          貼圖
        </button>
        <button
          type="button"
          className={`${styles.tab} ${tab === "vfx" ? styles.on : ""}`}
          onClick={() => setTab("vfx")}
        >
          特效字
        </button>
      </div>

      <p className={styles.hint}>拖到下方 {tab === "sticker" ? "sticker" : "VFX"} 軌即可加入</p>

      <div className={styles.grid}>
        {tab === "sticker"
          ? STICKER_ASSETS.map((a) => (
              <div
                key={a.id}
                className={styles.cell}
                draggable
                onDragStart={(ev) => startDrag(ev, { kind: "sticker", id: a.id })}
              >
                <div className={styles.thumb}>🖼</div>
                <div className={styles.label}>{a.name}</div>
                <div className={styles.family}>{a.category}</div>
              </div>
            ))
          : FX_ASSETS.map((a) => (
              <div
                key={a.id}
                className={styles.cell}
                draggable
                onDragStart={(ev) => startDrag(ev, { kind: "vfx", id: a.id })}
              >
                <div className={styles.thumb}>✨</div>
                <div className={styles.label}>{a.name.split("·")[1] ?? a.name}</div>
                <div className={styles.family}>{FX_FAMILY_LABEL[a.family] ?? a.family}</div>
              </div>
            ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 3: `StickerTrack` / `VfxTrack` 變成 drop target**

兩支各加一個 prop `onDropAsset(assetId: string, atSec: number)`，並在最外層 `div.track` 上加：

```tsx
onDragOver={(ev) => {
  if (ev.dataTransfer.types.includes(ASSET_MIME)) {
    ev.preventDefault();
    ev.dataTransfer.dropEffect = "copy";
  }
}}
onDrop={(ev) => {
  const raw = ev.dataTransfer.getData(ASSET_MIME);
  if (!raw) return;
  ev.preventDefault();
  const payload = JSON.parse(raw) as AssetDrag;
  const expected = "sticker"; // VfxTrack 用 "vfx"
  if (payload.kind !== expected) return;
  const x = ev.clientX - ev.currentTarget.getBoundingClientRect().left;
  onDropAsset(payload.id, Math.max(0, x2t(x, view, width)));
}}
```

`import { ASSET_MIME, type AssetDrag } from "../library/AssetLibrary";` 與 `import { t2x, x2t, type View } from "./geometry";`。

- [ ] **Step 4: `Timeline.tsx` 傳遞 handler**

`Timeline` props 新增：

```tsx
onAddSticker: (assetId: string, atSec: number) => void;
onAddVfx: (effectId: string, atSec: number) => void;
```

並轉給對應軌道：`<StickerTrack … onDropAsset={onAddSticker} />`、`<VfxTrack … onDropAsset={onAddVfx} />`。

- [ ] **Step 5: `EditorPage.tsx` 接上左欄與兩個 handler**

```tsx
<aside className={styles.left}>
  <AssetLibrary />
</aside>
```

```tsx
onAddSticker={(assetId, atSec) => e.dispatch({ type: "addSticker", assetId, start: atSec })}
onAddVfx={(effectId, atSec) => e.dispatch({ type: "addVfx", effectId, start: atSec })}
```

- [ ] **Step 6: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 7: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add asset library with drag-and-drop onto sticker and vfx tracks"
```

---

### Task 8: 右欄濾鏡 chips 與文字分頁面板

**Files:**
- Create: `web/src/pages/Editor/inspector/InspectorPanel.tsx`, `web/src/pages/Editor/inspector/InspectorPanel.module.css`
- Create: `web/src/pages/Editor/inspector/FilterChips.tsx`
- Create: `web/src/pages/Editor/inspector/TextList.tsx`
- Create: `web/src/pages/Editor/inspector/TextStyleForm.tsx`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `FILTER_ASSETS` / `FILTER_FAMILY_LABEL` / `TRANSITIONS`、`Selection`、`EditorAction`、`segLayout`
- Produces: `<InspectorPanel clip selection onDispatch onSelect />`（內部再分 `FilterChips` / `TextList` / `TextStyleForm`）

面板結構：
- 上：濾鏡家族下拉 ＋ 該家族 chips。點 chip → `setSegmentFilter` 套到**目前選中的段落**；若沒有選中段落，chips 停用並顯示提示。若選中段落且不是最後一段，下面多一列轉場下拉。
- 下：分頁「清單 / 樣式」。

- [ ] **Step 1: 寫 `web/src/pages/Editor/inspector/InspectorPanel.module.css`**

```css
.wrap { display: flex; flex-direction: column; height: 100%; min-height: 0; }

.section { padding: 14px 14px 12px; border-bottom: 1px solid var(--line); flex: none; }
.label { font-size: 11px; font-weight: 700; letter-spacing: 1px; color: var(--text-4); margin-bottom: 8px; }
.hint { font-size: 11.5px; color: var(--text-4); }

.select, .input {
  width: 100%;
  background: var(--input-bg);
  color: var(--text);
  border: 1px solid var(--border-control);
  border-radius: 9px;
  padding: 8px 10px;
  font-size: 13px;
}

.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
.chip {
  background: var(--card);
  color: var(--text-2);
  border: 1px solid var(--line-soft);
  border-radius: 8px;
  padding: 6px 9px;
  font-size: 11.5px;
  cursor: pointer;
}
.chip:hover:not(:disabled) { border-color: var(--accent-45); color: var(--text); }
.chip.on { background: var(--accent-18); color: var(--accent); border-color: var(--accent-45); }
.chip:disabled { opacity: .4; cursor: not-allowed; }

.row { display: flex; align-items: center; gap: 8px; margin-top: 10px; }
.rowLabel { width: 56px; flex: none; font-size: 12px; color: var(--text-2); }

.tabs { display: flex; gap: 4px; padding: 10px 14px 0; flex: none; }
.tab {
  flex: 1;
  background: transparent;
  color: var(--text-3);
  border: 1px solid transparent;
  border-radius: 9px 9px 0 0;
  padding: 7px 0;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
}
.tab.on { background: var(--card); color: var(--accent); border-color: var(--line-soft); border-bottom-color: transparent; }

.panel { flex: 1; min-height: 0; overflow-y: auto; padding: 12px 14px 16px; }

.textRow {
  display: flex;
  gap: 8px;
  align-items: center;
  padding: 7px 8px;
  border-radius: 8px;
  border: 1px solid transparent;
  cursor: pointer;
}
.textRow:hover { background: var(--card); }
.textRow.on { background: var(--accent-10); border-color: var(--accent-45); }
.time { font-family: var(--font-mono); font-size: 10.5px; color: var(--text-4); flex: none; width: 70px; }
.kind { font-size: 10px; color: var(--accent); flex: none; }
.textInput {
  flex: 1;
  min-width: 0;
  background: transparent;
  border: none;
  color: var(--text);
  font-size: 13px;
  padding: 2px 0;
}
.textInput:focus { outline: none; border-bottom: 1px solid var(--accent); }

.slider { flex: 1; accent-color: var(--accent); }
.color { width: 34px; height: 26px; padding: 0; border: 1px solid var(--border-control); border-radius: 6px; background: none; }

.apply {
  width: 100%;
  margin-top: 14px;
  background: var(--accent-16);
  color: var(--accent);
  border: 1px solid var(--accent-45);
  border-radius: 9px;
  padding: 9px 0;
  font-size: 12.5px;
  font-weight: 700;
  cursor: pointer;
}
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/inspector/FilterChips.tsx`**

```tsx
import { useState } from "react";
import type { Clip, VideoSegment } from "../../../types";
import { FILTER_ASSETS, FILTER_FAMILY_LABEL, TRANSITIONS } from "../../../mock";
import type { EditorAction } from "../state/editorReducer";
import styles from "./InspectorPanel.module.css";

type Props = {
  clip: Clip;
  segment: VideoSegment | undefined; // the selected segment, if any
  onDispatch: (a: EditorAction) => void;
};

const FAMILIES = [...new Set(FILTER_ASSETS.map((f) => f.family))];

export function FilterChips({ clip, segment, onDispatch }: Props) {
  const [family, setFamily] = useState(FAMILIES[0]);
  const isLast = segment ? clip.segments[clip.segments.length - 1]?.id === segment.id : false;

  return (
    <div className={styles.section}>
      <div className={styles.label}>濾鏡</div>
      <select className={styles.select} value={family} onChange={(ev) => setFamily(ev.target.value)}>
        {FAMILIES.map((f) => (
          <option key={f} value={f}>{FILTER_FAMILY_LABEL[f] ?? f}</option>
        ))}
      </select>

      <div className={styles.chips}>
        {FILTER_ASSETS.filter((f) => f.family === family).map((f) => (
          <button
            key={f.id}
            type="button"
            disabled={!segment}
            className={`${styles.chip} ${segment?.filter === f.id ? styles.on : ""}`}
            onClick={() => segment && onDispatch({ type: "setSegmentFilter", segId: segment.id, filterId: f.id })}
          >
            {f.name}
          </button>
        ))}
      </div>

      {!segment && <p className={styles.hint}>先在 video 軌選一個段落，才能套用濾鏡。</p>}

      {segment && !isLast && (
        <div className={styles.row}>
          <span className={styles.rowLabel}>轉場</span>
          <select
            className={styles.select}
            value={segment.transitionOut ?? "硬切"}
            onChange={(ev) => onDispatch({ type: "setTransition", segId: segment.id, transition: ev.target.value })}
          >
            {TRANSITIONS.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 3: 寫 `web/src/pages/Editor/inspector/TextList.tsx`**

```tsx
import type { Clip, Selection } from "../../../types";
import { fmtClock } from "../../../lib/format";
import type { EditorAction } from "../state/editorReducer";
import styles from "./InspectorPanel.module.css";

type Props = {
  clip: Clip;
  selection: Selection[];
  onDispatch: (a: EditorAction) => void;
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function TextList({ clip, selection, onDispatch, onSelect }: Props) {
  const rows = clip.textTracks
    .flatMap((t) => t.items.map((item) => ({ item, kind: t.kind })))
    .sort((a, b) => a.item.start - b.item.start);

  if (!rows.length) return <p className={styles.hint}>這支備選片還沒有文字。</p>;

  return (
    <div>
      {rows.map(({ item, kind }) => {
        const on = selection.some((s) => s.kind === "text" && s.id === item.id);
        return (
          <div
            key={item.id}
            className={`${styles.textRow} ${on ? styles.on : ""}`}
            onClick={() => onSelect([{ kind: "text", id: item.id }], false)}
          >
            <span className={styles.time}>{fmtClock(item.start)}–{fmtClock(item.end)}</span>
            <span className={styles.kind}>{kind === "subtitle" ? "字幕" : "花字"}</span>
            <input
              className={styles.textInput}
              value={item.text}
              onChange={(ev) => onDispatch({ type: "setTextContent", itemId: item.id, text: ev.target.value })}
            />
          </div>
        );
      })}
    </div>
  );
}
```

- [ ] **Step 4: 寫 `web/src/pages/Editor/inspector/TextStyleForm.tsx`**

```tsx
import type { TextItem, TextTrack } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import styles from "./InspectorPanel.module.css";

type Props = {
  item: TextItem | undefined;
  track: TextTrack | undefined;
  onDispatch: (a: EditorAction) => void;
};

const FONTS = ["Noto Sans TC", "JetBrains Mono", "system-ui"];

export function TextStyleForm({ item, track, onDispatch }: Props) {
  if (!item) return <p className={styles.hint}>先選一句文字（時間軸的 word 軌，或「清單」分頁）。</p>;

  const s = item.style;
  const patch = (p: Partial<typeof s>) => onDispatch({ type: "setTextStyle", itemId: item.id, patch: p });

  return (
    <div>
      <div className={styles.row}>
        <span className={styles.rowLabel}>字型</span>
        <select className={styles.select} value={s.fontFamily} onChange={(e) => patch({ fontFamily: e.target.value })}>
          {FONTS.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>字級</span>
        <input className={styles.slider} type="range" min={10} max={80}
          value={s.fontSize} onChange={(e) => patch({ fontSize: Number(e.target.value) })} />
        <span className={styles.time}>{s.fontSize}px</span>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>顏色</span>
        <input className={styles.color} type="color" value={s.color} onChange={(e) => patch({ color: e.target.value })} />
        <span className={styles.rowLabel}>描邊</span>
        <input className={styles.color} type="color" value={s.strokeColor} onChange={(e) => patch({ strokeColor: e.target.value })} />
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>描邊粗細</span>
        <input className={styles.slider} type="range" min={0} max={6}
          value={s.strokeWidth} onChange={(e) => patch({ strokeWidth: Number(e.target.value) })} />
        <span className={styles.time}>{s.strokeWidth}px</span>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>陰影</span>
        <input type="checkbox" checked={s.shadow} onChange={(e) => patch({ shadow: e.target.checked })} />
        <span className={styles.rowLabel}>對齊</span>
        <select className={styles.select} value={s.align}
          onChange={(e) => patch({ align: e.target.value as typeof s.align })}>
          <option value="left">靠左</option>
          <option value="center">置中</option>
          <option value="right">靠右</option>
        </select>
      </div>

      <div className={styles.row}>
        <span className={styles.rowLabel}>左右</span>
        <input className={styles.slider} type="range" min={-400} max={400}
          value={s.dx} onChange={(e) => patch({ dx: Number(e.target.value) })} />
      </div>
      <div className={styles.row}>
        <span className={styles.rowLabel}>上下</span>
        <input className={styles.slider} type="range" min={-400} max={400}
          value={s.dy} onChange={(e) => patch({ dy: Number(e.target.value) })} />
      </div>
      <div className={styles.row}>
        <span className={styles.rowLabel}>大小</span>
        <input className={styles.slider} type="range" min={40} max={150}
          value={s.scale} onChange={(e) => patch({ scale: Number(e.target.value) })} />
      </div>

      {track && (
        <button
          type="button"
          className={styles.apply}
          onClick={() => onDispatch({ type: "applyStyleToTrack", trackId: track.id, style: s })}
        >
          套用到整軌（{track.kind === "subtitle" ? "字幕" : "花字"}）
        </button>
      )}
    </div>
  );
}
```

- [ ] **Step 5: 寫 `web/src/pages/Editor/inspector/InspectorPanel.tsx`**

```tsx
import { useState } from "react";
import type { Clip, Selection } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import { FilterChips } from "./FilterChips";
import { TextList } from "./TextList";
import { TextStyleForm } from "./TextStyleForm";
import styles from "./InspectorPanel.module.css";

type Props = {
  clip: Clip;
  selection: Selection[];
  onDispatch: (a: EditorAction) => void;
  onSelect: (sel: Selection[], additive: boolean) => void;
};

export function InspectorPanel({ clip, selection, onDispatch, onSelect }: Props) {
  const [tab, setTab] = useState<"list" | "style">("list");

  const segSel = selection.find((s) => s.kind === "segment");
  const segment = segSel ? clip.segments.find((s) => s.id === segSel.id) : undefined;

  const textSel = selection.find((s) => s.kind === "text");
  const track = textSel ? clip.textTracks.find((t) => t.items.some((i) => i.id === textSel.id)) : undefined;
  const item = textSel ? track?.items.find((i) => i.id === textSel.id) : undefined;

  return (
    <div className={styles.wrap}>
      <FilterChips clip={clip} segment={segment} onDispatch={onDispatch} />

      <div className={styles.tabs}>
        <button type="button" className={`${styles.tab} ${tab === "list" ? styles.on : ""}`} onClick={() => setTab("list")}>
          清單
        </button>
        <button type="button" className={`${styles.tab} ${tab === "style" ? styles.on : ""}`} onClick={() => setTab("style")}>
          樣式
        </button>
      </div>

      <div className={styles.panel}>
        {tab === "list" ? (
          <TextList clip={clip} selection={selection} onDispatch={onDispatch} onSelect={onSelect} />
        ) : (
          <TextStyleForm item={item} track={track} onDispatch={onDispatch} />
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 6: `EditorPage.tsx` 接上右欄，並讓「重骰」有語意**

右欄：

```tsx
<aside className={styles.right}>
  <InspectorPanel clip={e.clip} selection={e.selection} onDispatch={e.dispatch} onSelect={e.select} />
</aside>
```

重骰：重新指派各段濾鏡（在新模型下這是最直接的對應）：

```tsx
const reroll = () => {
  if (!e.clip) return;
  e.clip.segments.forEach((seg, i) => {
    const f = FILTER_ASSETS[(i * 3 + Math.floor(performance.now())) % FILTER_ASSETS.length];
    e.dispatch({ type: "setSegmentFilter", segId: seg.id, filterId: f.id });
  });
};
```

並 `import { FILTER_ASSETS } from "../../mock";`，把 `onReroll={reroll}` 傳給 `TopBar`。

- [ ] **Step 7: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 8: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add filter chips and tabbed text panel"
```

---

### Task 9: 拖拉編輯（移動／拉伸／吸附／跨軌／框選）

**Files:**
- Create: `web/src/pages/Editor/timeline/useDragEdit.ts`
- Modify: `web/src/pages/Editor/timeline/Track.module.css`（加 handle 與框選矩形）
- Modify: `web/src/pages/Editor/timeline/VideoTrack.tsx`, `TextTrack.tsx`, `StickerTrack.tsx`, `VfxTrack.tsx`（加拖拉 handle）
- Modify: `web/src/pages/Editor/timeline/Timeline.tsx`（框選層 ＋ 把 drag 狀態接進來）
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `pxPerSec` / `x2t`、`EditorAction`、`Selection`
- Produces: `useDragEdit({ clip, view, width, playhead, selection, onSelect, dispatch })` 回傳
  ```ts
  {
    onBlockPointerDown(ev: React.PointerEvent, sel: Selection, mode: "move" | "resize-start" | "resize-end"): void;
    onLanePointerDown(ev: React.PointerEvent): void;   // 在空白處按下 → 框選 / 清除選取
    onPointerMove(ev: React.PointerEvent): void;       // 掛在 .lanes 容器上
    onPointerUp(ev: React.PointerEvent): void;         // 掛在 .lanes 容器上；結算框選
    marquee: { x: number; y: number; w: number; h: number } | null;   // 框選矩形（容器座標）
    dragging: boolean;
  }
  ```

吸附規則：拖拉時計算候選吸附點（播放頭、各段落邊界、同軌相鄰塊邊緣），若螢幕距離 < 8px 就吸過去。

- [ ] **Step 1: 寫 `web/src/pages/Editor/timeline/useDragEdit.ts`**

```ts
import { useCallback, useRef, useState } from "react";
import type { Clip, SelKind, Selection } from "../../../types";
import type { EditorAction } from "../state/editorReducer";
import { segLayout } from "../state/derive";
import { pxPerSec, x2t, type View } from "./geometry";

const SNAP_PX = 8;

type DragState =
  | { mode: "move"; startX: number; lastDelta: number }
  | { mode: "resize-start" | "resize-end"; sel: Selection; startX: number }
  | { mode: "marquee"; startX: number; startY: number; x: number; y: number };

type Args = {
  clip: Clip;
  view: View;
  width: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean) => void;
  dispatch: (a: EditorAction) => void;
};

export function useDragEdit({ clip, view, width, playhead, selection, onSelect, dispatch }: Args) {
  const [drag, setDrag] = useState<DragState | null>(null);
  const dragRef = useRef<DragState | null>(null);
  dragRef.current = drag;

  /** Times worth snapping to: playhead + every segment boundary. */
  const snapTargets = useCallback(() => {
    const layout = segLayout(clip);
    return [playhead, 0, ...layout.map((l) => l.end)];
  }, [clip, playhead]);

  const snap = useCallback(
    (t: number) => {
      const pps = pxPerSec(view, width);
      let best = t;
      let bestPx = SNAP_PX;
      for (const target of snapTargets()) {
        const px = Math.abs((target - t) * pps);
        if (px < bestPx) {
          bestPx = px;
          best = target;
        }
      }
      return best;
    },
    [snapTargets, view, width],
  );

  const onBlockPointerDown = useCallback(
    (ev: React.PointerEvent, sel: Selection, mode: "move" | "resize-start" | "resize-end") => {
      ev.stopPropagation();
      ev.preventDefault();
      (ev.target as Element).setPointerCapture?.(ev.pointerId);

      const additive = ev.metaKey || ev.ctrlKey;
      const alreadySelected = selection.some((s) => s.kind === sel.kind && s.id === sel.id);
      if (!alreadySelected) onSelect([sel], additive);

      if (mode === "move") setDrag({ mode: "move", startX: ev.clientX, lastDelta: 0 });
      else setDrag({ mode, sel, startX: ev.clientX });
    },
    [onSelect, selection],
  );

  const onLanePointerDown = useCallback(
    (ev: React.PointerEvent) => {
      if (ev.button !== 0) return;
      const rect = ev.currentTarget.getBoundingClientRect();
      setDrag({
        mode: "marquee",
        startX: ev.clientX - rect.left,
        startY: ev.clientY - rect.top,
        x: ev.clientX - rect.left,
        y: ev.clientY - rect.top,
      });
      if (!ev.metaKey && !ev.ctrlKey) onSelect([], false);
    },
    [onSelect],
  );

  const onPointerMove = useCallback(
    (ev: React.PointerEvent) => {
      const d = dragRef.current;
      if (!d) return;
      const pps = pxPerSec(view, width);

      if (d.mode === "move") {
        const rawDelta = (ev.clientX - d.startX) / pps;
        // Snap the *first* selected item's start to a snap target.
        const step = rawDelta - d.lastDelta;
        if (Math.abs(step) < 0.0005) return;
        dispatch({ type: "moveItems", selection: selection.filter((s) => s.kind !== "segment"), deltaSec: step });
        setDrag({ ...d, lastDelta: rawDelta });
        return;
      }

      if (d.mode === "resize-start" || d.mode === "resize-end") {
        const rect = (ev.currentTarget as HTMLElement).getBoundingClientRect();
        const t = snap(x2t(ev.clientX - rect.left, view, width));
        if (d.sel.kind === "segment") {
          // Segments resize in source time; convert screen delta directly.
          const deltaSec = (ev.clientX - d.startX) / pps;
          dispatch({
            type: "resizeSegment",
            segId: d.sel.id,
            edge: d.mode === "resize-start" ? "start" : "end",
            deltaSec,
          });
          setDrag({ ...d, startX: ev.clientX });
        } else {
          dispatch({
            type: "resizeItem",
            sel: d.sel,
            edge: d.mode === "resize-start" ? "start" : "end",
            timeSec: t,
          });
        }
        return;
      }

      if (d.mode === "marquee") {
        const rect = (ev.currentTarget as HTMLElement).getBoundingClientRect();
        setDrag({ ...d, x: ev.clientX - rect.left, y: ev.clientY - rect.top });
      }
    },
    [dispatch, selection, snap, view, width],
  );

  const onPointerUp = useCallback(
    (ev: React.PointerEvent) => {
      const d = dragRef.current;
      setDrag(null);
      if (!d || d.mode !== "marquee") return;

      // Marquee: select every block whose time range intersects the swept x-range.
      const x1 = Math.min(d.startX, d.x);
      const x2 = Math.max(d.startX, d.x);
      if (x2 - x1 < 4) return;
      const tA = x2t(x1, view, width);
      const tB = x2t(x2, view, width);
      const hit = (i: { start: number; end: number }) => i.start < tB && i.end > tA;

      const picked: Selection[] = [
        ...clip.textTracks.flatMap((t) =>
          t.items.filter(hit).map((i) => ({ kind: "text" as SelKind, id: i.id })),
        ),
        ...clip.stickers.filter(hit).map((s) => ({ kind: "sticker" as SelKind, id: s.id })),
        ...clip.vfx.filter(hit).map((v) => ({ kind: "vfx" as SelKind, id: v.id })),
      ];
      onSelect(picked, ev.metaKey || ev.ctrlKey);
    },
    [clip, onSelect, view, width],
  );

  const marquee =
    drag?.mode === "marquee"
      ? {
          x: Math.min(drag.startX, drag.x),
          y: Math.min(drag.startY, drag.y),
          w: Math.abs(drag.x - drag.startX),
          h: Math.abs(drag.y - drag.startY),
        }
      : null;

  return {
    onBlockPointerDown,
    onLanePointerDown,
    onPointerMove,
    onPointerUp,
    marquee,
    dragging: !!drag,
  };
}
```

- [ ] **Step 2: `Track.module.css` 加 handle 與框選矩形**

```css
.handle {
  position: absolute;
  top: 0;
  bottom: 0;
  width: 6px;
  cursor: ew-resize;
  z-index: 2;
}
.handleStart { left: 0; }
.handleEnd { right: 0; }
.handle:hover { background: var(--accent-40); }

.marquee {
  position: absolute;
  border: 1px solid var(--accent);
  background: var(--accent-16);
  pointer-events: none;
  z-index: 7;
}
```

- [ ] **Step 3: 四支軌道的塊加上 pointer handler 與 handle**

以 `TextTrack.tsx` 為例（`StickerTrack` / `VfxTrack` / `VideoTrack` 同法，`sel.kind` 各自不同）：

塊的 `<button>` 改成 `<div>`（button 內不能再放互動元素），並加：

```tsx
<div
  key={item.id}
  className={`${styles.block} ${isOn(item.id) ? styles.on : ""}`}
  style={{ left, width: Math.max(2, right - left - 2) }}
  onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "text", id: item.id }, "move")}
  title={item.text}
>
  <div
    className={`${styles.handle} ${styles.handleStart}`}
    onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "text", id: item.id }, "resize-start")}
  />
  <div className={styles.blockTitle}>{item.text}</div>
  <div
    className={`${styles.handle} ${styles.handleEnd}`}
    onPointerDown={(ev) => onBlockPointerDown(ev, { kind: "text", id: item.id }, "resize-end")}
  />
</div>
```

新增 prop：`onBlockPointerDown: (ev: React.PointerEvent, sel: Selection, mode: "move" | "resize-start" | "resize-end") => void`，取代原本的 `onSelect`（選取由 `onBlockPointerDown` 內部處理）。

`VideoTrack` 的段落塊：`move` 模式對段落沒有意義（段落是相接的），改成拖到相鄰段落上方時觸發 `reorderSegment`。做法：`VideoTrack` 的塊 `onPointerDown` 只傳 `resize-start` / `resize-end`；整段移動改用塊上的 `⇄` 小鈕，點一下與**下一段**互換順序：

```tsx
<button
  type="button"
  className={styles.swapBtn}
  onClick={(ev) => {
    ev.stopPropagation();
    onSwap(seg.id, idx + 1);
  }}
  title="與下一段交換順序"
>
  ⇄
</button>
```

`Track.module.css` 補：

```css
.swapBtn {
  position: absolute;
  right: 8px;
  top: 4px;
  background: var(--card);
  color: var(--text-3);
  border: 1px solid var(--border-control);
  border-radius: 6px;
  font-size: 10px;
  padding: 1px 5px;
  cursor: pointer;
  z-index: 3;
}
.swapBtn:hover { color: var(--accent); border-color: var(--accent-45); }
```

`VideoTrack` 新增 prop `onSwap(segId: string, toIndex: number)`；最後一段不顯示此鈕。

- [ ] **Step 4: `Timeline.tsx` 接上 `useDragEdit`**

在 `.lanes` 容器上掛 `onPointerMove` / `onPointerUp` / `onPointerDown`（框選），並在其中畫 `marquee`：

```tsx
const drag = useDragEdit({ clip, view, width, playhead, selection, onSelect, dispatch });

<div
  className={styles.lanes}
  ref={lanesRef}
  onPointerDown={drag.onLanePointerDown}
  onPointerMove={drag.onPointerMove}
  onPointerUp={drag.onPointerUp}
>
  … ruler / lanes …
  {drag.marquee && (
    <div
      className={trackStyles.marquee}
      style={{ left: drag.marquee.x, top: drag.marquee.y, width: drag.marquee.w, height: drag.marquee.h }}
    />
  )}
  <div className={styles.playhead} style={{ left: phX }}>…</div>
</div>
```

`Timeline` 新增 props：`dispatch: (a: EditorAction) => void`、`onSwap: (segId: string, toIndex: number) => void`，並把 `drag.onBlockPointerDown` 傳給四支軌道。

- [ ] **Step 5: 跨軌拖曳（文字塊在文字軌之間搬）**

文字軌的 lane `<div className={styles.lane}>` 加 drop 行為：拖曳中的文字塊放開時，若指標落在**另一條**文字軌的 lane 上，就派 `moveTextToTrack`。實作方式：在 `TextTrack` 的 lane 容器上：

```tsx
onPointerUp={(ev) => {
  const sel = selection.find((s) => s.kind === "text");
  if (!dragging || !sel) return;
  const inThisTrack = track.items.some((i) => i.id === sel.id);
  if (!inThisTrack) onDispatch({ type: "moveTextToTrack", itemId: sel.id, trackId: track.id });
  ev.stopPropagation();
}}
```

`TextTrack` 新增 props：`dragging: boolean`、`onDispatch: (a: EditorAction) => void`、`selection`。

- [ ] **Step 6: `EditorPage.tsx` 傳 `dispatch` 與 `onSwap`**

```tsx
<Timeline
  …
  dispatch={e.dispatch}
  onSwap={(segId, toIndex) => e.dispatch({ type: "reorderSegment", segId, toIndex })}
/>
```

- [ ] **Step 7: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 8: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add drag editing with snapping, marquee select and cross-track move"
```

---

### Task 10: Undo/Redo、快捷鍵、收尾

**Files:**
- Create: `web/src/pages/Editor/state/useShortcuts.ts`
- Modify: `web/src/pages/Editor/EditorPage.tsx`
- Modify: `web/src/pages/Editor/timeline/Timeline.module.css`, `Timeline.tsx`（工具列加 undo/redo 鈕）
- Modify: `README.md`

**Interfaces:**
- Consumes: `useEditorState` 的 `undo` / `redo` / `canUndo` / `canRedo` / `selection` / `dispatch` / `togglePlay`
- Produces: `useShortcuts({ onUndo, onRedo, onDelete, onTogglePlay })` — 綁在 `window` 上的鍵盤事件

- [ ] **Step 1: 寫 `web/src/pages/Editor/state/useShortcuts.ts`**

```ts
import { useEffect } from "react";

type Args = {
  onUndo: () => void;
  onRedo: () => void;
  onDelete: () => void;
  onTogglePlay: () => void;
};

/** Editor-wide keys. Ignored while typing in an input/select/textarea. */
export function useShortcuts({ onUndo, onRedo, onDelete, onTogglePlay }: Args) {
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      const el = ev.target as HTMLElement | null;
      const tag = el?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || el?.isContentEditable) return;

      const meta = ev.metaKey || ev.ctrlKey;
      if (meta && ev.key.toLowerCase() === "z") {
        ev.preventDefault();
        if (ev.shiftKey) onRedo();
        else onUndo();
        return;
      }
      if (ev.key === "Delete" || ev.key === "Backspace") {
        ev.preventDefault();
        onDelete();
        return;
      }
      if (ev.code === "Space") {
        ev.preventDefault();
        onTogglePlay();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onUndo, onRedo, onDelete, onTogglePlay]);
}
```

- [ ] **Step 2: `EditorPage.tsx` 掛上快捷鍵**

在 `EditorView` 內（早於 early return 之後的 JSX，但 hook 必須無條件呼叫，所以放在 `useEditorState` 之後、`if (!e.session…)` 之前）：

```tsx
useShortcuts({
  onUndo: e.undo,
  onRedo: e.redo,
  onDelete: () => e.selection.length && e.dispatch({ type: "deleteSelection", selection: e.selection }),
  onTogglePlay: e.togglePlay,
});
```

- [ ] **Step 3: 時間軸工具列加 undo / redo / 刪除鈕**

`Timeline` 新增 props：`canUndo` / `canRedo` / `onUndo` / `onRedo` / `onDeleteSelection` / `selectionCount`，工具列插入：

```tsx
<button type="button" className={styles.toolBtn} disabled={!canUndo} onClick={onUndo} title="復原 ⌘Z">↺</button>
<button type="button" className={styles.toolBtn} disabled={!canRedo} onClick={onRedo} title="重做 ⌘⇧Z">↻</button>
<button
  type="button"
  className={styles.toolBtn}
  disabled={!selectionCount}
  onClick={onDeleteSelection}
  title="刪除選中 (Delete)"
>
  🗑 {selectionCount || ""}
</button>
```

`Timeline.module.css` 補：

```css
.toolBtn:disabled { opacity: .35; cursor: not-allowed; }
```

`EditorPage.tsx` 傳入：

```tsx
canUndo={e.canUndo}
canRedo={e.canRedo}
onUndo={e.undo}
onRedo={e.redo}
selectionCount={e.selection.length}
onDeleteSelection={() => e.dispatch({ type: "deleteSelection", selection: e.selection })}
```

- [ ] **Step 4: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 5: 更新 `README.md` 的前端說明**

把「前端開發」段落改成：

```markdown
## 前端開發

```bash
cd web
npm install
npm run dev     # http://localhost:5173
```

`web/` 目前為純前端切版，資料全部來自 `src/mock/`（每支檔案標註了未來要接的 API endpoint）。
剪輯台為四軌時間軸編輯器（video / word / sticker / VFX），支援縮放、拖拉、多選與 undo/redo；
編輯操作集中在 `src/pages/Editor/state/editorReducer.ts`，與 dcut 的 EDL 操作一一對應。
```

- [ ] **Step 6: Commit**

```bash
git add web/src/pages/Editor README.md
git commit -m "feat(web): add undo/redo and editor keyboard shortcuts"
```

---

## 完成條件（由使用者在瀏覽器手動驗證）

`cd web && npm run dev` 後，從入口頁點進剪輯台，走完：

1. 四軌都畫得出來，且與 ruler 對齊；`word` 有兩條（字幕／花字）。
2. ⌘/Ctrl ＋ 滾輪縮放以游標為錨點；Shift ＋ 滾輪捲動；`＋` / `－` / `全片` 有效。
3. 點 `video` 軌的段落 → 右欄濾鏡 chips 啟用，點 chip → 預覽色調即時改變；轉場下拉可換。
4. 點 `word` 軌的塊或右欄「清單」的列 → 兩邊同步選中；在清單直接改字 → 預覽字幕跟著變。
5. 「樣式」分頁改字型／顏色／描邊／滑桿 → 預覽即時反映；「套用到整軌」把樣式刷到同軌所有句子。
6. 從左欄拖一個貼圖到 `sticker` 軌 → 出現新塊；拖一支特效字到 `VFX` 軌 → 出現新塊。
7. 拖塊移動／拉伸；靠近段落邊界或播放頭時吸附。
8. 在軌道空白處拖曳框選多個塊 → 一起拖動、按 Delete 一起刪除。
9. 文字塊拖到另一條文字軌 → 換軌成功。
10. ⌘Z / ⌘⇧Z 復原與重做；空白鍵播放／暫停。
11. 播放時預覽依播放頭切換段落濾鏡、字幕、花字、貼圖、特效。
12. Console 無 error。
