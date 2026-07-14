# 高光剪輯台 Web 前端切版 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `web/` 建立一版 React 前端：入口頁（主播 → 場次 → 備選片）＋ 高光剪輯台，全部使用假資料與佔位圖，不接 API。

**Architecture:** Vite + React + TypeScript，兩條 route。剪輯台切成 5 個區塊 component，狀態集中在單一 hook。所有色值來自 `tokens.css` 的 CSS variables；設計稿原本由「切角色」驅動的多色系，改為單一紫色 accent。假資料集中在 `src/mock/`，每支檔案標註未來要接的 API endpoint。

**Tech Stack:** Vite、React 18、TypeScript、react-router-dom、CSS Modules。無 UI 套件、無測試框架。

## Global Constraints

- 依 `docs/plans/2026-07-14-highlight-editor-web-design.md` 實作；與該 spec 衝突時以 spec 為準。
- 程式碼註解一律英文（專案規範）。commit message 一律英文，Conventional Commits 格式。
- 不修改 `backend/`。不接任何 API。
- Accent 主色固定 `#a855f7`；設計稿所有 `hexA(切角色, α)` 衍生色改吃此 accent 的透明度階。
- 主要按鈕（完成·輸出）與播放鈕的文字色 `#fff`（設計稿原為 `#04121a`）。
- 影像一律使用 `VideoPlaceholder`（條紋 div ＋ 播放鍵 icon），不得使用 `<video>` 或外部圖檔。
- 假文一律中文（沿用設計稿語感），不用 lorem ipsum。
- 不寫自動化測試。每個 task 的驗證方式是 `npm run dev` 後在瀏覽器實際看畫面。
- 不做：輸出 9:16 的實際行為、發布中心、上傳、時間軸拖拉調整段長。

---

### Task 1: 專案骨架與 design tokens

**Files:**
- Create: `web/package.json`, `web/vite.config.ts`, `web/tsconfig.json`, `web/tsconfig.node.json`, `web/.gitignore`
- Create: `web/index.html`（覆蓋現有空檔）
- Create: `web/src/main.tsx`, `web/src/App.tsx`, `web/src/styles/tokens.css`, `web/src/styles/global.css`

**Interfaces:**
- Consumes: 無
- Produces: 兩條 route（`/` 與 `/editor/:sessionId/:clipId`）的空殼頁面；`tokens.css` 的 CSS variables 供後續所有 component 使用。

- [ ] **Step 1: 建立 npm 專案與依賴**

```bash
cd web
npm init -y
npm install react@^18 react-dom@^18 react-router-dom@^6
npm install -D vite @vitejs/plugin-react typescript @types/react @types/react-dom
```

- [ ] **Step 2: 寫 `web/package.json` 的 scripts 與 type**

把 `web/package.json` 的內容改成（版本號沿用上一步 npm 實際裝出來的，不要手改）：

```json
{
  "name": "prism-web",
  "private": true,
  "version": "0.0.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "preview": "vite preview"
  }
}
```

保留 npm install 產生的 `dependencies` 與 `devDependencies` 區塊。

- [ ] **Step 3: 寫 `web/vite.config.ts`**

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173 },
});
```

- [ ] **Step 4: 寫 `web/tsconfig.json`**

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "lib": ["ES2022", "DOM", "DOM.Iterable"],
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "noUnusedLocals": true,
    "noUnusedParameters": true,
    "noEmit": true,
    "isolatedModules": true,
    "skipLibCheck": true,
    "resolveJsonModule": true
  },
  "include": ["src"],
  "references": [{ "path": "./tsconfig.node.json" }]
}
```

- [ ] **Step 5: 寫 `web/tsconfig.node.json`**

```json
{
  "compilerOptions": {
    "composite": true,
    "module": "ESNext",
    "moduleResolution": "bundler",
    "allowSyntheticDefaultImports": true,
    "skipLibCheck": true
  },
  "include": ["vite.config.ts"]
}
```

- [ ] **Step 6: 寫 `web/.gitignore`**

```text
node_modules/
dist/
```

- [ ] **Step 7: 寫 `web/index.html`**

```html
<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PRISM 高光剪輯台</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+TC:wght@400;500;700;900&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
</head>
<body>
  <div id="root"></div>
  <script type="module" src="/src/main.tsx"></script>
</body>
</html>
```

- [ ] **Step 8: 寫 `web/src/styles/tokens.css`**

設計稿的所有色值與尺寸；accent 的透明度階預先算好（`#a855f7` = `rgb(168,85,247)`），component 不在 runtime 算 rgba。

```css
/* Design tokens from the highlight-editor handoff. Single source of truth for colors. */
:root {
  /* surfaces */
  --bg: #0b0d13;
  --panel: #0e1017;
  --card: #12141d;
  --input-bg: #0b0d13;

  /* lines */
  --line: #1c202b;
  --line-thin: #161a23;
  --line-soft: #1c2030;
  --border-control: #262c3a;

  /* text */
  --text: #e9ecf5;
  --text-2: #9aa3b8;
  --text-3: #7c8598;
  --text-4: #6b7488;
  --text-5: #5a6276;

  /* accent (single purple; replaces the handoff's per-angle color system) */
  --accent: #a855f7;
  --accent-on: #fff;
  --accent-07: rgba(168, 85, 247, 0.07);
  --accent-10: rgba(168, 85, 247, 0.10);
  --accent-11: rgba(168, 85, 247, 0.11);
  --accent-14: rgba(168, 85, 247, 0.14);
  --accent-16: rgba(168, 85, 247, 0.16);
  --accent-18: rgba(168, 85, 247, 0.18);
  --accent-24: rgba(168, 85, 247, 0.24);
  --accent-25: rgba(168, 85, 247, 0.25);
  --accent-28: rgba(168, 85, 247, 0.28);
  --accent-40: rgba(168, 85, 247, 0.40);
  --accent-45: rgba(168, 85, 247, 0.45);
  --accent-50: rgba(168, 85, 247, 0.50);
  --accent-55: rgba(168, 85, 247, 0.55);
  --accent-60: rgba(168, 85, 247, 0.60);
  --accent-70: rgba(168, 85, 247, 0.70);

  /* semantic */
  --danger-fg: #ff8fa3;
  --danger-line: #4a2530;
  --live-dot: #ff3b5c;
  --chat-user: #c9a9ff;

  /* placeholder (video / avatar) */
  --ph-bg: #171a24;
  --ph-stripe-a: #1c2133;
  --ph-stripe-b: #161a28;
  --ph-icon: #4c5468;

  /* type */
  --font-ui: "Noto Sans TC", system-ui, sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, monospace;

  /* layout */
  --topbar-h: 58px;
  --editor-left-w: 236px;
  --editor-right-w: 344px;
  --timeline-h: 250px;
}
```

- [ ] **Step 9: 寫 `web/src/styles/global.css`**

```css
@import "./tokens.css";

html, body { margin: 0; height: 100%; background: var(--bg); }
body {
  font-family: var(--font-ui);
  color: var(--text);
  -webkit-font-smoothing: antialiased;
}
#root { height: 100%; }
* { box-sizing: border-box; }
a { color: var(--accent); text-decoration: none; }

::-webkit-scrollbar { width: 9px; height: 9px; }
::-webkit-scrollbar-thumb { background: #2a2f3d; border-radius: 6px; }
::-webkit-scrollbar-track { background: transparent; }

select, input, button { font-family: inherit; }

@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }
@keyframes floatUp { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
@keyframes popIn { 0% { transform: scale(.82); } 60% { transform: scale(1.06); } 100% { transform: scale(1); } }
@keyframes phPulse { 0%, 100% { opacity: .9; } 50% { opacity: .55; } }
```

- [ ] **Step 10: 寫 `web/src/main.tsx`**

```tsx
import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import "./styles/global.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
```

- [ ] **Step 11: 寫 `web/src/App.tsx`（先放兩個佔位頁）**

```tsx
import { BrowserRouter, Routes, Route } from "react-router-dom";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<div style={{ padding: 24 }}>入口頁</div>} />
        <Route
          path="/editor/:sessionId/:clipId"
          element={<div style={{ padding: 24 }}>剪輯台</div>}
        />
      </Routes>
    </BrowserRouter>
  );
}
```

- [ ] **Step 12: 在瀏覽器驗證**

Run: `cd web && npm run dev`
開 `http://localhost:5173/` → 深色底（`#0b0d13`）、白字「入口頁」。
開 `http://localhost:5173/editor/s1/c1` → 白字「剪輯台」。
兩頁都不能有 console error。

- [ ] **Step 13: Commit**

```bash
git add web/
git commit -m "feat(web): scaffold vite + react + ts app with design tokens"
```

---

### Task 2: 型別與假資料

**Files:**
- Create: `web/src/types/index.ts`
- Create: `web/src/mock/streamers.ts`, `web/src/mock/sessions.ts`, `web/src/mock/clips.ts`, `web/src/mock/assets.ts`
- Create: `web/src/mock/index.ts`

**Interfaces:**
- Consumes: 無
- Produces:
  - types: `Streamer`, `Session`, `Clip`, `Segment`, `AssetLibrary`
  - `MOCK_STREAMERS: Streamer[]`、`MOCK_SESSIONS: Session[]`、`MOCK_CLIPS: Clip[]`
  - `EFFECTS: string[]`、`FILTERS: string[]`、`FILTER_CSS: Record<string, string>`、`FILTER_TINT: Record<string, string>`
  - 查詢函式：`sessionsOf(streamerId)`、`clipsOf(sessionId)`、`findSession(id)`、`findClip(id)`

- [ ] **Step 1: 寫 `web/src/types/index.ts`**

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

/** One AI-generated candidate cut of a session. */
export type Clip = {
  id: string;
  sessionId: string;
  title: string;
  segments: Segment[];
};

export type Segment = {
  id: string;
  tag: string;
  punch: string; // big on-screen effect text
  dur: number; // seconds
  subtitle: string;
  effect: string;
  filter: string;
  dx: number;
  dy: number;
  scale: number;
  score: number;
  signalLabel: string;
  trigUser: string;
  trigText: string;
};
```

- [ ] **Step 2: 寫 `web/src/mock/streamers.ts`**

`genLiveId` 複製 backend 的規則（`str(uuid.uuid4().int)[:7]`）。ID 在 module 載入時生成一次，同一個 page session 內穩定。

```ts
import type { Streamer } from "../types";

// TODO(api): replace with GET /api/streamers — mock data until the contract lands

/** 浪 live account id rule: take the first 7 digits of a uuid4's integer form. */
export function genLiveId(): string {
  const hex = crypto.randomUUID().replace(/-/g, "");
  return BigInt(`0x${hex}`).toString().slice(0, 7);
}

export const MOCK_STREAMERS: Streamer[] = [
  { id: genLiveId(), name: "小魚 Yuki", contract: "簽約", rookie: false, skills: ["唱歌", "聊天"] },
  { id: genLiveId(), name: "妍妍Yani", contract: "簽約", rookie: false, skills: ["聊天", "遊戲"] },
  { id: genLiveId(), name: "栗栗兒Sylvia", contract: "簽約", rookie: false, skills: ["唱歌"] },
  { id: genLiveId(), name: "小鹿Lulu", contract: "非簽約", rookie: true, skills: ["聊天"] },
  { id: genLiveId(), name: "阿樂Ale", contract: "非簽約", rookie: false, skills: ["遊戲", "聊天"] },
  { id: genLiveId(), name: "緋彤", contract: "非簽約", rookie: true, skills: [] },
];
```

- [ ] **Step 3: 寫 `web/src/mock/sessions.ts`**

每位主播 2–3 場。用 `MOCK_STREAMERS` 的 index 綁定。

```ts
import type { Session } from "../types";
import { MOCK_STREAMERS } from "./streamers";

// TODO(api): replace with GET /api/streamers/{id}/packages — mock data until the contract lands

type Seed = Omit<Session, "id" | "streamerId">;

const SEEDS: Seed[][] = [
  [
    { title: "週五深夜雜談・抽獎場", durationSec: 5832, commentCount: 12480, giftCount: 3205, highlightCount: 18 },
    { title: "生日場・粉絲點歌大會", durationSec: 7210, commentCount: 20140, giftCount: 8890, highlightCount: 26 },
    { title: "睡前雜談・小夜燈", durationSec: 3120, commentCount: 4260, giftCount: 780, highlightCount: 7 },
  ],
  [
    { title: "開台三週年・回顧特別場", durationSec: 6640, commentCount: 15320, giftCount: 5410, highlightCount: 21 },
    { title: "遊戲亂鬥・觀眾同樂", durationSec: 4980, commentCount: 9870, giftCount: 1620, highlightCount: 12 },
  ],
  [
    { title: "深夜點唱機・整場清唱", durationSec: 5400, commentCount: 11020, giftCount: 4300, highlightCount: 19 },
    { title: "翻唱練習・跟著唱", durationSec: 2760, commentCount: 3380, giftCount: 520, highlightCount: 6 },
  ],
  [
    { title: "新人第一次開台", durationSec: 2400, commentCount: 1820, giftCount: 240, highlightCount: 4 },
    { title: "午後閒聊・追劇雜談", durationSec: 3960, commentCount: 3640, giftCount: 610, highlightCount: 8 },
  ],
  [
    { title: "極限挑戰・一命通關", durationSec: 8100, commentCount: 17650, giftCount: 2980, highlightCount: 23 },
    { title: "雙人連線・翻車現場", durationSec: 5220, commentCount: 8410, giftCount: 1340, highlightCount: 11 },
  ],
  [
    { title: "隨機聊天・什麼都聊", durationSec: 3300, commentCount: 2470, giftCount: 350, highlightCount: 5 },
    { title: "深夜哲學・人生大哉問", durationSec: 4500, commentCount: 5130, giftCount: 900, highlightCount: 9 },
  ],
];

export const MOCK_SESSIONS: Session[] = MOCK_STREAMERS.flatMap((s, si) =>
  SEEDS[si].map((seed, i) => ({ ...seed, id: `s${si + 1}-${i + 1}`, streamerId: s.id })),
);

export const sessionsOf = (streamerId: string) =>
  MOCK_SESSIONS.filter((s) => s.streamerId === streamerId);

export const findSession = (id: string) => MOCK_SESSIONS.find((s) => s.id === id);
```

- [ ] **Step 4: 寫 `web/src/mock/clips.ts`**

每場 3 支備選片，每支 3–5 段。段落資料沿用設計稿的語感。為了不手刻 6×2.5×3 支，用一組段落模板依 session id 生成。

```ts
import type { Clip, Segment } from "../types";
import { MOCK_SESSIONS } from "./sessions";

// TODO(api): replace with GET /api/sessions/{id} (clips + segments) — mock data until the contract lands

const CLIP_TITLES = [
  "抖內暴衝的那三分鐘",
  "全場笑到斷氣的翻車現場",
  "淚崩告白：謝謝你們還在",
];

const SEG_POOL: Omit<Segment, "id">[] = [
  { tag: "💎 打賞暴衝", punch: "暴衝！！", dur: 4.2, subtitle: "這什麼超巨額抖內啦？！", effect: "暴衝計數", filter: "賽博青橙", dx: 0, dy: -70, scale: 118, score: 512, signalLabel: "打賞事件", trigUser: "阿哲_大戶", trigText: "火箭 ×10 送給主播！" },
  { tag: "😱 名場面", punch: "手在抖", dur: 3.6, subtitle: "不是我真的手在抖你們看", effect: "驚嚇衝擊", filter: "震屏節奏", dx: 0, dy: 0, scale: 104, score: 388, signalLabel: "情緒尖峰", trigUser: "嵐嵐", trigText: "太真實了吧哈哈哈" },
  { tag: "🔥 金句", punch: "寵粉時間", dur: 4.0, subtitle: "今天就是要寵粉懂不懂", effect: "金句抽暗", filter: "電影暗調", dx: 0, dy: 90, scale: 100, score: 301, signalLabel: "留言暴衝", trigUser: "小綿羊", trigText: "主播最棒！！！" },
  { tag: "😂 玩梗", punch: "笑死", dur: 3.4, subtitle: "我沒有在裝可愛好嗎", effect: "爆笑大字報", filter: "夜店霓虹", dx: 0, dy: -40, scale: 110, score: 274, signalLabel: "留言洗版", trigUser: "路過的貓", trigText: "裝可愛實錘 www" },
  { tag: "🎯 嗆爆", punch: "嗆爆", dur: 3.8, subtitle: "黑粉都給我看好囉", effect: "嘲諷吐槽", filter: "負片衝擊", dx: 0, dy: 0, scale: 100, score: 322, signalLabel: "互動高光", trigUser: "鍵盤俠退散", trigText: "這段太颯了吧" },
  { tag: "🎤 KTV", punch: "一起唱", dur: 4.6, subtitle: "來大家跟我一起唱起來", effect: "KTV逐字", filter: "彩虹", dx: 0, dy: 95, scale: 100, score: 245, signalLabel: "合唱互動", trigUser: "K歌之王", trigText: "副歌來了！！" },
  { tag: "💛 圈粉", punch: "淚目", dur: 4.4, subtitle: "謝謝你們一直都在陪我", effect: "金句抽暗", filter: "膠片暖", dx: 0, dy: 70, scale: 100, score: 356, signalLabel: "情緒共鳴", trigUser: "老粉阿明", trigText: "跟你三年了嗚嗚" },
  { tag: "📣 召集令", punch: "追起來", dur: 3.8, subtitle: "記得幫我追蹤開通知喔", effect: "開場標題", filter: "柔光美顏", dx: 0, dy: -30, scale: 104, score: 210, signalLabel: "行動呼籲", trigUser: "新來的", trigText: "已追蹤＋開鈴鐺" },
  { tag: "🕹 神操作", punch: "這也行？", dur: 4.1, subtitle: "我自己都不知道我怎麼過的", effect: "熱血賽事", filter: "賽博青橙", dx: 0, dy: 40, scale: 108, score: 289, signalLabel: "同接飆升", trigUser: "電競魂", trigText: "這操作我服了" },
  { tag: "🫠 冷場", punch: "尷尬…", dur: 3.2, subtitle: "怎麼都沒人講話啦", effect: "尷尬冷場", filter: "復古VHS", dx: 0, dy: -20, scale: 96, score: 168, signalLabel: "留言驟降", trigUser: "沉默的大多數", trigText: "我在我在" },
];

/** 3 candidate clips per session; 3-5 segments each, rotated out of SEG_POOL. */
export const MOCK_CLIPS: Clip[] = MOCK_SESSIONS.flatMap((session, si) =>
  CLIP_TITLES.map((title, ci) => {
    const segCount = 3 + ((si + ci) % 3); // 3, 4 or 5
    const segments: Segment[] = Array.from({ length: segCount }, (_, k) => {
      const seed = SEG_POOL[(ci * 3 + si + k) % SEG_POOL.length];
      return { ...seed, id: `${session.id}-c${ci + 1}-${k + 1}` };
    });
    return { id: `${session.id}-c${ci + 1}`, sessionId: session.id, title, segments };
  }),
);

export const clipsOf = (sessionId: string) => MOCK_CLIPS.filter((c) => c.sessionId === sessionId);

export const findClip = (id: string) => MOCK_CLIPS.find((c) => c.id === id);
```

- [ ] **Step 5: 寫 `web/src/mock/assets.ts`**

素材庫：特效字、濾鏡（含 CSS filter 與 tint）。清單與對照表直接沿用設計稿。

```ts
// TODO(api): replace with GET /api/assets (effects / filters / stickers / bgm) — mock data until the contract lands

export const EFFECTS = [
  "爆笑大字報", "暴衝計數", "驚嚇衝擊", "金句抽暗", "嘲諷吐槽",
  "KTV逐字", "熱血賽事", "開場標題", "尷尬冷場", "懸念倒數",
];

export const FILTERS = [
  "賽博青橙", "電影暗調", "夜店霓虹", "負片衝擊", "膠片暖",
  "黑白高反差", "震屏節奏", "柔光美顏", "彩虹", "復古VHS",
];

export const FILTER_CSS: Record<string, string> = {
  賽博青橙: "saturate(1.5) contrast(1.08) hue-rotate(-8deg)",
  電影暗調: "contrast(1.15) brightness(.85) saturate(.9)",
  夜店霓虹: "saturate(1.8) contrast(1.1)",
  負片衝擊: "invert(1) hue-rotate(180deg)",
  膠片暖: "sepia(.35) saturate(1.2) brightness(1.03)",
  黑白高反差: "grayscale(1) contrast(1.28)",
  震屏節奏: "contrast(1.2) saturate(1.3)",
  柔光美顏: "brightness(1.08) saturate(1.05)",
  彩虹: "saturate(1.7) hue-rotate(18deg)",
  復古VHS: "saturate(1.2) contrast(.95) sepia(.2)",
};

export const FILTER_TINT: Record<string, string> = {
  賽博青橙: "linear-gradient(120deg,rgba(0,150,255,.30),rgba(255,130,40,.30))",
  電影暗調: "linear-gradient(0deg,rgba(20,20,55,.40),transparent)",
  夜店霓虹: "linear-gradient(120deg,rgba(255,0,170,.34),rgba(0,210,255,.30))",
  負片衝擊: "linear-gradient(0deg,rgba(120,0,120,.30),rgba(0,120,120,.22))",
  膠片暖: "linear-gradient(0deg,rgba(255,160,70,.30),transparent)",
  黑白高反差: "linear-gradient(0deg,rgba(140,140,140,.30),transparent)",
  震屏節奏: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(120,120,255,.24))",
  柔光美顏: "linear-gradient(0deg,rgba(255,200,210,.26),transparent)",
  彩虹: "linear-gradient(120deg,rgba(255,80,80,.24),rgba(80,255,180,.20),rgba(120,120,255,.24))",
  復古VHS: "linear-gradient(0deg,rgba(120,90,60,.30),transparent)",
};
```

- [ ] **Step 6: 寫 `web/src/mock/index.ts`**

```ts
export { MOCK_STREAMERS, genLiveId } from "./streamers";
export { MOCK_SESSIONS, sessionsOf, findSession } from "./sessions";
export { MOCK_CLIPS, clipsOf, findClip } from "./clips";
export { EFFECTS, FILTERS, FILTER_CSS, FILTER_TINT } from "./assets";
```

- [ ] **Step 7: 驗證型別無誤**

Run: `cd web && npx tsc --noEmit`
Expected: 無輸出（0 errors）。

- [ ] **Step 8: Commit**

```bash
git add web/src/types web/src/mock
git commit -m "feat(web): add domain types and mock data for streamers, sessions, clips, assets"
```

---

### Task 3: 共用 component（Avatar、VideoPlaceholder、格式化 helper）

**Files:**
- Create: `web/src/components/Avatar.tsx`, `web/src/components/Avatar.module.css`
- Create: `web/src/components/VideoPlaceholder.tsx`, `web/src/components/VideoPlaceholder.module.css`
- Create: `web/src/lib/format.ts`

**Interfaces:**
- Consumes: `tokens.css`
- Produces:
  - `<Avatar size?: number />` — 灰階預設貼圖頭像（無圖檔）
  - `<VideoPlaceholder ratio: "16/9" | "9/16" | "fill" className? filter? tint? children? />` — 條紋 div ＋ 播放鍵；`filter` 與 `tint` 供剪輯台預覽套濾鏡；`children` 供疊加圖層
  - `fmtClock(sec: number): string` — `mm:ss`
  - `fmtCount(n: number): string` — 千分位

- [ ] **Step 1: 寫 `web/src/lib/format.ts`**

```ts
/** mm:ss */
export function fmtClock(sec: number): string {
  const s = Math.max(0, sec);
  const m = Math.floor(s / 60);
  const ss = Math.floor(s % 60);
  return `${m}:${String(ss).padStart(2, "0")}`;
}

export const fmtCount = (n: number): string => n.toLocaleString("en-US");
```

- [ ] **Step 2: 寫 `web/src/components/Avatar.module.css`**

```css
.avatar {
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 9px;
  background: var(--ph-stripe-a);
  border: 1px solid var(--line-soft);
  color: var(--ph-icon);
}
```

- [ ] **Step 3: 寫 `web/src/components/Avatar.tsx`**

```tsx
import styles from "./Avatar.module.css";

type Props = { size?: number };

/** Default grayscale avatar. No image asset — a person glyph on a flat tile. */
export function Avatar({ size = 40 }: Props) {
  return (
    <div className={styles.avatar} style={{ width: size, height: size }}>
      <svg width={size * 0.55} height={size * 0.55} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
        <circle cx="12" cy="8" r="4" />
        <path d="M4 20c0-4 3.6-6 8-6s8 2 8 6v1H4z" />
      </svg>
    </div>
  );
}
```

- [ ] **Step 4: 寫 `web/src/components/VideoPlaceholder.module.css`**

```css
.ph {
  position: relative;
  overflow: hidden;
  background-color: var(--ph-bg);
  background-image: repeating-linear-gradient(
    135deg,
    var(--ph-stripe-a) 0 22px,
    var(--ph-stripe-b) 22px 44px
  );
  transition: filter .25s;
}

.r169 { aspect-ratio: 16 / 9; }
.r916 { aspect-ratio: 9 / 16; }
.fill { width: 100%; height: 100%; }

.tint {
  position: absolute;
  inset: 0;
  mix-blend-mode: screen;
  pointer-events: none;
}

.play {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  pointer-events: none;
}

.playDisc {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: rgba(0, 0, 0, .5);
  backdrop-filter: blur(3px);
  border: 1px solid rgba(255, 255, 255, .22);
  color: rgba(255, 255, 255, .85);
}
```

- [ ] **Step 5: 寫 `web/src/components/VideoPlaceholder.tsx`**

```tsx
import type { ReactNode } from "react";
import styles from "./VideoPlaceholder.module.css";

type Props = {
  ratio: "16/9" | "9/16" | "fill";
  /** CSS filter string applied to the striped surface (used by the editor's filter picker). */
  filter?: string;
  /** Full-bleed gradient overlay blended over the surface. */
  tint?: string;
  showPlay?: boolean;
  className?: string;
  children?: ReactNode;
};

const RATIO_CLASS = { "16/9": styles.r169, "9/16": styles.r916, fill: styles.fill } as const;

/** Stand-in for real footage: striped surface + play glyph. No <video>, no image asset. */
export function VideoPlaceholder({
  ratio,
  filter,
  tint,
  showPlay = true,
  className,
  children,
}: Props) {
  return (
    <div className={`${styles.ph} ${RATIO_CLASS[ratio]} ${className ?? ""}`} style={{ filter }}>
      {tint && <div className={styles.tint} style={{ background: tint }} />}
      {showPlay && (
        <div className={styles.play}>
          <div className={styles.playDisc}>
            <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor" aria-hidden>
              <path d="M8 5v14l11-7z" />
            </svg>
          </div>
        </div>
      )}
      {children}
    </div>
  );
}
```

- [ ] **Step 6: 暫時掛到首頁驗證**

把 `web/src/App.tsx` 的 `/` route element 暫時換成：

```tsx
<div style={{ padding: 24, display: "flex", gap: 16, alignItems: "flex-start" }}>
  <Avatar />
  <div style={{ width: 240 }}><VideoPlaceholder ratio="16/9" /></div>
  <div style={{ width: 135 }}><VideoPlaceholder ratio="9/16" /></div>
</div>
```

並 import `Avatar` 與 `VideoPlaceholder`。

- [ ] **Step 7: 在瀏覽器驗證**

Run: `cd web && npm run dev`
開 `http://localhost:5173/`：看到一個灰色人形頭像方塊、一個 16:9 條紋佔位（正中播放鍵）、一個 9:16 條紋佔位。條紋為 45°、播放鍵在正中央、圓角無溢出。

- [ ] **Step 8: 還原 App.tsx 的 `/` route**

把 `/` 的 element 改回 `<div style={{ padding: 24 }}>入口頁</div>`，並移除剛才的 import（下一個 task 會接真正的入口頁）。

- [ ] **Step 9: Commit**

```bash
git add web/src/components web/src/lib web/src/App.tsx
git commit -m "feat(web): add avatar and video placeholder components"
```

---

### Task 4: 入口頁 `/`（主播 → 場次 → 備選片）

**Files:**
- Create: `web/src/pages/Browse/BrowsePage.tsx`, `web/src/pages/Browse/BrowsePage.module.css`
- Create: `web/src/pages/Browse/StreamerList.tsx`, `web/src/pages/Browse/StreamerList.module.css`
- Create: `web/src/pages/Browse/SessionList.tsx`, `web/src/pages/Browse/SessionList.module.css`
- Create: `web/src/pages/Browse/ClipList.tsx`, `web/src/pages/Browse/ClipList.module.css`
- Modify: `web/src/App.tsx`

**Interfaces:**
- Consumes: `MOCK_STREAMERS`、`sessionsOf`、`clipsOf`、`Avatar`、`VideoPlaceholder`、`fmtClock`、`fmtCount`
- Produces: `<BrowsePage />`；點備選片卡導向 `/editor/:sessionId/:clipId`

- [ ] **Step 1: 寫 `web/src/pages/Browse/BrowsePage.module.css`**

```css
.page { height: 100%; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); }

.topbar {
  height: var(--topbar-h);
  flex: none;
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 0 18px;
  border-bottom: 1px solid var(--line);
  background: var(--panel);
}

.logo {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  font-size: 15px;
  background: linear-gradient(135deg, #ff5a5f, #ff8fb8 55%, #ffcf33);
  box-shadow: 0 4px 14px -4px #ff5a5f88;
}

.title { font-size: 14px; font-weight: 900; letter-spacing: .5px; line-height: 1.1; }
.subtitle { font-size: 11px; color: var(--text-3); line-height: 1.2; }

.cols { flex: 1; display: flex; min-height: 0; }
.colStreamers { width: 288px; flex: none; border-right: 1px solid var(--line); background: var(--panel); display: flex; flex-direction: column; min-height: 0; }
.colSessions { width: 320px; flex: none; border-right: 1px solid var(--line); background: var(--panel); display: flex; flex-direction: column; min-height: 0; }
.colClips { flex: 1; min-width: 0; display: flex; flex-direction: column; background: radial-gradient(120% 90% at 50% 0%, #111420, #0b0d13); }

.colHead {
  padding: 15px 15px 10px;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 1.5px;
  color: var(--text-4);
  flex: none;
}

.scroll { flex: 1; overflow-y: auto; padding: 0 12px 16px; min-height: 0; }

.empty { padding: 16px; font-size: 12.5px; color: var(--text-3); }
```

- [ ] **Step 2: 寫 `web/src/pages/Browse/StreamerList.module.css`**

```css
.search {
  margin: 0 12px 10px;
  padding: 9px 11px;
  background: var(--input-bg);
  color: var(--text);
  border: 1px solid var(--border-control);
  border-radius: 9px;
  font-size: 13px;
}

.list { display: flex; flex-direction: column; gap: 8px; }

.card {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 10px 11px;
  border-radius: 12px;
  cursor: pointer;
  background: var(--card);
  border: 1px solid var(--line-soft);
  transition: .12s;
  text-align: left;
  width: 100%;
}
.card:hover { border-color: var(--accent-40); }
.card.active { background: var(--accent-10); border-color: var(--accent-45); }

.meta { min-width: 0; flex: 1; }
.name { font-size: 13.5px; font-weight: 700; line-height: 1.2; color: var(--text); }
.id { font-family: var(--font-mono); font-size: 11px; color: var(--text-3); margin-left: 6px; }
.tags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }

.tag {
  font-size: 10.5px;
  padding: 2px 7px;
  border-radius: 20px;
  background: var(--line-soft);
  color: var(--text-2);
  border: 1px solid var(--border-control);
}
.tagGold { color: #ffcf33; border-color: rgba(255, 207, 51, .4); background: rgba(255, 207, 51, .12); }
.tagGreen { color: #5be0a0; border-color: rgba(91, 224, 160, .4); background: rgba(91, 224, 160, .12); }
```

- [ ] **Step 3: 寫 `web/src/pages/Browse/StreamerList.tsx`**

```tsx
import { useState } from "react";
import type { Streamer } from "../../types";
import { MOCK_STREAMERS } from "../../mock";
import { Avatar } from "../../components/Avatar";
import styles from "./StreamerList.module.css";

type Props = { selectedId: string | null; onSelect: (s: Streamer) => void };

export function StreamerList({ selectedId, onSelect }: Props) {
  const [q, setQ] = useState("");
  const list = MOCK_STREAMERS.filter(
    (s) => s.name.includes(q) || s.id.includes(q) || s.skills.some((k) => k.includes(q)),
  );

  return (
    <>
      <input
        className={styles.search}
        type="search"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="搜尋主播 / 標籤"
      />
      <div className={styles.list}>
        {list.map((s) => (
          <button
            key={s.id}
            type="button"
            className={`${styles.card} ${selectedId === s.id ? styles.active : ""}`}
            onClick={() => onSelect(s)}
          >
            <Avatar size={40} />
            <div className={styles.meta}>
              <div className={styles.name}>
                {s.name}
                <span className={styles.id}>#{s.id}</span>
              </div>
              <div className={styles.tags}>
                <span className={`${styles.tag} ${s.contract === "簽約" ? styles.tagGold : ""}`}>{s.contract}</span>
                {s.rookie && <span className={`${styles.tag} ${styles.tagGreen}`}>萌新</span>}
                {s.skills.map((k) => (
                  <span key={k} className={styles.tag}>{k}</span>
                ))}
              </div>
            </div>
          </button>
        ))}
      </div>
    </>
  );
}
```

- [ ] **Step 4: 寫 `web/src/pages/Browse/SessionList.module.css`**

```css
.list { display: flex; flex-direction: column; gap: 10px; }

.card {
  padding: 0;
  border-radius: 12px;
  overflow: hidden;
  cursor: pointer;
  background: var(--card);
  border: 1px solid var(--line-soft);
  transition: .12s;
  text-align: left;
  width: 100%;
}
.card:hover { border-color: var(--accent-40); }
.card.active { border-color: var(--accent-45); background: var(--accent-10); }

.body { padding: 10px 12px 12px; }
.title { font-size: 13.5px; font-weight: 700; line-height: 1.3; color: var(--text); }
.stats { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 7px; font-size: 11px; color: var(--text-3); }
.stat { display: flex; align-items: center; gap: 4px; }
.num { font-family: var(--font-mono); color: var(--text-2); }
```

- [ ] **Step 5: 寫 `web/src/pages/Browse/SessionList.tsx`**

```tsx
import type { Session } from "../../types";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock, fmtCount } from "../../lib/format";
import styles from "./SessionList.module.css";

type Props = { sessions: Session[]; selectedId: string | null; onSelect: (s: Session) => void };

export function SessionList({ sessions, selectedId, onSelect }: Props) {
  return (
    <div className={styles.list}>
      {sessions.map((s) => (
        <button
          key={s.id}
          type="button"
          className={`${styles.card} ${selectedId === s.id ? styles.active : ""}`}
          onClick={() => onSelect(s)}
        >
          <VideoPlaceholder ratio="16/9" />
          <div className={styles.body}>
            <div className={styles.title}>{s.title}</div>
            <div className={styles.stats}>
              <span className={styles.stat}>⏱ <span className={styles.num}>{fmtClock(s.durationSec)}</span></span>
              <span className={styles.stat}>💬 <span className={styles.num}>{fmtCount(s.commentCount)}</span></span>
              <span className={styles.stat}>💎 <span className={styles.num}>{fmtCount(s.giftCount)}</span></span>
            </div>
          </div>
        </button>
      ))}
    </div>
  );
}
```

- [ ] **Step 6: 寫 `web/src/pages/Browse/ClipList.module.css`**

```css
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 16px;
  padding: 0 18px 18px;
}

.card {
  padding: 0;
  border-radius: 14px;
  overflow: hidden;
  cursor: pointer;
  background: var(--card);
  border: 1px solid var(--line-soft);
  transition: transform .12s, border-color .12s, box-shadow .12s;
  text-align: left;
}
.card:hover {
  transform: translateY(-2px);
  border-color: var(--accent-45);
  box-shadow: 0 10px 26px -12px var(--accent-70);
}

.body { padding: 11px 12px 13px; }
.title { font-size: 13.5px; font-weight: 700; line-height: 1.3; color: var(--text); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }

.chip {
  font-size: 10.5px;
  padding: 3px 8px;
  border-radius: 8px;
  background: var(--line-soft);
  color: var(--text-2);
  border: 1px solid var(--border-control);
}
.chipScore {
  font-family: var(--font-mono);
  background: var(--accent-16);
  color: var(--accent);
  border-color: var(--accent-40);
}
```

- [ ] **Step 7: 寫 `web/src/pages/Browse/ClipList.tsx`**

```tsx
import { useNavigate } from "react-router-dom";
import type { Clip } from "../../types";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./ClipList.module.css";

type Props = { clips: Clip[] };

export function ClipList({ clips }: Props) {
  const navigate = useNavigate();

  return (
    <div className={styles.grid}>
      {clips.map((c) => {
        const total = c.segments.reduce((a, s) => a + s.dur, 0);
        const topScore = Math.max(...c.segments.map((s) => s.score));
        return (
          <button
            key={c.id}
            type="button"
            className={styles.card}
            onClick={() => navigate(`/editor/${c.sessionId}/${c.id}`)}
          >
            <VideoPlaceholder ratio="9/16" />
            <div className={styles.body}>
              <div className={styles.title}>{c.title}</div>
              <div className={styles.chips}>
                <span className={styles.chip}>⏱ {fmtClock(total)}</span>
                <span className={styles.chip}>✂ {c.segments.length} 段</span>
                <span className={`${styles.chip} ${styles.chipScore}`}>✨ {topScore}</span>
              </div>
            </div>
          </button>
        );
      })}
    </div>
  );
}
```

- [ ] **Step 8: 寫 `web/src/pages/Browse/BrowsePage.tsx`**

```tsx
import { useState } from "react";
import type { Session, Streamer } from "../../types";
import { clipsOf, sessionsOf } from "../../mock";
import { StreamerList } from "./StreamerList";
import { SessionList } from "./SessionList";
import { ClipList } from "./ClipList";
import styles from "./BrowsePage.module.css";

export function BrowsePage() {
  const [streamer, setStreamer] = useState<Streamer | null>(null);
  const [session, setSession] = useState<Session | null>(null);

  function selectStreamer(s: Streamer) {
    setStreamer(s);
    setSession(null);
  }

  const sessions = streamer ? sessionsOf(streamer.id) : [];
  const clips = session ? clipsOf(session.id) : [];

  return (
    <div className={styles.page}>
      <header className={styles.topbar}>
        <div className={styles.logo}>🎬</div>
        <div>
          <div className={styles.title}>高光剪輯台</div>
          <div className={styles.subtitle}>選擇主播 · 直播場次 · 備選影片</div>
        </div>
      </header>

      <div className={styles.cols}>
        <aside className={styles.colStreamers}>
          <div className={styles.colHead}>主播</div>
          <div className={styles.scroll}>
            <StreamerList selectedId={streamer?.id ?? null} onSelect={selectStreamer} />
          </div>
        </aside>

        <aside className={styles.colSessions}>
          <div className={styles.colHead}>直播原檔</div>
          <div className={styles.scroll}>
            {streamer ? (
              <SessionList sessions={sessions} selectedId={session?.id ?? null} onSelect={setSession} />
            ) : (
              <p className={styles.empty}>先在左側選一位主播</p>
            )}
          </div>
        </aside>

        <section className={styles.colClips}>
          <div className={styles.colHead}>備選影片</div>
          <div className={styles.scroll}>
            {session ? (
              <ClipList clips={clips} />
            ) : (
              <p className={styles.empty}>選一場直播，看 AI 產出的備選影片</p>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
```

- [ ] **Step 9: 掛上 route（`web/src/App.tsx`）**

```tsx
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { BrowsePage } from "./pages/Browse/BrowsePage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<BrowsePage />} />
        <Route
          path="/editor/:sessionId/:clipId"
          element={<div style={{ padding: 24 }}>剪輯台</div>}
        />
      </Routes>
    </BrowserRouter>
  );
}
```

- [ ] **Step 10: 在瀏覽器驗證**

Run: `cd web && npm run dev`，開 `http://localhost:5173/`：
1. 左欄 6 位主播，每位有灰色頭像、名字、`#` 開頭的 7 位數 ID、標籤 chips。
2. 中／右欄一開始是空狀態文字。
3. 點主播 → 中欄出現 2–3 張場次卡（16:9 條紋佔位＋播放鍵、標題、時長／留言／打賞）。
4. 點場次 → 右欄出現 3 張備選片卡（9:16 佔位、標題、時長／段數／分數）。
5. 切換主播時，中欄換資料、右欄回到空狀態。
6. 搜尋框輸入「唱歌」→ 左欄只剩有該技能的主播。
7. 點備選片卡 → 網址變成 `/editor/<sessionId>/<clipId>`，畫面顯示「剪輯台」。
8. Console 無 error。

- [ ] **Step 11: Commit**

```bash
git add web/src/pages/Browse web/src/App.tsx
git commit -m "feat(web): add browse page with streamer, session and clip columns"
```

---

### Task 5: 剪輯台狀態與版面骨架

**Files:**
- Create: `web/src/pages/Editor/useEditorState.ts`
- Create: `web/src/pages/Editor/EditorPage.tsx`, `web/src/pages/Editor/EditorPage.module.css`
- Modify: `web/src/App.tsx`

**Interfaces:**
- Consumes: `findSession`、`clipsOf`、`EFFECTS`、`FILTERS`
- Produces: `useEditorState(sessionId, clipId)` 回傳
  ```ts
  {
    session: Session;
    clips: Clip[];            // this session's candidate clips (editable copies)
    clip: Clip;               // currently selected candidate clip
    seg: Segment;             // currently selected segment
    segIndex: number;         // 0-based
    total: number;            // total duration of the current clip, seconds
    playing: boolean;
    playhead: number;         // seconds into the current clip
    selectClip: (clipId: string) => void;
    selectSeg: (segId: string) => void;
    togglePlay: () => void;
    patchSeg: (patch: Partial<Segment>) => void;
    deleteSeg: () => void;
    reroll: () => void;
  }
  ```
  以及 5 個區塊的版面骨架（頂欄 / 左 / 中 / 右 / 時間軸）。

- [ ] **Step 1: 寫 `web/src/pages/Editor/useEditorState.ts`**

```ts
import { useEffect, useMemo, useRef, useState } from "react";
import type { Clip, Segment } from "../../types";
import { clipsOf, findSession, EFFECTS, FILTERS } from "../../mock";

const TICK_MS = 80;
const TICK_SEC = 0.08;

export function useEditorState(sessionId: string, initialClipId: string) {
  const session = findSession(sessionId);
  // Editable local copy of this session's candidate clips. No API — edits stay in memory.
  const [clips, setClips] = useState<Clip[]>(() =>
    clipsOf(sessionId).map((c) => ({ ...c, segments: c.segments.map((s) => ({ ...s })) })),
  );
  const [clipId, setClipId] = useState(initialClipId);
  const [selId, setSelId] = useState<string>(
    () => clipsOf(sessionId).find((c) => c.id === initialClipId)?.segments[0]?.id ?? "",
  );
  const [playing, setPlaying] = useState(false);
  const [playhead, setPlayhead] = useState(0);

  // `clip` is undefined when the url points at an unknown session/clip — EditorPage renders a
  // not-found state in that case, so everything below must tolerate the empty shape.
  const clip = clips.find((c) => c.id === clipId) ?? clips[0];
  const segs = clip?.segments ?? [];
  const total = useMemo(() => segs.reduce((a, s) => a + s.dur, 0) || 1, [segs]);
  const segIndex = Math.max(0, segs.findIndex((s) => s.id === selId));
  const seg = segs[segIndex] ?? segs[0];

  // Playback: advance the playhead, and select whichever segment it is sweeping over.
  const totalRef = useRef(total);
  totalRef.current = total;
  const segsRef = useRef(segs);
  segsRef.current = segs;

  useEffect(() => {
    if (!playing) return;
    const iv = setInterval(() => {
      setPlayhead((prev) => {
        let ph = prev + TICK_SEC;
        if (ph >= totalRef.current) ph = 0;
        let acc = 0;
        for (const s of segsRef.current) {
          if (ph >= acc && ph < acc + s.dur) {
            setSelId(s.id);
            break;
          }
          acc += s.dur;
        }
        return ph;
      });
    }, TICK_MS);
    return () => clearInterval(iv);
  }, [playing]);

  function selectClip(nextId: string) {
    const next = clips.find((c) => c.id === nextId);
    if (!next) return;
    setClipId(nextId);
    setSelId(next.segments[0].id);
    setPlayhead(0);
  }

  function patchSeg(patch: Partial<Segment>) {
    setClips((prev) =>
      prev.map((c) =>
        c.id !== clipId
          ? c
          : { ...c, segments: c.segments.map((s) => (s.id === selId ? { ...s, ...patch } : s)) },
      ),
    );
  }

  function deleteSeg() {
    if (segs.length <= 1) return;
    const remaining = segs.filter((s) => s.id !== selId);
    setClips((prev) =>
      prev.map((c) =>
        c.id !== clipId ? c : { ...c, segments: c.segments.filter((s) => s.id !== selId) },
      ),
    );
    // Select the segment before the deleted one; deleting the first one selects the new first.
    setSelId(remaining[Math.max(0, segIndex - 1)].id);
    setPlayhead(0);
  }

  /** Reassign every segment's effect and filter in the current clip. */
  function reroll() {
    const off = Math.floor(performance.now()) % 7;
    setClips((prev) =>
      prev.map((c) =>
        c.id !== clipId
          ? c
          : {
              ...c,
              segments: c.segments.map((s, i) => ({
                ...s,
                effect: EFFECTS[(i * 3 + off) % EFFECTS.length],
                filter: FILTERS[(i * 4 + off) % FILTERS.length],
              })),
            },
      ),
    );
  }

  return {
    session,
    clips,
    clip,
    seg,
    segIndex,
    total,
    playing,
    playhead,
    selectClip,
    selectSeg: setSelId,
    togglePlay: () => setPlaying((p) => !p),
    patchSeg,
    deleteSeg,
    reroll,
  };
}
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/EditorPage.module.css`（版面骨架）**

```css
.page { height: 100vh; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); }
.workspace { flex: 1; display: flex; min-height: 0; }

.left {
  width: var(--editor-left-w);
  flex: none;
  border-right: 1px solid var(--line);
  background: var(--panel);
  display: flex;
  flex-direction: column;
  overflow-y: auto;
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
  overflow-y: auto;
}

.timeline {
  height: var(--timeline-h);
  flex: none;
  border-top: 1px solid var(--line);
  background: var(--panel);
  display: flex;
  flex-direction: column;
}

.missing { padding: 24px; color: var(--text-2); }
```

- [ ] **Step 3: 寫 `web/src/pages/Editor/EditorPage.tsx`（先掛骨架，五個區塊放文字佔位）**

```tsx
import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./useEditorState";
import styles from "./EditorPage.module.css";

export function EditorPage() {
  const { sessionId, clipId } = useParams();
  return <EditorView sessionId={sessionId!} clipId={clipId!} />;
}

function EditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const editor = useEditorState(sessionId, clipId);

  if (!editor.session || !editor.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <div style={{ height: "var(--topbar-h)", flex: "none", borderBottom: "1px solid var(--line)", background: "var(--panel)", display: "flex", alignItems: "center", padding: "0 18px" }}>
        頂欄：{editor.session.title} · {editor.clip.title}
      </div>
      <div className={styles.workspace}>
        <aside className={styles.left}>左：備選片 bin</aside>
        <main className={styles.center}>中：預覽（段 {editor.segIndex + 1}／{editor.clip.segments.length}）</main>
        <aside className={styles.right}>右：屬性面板</aside>
      </div>
      <section className={styles.timeline}>底部：時間軸（總長 {editor.total.toFixed(1)}s）</section>
    </div>
  );
}
```

- [ ] **Step 4: 掛上 route（`web/src/App.tsx`）**

```tsx
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { BrowsePage } from "./pages/Browse/BrowsePage";
import { EditorPage } from "./pages/Editor/EditorPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<BrowsePage />} />
        <Route path="/editor/:sessionId/:clipId" element={<EditorPage />} />
      </Routes>
    </BrowserRouter>
  );
}
```

- [ ] **Step 5: 在瀏覽器驗證**

Run: `cd web && npm run dev`
從入口頁點進一支備選片：看到五個區塊各就各位（頂欄 58px、左 236px、右 344px、底部 250px、中間撐滿），文字顯示正確的場次標題、備選片標題、段數與總長。視窗不出現捲軸。
手動改網址成 `/editor/xxx/yyy` → 顯示「找不到這支備選影片」與回首頁連結。

- [ ] **Step 6: Commit**

```bash
git add web/src/pages/Editor web/src/App.tsx
git commit -m "feat(web): add editor state hook and workspace layout skeleton"
```

---

### Task 6: 頂欄與左側備選片 bin

**Files:**
- Create: `web/src/pages/Editor/TopBar.tsx`, `web/src/pages/Editor/TopBar.module.css`
- Create: `web/src/pages/Editor/ClipBin.tsx`, `web/src/pages/Editor/ClipBin.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `useEditorState` 回傳的 `session`、`clips`、`clip`、`selectClip`、`reroll`
- Produces: `<TopBar session clips clipId onSelectClip onReroll />`、`<ClipBin session clips clipId onSelectClip />`

- [ ] **Step 1: 寫 `web/src/pages/Editor/TopBar.module.css`**

```css
.bar {
  height: var(--topbar-h);
  flex: none;
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 0 18px;
  border-bottom: 1px solid var(--line);
  background: var(--panel);
}

.brand { display: flex; align-items: center; gap: 11px; min-width: 0; }
.logo {
  width: 30px; height: 30px; border-radius: 9px; display: grid; place-items: center; font-size: 15px;
  background: linear-gradient(135deg, #ff5a5f, #ff8fb8 55%, #ffcf33);
  box-shadow: 0 4px 14px -4px #ff5a5f88;
}
.title { font-size: 14px; font-weight: 900; letter-spacing: .5px; line-height: 1.1; }
.sub {
  font-size: 11px; color: var(--text-3); line-height: 1.2;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 220px;
}

.switcher {
  display: flex; gap: 4px; padding: 4px; margin: 0 auto;
  background: var(--card); border: 1px solid #1f2430; border-radius: 12px;
}

.tab {
  display: flex; align-items: center; gap: 7px;
  border: none; border-radius: 9px; padding: 7px 13px;
  font-size: 13px; font-weight: 700; cursor: pointer; transition: .12s;
  background: transparent; color: #8b93a6;
  max-width: 220px;
}
.tab.on {
  background: var(--accent-18);
  color: var(--accent);
  box-shadow: inset 0 0 0 1px var(--accent-50);
}
.tabName { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.count {
  font-family: var(--font-mono); font-size: 11px; padding: 1px 6px; border-radius: 20px;
  background: var(--line-soft); color: var(--text-4);
}
.tab.on .count { background: var(--accent-25); color: var(--accent); }

.actions { display: flex; gap: 9px; align-items: center; flex: none; }

.ghost {
  display: flex; align-items: center; gap: 7px;
  background: #171a24; color: var(--text);
  border: 1px solid var(--border-control); border-radius: 10px;
  padding: 9px 13px; font-size: 13px; font-weight: 500; cursor: pointer;
}

.primary {
  display: flex; align-items: center; gap: 7px;
  background: var(--accent); color: var(--accent-on);
  border: none; border-radius: 10px;
  padding: 9px 16px; font-size: 13px; font-weight: 900; cursor: pointer;
  box-shadow: 0 4px 16px -4px var(--accent);
}
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/TopBar.tsx`**

```tsx
import { Link } from "react-router-dom";
import type { Clip, Session } from "../../types";
import styles from "./TopBar.module.css";

type Props = {
  session: Session;
  clips: Clip[];
  clipId: string;
  onSelectClip: (id: string) => void;
  onReroll: () => void;
};

export function TopBar({ session, clips, clipId, onSelectClip, onReroll }: Props) {
  return (
    <header className={styles.bar}>
      <Link to="/" className={styles.brand} title="回入口頁">
        <div className={styles.logo}>🎬</div>
        <div style={{ minWidth: 0 }}>
          <div className={styles.title}>高光剪輯台</div>
          <div className={styles.sub}>{session.title}</div>
        </div>
      </Link>

      <div className={styles.switcher}>
        {clips.map((c) => (
          <button
            key={c.id}
            type="button"
            className={`${styles.tab} ${c.id === clipId ? styles.on : ""}`}
            onClick={() => onSelectClip(c.id)}
          >
            <span style={{ fontSize: 14 }}>✨</span>
            <span className={styles.tabName}>{c.title}</span>
            <span className={styles.count}>{c.segments.length}</span>
          </button>
        ))}
      </div>

      <div className={styles.actions}>
        <button type="button" className={styles.ghost} onClick={onReroll} title="重新生成本備選片的特效與濾鏡">
          🎲 重骰
        </button>
        <button type="button" className={styles.primary}>完成 · 輸出 9:16 ›</button>
      </div>
    </header>
  );
}
```

- [ ] **Step 3: 寫 `web/src/pages/Editor/ClipBin.module.css`**

```css
.head {
  padding: 15px 15px 8px;
  font-size: 11px; font-weight: 700; letter-spacing: 1.5px; color: var(--text-4);
}

.list { padding: 0 12px; display: flex; flex-direction: column; gap: 9px; }

.card {
  cursor: pointer; padding: 11px 12px; border-radius: 12px; transition: .12s;
  background: var(--card); border: 1px solid var(--line-soft);
  text-align: left; width: 100%;
}
.card.on { background: var(--accent-10); border-color: var(--accent-45); }

.row { display: flex; align-items: center; gap: 9px; }

.dot {
  width: 30px; height: 30px; flex: none; border-radius: 9px;
  display: grid; place-items: center; font-size: 15px;
  background: var(--accent-16); border: 1px solid var(--accent-40);
}

.meta { flex: 1; min-width: 0; }
.name { font-size: 13.5px; font-weight: 700; line-height: 1.2; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sub { font-size: 11px; color: var(--text-3); margin-top: 2px; }

.check {
  width: 18px; height: 18px; flex: none; border-radius: 50%;
  display: grid; place-items: center; font-size: 10px; font-weight: 900;
  background: transparent; color: var(--accent-on);
  border: 1px solid #2a3040; opacity: .4;
}
.card.on .check { background: var(--accent); border: none; opacity: 1; }

.track { height: 4px; border-radius: 3px; margin-top: 9px; background: var(--bg); overflow: hidden; }
.fill { height: 100%; border-radius: 3px; background: var(--accent); opacity: .5; }
.card.on .fill { opacity: 1; }

.stats { margin: 18px 12px 12px; padding-top: 14px; border-top: 1px solid var(--line); }
.statsHead { font-size: 11px; font-weight: 700; letter-spacing: 1.5px; color: var(--text-4); padding: 0 3px 10px; }
.statRow {
  display: flex; justify-content: space-between; align-items: baseline;
  padding: 7px 3px; border-top: 1px solid var(--line-thin);
}
.statRow:first-of-type { border-top: none; }
.statLabel { font-size: 12.5px; color: var(--text-2); }
.statValue { font-family: var(--font-mono); font-size: 13px; }
.statValue.accent { color: var(--accent); }
```

- [ ] **Step 4: 寫 `web/src/pages/Editor/ClipBin.tsx`**

```tsx
import type { Clip, Session } from "../../types";
import { fmtClock, fmtCount } from "../../lib/format";
import styles from "./ClipBin.module.css";

type Props = {
  session: Session;
  clips: Clip[];
  clipId: string;
  onSelectClip: (id: string) => void;
};

export function ClipBin({ session, clips, clipId, onSelectClip }: Props) {
  return (
    <>
      <div className={styles.head}>備選影片 · 同素材多剪法</div>
      <div className={styles.list}>
        {clips.map((c) => {
          const dur = c.segments.reduce((a, s) => a + s.dur, 0);
          const on = c.id === clipId;
          return (
            <button
              key={c.id}
              type="button"
              className={`${styles.card} ${on ? styles.on : ""}`}
              onClick={() => onSelectClip(c.id)}
            >
              <div className={styles.row}>
                <div className={styles.dot}>✨</div>
                <div className={styles.meta}>
                  <div className={styles.name}>{c.title}</div>
                  <div className={styles.sub}>{c.segments.length} 段 · 約 {fmtClock(dur)}</div>
                </div>
                <div className={styles.check}>✓</div>
              </div>
              <div className={styles.track}>
                {/* Bar length is relative to a 6s reference cut, same as the handoff. */}
                <div className={styles.fill} style={{ width: `${Math.min(100, (dur / 6) * 100)}%` }} />
              </div>
            </button>
          );
        })}
      </div>

      <div className={styles.stats}>
        <div className={styles.statsHead}>來源直播</div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>⏱ 時長</span>
          <span className={styles.statValue}>{fmtClock(session.durationSec)}</span>
        </div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>💬 留言</span>
          <span className={styles.statValue}>{fmtCount(session.commentCount)}</span>
        </div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>💎 打賞</span>
          <span className={styles.statValue}>{fmtCount(session.giftCount)}</span>
        </div>
        <div className={styles.statRow}>
          <span className={styles.statLabel}>✨ 高光段</span>
          <span className={`${styles.statValue} ${styles.accent}`}>{session.highlightCount}</span>
        </div>
      </div>
    </>
  );
}
```

- [ ] **Step 5: 接進 `EditorPage.tsx`**

把頂欄的臨時 div 換成 `<TopBar>`，左欄內容換成 `<ClipBin>`：

```tsx
import { useParams, Link } from "react-router-dom";
import { useEditorState } from "./useEditorState";
import { TopBar } from "./TopBar";
import { ClipBin } from "./ClipBin";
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
        onReroll={e.reroll}
      />
      <div className={styles.workspace}>
        <aside className={styles.left}>
          <ClipBin session={e.session} clips={e.clips} clipId={e.clip.id} onSelectClip={e.selectClip} />
        </aside>
        <main className={styles.center}>中：預覽（段 {e.segIndex + 1}／{e.clip.segments.length}）</main>
        <aside className={styles.right}>右：屬性面板</aside>
      </div>
      <section className={styles.timeline}>底部：時間軸（總長 {e.total.toFixed(1)}s）</section>
    </div>
  );
}
```

- [ ] **Step 6: 在瀏覽器驗證**

Run: `cd web && npm run dev`，從入口頁點進備選片：
1. 頂欄：品牌區顯示場次標題；中央三顆分段鈕（✨＋備選片標題＋段數 pill），選中的那顆是紫底紫字；右側「🎲 重骰」與紫底白字的「完成 · 輸出 9:16 ›」。
2. 左欄：三張備選片卡，選中那張是紫邊紫底、勾勾實心；底下「來源直播」四列數字（高光段是紫色）。
3. 點頂欄另一顆分段鈕 → 左欄選中狀態同步、中央文字的段數跟著換。點左欄卡片 → 頂欄同步。
4. 點「重骰」→ 目前沒有 UI 顯示特效／濾鏡，暫時無法目視；先確認不報錯（Console 無 error）。
5. 點左上品牌區 → 回到入口頁。

- [ ] **Step 7: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add editor top bar and candidate clip bin"
```

---

### Task 7: 中央 9:16 預覽與 transport

**Files:**
- Create: `web/src/pages/Editor/Preview.tsx`, `web/src/pages/Editor/Preview.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `Segment`、`FILTER_CSS`、`FILTER_TINT`、`VideoPlaceholder`、`fmtClock`
- Produces: `<Preview seg segIndex total playhead playing onTogglePlay />`

- [ ] **Step 1: 寫 `web/src/pages/Editor/Preview.module.css`**

```css
.frame {
  height: 100%;
  max-height: 100%;
  aspect-ratio: 9 / 16;
  position: relative;
  border-radius: 18px;
  overflow: hidden;
  border: 1px solid #23283a;
  box-shadow: 0 24px 60px -20px #000, 0 0 0 6px #0e101755;
}

.vignette {
  position: absolute;
  inset: 0;
  background: linear-gradient(180deg, rgba(0,0,0,.28), transparent 22%, transparent 62%, rgba(0,0,0,.6));
  pointer-events: none;
}

.badge {
  position: absolute; top: 14px; left: 14px;
  display: flex; align-items: center; gap: 6px;
  background: rgba(0,0,0,.55); backdrop-filter: blur(4px);
  padding: 5px 10px; border-radius: 8px; font-size: 11px; font-weight: 800;
}
.dot { width: 7px; height: 7px; border-radius: 50%; background: var(--live-dot); animation: blink 1.4s infinite; }

.filterName {
  position: absolute; top: 14px; right: 14px;
  background: rgba(0,0,0,.55); backdrop-filter: blur(4px);
  padding: 5px 10px; border-radius: 8px;
  font-size: 11px; font-family: var(--font-mono);
}

.chat { position: absolute; left: 12px; bottom: 150px; display: flex; flex-direction: column; gap: 7px; max-width: 66%; }
.bubble {
  background: rgba(0,0,0,.5); backdrop-filter: blur(3px);
  color: #eef2fb; font-size: 12.5px; line-height: 1.4;
  padding: 5px 10px; border-radius: 11px; border-bottom-left-radius: 3px;
}
.bubbleUser { font-weight: 700; color: var(--chat-user); }

.punchWrap { position: absolute; inset: 0; display: grid; place-items: center; pointer-events: none; padding: 0 18px; }
.punch {
  font-size: clamp(30px, 7vw, 58px);
  font-weight: 900;
  letter-spacing: 2px;
  color: #fff;
  -webkit-text-stroke: 2px var(--accent);
  text-shadow: 0 4px 0 var(--accent-55), 0 0 24px var(--accent-60);
  animation: popIn .25s;
}

.subtitle {
  position: absolute; left: 0; right: 0; bottom: 64px;
  display: flex; justify-content: center; padding: 0 18px; pointer-events: none;
}
.subtitleText {
  background: rgba(0,0,0,.62); backdrop-filter: blur(3px);
  color: #fff; font-weight: 700; font-size: 15px; line-height: 1.4;
  padding: 6px 12px; border-radius: 9px; text-align: center; text-wrap: balance;
}

.transport { width: 100%; max-width: 520px; display: flex; align-items: center; gap: 14px; margin-top: 14px; }
.play {
  width: 44px; height: 44px; flex: none; border-radius: 50%;
  background: var(--accent); color: var(--accent-on); border: none;
  font-size: 16px; cursor: pointer; display: grid; place-items: center;
  box-shadow: 0 4px 16px -4px var(--accent);
}
.time { font-family: var(--font-mono); font-size: 13px; color: #c9d0e0; }
.cur { color: var(--accent); }
.tot { color: #4c5468; }
.scrub { flex: 1; height: 5px; border-radius: 3px; background: #1c2030; position: relative; overflow: hidden; }
.scrubFill { position: absolute; top: 0; left: 0; height: 100%; background: var(--accent); border-radius: 3px; }
.segLabel { font-size: 12px; color: var(--text-3); white-space: nowrap; }
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/Preview.tsx`**

```tsx
import type { Segment } from "../../types";
import { FILTER_CSS, FILTER_TINT } from "../../mock";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./Preview.module.css";

type Props = {
  seg: Segment;
  segIndex: number;
  segCount: number;
  total: number;
  playhead: number;
  playing: boolean;
  onTogglePlay: () => void;
};

/** Preview scale factor for the fx-text offset sliders, same as the handoff. */
const FX_SCALE = 0.16;

export function Preview({ seg, segIndex, segCount, total, playhead, playing, onTogglePlay }: Props) {
  const chat = [
    { user: seg.trigUser, text: seg.trigText },
    { user: "觀眾123", text: "這段一定要剪出來" },
    { user: "路人甲", text: "哈哈哈哈笑死" },
  ];

  return (
    <>
      <div className={styles.frame}>
        <VideoPlaceholder
          ratio="fill"
          showPlay={false}
          filter={FILTER_CSS[seg.filter]}
          tint={FILTER_TINT[seg.filter]}
        >
          <div className={styles.vignette} />

          <div className={styles.badge}>
            <span className={styles.dot} />
            LIVE 回放
          </div>
          <div className={styles.filterName}>{seg.filter}</div>

          <div className={styles.chat}>
            {chat.map((c, i) => (
              <div
                key={`${c.user}-${i}`}
                className={styles.bubble}
                style={{ animation: `floatUp .4s ${i * 0.08}s both` }}
              >
                <b className={styles.bubbleUser}>{c.user}</b> {c.text}
              </div>
            ))}
          </div>

          <div className={styles.punchWrap}>
            <div
              className={styles.punch}
              style={{
                transform: `translate(${seg.dx * FX_SCALE}px, ${seg.dy * FX_SCALE}px) scale(${seg.scale / 100}) rotate(-3deg)`,
              }}
            >
              {seg.punch}
            </div>
          </div>

          <div className={styles.subtitle}>
            <div className={styles.subtitleText}>{seg.subtitle}</div>
          </div>
        </VideoPlaceholder>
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
          <div className={styles.scrubFill} style={{ width: `${Math.min(100, (playhead / total) * 100)}%` }} />
        </div>
        <div className={styles.segLabel}>段 {segIndex + 1}／{segCount} · {seg.tag}</div>
      </div>
    </>
  );
}
```

注意：`VideoPlaceholder` 的 `filter` 會套在條紋 div 上；`tint` overlay 走 `mix-blend-mode: screen`。因為 `filter` 會建立新的 containing block，`children`（vignette / badge / 彈幕 / 特效字 / 字幕）也會被濾鏡影響 —— 這與設計稿不同（設計稿只把 filter 套在底層）。若目視發現字幕/彈幕被濾鏡染色（尤其「負片衝擊」會整個反相），改成把濾鏡與 tint 包成一層獨立的絕對定位底圖，`children` 放在它之外：即 `Preview` 內部改用兩個絕對定位層，底層 `<VideoPlaceholder ratio="fill" showPlay={false} filter tint />`，上層 `<div className={styles.overlays}>…</div>`（`position:absolute; inset:0`）。這是驗證步驟必須確認的重點。

- [ ] **Step 3: 接進 `EditorPage.tsx` 的中欄**

把 `<main className={styles.center}>` 的內容換成：

```tsx
<main className={styles.center}>
  <Preview
    seg={e.seg}
    segIndex={e.segIndex}
    segCount={e.clip.segments.length}
    total={e.total}
    playhead={e.playhead}
    playing={e.playing}
    onTogglePlay={e.togglePlay}
  />
</main>
```

並 import `Preview`。

- [ ] **Step 4: 在瀏覽器驗證**

Run: `cd web && npm run dev`，進剪輯台：
1. 中央 9:16 預覽框：條紋底、圓角 18px、外圈陰影。左上「LIVE 回放」紅點在閃、右上顯示濾鏡名（等寬字）。
2. 左下三條彈幕泡（第一條是觸發留言、user 淡紫色），依序淡入。
3. 正中大特效字（白字＋紫色描邊＋紫色光暈），旋轉 -3°。
4. 底部字幕條。
5. **關鍵檢查**：字幕與彈幕的文字沒有被濾鏡染色／反相。若有，依 Step 2 的說明把 overlays 移出 `VideoPlaceholder`，改成獨立的絕對定位層，然後重新確認。
6. Transport：點播放鈕 → 時間碼開始跑、scrub bar 前進、掃過段界時預覽內容（特效字／字幕／濾鏡）跟著換、右側「段 n／N」同步；到底循環回 0。再點一次暫停。
7. 離開頁面（點左上回入口頁）後 Console 無 "state update on unmounted component" 類警告。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add 9:16 preview with filter, chat, fx text and transport"
```

---

### Task 8: 右側屬性面板

**Files:**
- Create: `web/src/pages/Editor/Inspector.tsx`, `web/src/pages/Editor/Inspector.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `Segment`、`EFFECTS`、`FILTERS`、`patchSeg`、`deleteSeg`
- Produces: `<Inspector seg segIndex segCount onPatch onDelete />`

- [ ] **Step 1: 寫 `web/src/pages/Editor/Inspector.module.css`**

```css
.head {
  padding: 15px 16px;
  border-bottom: 1px solid var(--line);
  display: flex; align-items: center; justify-content: space-between;
}
.headLeft { display: flex; align-items: center; gap: 9px; }

.tagChip {
  display: inline-flex; align-items: center;
  font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 8px;
  background: var(--accent-16); color: var(--accent); border: 1px solid var(--accent-40);
}
.segN { font-size: 13px; color: var(--text-3); }

.delete {
  background: transparent; border: 1px solid var(--danger-line); color: var(--danger-fg);
  border-radius: 8px; padding: 6px 10px; font-size: 12px; cursor: pointer;
}

.body { padding: 16px; display: flex; flex-direction: column; gap: 16px; }

.why { padding: 13px 14px; border-radius: 12px; background: var(--accent-07); border: 1px solid var(--accent-28); }
.whyHead { display: flex; align-items: center; gap: 7px; font-size: 11px; font-weight: 700; letter-spacing: 1px; color: var(--accent); }
.scoreRow { display: flex; align-items: center; gap: 8px; margin-top: 9px; }
.score { font-family: var(--font-mono); font-size: 22px; font-weight: 600; color: var(--accent); line-height: 1; }
.scoreLabel { font-size: 11px; color: var(--text-2); line-height: 1.35; }
.trigger {
  margin-top: 10px; padding: 9px 11px;
  background: var(--bg); border: 1px solid var(--line-soft); border-radius: 9px;
  font-size: 12.5px; line-height: 1.45;
}
.triggerHint { color: var(--text-3); }
.triggerUser { color: var(--chat-user); font-weight: 700; }
.triggerText { color: #d5dbea; }

.label { font-size: 11px; font-weight: 700; letter-spacing: 1px; color: var(--text-4); margin-bottom: 7px; }

.input, .select {
  width: 100%;
  background: var(--input-bg); color: var(--text);
  border: 1px solid var(--border-control); border-radius: 9px;
  padding: 10px 11px; font-size: 13.5px;
}
.select { padding: 10px 8px; font-size: 13px; cursor: pointer; }

.two { display: grid; grid-template-columns: 1fr 1fr; gap: 11px; }

.sliderRow { display: flex; align-items: center; gap: 10px; margin-bottom: 11px; }
.sliderRow:last-child { margin-bottom: 0; }
.sliderLabel { width: 38px; font-size: 12px; color: var(--text-2); flex: none; }
.slider { flex: 1; accent-color: var(--accent); }

.hint {
  padding: 11px; border-radius: 10px;
  background: var(--accent-10); border: 1px solid var(--accent-28);
  font-size: 12px; color: #c3b0d8; line-height: 1.5;
  display: flex; gap: 8px;
}
.hintAccent { color: var(--accent); font-weight: 700; }
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/Inspector.tsx`**

```tsx
import type { Segment } from "../../types";
import { EFFECTS, FILTERS } from "../../mock";
import styles from "./Inspector.module.css";

type Props = {
  seg: Segment;
  segIndex: number;
  segCount: number;
  onPatch: (patch: Partial<Segment>) => void;
  onDelete: () => void;
};

export function Inspector({ seg, segIndex, segCount, onPatch, onDelete }: Props) {
  return (
    <>
      <div className={styles.head}>
        <div className={styles.headLeft}>
          <div className={styles.tagChip}>{seg.tag}</div>
          <span className={styles.segN}>段 {segIndex + 1}／{segCount}</span>
        </div>
        <button type="button" className={styles.delete} onClick={onDelete} title="刪除此段">
          🗑 刪段
        </button>
      </div>

      <div className={styles.body}>
        <div className={styles.why}>
          <div className={styles.whyHead}>AI 為什麼選這段</div>
          <div className={styles.scoreRow}>
            <div className={styles.score}>{seg.score}</div>
            <div className={styles.scoreLabel}>高光分數<br />{seg.signalLabel}</div>
          </div>
          <div className={styles.trigger}>
            <span className={styles.triggerHint}>↳ 觸發留言　</span>
            <b className={styles.triggerUser}>{seg.trigUser}</b>
            <br />
            <span className={styles.triggerText}>「{seg.trigText}」</span>
          </div>
        </div>

        <label>
          <div className={styles.label}>字幕（逐字稿）</div>
          <input
            className={styles.input}
            type="text"
            value={seg.subtitle}
            onChange={(e) => onPatch({ subtitle: e.target.value })}
          />
        </label>

        <div className={styles.two}>
          <label style={{ minWidth: 0 }}>
            <div className={styles.label}>特效字</div>
            <select className={styles.select} value={seg.effect} onChange={(e) => onPatch({ effect: e.target.value })}>
              {EFFECTS.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
          <label style={{ minWidth: 0 }}>
            <div className={styles.label}>濾鏡</div>
            <select className={styles.select} value={seg.filter} onChange={(e) => onPatch({ filter: e.target.value })}>
              {FILTERS.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
        </div>

        <div>
          <div className={styles.label} style={{ marginBottom: 11 }}>特效字位置與大小</div>
          <div className={styles.sliderRow}>
            <span className={styles.sliderLabel}>左右</span>
            <input className={styles.slider} type="range" min={-400} max={400}
              value={seg.dx} onChange={(e) => onPatch({ dx: Number(e.target.value) })} />
          </div>
          <div className={styles.sliderRow}>
            <span className={styles.sliderLabel}>上下</span>
            <input className={styles.slider} type="range" min={-400} max={400}
              value={seg.dy} onChange={(e) => onPatch({ dy: Number(e.target.value) })} />
          </div>
          <div className={styles.sliderRow}>
            <span className={styles.sliderLabel}>大小</span>
            <input className={styles.slider} type="range" min={40} max={150}
              value={seg.scale} onChange={(e) => onPatch({ scale: Number(e.target.value) })} />
          </div>
        </div>

        <div className={styles.hint}>
          <span style={{ flex: "none" }}>⚡</span>
          <span>改動只會 <b className={styles.hintAccent}>重算這一段</b>，其他段不受影響 —— 秒級預覽。</span>
        </div>
      </div>
    </>
  );
}
```

- [ ] **Step 3: 接進 `EditorPage.tsx` 的右欄**

```tsx
<aside className={styles.right}>
  <Inspector
    seg={e.seg}
    segIndex={e.segIndex}
    segCount={e.clip.segments.length}
    onPatch={e.patchSeg}
    onDelete={e.deleteSeg}
  />
</aside>
```

並 import `Inspector`。

- [ ] **Step 4: 在瀏覽器驗證**

Run: `cd web && npm run dev`，進剪輯台：
1. 右欄面板頭：紫色 tag chip ＋「段 n／N」＋紅框「🗑 刪段」。
2. 「AI 為什麼選這段」卡：紫色細框、大分數（等寬字）、觸發留言小卡（user 淡紫）。
3. 改字幕 input → 中央預覽的字幕條**即時**跟著變。
4. 換「濾鏡」下拉 → 預覽的條紋底色調即時改變（`.25s` 過渡）；右上濾鏡名同步；選「負片衝擊」時確認字幕沒有跟著反相。
5. 換「特效字」下拉 → 值有更新（此版特效字只換 select 的值，預覽大字內容不變，符合設計稿）。
6. 拖三條滑桿 → 預覽大特效字即時位移／縮放。
7. 點「🗑 刪段」→ 段數減一、選中跳到前一段；剩最後一段時再按無反應（不報錯）。
8. 點頂欄「🎲 重骰」→ 右欄的特效字／濾鏡下拉值改變、預覽色調跟著換。
9. 切到另一支備選片再切回來 → 剛才的編輯結果還在（同一個 page session 內狀態保留）。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add inspector panel with subtitle, effect, filter and fx sliders"
```

---

### Task 9: 底部時間軸（ruler ＋ clip track ＋ 訊號軌）

**Files:**
- Create: `web/src/pages/Editor/Timeline.tsx`, `web/src/pages/Editor/Timeline.module.css`
- Modify: `web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: `Segment[]`、`selId`、`playhead`、`total`、`selectSeg`、`fmtClock`
- Produces: `<Timeline segs selId playhead total onSelectSeg />`

幾何規則（照設計稿）：每段 `left = 累計起點/總長*100%`、`width = calc(段長/總長*100% - 5px)`、`margin: 0 2.5px`。訊號柱高 `min(100, score/560*100)%`。ruler 在每個累計段界放時間碼，0:00 靠左、最後一個 `translateX(-100%)`、中間 `translateX(-50%)`。

- [ ] **Step 1: 寫 `web/src/pages/Editor/Timeline.module.css`**

```css
.toolbar {
  height: 34px; flex: none;
  display: flex; align-items: center; gap: 14px;
  padding: 0 16px; border-bottom: 1px solid var(--line-thin);
}
.toolTitle { font-size: 11px; font-weight: 700; letter-spacing: 1.5px; color: var(--text-4); }
.toolInfo { font-size: 11.5px; color: var(--text-3); }
.toolNum { font-family: var(--font-mono); color: #c9d0e0; }
.legend { margin-left: auto; display: flex; align-items: center; gap: 6px; font-size: 11px; color: var(--text-4); }
.legendDot { width: 9px; height: 9px; border-radius: 3px; background: var(--accent); }

.body { flex: 1; position: relative; padding: 0 16px; min-height: 0; display: flex; flex-direction: column; }

.ruler { height: 20px; position: relative; flex: none; margin-top: 4px; }
.tick { position: absolute; top: 0; font-family: var(--font-mono); font-size: 10px; color: var(--text-5); }

.track { position: relative; height: 60px; flex: none; margin-top: 2px; }

.clip {
  position: absolute; top: 0; bottom: 0;
  margin: 0 2.5px; border-radius: 9px; overflow: hidden; cursor: pointer;
  padding: 8px 10px;
  display: flex; flex-direction: column; justify-content: space-between;
  transition: transform .12s;
  background: var(--accent-11);
  border: 1.5px solid transparent;
  text-align: left;
}
.clip.on {
  background: var(--accent-24);
  border-color: var(--accent);
  box-shadow: 0 0 0 1px var(--accent), 0 8px 22px -8px var(--accent-70);
  transform: translateY(-1px);
}
.clipTag { font-size: 12px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: var(--text); }
.clipFoot { display: flex; justify-content: space-between; align-items: center; }
.clipPunch { font-size: 10.5px; color: #c9d0e0; opacity: .85; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.clipDur { font-family: var(--font-mono); font-size: 10px; color: #c9d0e0; opacity: .7; flex: none; margin-left: 6px; }

.playhead {
  position: absolute; top: -6px; bottom: -6px; width: 2px;
  background: var(--accent); box-shadow: 0 0 8px var(--accent);
  z-index: 5; pointer-events: none; animation: phPulse 1.6s infinite;
}
.knob {
  position: absolute; top: -5px; left: -4px;
  width: 10px; height: 10px; border-radius: 50%;
  background: var(--accent); box-shadow: 0 0 8px var(--accent);
}

.signals {
  position: relative; height: 40px; flex: none;
  margin-top: 8px; border-top: 1px solid var(--line-thin); padding-top: 6px;
}
.signalWrap { position: absolute; top: 0; bottom: 0; margin: 0 2.5px; display: flex; flex-direction: column; justify-content: flex-end; }
.signalBar {
  min-height: 6px; border-radius: 6px 6px 0 0;
  background: linear-gradient(0deg, var(--accent-55), var(--accent-14));
  border: 1px solid var(--accent-40); border-bottom: none;
}
.signalLabel {
  position: absolute; bottom: 2px; left: 0; right: 0;
  text-align: center; font-size: 9.5px; color: #8892a6;
  white-space: nowrap; overflow: hidden;
}
```

- [ ] **Step 2: 寫 `web/src/pages/Editor/Timeline.tsx`**

```tsx
import type { Segment } from "../../types";
import { fmtClock } from "../../lib/format";
import styles from "./Timeline.module.css";

type Props = {
  segs: Segment[];
  selId: string;
  playhead: number;
  total: number;
  onSelectSeg: (id: string) => void;
};

/** Signal bars are scaled against this reference score, same as the handoff. */
const MAX_SCORE = 560;

export function Timeline({ segs, selId, playhead, total, onSelectSeg }: Props) {
  // Cumulative layout: each segment gets left% / width% of the finished cut.
  let acc = 0;
  const laid = segs.map((s) => {
    const left = (acc / total) * 100;
    const width = (s.dur / total) * 100;
    acc += s.dur;
    return { seg: s, left, width };
  });

  const ticks: { label: string; at: number }[] = [{ label: "0:00", at: 0 }];
  let cum = 0;
  for (const s of segs) {
    cum += s.dur;
    ticks.push({ label: fmtClock(cum), at: cum });
  }

  const phPct = Math.min(100, (playhead / total) * 100);

  return (
    <>
      <div className={styles.toolbar}>
        <span className={styles.toolTitle}>時間軸</span>
        <span className={styles.toolInfo}>
          已組 {segs.length} 段 · 成品 <span className={styles.toolNum}>{fmtClock(total)}</span>
        </span>
        <div className={styles.legend}>
          <span className={styles.legendDot} />播放頭
          <span style={{ marginLeft: 8 }}>▮ 訊號強度（越高＝越有梗）</span>
        </div>
      </div>

      <div className={styles.body}>
        <div className={styles.ruler}>
          {ticks.map((t, i) => (
            <div
              key={`${t.label}-${i}`}
              className={styles.tick}
              style={{
                left: `${Math.min(100, (t.at / total) * 100)}%`,
                transform: `translateX(${t.at === 0 ? "0" : t.at >= total ? "-100%" : "-50%"})`,
              }}
            >
              {t.label}
            </div>
          ))}
        </div>

        <div className={styles.track}>
          {laid.map(({ seg, left, width }) => (
            <button
              key={seg.id}
              type="button"
              className={`${styles.clip} ${seg.id === selId ? styles.on : ""}`}
              style={{ left: `${left}%`, width: `calc(${width}% - 5px)` }}
              onClick={() => onSelectSeg(seg.id)}
            >
              <div className={styles.clipTag}>{seg.tag}</div>
              <div className={styles.clipFoot}>
                <span className={styles.clipPunch}>{seg.punch}</span>
                <span className={styles.clipDur}>{seg.dur.toFixed(1)}s</span>
              </div>
            </button>
          ))}
          <div className={styles.playhead} style={{ left: `${phPct}%` }}>
            <div className={styles.knob} />
          </div>
        </div>

        <div className={styles.signals}>
          {laid.map(({ seg, left, width }) => (
            <div
              key={seg.id}
              className={styles.signalWrap}
              style={{ left: `${left}%`, width: `calc(${width}% - 5px)` }}
            >
              <div
                className={styles.signalBar}
                style={{ height: `${Math.min(100, Math.round((seg.score / MAX_SCORE) * 100))}%` }}
              />
              <div className={styles.signalLabel}>{seg.signalLabel}</div>
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
```

- [ ] **Step 3: 接進 `EditorPage.tsx` 的時間軸區**

```tsx
<section className={styles.timeline}>
  <Timeline
    segs={e.clip.segments}
    selId={e.seg.id}
    playhead={e.playhead}
    total={e.total}
    onSelectSeg={e.selectSeg}
  />
</section>
```

並 import `Timeline`。

- [ ] **Step 4: 在瀏覽器驗證**

Run: `cd web && npm run dev`，進剪輯台：
1. 時間軸工具列：「時間軸」「已組 N 段 · 成品 mm:ss」、右側圖例（紫色方塊＋播放頭、訊號強度說明）。
2. Ruler：時間碼落在每個段界上；`0:00` 靠左不被裁切、最後一個貼齊右緣。
3. Clip track：每段一條，寬度與段長成正比、彼此有間隙；選中那條是紫邊紫底、微微上浮並有光暈。段內顯示 tag（上）、punch（左下）、`x.xs`（右下）。
4. 點某條 clip → 該段被選中，中央預覽與右側屬性面板同步換成該段。
5. 訊號軌：每段一根柱子，與上方 clip 左右對齊，高度隨分數不同；柱下有訊號標籤。
6. 播放：點播放鈕 → 播放頭（紫色細線＋圓 knob）由左往右掃，掃到哪段哪段就變成選中；到底回 0。
7. 刪段後：clip track 與訊號軌重新分配寬度，總長更新。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): add timeline with ruler, clip track and signal lane"
```

---

### Task 10: 全頁收尾檢查

**Files:**
- Modify: 依檢查結果修正既有檔案
- Modify: `README.md`（新增 web 的啟動說明）

- [ ] **Step 1: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 兩者皆 0 error。

- [ ] **Step 2: 全流程瀏覽器驗證**

Run: `cd web && npm run dev`
走完整條路徑：入口頁 → 選主播 → 選場次 → 選備選片 → 剪輯台 → 播放 → 選段 → 改字幕 → 換濾鏡 → 拖滑桿 → 刪段 → 重骰 → 切備選片 → 回入口頁。
確認：
- 全程 Console 無 error 與 warning。
- 剪輯台在 1280×820（設計稿的 preview 尺寸）與 1440×900 下都不出現非預期捲軸、預覽框不被裁切。
- 所有影像位置都是條紋佔位（沒有任何 `<video>` 或破圖）。
- 頁面沒有任何英文 lorem ipsum。

- [ ] **Step 3: 補 README 的啟動說明**

在 `README.md` 的「目錄」段落後新增：

```markdown
## 前端開發

```bash
cd web
npm install
npm run dev     # http://localhost:5173
```

目前 `web/` 為純前端切版，資料全部來自 `src/mock/`（每支檔案標註了未來要接的 API endpoint）。
```

- [ ] **Step 4: Commit**

```bash
git add README.md web/
git commit -m "docs: add web dev instructions"
```

---

## 完成條件

- 兩條 route 皆可正常渲染，操作流程走得通。
- `npx tsc --noEmit` 與 `npm run build` 皆通過。
- 假資料集中在 `src/mock/`，四支檔案都標註未來的 API endpoint。
- 沒有 `<video>`、沒有外部圖檔、沒有 lorem ipsum。
- `backend/` 未被修改。
