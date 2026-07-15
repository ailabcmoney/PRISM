# web-redesign-03 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 三項前端調整——移除死欄位鑽石(gift)、後台 header 換 PRISM 品牌、把 API 契約型別抽成獨立檔並對 openapi 做 audit 修正。

**Architecture:** 純前端 CSS/TSX 改動 + 型別檔拆分(新增 `types/api.ts`,`types/index.ts` 改為 re-export,既有 import 不動)+ openapi 契約 `Clip` 補欄位;需後端配合者寫進需求單。

**Tech Stack:** React 18 + TypeScript + Vite + CSS Modules。無新增第三方套件。

**Spec:** `docs/superpowers/specs/2026-07-15-web-redesign-03-design.md`

## Global Constraints

- 回覆繁體中文,技術名詞保留英文;**程式碼註解一律英文**。
- 不新增第三方套件 / 外部 CDN。
- 不改 `backend/` 實作;需後端配合寫進 `docs/plans/backend-requests.md`。
- 無 lint/build/test 指令。每個 task 的驗證 = `cd web && npx tsc --noEmit` 通過 + 瀏覽器實看(dev server 已在 `http://localhost:5173`,`/api` proxy 到已部署 backend)。宣稱完成前必須實看畫面。
- 前端 camelCase 欄位須與後端 `to_camel` alias 一致(勿改成 snake_case)。
- Conventional Commits,描述用英文。分支 `feat/web-redesign-03`(已建立)。

## File Structure

- `web/src/types/api.ts` — **新增**。所有 API 契約型別(單一來源)。
- `web/src/types/index.ts` — **改**。只留純前端型別 `Selection`,`export * from "./api"`。
- `web/src/mock/sessions.ts` — **改**。移除 `giftCount`。
- `web/src/pages/Browse/SessionList.tsx` — **改**。移除卡片 💎 stat。
- `web/src/pages/Browse/BrowsePage.tsx` — **改**。header 換 PRISM 品牌列。
- `web/src/pages/Browse/BrowsePage.module.css` — **改**。brand 樣式、移除 subtitle。
- `web/src/data/catalogs.tsx` — **改**。`Catalogs` 型別改由 `types` 匯入。
- `contracts/openapi/prism-backend-v1.json` — **改**。`Clip` schema 補 `tags`/`reason`。
- `docs/plans/backend-requests.md` — **改**。append 第 10、11 節。

---

### Task 1: 移除鑽石(gift)欄位與 UI (Req1)

一次改型別 + mock + UI,讓 tsc 在 task 邊界保持綠燈(型別移除 `giftCount` 會連帶要求 mock 與 UI 同步)。

**Files:**
- Modify: `web/src/types/index.ts`(移除 `Session.giftCount`)
- Modify: `web/src/mock/sessions.ts`(12 筆移除 `giftCount`)
- Modify: `web/src/pages/Browse/SessionList.tsx`(移除 💎 span)

**Interfaces:**
- Produces: `Session` 型別不再有 `giftCount`(Task 3 會把此型別搬到 `api.ts`)。

- [ ] **Step 1: 從 `Session` 型別移除 `giftCount`**

`web/src/types/index.ts`,把 `Session` 定義中的 `giftCount: number;` 整行刪除。改後:

```ts
/** A raw live-stream recording. The editor's "來源直播" stats come from here. */
export type Session = {
  id: string;
  streamerId: string;
  title: string;
  durationSec: number;
  commentCount: number;
  highlightCount: number;
};
```

- [ ] **Step 2: 從 mock 12 筆移除 `giftCount`**

`web/src/mock/sessions.ts`,`SEEDS` 陣列每個物件刪掉 `giftCount: N,`。`Seed` 型別是 `Omit<Session,"id"|"streamerId">`,`Session` 已無 `giftCount`,故殘留會觸發 excess-property error。改後每列形如:

```ts
    { title: "週五深夜雜談・抽獎場", durationSec: 5832, commentCount: 12480, highlightCount: 18 },
```

(其餘 11 列比照,只移除 `giftCount: N,`,其他不動。)

- [ ] **Step 3: 移除 SessionList 卡片的 💎 stat**

`web/src/pages/Browse/SessionList.tsx`,刪除這一行:

```tsx
              <span className={styles.stat}>💎 <span className={styles.num}>{fmtCount(s.giftCount)}</span></span>
```

改後 `.stats` 內只剩 ⏱ 與 💬 兩個 span。

- [ ] **Step 4: 驗證 tsc**

Run: `cd web && npx tsc --noEmit`
Expected: 無輸出(exit 0)。若報 `giftCount` 相關錯誤,表示還有殘留引用,依錯誤位置清掉。

- [ ] **Step 5: 瀏覽器實看**

開 `http://localhost:5173`,登入後選一位主播 →「直播原檔」欄。卡片統計列應只有 ⏱ 時長、💬 留言,**無鑽石**。

- [ ] **Step 6: Commit**

```bash
git add web/src/types/index.ts web/src/mock/sessions.ts web/src/pages/Browse/SessionList.tsx
git commit -m "feat(web): remove dead gift/diamond stat from session card"
```

---

### Task 2: 後台 header 換 PRISM 品牌 (Req2)

**Files:**
- Modify: `web/src/pages/Browse/BrowsePage.tsx`(header 區塊)
- Modify: `web/src/pages/Browse/BrowsePage.module.css`(brand 樣式、移除 subtitle)

**Interfaces:**
- Consumes: 既有 `styles.topbar`、`styles.title`、`styles.logout`。
- Produces: 新增 `styles.brand`、`styles.brandIcon`;移除 `styles.subtitle` 使用。

- [ ] **Step 1: 換掉 header 標題區塊**

`web/src/pages/Browse/BrowsePage.tsx`,把:

```tsx
        <div>
          <div className={styles.title}>後台管理</div>
          <div className={styles.subtitle}>選擇主播 · 直播場次 · 備選影片</div>
        </div>
```

改為(菱鏡 icon 單色線稿 + wordmark,風格對齊同檔登出 icon):

```tsx
        <div className={styles.brand}>
          <span className={styles.brandIcon} aria-hidden>
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 4 4 19h16z" />
              <path d="M3 13h5" />
              <path d="M13.6 13.4l6.8-1.8" />
              <path d="M13.9 14.3h6.6" />
              <path d="M13.6 15.2l6.8 1.8" />
            </svg>
          </span>
          <span className={styles.title}>PRISM・影音管理</span>
        </div>
```

- [ ] **Step 2: 調整 CSS**

`web/src/pages/Browse/BrowsePage.module.css`。新增 brand 樣式,並移除已不用的 `.subtitle` rule。加入:

```css
.brand { display: flex; align-items: center; gap: 9px; }
.brandIcon { display: inline-flex; color: var(--accent); flex: none; }
```

刪除這一行(不再使用):

```css
.subtitle { font-size: 11px; color: var(--text-3); line-height: 1.2; }
```

`.title`(font-size 14 / weight 900)保留當 wordmark。

- [ ] **Step 3: 驗證 tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。

- [ ] **Step 4: 瀏覽器實看**

`http://localhost:5173` 後台頁左上:應為「[菱鏡 icon] PRISM・影音管理」一列、**無副標**。icon 為 accent 色線稿稜鏡 + 分光。若線條比例不佳,可在此步微調 SVG 的 path 座標(僅座標,結構不變);若要品牌感更強,可把 `.brandIcon` 的 `color` 改回 `#fff` 並包進既有 `.logo` gradient 方塊(此為選配,預設維持 accent 線稿)。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Browse/BrowsePage.tsx web/src/pages/Browse/BrowsePage.module.css
git commit -m "feat(web): rebrand backstage header to PRISM with prism mark"
```

---

### Task 3: 拆 API 型別檔 + audit 修正 (Req3)

**Files:**
- Create: `web/src/types/api.ts`
- Modify: `web/src/types/index.ts`
- Modify: `web/src/data/catalogs.tsx`
- Modify: `contracts/openapi/prism-backend-v1.json`

**Interfaces:**
- Consumes: Task 1 後的 `Session`(無 `giftCount`)。
- Produces: `types/api.ts` 匯出所有契約型別 + `Catalogs` + `Job`;`types/index.ts` `export * from "./api"` 並保留 `Selection`。既有 `import ... from "../../types"` 不變。

> **Audit 決策(對 spec 表格的一處修正)**:`imageUrl`/`source`/`needsOverlay` 契約標 required,但前端無任何消費者且 mock 未提供,故在前端設為 **optional**(與 `thumbnailUrl?` 同一原則,#5),**mock/assets.ts 不需改動**。

- [ ] **Step 1: 建立 `web/src/types/api.ts`**

把原 `index.ts` 中所有型別(除 `Selection`)搬到新檔,套用 audit 修正:`Streamer.contract` 改 `string`;`Session` 無 `giftCount`(Task 1 已移);各 Asset 補 optional 契約欄位;新增 `Catalogs`、`Job`。完整內容:

```ts
// Single source of truth for backend API contract types.
// Field names are camelCase to match the backend's to_camel alias output.
// Verified against contracts/openapi/prism-backend-v1.json.

export type Streamer = {
  id: string; // 7-digit numeric, per the 浪 live rule
  name: string;
  contract: string; // e.g. "簽約" / "非簽約"; kept as string to match the contract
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
  highlightCount: number;
};

/** One AI-generated candidate cut. All item times below are seconds on the FINISHED timeline. */
export type Clip = {
  id: string;
  sessionId: string;
  title: string;
  coverAt: number | null; // cover frame, seconds on the finished timeline
  segments: VideoSegment[]; // the video track
  tracks: Track[]; // every other track, top-to-bottom as they stack on screen
  tags?: string[]; // AI-generated tags (contract: optional, backend to populate)
  reason?: string; // AI selection reason (contract: optional, backend to populate)
};

export type VideoSegment = {
  id: string;
  srcStart: number; // in-point in the source stream
  srcEnd: number; // out-point in the source stream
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
  bold: boolean;
  italic: boolean;
  strikethrough: boolean;
  background: string | null; // solid box behind the text; null = none
};

/** A styled character range within one text item. `style` overrides only character-level fields
 * (color / bold / italic / strikethrough / strokeWidth / strokeColor / background); item-level
 * fields (align / scale / templateId / fontFamily / fontSize) in the patch are ignored at render. */
export type TextSpan = { start: number; length: number; style: Partial<TextStyle> };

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

/** Asset catalogs. `thumbnailUrl`/`imageUrl`/`source`/`needsOverlay` are required in the
 * contract but kept optional here: the offline mock omits them and no consumer requires them. */
export type StickerAsset = {
  id: string;
  name: string;
  category: string;
  thumbnailUrl?: string;
  imageUrl?: string;
  source?: string;
};
export type VfxAsset = { id: string; name: string; category: string; thumbnailUrl?: string; needsOverlay?: boolean };
export type FilterAsset = {
  id: string;
  family: string;
  name: string;
  vf: string; // ffmpeg filter string, for the backend
  cssFilter: string; // preview approximation
  tint: string;
  thumbnailUrl?: string;
  needsOverlay?: boolean;
};
export type TextTemplate = {
  id: string;
  name: string;
  family: string;
  colorTag: string;
  thumbnailUrl?: string;
};

/** GET /api/catalogs payload. */
export type Catalogs = {
  textTemplates: TextTemplate[];
  filters: FilterAsset[];
  stickers: StickerAsset[];
  vfx: VfxAsset[];
};

/** GET /api/jobs/{id} — process/render job status. */
export type Job = {
  id: string;
  sessionId: string;
  kind: "process" | "render";
  status: "queued" | "running" | "done" | "error";
  clipId?: string | null;
  progress?: number;
  detail?: string;
  error?: string;
  warnings?: string[];
};
```

- [ ] **Step 2: 改寫 `web/src/types/index.ts`**

整檔換成:

```ts
export * from "./api";

/** Client-only: which timeline item is selected. Not part of any API contract. */
export type Selection = { trackId: string; itemId: string } | { trackId: "video"; itemId: string };
```

- [ ] **Step 3: `catalogs.tsx` 改用共用 `Catalogs` 型別**

`web/src/data/catalogs.tsx`,把 import 補上 `Catalogs`,並刪除檔內本地 `type Catalogs = {...}` 定義(避免與 `api.ts` 重複)。

import 行改為:

```ts
import type { Catalogs, FilterAsset, StickerAsset, TextTemplate, VfxAsset } from "../types";
```

刪除這段本地定義:

```ts
type Catalogs = {
  textTemplates: TextTemplate[];
  filters: FilterAsset[];
  stickers: StickerAsset[];
  vfx: VfxAsset[];
};
```

其餘(`CatalogsValue`、`EMPTY`、`getJSON<Catalogs>`)不動。

- [ ] **Step 4: openapi `Clip` schema 補 `tags`/`reason`**

`contracts/openapi/prism-backend-v1.json`,`components.schemas.Clip.properties` 內新增兩個 key(optional,不加進 `required`)。在 `"tracks": { ... }` 之後插入:

```json
    "tags": {
      "anyOf": [
        { "items": { "type": "string" }, "type": "array" },
        { "type": "null" }
      ],
      "title": "Tags"
    },
    "reason": {
      "anyOf": [
        { "type": "string" },
        { "type": "null" }
      ],
      "title": "Reason"
    },
```

(注意 `Clip` 有 `"additionalProperties": false`,故未列入 properties 的欄位會被拒,必須這樣加。)

- [ ] **Step 5: 驗證 tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。所有 `import ... from "../../types"`(含 editor/mock/pages)應照常解析。

- [ ] **Step 6: 驗證 openapi JSON 合法**

Run: `python3 -c "import json; json.load(open('contracts/openapi/prism-backend-v1.json')); print('ok')"`
Expected: 印出 `ok`。

- [ ] **Step 7: 瀏覽器實看**

`http://localhost:5173`:catalogs 仍正常載入(樣式/貼圖/濾鏡/特效分頁有內容)、選一場直播後「備選影片」的 clip 卡片 `tags`/`reason` 仍正常顯示、主播列表 contract tag(簽約/非簽約)正常。

- [ ] **Step 8: Commit**

```bash
git add web/src/types/api.ts web/src/types/index.ts web/src/data/catalogs.tsx contracts/openapi/prism-backend-v1.json
git commit -m "refactor(web): split API contract types into types/api.ts and align with openapi"
```

---

### Task 4: 後端需求單 (backend requests)

**Files:**
- Modify: `docs/plans/backend-requests.md`(append)

- [ ] **Step 1: append 兩節**

在 `docs/plans/backend-requests.md` 檔尾加入:

```markdown

## 10. 移除 `gift_count`(死欄位)

**前端現況**:前端已移除鑽石 stat 與 `Session.giftCount`(web-redesign-03 Task 1)。
`gift_count` 在 `backend/store/models.py` 已註明「恆 0:無禮物資料」,為永久 0 的死欄位。

**需要後端處理**:移除 `gift_count` —— `backend/store/models.py` 的 `Session`、
`backend/store/db.py` `sessions` 表欄位、`backend/store/repo.py` 讀寫、
`contracts/openapi/prism-backend-v1.json` 的 `Session` schema,並提供對應 DB migration。

## 11. `GET /api/sessions/{id}/clips` 補 `tags`、`reason`

**前端現況**:前端 `Clip` 型別有 `tags?: string[]`、`reason?: string`,ClipList 有顯示。
openapi 的 `Clip` schema 已補上這兩個 optional 欄位(web-redesign-03 Task 3),但後端目前不回傳。

**需要後端處理**:`GET /api/sessions/{id}/clips` 回傳的 clip 物件補上 AI 產生的 `tags`
(字串陣列)與 `reason`(選片理由字串)。

> 附記(既有已知缺口,非本次範圍):前端已呼叫但後端未實作的 endpoint ——
> `/api/ai`、`/api/streamers/{id}/packages`、`/api/sessions/{id}/comments`、
> `/api/sessions/{id}/transcript`。
```

- [ ] **Step 2: Commit**

```bash
git add docs/plans/backend-requests.md
git commit -m "docs: log backend requests for gift_count removal and clip tags/reason"
```

---

## Self-Review

**1. Spec coverage:**
- Req1(移除鑽石)→ Task 1 + Task 4 §10 ✅
- Req2(PRISM header,移 subtitle)→ Task 2 ✅
- Req3(拆 API 型別 + audit)→ Task 3 ✅;audit 各項:contract→string(T3 S1)、StickerAsset imageUrl/source(T3 S1)、Vfx/Filter needsOverlay(T3 S1)、thumbnailUrl 維持 optional(T3 S1 註解)、Clip tags/reason(T3 S4 + T4 §11)、Catalogs/Job 補上(T3 S1)✅

**2. Placeholder scan:** 無 TBD/TODO 佔位;所有 code step 附完整程式碼。✅

**3. Type consistency:** `Session`(去 giftCount)在 T1 定義、T3 搬檔一致;`Catalogs` 型別 T3 S1 定義、S3 消費一致;`types/index.ts` re-export 使既有 import 不變。✅

**一處 spec 偏離已標明**:asset 新欄位採 optional(非 spec 表格的 required),理由見 Task 3 決策註記。
