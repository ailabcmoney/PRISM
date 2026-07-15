# redesign→真 API 整合 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 `feat/web-redesign-01`（新編輯器，純 mock）合併 `main`（真 API 資料層 + durable-storage 後端），並把重寫過的編輯器/瀏覽頁從 mock 改吃真 API，跑通「瀏覽 → 編輯 → 輸出」。

**Architecture:** merge 帶入後端 + 資料層（乾淨新增）；核心工是把 redesign 的 UI 資料來源從 `../../mock` 換成 `data/*` 的真 hook（`useStreamers/useSessions/useClips`、`CatalogsProvider`/`useCatalogs`、`useRenderExport`、`uiConstants`）。只換資料來源，不動 redesign 的 UI/reducer/互動。兩個 AI 面維持 placeholder。

**Tech Stack:** React 18 + TS + Vite；無前端測試框架（不加）。驗證：`cd web && npm run build`（tsc + vite build）+ 起前端打 `:8010` 實跑。

## Global Constraints

- **只換資料來源**：不動 redesign 的 UI / reducer / 互動（track 重排、磁吸拖曳、樣式分頁是 redesign 的價值）。
- **不動後端實作**：durable storage 由 merge 帶入,維持。
- **AI 面 placeholder**：`LeftPanel` 的 AI 範本/generate-more、`ExportPage` 的 AI 文案 → 顯示但不接（SP3/SP4）。
- **不加依賴 / 不加前端測試框架。**
- **每個 Task 結束跑 `cd web && npm run build`,必須綠**（型別會抓出沒接好的 mock 殘留）。
- hook 契約（來自 main `data/*`,merge 後可用）：
  - `useStreamers(): {data: Streamer[]; loading; error}`、`useSessions(id|null)`、`useClips(id|null)`（`data/useBrowse.ts`）
  - `useCatalogs(): {textTemplates,filters,stickers,vfx, findTemplate,findFilter,findSticker,findVfx}`,須在 `<CatalogsProvider>` 內（`data/catalogs.tsx`）
  - `useRenderExport(): {exportClip(clip), status:{phase,message}}`（`data/useRenderExport.ts`）
  - `TEMPLATE_COLOR_TAGS / FILTER_FAMILY_LABEL / TRANSITIONS`（`data/uiConstants.ts`）
  - `getJSON/putJSON/postJSON/videoUrl`（`lib/api.ts`）

---

## File Structure

**merge 帶入(不改)**：`backend/*`、`web/src/lib/api.ts`、`web/src/data/{useBrowse,catalogs,useRenderExport,uiConstants}.*`。

**改(換資料來源)**：`web/src/App.tsx`（掛 Provider）、`Browse/{StreamerList,BrowsePage}.tsx`、`Editor/state/useEditorState.ts`、`Editor/EditorPage.tsx`、`Editor/PreviewStage.tsx`、`Editor/timeline/TrackLane.tsx`、`Editor/inspector/{FilterTab,StickerTab,VfxTab,TemplatePicker}.tsx`、`Export/ExportPage.tsx`。

**placeholder**：`Editor/left/LeftPanel.tsx`、`Export/ExportPage.tsx`（文案區）。

**順序**：Task 1 merge → 2 catalogs → 3 Browse → 4 editor load → 5 export → 6 AI placeholder → 7 驗收。（2–5 彼此獨立,但都靠 1。）

---

### Task 1: Merge main + 以 redesign 為主解衝突 + build 綠

把後端 + 資料層併進來,衝突/可疑檔一律取 redesign UI 版本,先建立「redesign 仍吃 mock、但 main 資料層已在」的可 build 基座。

**Files:** 全 repo（merge）

- [ ] **Step 1: merge**

```bash
cd /Users/a04-0214-0370/dev/cmoney/Hackathon/PRISM-CLAUDE/.claude/worktrees/feat+redesign-integrate-api
git merge origin/main
```
Expected: 停在 conflict（5 檔）。

- [ ] **Step 2: 5 個衝突檔取 redesign（`--ours`,因為在 redesign 分支上 merge main）**

```bash
git checkout --ours web/src/pages/Editor/EditorPage.tsx \
  web/src/pages/Editor/PreviewStage.tsx \
  web/src/pages/Editor/TopBar.tsx \
  web/src/pages/Editor/inspector/StickerTab.tsx \
  web/src/pages/Editor/inspector/VfxTab.tsx
```

- [ ] **Step 3: 兩個「自動合併但混 mock/API」的檔強制取 redesign 版（稍後 Task 3/4 重接）**

```bash
git checkout HEAD -- web/src/pages/Browse/BrowsePage.tsx web/src/pages/Editor/state/useEditorState.ts
```
（`types/index.ts` 的自動合併保留 —— 它把 redesign 的文字樣式擴充與 main 的 thumbnailUrl 分區合併,兩邊都要,Step 5 build 會驗。）

- [ ] **Step 4: 完成 merge commit**

```bash
git add -A
git commit --no-edit
```

- [ ] **Step 5: build 綠（此時 redesign 仍吃 mock,main 資料層存在但未被 import）**

Run: `cd web && npm install && npm run build`
Expected: 成功。若 `types/index.ts` 合併有型別衝突 → 手動修到讓「redesign UI + main 資料層」都過（保留兩邊欄位）。

- [ ] **Step 6: Commit（若 Step 5 有手改 types）**

```bash
git add -A && git commit -m "chore(web): merge main into redesign; resolve editor files to redesign UI" || echo "merge commit 已含"
```

---

### Task 2: 掛 CatalogsProvider + 目錄消費者改 useCatalogs

**Files:** `web/src/App.tsx`、`Editor/PreviewStage.tsx`、`Editor/timeline/TrackLane.tsx`、`Editor/inspector/{StickerTab,VfxTab,FilterTab,TemplatePicker}.tsx`

- [ ] **Step 1: App.tsx 掛 Provider**

`web/src/App.tsx`:加 import 並把 `<Routes>` 包起來:
```tsx
import { CatalogsProvider } from "./data/catalogs";
// ...
export function App() {
  return (
    <BrowserRouter>
      <CatalogsProvider>
        <Routes>
          {/* 原有 3 條 route 不動 */}
        </Routes>
      </CatalogsProvider>
    </BrowserRouter>
  );
}
```

- [ ] **Step 2: StickerTab 換 useCatalogs（此為所有 inspector 分頁的範本）**

`web/src/pages/Editor/inspector/StickerTab.tsx`:
- 移除 `import { STICKER_ASSETS } from "../../../mock";`,改 `import { useCatalogs } from "../../../data/catalogs";`
- 把 module 級 `const CATEGORIES = ["全部", ...unique from STICKER_ASSETS]` **移進 component**,用 hook 資料 + `useMemo`：
```tsx
export function StickerTab({ clip, selection, dispatch }: TabProps) {
  const { stickers } = useCatalogs();
  const [search, setSearch] = useState("");
  const categories = useMemo(
    () => ["全部", ...Array.from(new Set(stickers.map((a) => a.category)))],
    [stickers],
  );
  const [category, setCategory] = useState("全部");
  // ...其餘不動,只把兩處 STICKER_ASSETS → stickers、CATEGORIES → categories
  const assets = stickers.filter(
    (a) => (category === "全部" || a.category === category) && (!search || a.name.includes(search)),
  );
  // grid 的 <AssetThumb label={a.name} .../> 可選加 thumbnailUrl={a.thumbnailUrl}（非必須,本階段可略）
```
（記得 `import { useMemo }`。）

- [ ] **Step 3: 同法套 VfxTab / FilterTab / TemplatePicker**

逐檔比照 Step 2 的 pattern（移除 mock import → `useCatalogs()` → 對應欄位;module 級衍生常數移進 component）:
| 檔 | mock symbol | 換成 | 額外 |
|---|---|---|---|
| `VfxTab.tsx` | `VFX_ASSETS` | `useCatalogs().vfx` | 同 Sticker,CATEGORIES 由 `vfx` 衍生 |
| `FilterTab.tsx` | `FILTER_ASSETS`,`FILTER_FAMILY_LABEL`,`TRANSITIONS` | `useCatalogs().filters` + `import { FILTER_FAMILY_LABEL, TRANSITIONS } from "../../../data/uiConstants"` | family 分組由 `filters` 衍生 |
| `TemplatePicker.tsx` | `TEXT_TEMPLATES`,`TEMPLATE_COLOR_TAGS` | `useCatalogs().textTemplates` + `import { TEMPLATE_COLOR_TAGS } from "../../../data/uiConstants"` | colorTag 分組由 `textTemplates` 衍生 |

- [ ] **Step 4: PreviewStage + TrackLane 換 finder**

- `Editor/PreviewStage.tsx`:移除 `import { findFilter, findSticker, findTemplate, findVfx } from "../../mock";`,在 component 內加 `const { findFilter, findSticker, findTemplate, findVfx } = useCatalogs();`（`import { useCatalogs } from "../../data/catalogs";`）。用法不動。
- `Editor/timeline/TrackLane.tsx`:移除 `import { findFilter, findSticker, findVfx } from "../../../mock";`,在 component 內 `const { findFilter, findSticker, findVfx } = useCatalogs();`（`import from "../../../data/catalogs"`）。

- [ ] **Step 5: build**

Run: `cd web && npm run build`
Expected: 成功。載入中 catalog 為空陣列/`finder` 回 undefined,redesign 既有 `?.` 應容忍;若某處 TS 抱怨 undefined,補 `?.`/預設值（不改 UI）。

- [ ] **Step 6: Commit**

```bash
git add web/src/App.tsx web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/timeline/TrackLane.tsx web/src/pages/Editor/inspector
git commit -m "feat(web): editor catalogs from useCatalogs (real /api/catalogs)"
```

---

### Task 3: Browse 改真 API

**Files:** `Browse/StreamerList.tsx`、`Browse/BrowsePage.tsx`

- [ ] **Step 1: StreamerList 用 useStreamers**

移除 `import { MOCK_STREAMERS } from "../../mock";` → `import { useStreamers } from "../../data/useBrowse";`;component 內 `const { data: streamers } = useStreamers();`,把 `MOCK_STREAMERS.filter(...)` 改成 `streamers.filter(...)`。其餘 UI 不動。

- [ ] **Step 2: BrowsePage 用 useSessions/useClips**

移除 `import { clipsOf, sessionsOf } from "../../mock";` → `import { useSessions, useClips } from "../../data/useBrowse";`;把
```tsx
const sessions = streamer ? sessionsOf(streamer.id) : [];
const clips = session ? clipsOf(session.id) : [];
```
改成
```tsx
const sessions = useSessions(streamer?.id ?? null).data;
const clips = useClips(session?.id ?? null).data;
```
（redesign 版 BrowsePage 若結構不同,只換這兩行資料來源,JSX 不動。）

- [ ] **Step 3: build + Commit**

Run: `cd web && npm run build`（綠）
```bash
git add web/src/pages/Browse
git commit -m "feat(web): Browse reads real streamers/sessions/clips via API"
```

---

### Task 4: 編輯台載入真 clip/session（useEditorState async）

把 `useEditorState` 的 seed 從同步 mock 改成 async fetch;`EditorView` 用 loading 狀態。

**Files:** `Editor/state/useEditorState.ts`、`Editor/EditorPage.tsx`

- [ ] **Step 1: useEditorState 改 async 載入**

`web/src/pages/Editor/state/useEditorState.ts`:
- 移除 `import { clipsOf, findSession } from "../../../mock";` → `import { getJSON } from "../../../lib/api"; import type { Session } from "../../../types";`
- `session` 改 state:`const [session, setSession] = useState<Session | undefined>(undefined);`
- history 初值改空:`const [history, setHistory] = useState<History<EditorData>>(() => createHistory({ clips: [] }));`
- 加 `const [loading, setLoading] = useState(true);`
- 加載入 effect（掛載 / sessionId 變）:
```tsx
useEffect(() => {
  let alive = true;
  setLoading(true);
  Promise.all([
    getJSON<Clip[]>(`/api/sessions/${sessionId}/clips`),
    getJSON<Session>(`/api/sessions/${sessionId}`),
  ])
    .then(([clips, ses]) => {
      if (!alive) return;
      setHistory(createHistory({ clips: clips.map((c) => structuredClone(c)) }));
      setSession(ses);
      setLoading(false);
    })
    .catch(() => alive && setLoading(false));
  return () => {
    alive = false;
  };
}, [sessionId]);
```
- 在回傳物件加 `loading`。其餘（reducer/history/playback/select/addAssetItem…）**完全不動**。

- [ ] **Step 2: EditorView 顯示 loading**

`web/src/pages/Editor/EditorPage.tsx`,把
```tsx
if (!e.session || !e.clip) {
  return (<div className={styles.missing}>找不到這支備選影片。<Link to="/">回入口頁</Link></div>);
}
```
改成
```tsx
if (e.loading) {
  return <div className={styles.missing}>載入中…</div>;
}
if (!e.session || !e.clip) {
  return (<div className={styles.missing}>找不到這支備選影片。<Link to="/">回入口頁</Link></div>);
}
```

- [ ] **Step 3: build + Commit**

Run: `cd web && npm run build`（綠）
```bash
git add web/src/pages/Editor/state/useEditorState.ts web/src/pages/Editor/EditorPage.tsx
git commit -m "feat(web): editor loads real clips + session via API"
```

---

### Task 5: ExportPage 接真 clip/session + 真輸出

**Files:** `Export/ExportPage.tsx`

- [ ] **Step 1: 讀真 clip/session + 接 exportClip**

`web/src/pages/Export/ExportPage.tsx`:
- 移除 `import { findClip, findSession } from "../../mock";`
- 改用路由參數 `useParams()` 拿 sessionId/clipId,`getJSON` 載入該 session 的 clips 找出這支 clip（比照 useEditorState 的載入,或用一個小 `getJSON<Clip[]>('/api/sessions/{id}/clips')` 找 `clipId`);session 用 `getJSON<Session>('/api/sessions/{id}')`。載入中顯示既有空狀態。
- 匯出按鈕接 `const { exportClip, status } = useRenderExport();`（`import from "../../data/useRenderExport"`）,點擊 `exportClip(clip)`,按鈕文字/disabled 依 `status.phase`/`status.message`（沿用 redesign 既有按鈕樣式）。
- `MOCK_COPY` 文案區**先不動**（Task 6 標記為 placeholder）。

- [ ] **Step 2: build + Commit**

Run: `cd web && npm run build`（綠）
```bash
git add web/src/pages/Export/ExportPage.tsx
git commit -m "feat(web): export page loads real clip + runs real render/download"
```

---

### Task 6: 兩個 AI 面標為 placeholder

**Files:** `Editor/left/LeftPanel.tsx`、`Export/ExportPage.tsx`

- [ ] **Step 1: LeftPanel AI 範本 / generate-more → placeholder**

`LeftPanel.tsx`:保留 `AI_TEMPLATES`（來自 mock,當靜態選項清單顯示 OK）與 generate-more 按鈕;按下去顯示「後端尚未提供（AI 範本 / 重新生成）」的 inert 狀態（比照現有 recut placeholder 模式,等 3 秒或直接 disabled + hint）。不呼叫任何 API。加註解 `// TODO(SP3): POST 生成候選剪輯`。

- [ ] **Step 2: ExportPage AI 文案 → placeholder**

`ExportPage.tsx`:`MOCK_COPY` 區塊維持顯示假文案,但加明確標示「AI 文案（示意,後端未接）」,加註解 `// TODO(SP4): AI 平台文案生成`。

- [ ] **Step 3: build + Commit**

Run: `cd web && npm run build`（綠）
```bash
git add web/src/pages/Editor/left/LeftPanel.tsx web/src/pages/Export/ExportPage.tsx
git commit -m "chore(web): mark AI templates + export copy as placeholders (SP3/SP4)"
```

---

### Task 7: build 綠 + 實跑驗收

**Files:** 無

- [ ] **Step 1: 全前端 build**

Run: `cd web && npm run build`
Expected: 成功、無殘留 mock 型別錯誤。

- [ ] **Step 2: 起前端指向跑中的後端 `:8010`**

```bash
cd web && PRISM_API_TARGET=http://localhost:8010 npm run dev -- --port 5184 --strictPort --host 0.0.0.0
```
（用 5184 避開影片預覽 worktree 佔用的 5183;`PRISM_API_TARGET` 由 main 帶入的 env-overridable proxy 支援。若 vite.config 尚無此支援,臨時把 proxy target 改 `:8010`,驗收後還原。）

- [ ] **Step 3: 驅動並肉眼確認**

`http://localhost:5184` →
1. Browse 顯示**真**主播(村莊妮)→ 直播 → 真 clip(不再 mock)。
2. 進編輯台:clip/session/目錄都來自 API;四個 inspector 分頁顯示真素材。
3. redesign 的拖曳/樣式分頁/軌道重排/磁吸等互動正常。
4. Export 頁:按輸出 → 真 render → 下載反映編輯的 mp4。
5. AI 範本 / export 文案:顯示為 placeholder,不誤導、不壞頁。

- [ ] **Step 4: 還原臨時改動（如有）**

```bash
git checkout -- web/vite.config.ts 2>/dev/null || true
git status --short
```

---

## Self-Review

**Spec coverage：**
- Merge + 以 redesign 解衝突（spec §2）→ Task 1 ✓
- 重接 11 個 mock 點（§3）→ Task 2（catalogs×6）+ Task 3（Browse×2）+ Task 4（editor load）+ Task 5（export）✓
- 兩個 AI placeholder（§4）→ Task 6 ✓
- build 綠 + 實跑驗收（§6）→ 每 Task + Task 7 ✓

**Placeholder scan：** 無 TBD;mechanical 檔給精確 swap-map + 範本(StickerTab)全碼;tricky 檔(merge/useEditorState/App/ExportPage)給完整程式碼。

**Type consistency：**
- hook 契約(useCatalogs/useBrowse/useRenderExport/uiConstants)在 Global Constraints 列明,各 Task 依此呼叫一致。
- `useEditorState` 新增 `loading`（Task 4 定義 + EditorView 消費一致）。
- catalog `finder` 回 undefined、`data` 空陣列的載入中狀態,各消費者用 `?.` 容忍(Task 2 Step 5 補齊)。

**已知風險（同 spec §8）：** 自動合併的 types 要 build 驗;async 載入嵌進 redesign 版 useEditorState(只改 seed,不動 reducer);ExportPage 載入 clip 的細節依 redesign 版結構,實作時讀檔確認。
