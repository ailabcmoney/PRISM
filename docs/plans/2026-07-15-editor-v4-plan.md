# 剪輯台 v4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 依 `docs/plans/2026-07-15-editor-v4-design.md` 實作 12 項回饋：磁性時間軸（同軌不重疊、跨軌拖、軌道排序）、播放頭跟隨、左欄分頁、字幕預設與底色框修正、放大鈕移位、樣式子分頁一致化、預覽等比縮放、輸出頁置中、新增文字入口。

**Architecture:** 時間軸互動（防重疊/跨軌/軌道排序）集中在 `useDragEdit` 與 `Timeline`；播放頭跟隨由 `useEditorState` 的 select 與各呼叫端統一。預覽改成固定設計尺寸畫布＋整體 scale，達成等比。reducer 新增 `reorderTrack` 並在 move/resize 做防重疊夾取。

**Tech Stack:** 既有 Vite + React 18 + TypeScript + react-router-dom + CSS Modules。不新增套件。

## Global Constraints

- 依 `docs/plans/2026-07-15-editor-v4-design.md`；衝突時以 spec 為準。
- 程式碼註解英文；commit message 英文、Conventional Commits。
- 不改 `backend/`、不接 API、不新增第三方套件、不寫自動化測試。
- 色值只用 `web/src/styles/tokens.css` 的 CSS variables（假資料與預設樣式裡的色碼是資料，可用字面值）。
- 影像用灰階佔位，不得用 emoji 當 icon／素材縮圖、不得用 `<video>` 或外部圖檔。
- 每個 task 以 `cd web && npx tsc --noEmit && npm run build` 收尾，必須 0 error。
- 分支 `feat/web-redesign-01`。
- 最短塊長 `MIN_DUR = 0.2`；預覽設計尺寸 9:16 用 `DESIGN_W = 405` / `DESIGN_H = 720`。

---

### Task 1: reducer — reorderTrack、字幕預設 render 修正、move/resize 防重疊

**Files:**
- Modify: `web/src/pages/Editor/state/editorReducer.ts`
- Modify: `web/src/pages/Editor/state/derive.ts`（新增防重疊 helper）

**Interfaces:**
- Produces：`reorderTrack` action；`derive.ts` 匯出 `neighborBounds(track, itemId): { lo: number; hi: number }`（同軌相鄰塊夾住的可用時間範圍，`lo`=左鄰塊 end 或 0，`hi`=右鄰塊 start 或 Infinity）
- Consumes：`Track` / `TrackItem` / `Selection`

- [ ] **Step 1: `derive.ts` 加 `neighborBounds`**

```ts
/** The gap a given item may occupy on its track without overlapping neighbours.
 * lo = end of the nearest earlier block (or 0); hi = start of the nearest later block (or Infinity). */
export function neighborBounds(track: Track, itemId: string): { lo: number; hi: number } {
  const others = track.items.filter((i) => i.id !== itemId).sort((a, b) => a.start - b.start);
  const self = track.items.find((i) => i.id === itemId);
  if (!self) return { lo: 0, hi: Infinity };
  let lo = 0;
  let hi = Infinity;
  for (const o of others) {
    if (o.end <= self.start) lo = Math.max(lo, o.end);
    if (o.start >= self.end) { hi = o.start; break; }
  }
  return { lo, hi };
}
```

（`Track` 需 import。）

- [ ] **Step 2: `editorReducer.ts` — `moveItems` 防重疊**

`moveItems` 目前把選取的塊平移 `deltaSec`。改成：對每個被移動的塊，用 `neighborBounds`（其所屬軌）
夾住新的 `start`（`start` 不得小於 `lo`、`start + len` 不得大於 `hi`）。找出塊所屬 track 的 helper：
在 reducer 內用 `clip.tracks.find(t => t.items.some(i => i.id === id))`。

在 `moveItems` 的 shift 邏輯裡，把每個 item 的位移改成：

```ts
const shiftItem = <T extends { id: string; start: number; end: number }>(track: Track, i: T): T => {
  const len = i.end - i.start;
  const { lo, hi } = neighborBounds(track, i.id);
  const start = Math.min(Math.max(i.start + action.deltaSec, lo), Math.max(lo, hi - len));
  return { ...i, start, end: start + len };
};
```

並在 map 各軌時，對選取到的 item 套 `shiftItem(track, i)`。（保留原本 total 夾取。）

- [ ] **Step 3: `editorReducer.ts` — `resizeItem` 防重疊**

`resizeItem` 目前把 `start` 或 `end` 夾在 `[0, total]` 與 `MIN_DUR`。加上：`start` 不得小於
`neighborBounds(track, id).lo`；`end` 不得大於 `neighborBounds(track, id).hi`。在 `fit` 函式內
先取得該 item 所屬 track 的 `neighborBounds`，再夾。

- [ ] **Step 4: `editorReducer.ts` — 新增 `reorderTrack`**

action union 加：

```ts
  | { type: "reorderTrack"; trackId: string; toIndex: number }
```

body（放在 `addTrack` 附近）：

```ts
    case "reorderTrack": {
      const from = clip.tracks.findIndex((t) => t.id === action.trackId);
      if (from < 0) return clip;
      const to = Math.min(Math.max(action.toIndex, 0), clip.tracks.length - 1);
      if (to === from) return clip;
      const tracks = [...clip.tracks];
      const [moved] = tracks.splice(from, 1);
      tracks.splice(to, 0, moved);
      return { ...clip, tracks };
    }
```

- [ ] **Step 5: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 6: Commit**

```bash
git add web/src/pages/Editor/state/editorReducer.ts web/src/pages/Editor/state/derive.ts
git commit -m "feat(web): add track reorder and no-overlap clamping to the reducer"
```

---

### Task 2: 預覽 — 底色框整塊、paint-order、等比縮放畫布

**Files:**
- Modify: `web/src/pages/Editor/PreviewStage.tsx`, `web/src/pages/Editor/PreviewStage.module.css`

**Interfaces:**
- Consumes：`TextItem` / `TextStyle` / `TextSpan`
- Produces：`PreviewStage` 內容以固定設計尺寸渲染並整體 scale；文字底色為整塊連續框

- [ ] **Step 1: 底色框改整塊 ＋ paint-order（item 2/3）**

`runCss`（per-run）移除 `background` / `padding` / `borderRadius`，改加 `paintOrder: "stroke"`：

```ts
function runCss(base: TextStyle, patch?: Partial<TextStyle>): CSSProperties {
  const s = { ...base, ...(patch ?? {}) };
  const deco = s.strikethrough ? "line-through" : undefined;
  return {
    color: s.color,
    fontWeight: s.bold ? 700 : 400,
    fontStyle: s.italic ? "italic" : "normal",
    textDecoration: deco,
    WebkitTextStroke: s.strokeWidth > 0 ? `${s.strokeWidth}px ${s.strokeColor}` : undefined,
    paintOrder: "stroke", // draw stroke behind the fill so CJK glyphs aren't eaten by the outline
  };
}
```

文字塊本體 `style` 加整塊底色框（當 item 級 `background` 有值時）：

```ts
                background: item.style.background ?? undefined,
                padding: item.style.background ? "2px 8px" : undefined,
                borderRadius: item.style.background ? "6px" : undefined,
```

（span 的 background 不再處理 —— `renderSpans` 的 run 不套 background。）

- [ ] **Step 2: 等比縮放畫布（item 8）**

`PreviewStage` 目前 overlay 與底圖都用實際容器尺寸、內部 px（fontSize、sticker px）不隨容器縮放。
改成「固定設計畫布 ＋ scale」：

- 外層容器（`.frame` 或新 `.fit`）用 `ResizeObserver` 量實際寬 `w`。
- 內層 `.canvas` 固定 `width: DESIGN_W; height: DESIGN_H`（`405 × 720`），
  套 `transform: scale(w / DESIGN_W); transform-origin: top left`。
- 濾鏡底圖、overlay（文字/貼圖/特效）全部放進 `.canvas`，用設計尺寸座標（px 與 % 都以 DESIGN 尺寸為準）。
- `DESIGN_W = 405; DESIGN_H = 720`（9:16）。fontSize/scale 的 px 值就是「在 405 寬畫布上的 px」，
  scale 後對任何實際寬度都等比。

CSS：

```css
.fit { position: relative; width: 100%; height: 100%; overflow: hidden; }
.canvas { position: absolute; top: 0; left: 0; transform-origin: top left; }
```

TSX 骨架（保留既有的濾鏡/overlay 結構，只是移進 `.canvas` 並包一層 `.fit`）：

```tsx
const DESIGN_W = 405;
const DESIGN_H = 720;
// ...量到 w 後：
<div className={styles.fit} ref={fitRef}>
  <div className={styles.canvas} style={{ width: DESIGN_W, height: DESIGN_H, transform: `scale(${w / DESIGN_W})` }}>
    {/* VideoPlaceholder(濾鏡) + overlays，全部以 DESIGN 尺寸為座標系 */}
  </div>
</div>
```

拖曳文字/貼圖定位的百分比換算仍用 `.canvas` 的 `getBoundingClientRect()`（scale 後的實際框），
百分比不受 scale 影響（%相對自身），維持既有 `x`/`y` 語意。

- [ ] **Step 3: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 4: Commit**

```bash
git add web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/PreviewStage.module.css
git commit -m "feat(web): continuous text background, stroke paint-order, uniform preview scaling"
```

---

### Task 3: 放大鈕移到播放列（item 4）

**Files:**
- Modify: `web/src/pages/Editor/PreviewStage.tsx`（移除角落放大鈕）、`web/src/pages/Editor/Preview.tsx`, `Preview.module.css`（transport 加放大鈕）

**Interfaces:**
- Consumes：`PreviewStage` 的 `onExpand` prop（移除角落鈕，改由 Preview 的 transport 觸發）

- [ ] **Step 1: `PreviewStage.tsx` 移除角落放大鈕**

`PreviewStage` 目前有一個右上角展開鈕（由 `onExpand` prop 觸發）。移除該鈕與其容器；
`onExpand` prop 一併移除（Preview 不再傳）。

- [ ] **Step 2: `Preview.tsx` transport 右側加放大鈕**

`Preview` 的 transport 列（播放鈕、時間碼、scrub）最右側加一個放大鈕：

```tsx
<button type="button" className={styles.expandBtn} title="放大預覽" onClick={() => setExpanded(true)}>
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M8 3H3v5M16 3h5v5M21 16v5h-5M3 16v5h5" />
  </svg>
</button>
```

`Preview.module.css`：

```css
.expandBtn {
  width: 36px; height: 36px; flex: none; display: grid; place-items: center;
  border-radius: 9px; background: var(--card); color: var(--text-2);
  border: 1px solid var(--border-control); cursor: pointer;
}
.expandBtn:hover { border-color: var(--accent-45); color: var(--text); }
```

（`expanded` state 與 `PreviewModal` 沿用既有；scrub 列用 flex，放大鈕放最右。）

- [ ] **Step 3: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 4: Commit**

```bash
git add web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/Preview.tsx web/src/pages/Editor/Preview.module.css
git commit -m "feat(web): move the fullscreen button into the transport bar"
```

---

### Task 4: 播放頭跟隨選取/新增/修改（items 10/12）

**Files:**
- Modify: `web/src/pages/Editor/state/useEditorState.ts`
- Modify: `web/src/pages/Editor/inspector/TextTab.tsx`, `web/src/pages/Editor/inspector/InspectorPanel.tsx`
- Modify: `web/src/pages/Editor/timeline/Timeline.tsx`（播放頭超出視窗自動捲入）

**Interfaces:**
- Produces：`useEditorState` 的 `select` 接受可選 `jumpTo?: number`（跳播放頭）；`addTextItem` / `addAssetItem`（若有）新增後把播放頭設到新塊 start；時間軸偵測播放頭出界自動捲入

- [ ] **Step 1: `useEditorState` — select 可帶跳播放頭；找 item start 的 helper**

`select` 增加第三參數或改成物件；最簡單做法：新增一個 `selectAndSeek(sel: Selection[], jumpToSec?: number)`
包裝 `setSelection` ＋（若給 `jumpToSec`）`setPlayhead(jumpToSec)`。或直接讓現有 `select` 多收
`jumpTo?: number`。實作後，各呼叫端在選取時傳入該塊的 `start`。

`addTextItem` 內在算出新塊後，`setPlayhead(start)`。若有 `addAssetItem`（Task 來自 v2 拖素材），
同樣新增後 `setPlayhead(start)`。

修改（move/resize）時：這些走 `dispatch`。在 `dispatch` 的呼叫端（拖曳）已知道被改塊的新 start，
於拖曳結束時 `setPlayhead(newStart)`。最小實作：在 `useDragEdit` 的 move/resize 結束（pointerup）
時，把主要塊的 `start` 傳出讓 Timeline `setPlayhead`。

- [ ] **Step 2: 選取時跳播放頭 —— 時間軸塊與逐字稿列**

- `Timeline`/`TrackLane`/`VideoTrack` 點塊選取時，除了 `onSelect`，一併把該塊 `start` 設為播放頭。
  作法：`Timeline` 收到選取事件時 `onSetPlayhead(item.start)`（需要能查到 start —— 從 `clip` 找）。
- `TextTab` 點列時：`onSelect(...)` 後 `onSetPlayhead(item.start)`。`TextTab` 需要 `onSetPlayhead` prop
  （由 `InspectorPanel` → `EditorPage` 傳入 `e.setPlayhead`）。

- [ ] **Step 3: 播放頭出界自動捲入（`Timeline.tsx`）**

`Timeline` 內用 `useEffect([playhead])`：若 `playhead < view.start || playhead > view.end`，
`scrollBy` 或 `setView` 使 `playhead` 落在視窗內（置中或貼邊即可）。

- [ ] **Step 4: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor
git commit -m "feat(web): make the playhead follow selection, add and edit"
```

---

### Task 5: 時間軸 — 同軌防重疊拖曳、跨軌、軌道排序、垂直捲動（items 6/7）

**Files:**
- Modify: `web/src/pages/Editor/timeline/useDragEdit.ts`
- Modify: `web/src/pages/Editor/timeline/TrackHead.tsx`（軌道排序拖曳）
- Modify: `web/src/pages/Editor/timeline/Timeline.tsx`, `Timeline.module.css`（垂直捲動、接 reorderTrack）

**Interfaces:**
- Consumes：`reorderTrack` / `moveItems`（已防重疊）/ `moveItemToTrack` / `resizeItem`
- Produces：塊拖曳同軌不重疊、可跨同類軌；軌道名欄可上下拖排序；時間軸垂直可捲

- [ ] **Step 1: 同軌不重疊 ＋ 跨軌落點（`useDragEdit.ts`）**

拖曳（move）時：
- 水平位移仍 dispatch `moveItems`（reducer 已在 Task 1 做同軌防重疊夾取）。
- 放開（pointerup）時，用 `document.elementFromPoint(x, y)` 找落點所在的軌（lane 容器帶 `data-track-id`
  與 `data-track-kind`）。若落點軌與被拖塊**同類但不同軌** → `moveItemToTrack`；同軌或非同類軌 → 不換軌。
- 這沿用 v2 已修過的「跨軌落點用 elementFromPoint 而非事件冒泡」的做法。

拉伸（resize）：reducer 已在 Task 1 夾住相鄰塊邊緣，UI 不需額外處理。

- [ ] **Step 2: 軌道名欄上下拖排序（`TrackHead.tsx` + `Timeline.tsx`）**

- `TrackHead` 的列（非 `video`）加一個拖曳把手（或整列 `onPointerDown` 啟動排序，但要避開控制鈕
  👁🔒＋✕ 的點擊 —— 把手用一個小 `⠿` icon 區域，或列左側留一塊 draggable 區）。
- 拖曳時計算指標落在第幾列 → `dispatch({ type: "reorderTrack", trackId, toIndex })`。
  `video` 軌固定第 0 列不參與（`toIndex` 至少為 1）。
- 提供拖曳中的視覺（該列半透明 ＋ 插入位置指示線）。

`video` 軌永遠在 `clip.tracks` 之外（它是 `clip.segments`），所以 `reorderTrack` 的 index 就是
`clip.tracks` 內的 index，名欄渲染時 video 列固定在最上。

- [ ] **Step 3: 時間軸垂直捲動不爆版（`Timeline.module.css`，item 6）**

- `.body`（含 `.names` 與 `.lanes`）在軌道總高超過時間軸高度時 `overflow-y: auto`，
  名欄與 lanes 一起捲（兩者在同一個捲動容器內，或用同一個 scrollTop 同步）。
- 確認 `.names` 每列固定高 `trackH`、控制鈕不換行（`.nameCell` `white-space: nowrap`、
  必要時縮小間距），新增空軌後不擠爆。
- 播放頭（`.playhead` / `.hitArea`）已用 `.lanes` 內容高度（v3 修過），垂直捲動時跟著捲。

- [ ] **Step 4: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor/timeline
git commit -m "feat(web): magnetic no-overlap drag, cross-track moves and track reordering"
```

---

### Task 6: 左欄分頁（item 1）

**Files:**
- Modify: `web/src/pages/Editor/left/LeftPanel.tsx`, `web/src/pages/Editor/left/LeftPanel.module.css`

**Interfaces:**
- Consumes：`AI_TEMPLATES`、`AssetThumb`、`totalDur`、`fmtClock`
- Produces：`LeftPanel` 頂部兩分頁 `[備選片段] [AI 模版]`

- [ ] **Step 1: `LeftPanel.tsx` 加分頁**

頂部加分頁 nav（樣式比照右欄 `InspectorPanel` 的 `nav`/`navTab`）：
`const [tab, setTab] = useState<"clips" | "ai">("clips")`。
- `clips` 分頁：現有備選片清單。
- `ai` 分頁：現有「生成更多片段」＋模版縮圖庫＋「AI 重新編輯」（把 v3 的 `actions` 區塊移到這裡）。

- [ ] **Step 2: `LeftPanel.module.css` 加分頁樣式**

```css
.tabs { display: flex; gap: 4px; padding: 10px 12px 0; }
.tab { flex: 1; padding: 8px 0; border: none; border-radius: 9px 9px 0 0; background: transparent; color: var(--text-3); font-size: 12.5px; font-weight: 700; cursor: pointer; }
.tab.on { background: var(--card); color: var(--accent); }
.tabBody { flex: 1; min-height: 0; overflow-y: auto; }
```

- [ ] **Step 3: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 4: Commit**

```bash
git add web/src/pages/Editor/left
git commit -m "feat(web): tab the left panel into candidate clips and ai templates"
```

---

### Task 7: 樣式子分頁一致化 ＋ 新增文字入口（items 5/11）

**Files:**
- Create: `web/src/pages/Editor/inspector/style/StyleHeader.tsx`（樣式預覽框 ＋ 文字框，共用）
- Modify: `web/src/pages/Editor/inspector/style/QuickStyle.tsx`、`web/src/pages/Editor/inspector/StyleTab.tsx`
- Modify: `web/src/pages/Editor/inspector/InspectorPanel.module.css`（若需）

**Interfaces:**
- Produces：`<StyleHeader item dispatch onCaptureRange />`（預覽 ＋ 可編輯文字框）；三個樣式子分頁共用

- [ ] **Step 1: 抽出 `StyleHeader.tsx`**

把 `QuickStyle` 頂端的「樣式預覽框 ＋ 文字框」抽成 `StyleHeader`：
- props：`{ item: TextItem; dispatch; onRangeChange: (range: {start:number;end:number} | null) => void }`。
- 內含樣式預覽框（顯示 item 套樣式的示範）＋ 可編輯文字框（`onChange`→`setTextContent`；
  `onSelect`/`onKeyUp`/`onMouseUp`→回報選取範圍給 `onRangeChange`）。
- **移除**「已選取第 X 字／未選取」提示文字（item 5）。

- [ ] **Step 2: `QuickStyle` 用 `StyleHeader`；`StyleTab` 的 自訂/花字 也加 `StyleHeader`**

- `QuickStyle` 頂端改用 `<StyleHeader>`，選取範圍存進 local state（供快速格式/顏色套 span 或整句）。
- `StyleTab` 的「自訂」子分頁：在 `TextStyleFields` 上方加 `<StyleHeader>`。
- 「花字」子分頁：在 `TemplatePicker` 上方加 `<StyleHeader>`。
- （選取範圍在自訂/花字子分頁不需要驅動 span，可傳一個 no-op `onRangeChange`。）

- [ ] **Step 3: 新增文字入口改 placeholder ＋ 即時插入（`StyleTab.tsx`，item 11）**

未選取文字時的「新增文字」區改成：
- input：`value` 預設 `""`、`placeholder="新文字"`。
- input **正下方**放「新增到目前播放頭」按鈕（不必先挑樣式）。
- 花字模板與 `TextStyleFields` 仍在按鈕下方（可選）。
- 按鈕 onClick：`addTextItem(newText.trim() || "新文字", playhead, newStyle)`，然後清空 input。
  （`addTextItem` 已在 Task 4 讓播放頭跟過去並選中新塊。）

- [ ] **Step 4: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor/inspector
git commit -m "feat(web): shared style header across sub-tabs and placeholder add-text entry"
```

---

### Task 8: 輸出頁置中（item 9）

**Files:**
- Modify: `web/src/pages/Export/ExportPage.module.css`

- [ ] **Step 1: `.body` 置中**

`.body`（含 `.previewCol` 與 `.publishCol`）改成水平＋垂直置中，內容過高可捲：

```css
.body {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 40px;
  min-height: 0;
  overflow: auto;
  padding: 32px;
}
```

（`.publishCol` 維持 `max-width`，`.previewCol` 不變。）

- [ ] **Step 2: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 3: Commit**

```bash
git add web/src/pages/Export/ExportPage.module.css
git commit -m "fix(web): center the export page content"
```

---

### Task 9: 收尾與全流程驗證

**Files:**
- Modify: `docs/plans/backend-requests.md`（若有新契約需求；本輪多為前端行為，通常不需）

- [ ] **Step 1: 全面型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 2: Commit（如有 doc 變更）**

```bash
git add docs/plans/backend-requests.md
git commit -m "docs: note v4 editor behavior changes"
```

（本輪若無新後端契約，可略過此 commit。）

---

## 完成條件（使用者在瀏覽器手動驗證）

1. 左欄頂部兩分頁 `[備選片段] [AI 模版]` 可切換。
2. 字幕預設「黑邊白字/白邊黑字」描邊正確、中文字不被描邊吃掉（paint-order）。
3. 黑底白字/白底黑字是**一條連續底色框**，不是每個字一個小方塊。
4. 放大鈕在播放列右側，點了開全螢幕預覽。
5. 樣式的「自訂」「花字」子分頁上方也有樣式預覽框＋文字框；沒有「已選取第 X 字」提示。
6. 預覽放大/縮小時文字與貼圖**等比縮放、位置不跑掉**（inline 與 fullscreen 一致）。
7. 輸出頁整塊水平＋垂直置中。
8. 新增文字：input 是 placeholder（不預填），按鈕就在下方，不必先挑樣式即可插入。
9. 點時間軸塊、點逐字稿列、新增、修改 → 播放頭都跳到該物件、時間軸捲到可見、預覽顯示那一幀。
10. 同軌兩塊不重疊：拖成重疊會吸附到相鄰邊緣；往上/下拖到另一條同類軌會換軌。
11. 拖軌道名欄上下 → 軌道重新排序；新增軌道後不爆版、超出可垂直捲動。
12. 1280/1440/1680 三寬度不爆版、無水平捲軸；Console 無 error。
