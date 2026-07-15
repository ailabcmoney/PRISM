# Web Redesign 02b：簡易編輯 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 依 `docs/plans/2026-07-15-web-redesign-02-design.md` 實作簡易編輯 `/simple-editor/:sessionId/:clipId`：左預覽｜右上「調整」（逐字稿常駐＋選塊出現的精簡控制）｜右下時間軸（左右拖／拉伸／刪塊），與專業編輯共用同一份 Clip 與 `editorReducer`。

**Architecture:** 複用 `useEditorState`、`Preview`、`QuickStyle`、時間軸 `geometry`、`editorReducer`。新增瘦身版三個元件：`SimpleEditorPage`（版面）、`SimpleInspector`（右半精簡控制，依選中塊 kind 切換）、`SimpleTimeline`（互動限縮的時間軸）。

**Tech Stack:** 既有 Vite + React 18 + TypeScript + react-router-dom + CSS Modules。不新增套件。

## Global Constraints

- 依 `docs/plans/2026-07-15-web-redesign-02-design.md`；衝突時以 spec 為準。分支 `feat/web-redesign-02`。
- 程式碼註解英文；commit message 英文、Conventional Commits。
- 不改 `backend/`、不新增第三方套件、不寫自動化測試。
- 色值只用 `web/src/styles/tokens.css` 的 CSS variables。
- 每個 task 以 `cd web && npx tsc --noEmit && npm run build` 收尾，必須 0 error。
- 簡易編輯與專業編輯改**同一份 Clip、同一個 `editorReducer`**（`useEditorState(sessionId, clipId)`）。
- 簡易時間軸互動限縮：塊可左右拖、拉伸、刪除；**不做**加素材／換軌／軌道排序／縮放／多選／框選。
- 前置：`web/src/App.tsx` 已在 plan 02a 用 `RequireAuth` 包受保護路由；本 plan 的 `/simple-editor` route 也要包。

## 複用介面（來自現有編輯器，供各 task 參照）

- `useEditorState(sessionId, clipId)` 回傳含：`session` / `loading` / `clip` / `total` / `playing` / `playhead` / `selection` / `setPlayhead` / `togglePlay` / `select(sel, additive, jumpToSec?)` / `dispatch(action)` / `addAssetItem` 等。
- `Preview` props：`{ clip, total?, playhead, playing, onTogglePlay, selection, dispatch, addAssetItem }`（沿用專業編輯的傳法）。
- `QuickStyle` props：`{ trackId: string; item: TextItem; dispatch: (a: EditorAction) => void }`。
- `geometry`：`View`、`t2x(t, view, width)`、`x2t(x, view, width)`、`pxPerSec(view, width)`、`TRACK_PAD`。
- `derive`：`segLayout(clip)`、`totalDur(clip)`、`findItem(clip, sel)`、`neighborBounds(track, itemId)`。
- `editorReducer` actions：`moveItems` / `resizeItem` / `deleteSelection` / `setTextPosition` / `setStickerPosition` / `setStickerScale` / `setVfxIntensity` / `setFilterAsset`。
- `useCatalogs()`（`data/catalogs`）：貼圖／特效／濾鏡目錄（沿用專業 StickerTab/VfxTab/FilterTab 的取法）。
- `Selection = { trackId: string; itemId: string }`；`TrackItem` 依 `kind` 為 text/sticker/vfx/filter。

---

### Task 1: SimpleEditorPage 骨架、route、左預覽

**Files:**
- Create: `web/src/pages/SimpleEditor/SimpleEditorPage.tsx`, `web/src/pages/SimpleEditor/SimpleEditorPage.module.css`
- Modify: `web/src/App.tsx`

**Interfaces:**
- Consumes：`useEditorState`、`Preview`、`RequireAuth`
- Produces：`<SimpleEditorPage />`；`/simple-editor/:sessionId/:clipId` route

- [ ] **Step 1: `SimpleEditorPage.tsx`（骨架：頂欄＋左預覽＋右上調整佔位＋右下時間軸佔位）**

```tsx
import { useParams, useNavigate, Link } from "react-router-dom";
import { useEditorState } from "../Editor/state/useEditorState";
import { Preview } from "../Editor/Preview";
import styles from "./SimpleEditorPage.module.css";

export function SimpleEditorPage() {
  const { sessionId, clipId } = useParams();
  return <SimpleEditorView sessionId={sessionId!} clipId={clipId!} />;
}

function SimpleEditorView({ sessionId, clipId }: { sessionId: string; clipId: string }) {
  const e = useEditorState(sessionId, clipId);
  const navigate = useNavigate();

  if (e.loading) return <div className={styles.missing}>載入中…</div>;
  if (!e.session || !e.clip) {
    return <div className={styles.missing}>找不到這支備選影片。<Link to="/">回入口頁</Link></div>;
  }

  return (
    <div className={styles.page}>
      <header className={styles.bar}>
        <button type="button" className={styles.back} title="返回" onClick={() => navigate(-1)}>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M15 18l-6-6 6-6" /></svg>
          返回
        </button>
        <div className={styles.title}>簡易編輯 · {e.clip.title}</div>
        <button type="button" className={styles.export} onClick={() => navigate(`/export/${sessionId}/${clipId}`)}>完成 · 輸出 9:16 ›</button>
      </header>

      <div className={styles.body}>
        <section className={styles.previewCol}>
          <Preview
            clip={e.clip}
            playhead={e.playhead}
            playing={e.playing}
            onTogglePlay={e.togglePlay}
            selection={e.selection}
            dispatch={e.dispatch}
            addAssetItem={e.addAssetItem}
          />
        </section>

        <section className={styles.editCol}>
          <div className={styles.adjust}>
            <div className={styles.transcript}>逐字稿（Task 2）</div>
            <div className={styles.inspector}>點下方軌道的塊來調整（Task 2）</div>
          </div>
          <div className={styles.timeline}>時間軸（Task 3）</div>
        </section>
      </div>
    </div>
  );
}
```

（若 `Preview` 的必填 props 與此不符，以 `web/src/pages/Editor/EditorPage.tsx` 傳 `Preview` 的實際寫法為準，複製那組 props。）

- [ ] **Step 2: `SimpleEditorPage.module.css`**

```css
.page { height: 100vh; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); }
.bar { height: var(--topbar-h); flex: none; display: flex; align-items: center; gap: 14px; padding: 0 18px; border-bottom: 1px solid var(--line); background: var(--panel); }
.back { display: inline-flex; align-items: center; gap: 6px; background: var(--card); color: var(--text-2); border: 1px solid var(--border-control); border-radius: 9px; padding: 7px 12px; font-size: 13px; cursor: pointer; }
.back:hover { border-color: var(--accent-45); color: var(--text); }
.title { flex: 1; font-size: 14px; font-weight: 700; color: var(--accent); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.export { background: var(--accent); color: var(--accent-on); border: none; border-radius: 10px; padding: 9px 16px; font-size: 13px; font-weight: 900; cursor: pointer; }

.body { flex: 1; display: flex; min-height: 0; }
.previewCol { flex: none; width: 34%; max-width: 460px; display: flex; align-items: center; justify-content: center; padding: 20px; background: radial-gradient(120% 90% at 50% 0%, #111420, var(--bg)); }
.editCol { flex: 1; min-width: 0; display: flex; flex-direction: column; }

.adjust { flex: 1; min-height: 0; display: flex; border-bottom: 1px solid var(--line); }
.transcript { flex: 1; min-width: 0; overflow-y: auto; border-right: 1px solid var(--line); padding: 12px; }
.inspector { width: 320px; flex: none; overflow-y: auto; padding: 12px; }

.timeline { height: 40%; min-height: 200px; flex: none; background: var(--panel); border-top: 1px solid var(--line); overflow: auto; }
.missing { padding: 24px; color: var(--text-2); }
```

- [ ] **Step 3: `App.tsx` — 加 /simple-editor route（含 guard）**

`import { SimpleEditorPage } from "./pages/SimpleEditor/SimpleEditorPage";`，在 Routes 內加：

```tsx
          <Route path="/simple-editor/:sessionId/:clipId" element={<RequireAuth><SimpleEditorPage /></RequireAuth>} />
```

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/SimpleEditor web/src/App.tsx
git commit -m "feat(web): simple editor skeleton with preview and route"
```

---

### Task 2: 調整區 — 逐字稿常駐 ＋ 選塊精簡控制

**Files:**
- Create: `web/src/pages/SimpleEditor/SimpleTranscript.tsx`
- Create: `web/src/pages/SimpleEditor/SimpleInspector.tsx`
- Modify: `web/src/pages/SimpleEditor/SimpleEditorPage.tsx`

**Interfaces:**
- Consumes：`QuickStyle`、`useCatalogs`、`findItem`、`editorReducer` actions
- Produces：`<SimpleTranscript clip selection onSelect dispatch />`、`<SimpleInspector clip selection dispatch />`

- [ ] **Step 1: `SimpleTranscript.tsx`（逐字稿常駐，改字＋點列選中）**

```tsx
import type { Clip, Selection, TextItem } from "../../types";
import { fmtClock } from "../../lib/format";
import type { EditorAction } from "../Editor/state/editorReducer";
import styles from "./SimpleEditorPage.module.css";

type Props = {
  clip: Clip;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean, jumpToSec?: number) => void;
  dispatch: (a: EditorAction) => void;
};

/** Always-on transcript list: fix typos + click a row to select its text block. */
export function SimpleTranscript({ clip, selection, onSelect, dispatch }: Props) {
  const sel = selection.length === 1 ? selection[0] : undefined;
  const rows = clip.tracks
    .filter((t) => t.kind === "text")
    .flatMap((t) => t.items.filter((i): i is TextItem => i.kind === "text").map((item) => ({ trackId: t.id, item })))
    .sort((a, b) => a.item.start - b.item.start);

  if (!rows.length) return <div className={styles.empty}>這支備選片沒有文字。</div>;

  return (
    <div className={styles.rows}>
      {rows.map(({ trackId, item }) => {
        const on = sel?.trackId === trackId && sel?.itemId === item.id;
        return (
          <div
            key={item.id}
            className={`${styles.row} ${on ? styles.rowOn : ""}`}
            onClick={() => onSelect([{ trackId, itemId: item.id }], false, item.start)}
          >
            <span className={styles.rowTime}>{fmtClock(item.start)}</span>
            <input
              className={styles.rowInput}
              value={item.text}
              onFocus={() => onSelect([{ trackId, itemId: item.id }], false, item.start)}
              onChange={(ev) => dispatch({ type: "setTextContent", sel: { trackId, itemId: item.id }, text: ev.target.value })}
            />
          </div>
        );
      })}
    </div>
  );
}
```

（CSS `.rows`/`.row`/`.rowOn`/`.rowTime`/`.rowInput`/`.empty` 在 Step 3 補進 `SimpleEditorPage.module.css`。）

- [ ] **Step 2: `SimpleInspector.tsx`（依選中塊 kind 顯示精簡控制）**

文字塊直接複用 `QuickStyle`；其餘為精簡控制（貼圖：換素材＋x/y＋縮放；特效：換素材＋強度；濾鏡：換濾鏡）。素材目錄用 `useCatalogs()`（取法對照專業的 `StickerTab`/`VfxTab`/`FilterTab`）。

```tsx
import type { Clip, Selection } from "../../types";
import { findItem } from "../Editor/state/derive";
import { QuickStyle } from "../Editor/inspector/style/QuickStyle";
import { useCatalogs } from "../../data/catalogs";
import { AssetThumb } from "../../components/AssetThumb";
import type { EditorAction } from "../Editor/state/editorReducer";
import styles from "./SimpleEditorPage.module.css";

type Props = { clip: Clip; selection: Selection[]; dispatch: (a: EditorAction) => void };

export function SimpleInspector({ clip, selection, dispatch }: Props) {
  const { stickers, vfx, filters } = useCatalogs();
  const sel = selection.length === 1 ? selection[0] : undefined;
  const item = sel ? findItem(clip, sel) : undefined;

  if (!sel || !item) return <div className={styles.empty}>點下方軌道的塊來調整</div>;

  if (item.kind === "text") {
    return <QuickStyle trackId={sel.trackId} item={item} dispatch={dispatch} />;
  }

  if (item.kind === "sticker") {
    return (
      <div className={styles.controls}>
        <Slider label="水平 x" value={item.x} min={0} max={100} onChange={(x) => dispatch({ type: "setStickerPosition", sel, x, y: item.y })} />
        <Slider label="垂直 y" value={item.y} min={0} max={100} onChange={(y) => dispatch({ type: "setStickerPosition", sel, x: item.x, y })} />
        <Slider label="縮放" value={item.scale} min={40} max={150} onChange={(scale) => dispatch({ type: "setStickerScale", sel, scale })} />
        <Grid items={stickers} activeId={item.assetId} onPick={(id) => dispatch({ type: "addSticker", assetId: id, start: item.start })} label="換貼圖" />
      </div>
    );
  }

  if (item.kind === "vfx") {
    return (
      <div className={styles.controls}>
        <Slider label="強度" value={item.intensity} min={40} max={150} onChange={(intensity) => dispatch({ type: "setVfxIntensity", sel, intensity })} />
        <Grid items={vfx} activeId={item.effectId} onPick={(id) => dispatch({ type: "addVfx", effectId: id, start: item.start })} label="換特效" />
      </div>
    );
  }

  // filter
  return (
    <div className={styles.controls}>
      <Grid items={filters} activeId={item.filterId} onPick={(id) => dispatch({ type: "setFilterAsset", sel, filterId: id })} label="換濾鏡" />
    </div>
  );
}

function Slider({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  return (
    <label className={styles.slider}>
      <span>{label}<b>{value}</b></span>
      <input type="range" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}

function Grid({ items, activeId, onPick, label }: { items: { id: string; name: string; thumbnailUrl?: string }[]; activeId: string; onPick: (id: string) => void; label: string }) {
  return (
    <div className={styles.grid}>
      <div className={styles.gridLabel}>{label}</div>
      <div className={styles.gridInner}>
        {items.map((a) => (
          <button key={a.id} type="button" className={styles.gridCell} onClick={() => onPick(a.id)}>
            <AssetThumb label={a.name} thumbnailUrl={a.thumbnailUrl} selected={a.id === activeId} />
          </button>
        ))}
      </div>
    </div>
  );
}
```

**注意**：`setStickerPosition` 只換位置，換貼圖素材需要對應 action —— 若 reducer 沒有「換 sticker 素材」的
action，改為對選中塊直接 patch assetId 的既有機制（對照 `StickerTab` 怎麼換素材；若它是重新拖入而非
就地換，則此處「換貼圖」改為就地替換 assetId 的 action，若不存在則在本 task 於 reducer 補一個
`setStickerAsset` / `setVfxAsset`）。實作者先讀 `StickerTab.tsx` / `VfxTab.tsx` 確認換素材的實際 action，
以它為準；`useCatalogs` 回傳的欄位名（`stickers`/`vfx`/`filters`、每筆的 `id`/`name`/`thumbnailUrl`）也以
`catalogs.tsx` 實際型別為準。

- [ ] **Step 3: 接進 `SimpleEditorPage.tsx` 的調整區 ＋ 補 CSS**

把 `.adjust` 內的兩個佔位換成：

```tsx
          <div className={styles.adjust}>
            <div className={styles.transcript}>
              <SimpleTranscript clip={e.clip} selection={e.selection} onSelect={e.select} dispatch={e.dispatch} />
            </div>
            <div className={styles.inspector}>
              <SimpleInspector clip={e.clip} selection={e.selection} dispatch={e.dispatch} />
            </div>
          </div>
```

`SimpleEditorPage.module.css` 補：

```css
.rows { display: flex; flex-direction: column; }
.row { display: flex; gap: 8px; align-items: center; padding: 7px 8px; border-radius: 8px; cursor: pointer; }
.row:hover { background: var(--card); }
.rowOn { background: var(--accent-10); box-shadow: inset 2px 0 0 var(--accent); }
.rowTime { font-family: var(--font-mono); font-size: 10.5px; color: var(--text-4); flex: none; width: 44px; }
.rowInput { flex: 1; min-width: 0; background: transparent; border: none; color: var(--text); font-size: 13px; }
.rowInput:focus { outline: none; border-bottom: 1px solid var(--accent); }
.empty { padding: 14px; font-size: 12.5px; color: var(--text-3); }
.controls { display: flex; flex-direction: column; gap: 12px; }
.slider { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--text-2); }
.slider span { display: flex; justify-content: space-between; }
.slider input { accent-color: var(--accent); }
.grid { display: flex; flex-direction: column; gap: 6px; }
.gridLabel { font-size: 11px; font-weight: 700; color: var(--text-4); }
.gridInner { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.gridCell { padding: 0; background: none; border: none; cursor: pointer; }
```

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/SimpleEditor
git commit -m "feat(web): simple editor adjust area — transcript and contextual controls"
```

---

### Task 3: SimpleTimeline（左右拖／拉伸／刪塊）

**Files:**
- Create: `web/src/pages/SimpleEditor/SimpleTimeline.tsx`, `web/src/pages/SimpleEditor/SimpleTimeline.module.css`
- Modify: `web/src/pages/SimpleEditor/SimpleEditorPage.tsx`

**Interfaces:**
- Consumes：`geometry`（`t2x`/`x2t`/`pxPerSec`/`View`/`TRACK_PAD`）、`segLayout`/`totalDur`、`moveItems`/`resizeItem`/`deleteSelection` actions
- Produces：`<SimpleTimeline clip total playhead selection onSelect onSetPlayhead dispatch />`

- [ ] **Step 1: `SimpleTimeline.tsx`**

視窗固定 = 全片（`view = {start:0, end: total}`，不縮放）。逐軌渲染塊；塊可：
- 點：選取（`onSelect`＋播放頭跳到 start）。
- 中段拖：`moveItems`（連續 delta，reducer 已防重疊/夾邊界）。
- 左右 handle 拖：`resizeItem`（reducer 已夾）。
- 選中時顯示刪除鈕：`deleteSelection`。

用 window-level pointer 監聽驅動拖曳（與專業時間軸播放頭同一套穩定做法：pointerdown 記錄起點與模式，
window pointermove 依模式 dispatch，pointerup 收尾）。ruler 點擊/拖曳設定播放頭。

```tsx
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { Clip, Selection, TrackItem } from "../../types";
import { segLayout } from "../Editor/state/derive";
import { t2x, x2t, type View } from "../Editor/timeline/geometry";
import { fmtClock } from "../../lib/format";
import type { EditorAction } from "../Editor/state/editorReducer";
import styles from "./SimpleTimeline.module.css";

type Props = {
  clip: Clip;
  total: number;
  playhead: number;
  selection: Selection[];
  onSelect: (sel: Selection[], additive: boolean, jumpToSec?: number) => void;
  onSetPlayhead: (t: number) => void;
  dispatch: (a: EditorAction) => void;
};

type Drag =
  | { mode: "move"; startX: number; lastDelta: number; sel: Selection }
  | { mode: "resize-start" | "resize-end"; sel: Selection }
  | { mode: "scrub" };

const clamp = (v: number, lo: number, hi: number) => Math.min(Math.max(v, lo), hi);

export function SimpleTimeline({ clip, total, playhead, selection, onSelect, onSetPlayhead, dispatch }: Props) {
  const lanesRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  const dragRef = useRef<Drag | null>(null);
  const view: View = { start: 0, end: Math.max(total, 0.001) };

  useLayoutEffect(() => {
    const el = lanesRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setWidth(el.clientWidth));
    ro.observe(el);
    setWidth(el.clientWidth);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    function move(ev: PointerEvent) {
      const d = dragRef.current;
      if (!d) return;
      const rect = lanesRef.current?.getBoundingClientRect();
      if (!rect) return;
      const t = clamp(x2t(ev.clientX - rect.left, view, width), 0, total);
      if (d.mode === "scrub") { onSetPlayhead(t); return; }
      if (d.mode === "move") {
        const rawStart = clamp(x2t(ev.clientX - rect.left, view, width), 0, total);
        // Use absolute pointer time as the target start; reducer clamps to neighbours.
        void rawStart;
        const item = findById(clip, d.sel);
        if (!item) return;
        const targetStart = clamp(t - (item.end - item.start) / 2, 0, total); // center-follow
        dispatch({ type: "moveItems", selection: [d.sel], deltaSec: targetStart - item.start });
        return;
      }
      dispatch({ type: "resizeItem", sel: d.sel, edge: d.mode === "resize-start" ? "start" : "end", timeSec: t });
    }
    function up() { dragRef.current = null; }
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
    };
  }, [clip, view, width, total, dispatch, onSetPlayhead]);

  const laid = segLayout(clip);
  const phX = t2x(playhead, view, width);
  const sel = selection.length === 1 ? selection[0] : undefined;

  const startBlock = (ev: React.PointerEvent, s: Selection, mode: Drag["mode"], jumpTo: number) => {
    ev.stopPropagation();
    onSelect([s], false, jumpTo);
    dragRef.current = mode === "scrub" ? { mode: "scrub" } : { mode, startX: ev.clientX, lastDelta: 0, sel: s } as Drag;
  };

  return (
    <div className={styles.wrap}>
      <div className={styles.toolbar}>
        <span>成品 {fmtClock(total)}</span>
        <button
          type="button"
          className={styles.del}
          disabled={!sel}
          onClick={() => sel && dispatch({ type: "deleteSelection", selection: [sel] })}
        >
          🗑 刪除選中
        </button>
      </div>
      <div
        className={styles.lanes}
        ref={lanesRef}
        onPointerDown={(ev) => { dragRef.current = { mode: "scrub" }; const r = ev.currentTarget.getBoundingClientRect(); onSetPlayhead(clamp(x2t(ev.clientX - r.left, view, width), 0, total)); }}
      >
        {/* video segments (read-only band) */}
        <div className={styles.lane}>
          {laid.map(({ seg, start, end }) => (
            <div key={seg.id} className={`${styles.block} ${styles.seg}`} style={{ left: t2x(start, view, width), width: Math.max(2, t2x(end, view, width) - t2x(start, view, width) - 2) }}>
              {fmtClock(end - start)}
            </div>
          ))}
        </div>
        {/* editable tracks */}
        {clip.tracks.map((tr) => (
          <div key={tr.id} className={styles.lane}>
            {tr.items.map((it) => {
              const s: Selection = { trackId: tr.id, itemId: it.id };
              const on = sel?.trackId === tr.id && sel?.itemId === it.id;
              const left = t2x(it.start, view, width);
              const w = Math.max(6, t2x(it.end, view, width) - left - 2);
              return (
                <div
                  key={it.id}
                  className={`${styles.block} ${on ? styles.on : ""}`}
                  style={{ left, width: w }}
                  onPointerDown={(ev) => startBlock(ev, s, "move", it.start)}
                >
                  <span className={`${styles.handle} ${styles.handleStart}`} onPointerDown={(ev) => startBlock(ev, s, "resize-start", it.start)} />
                  <span className={styles.blockLabel}>{labelOf(it)}</span>
                  <span className={`${styles.handle} ${styles.handleEnd}`} onPointerDown={(ev) => startBlock(ev, s, "resize-end", it.start)} />
                </div>
              );
            })}
          </div>
        ))}
        <div className={styles.playhead} style={{ left: phX }} />
      </div>
    </div>
  );
}

function findById(clip: Clip, sel: Selection): TrackItem | undefined {
  return clip.tracks.find((t) => t.id === sel.trackId)?.items.find((i) => i.id === sel.itemId);
}
function labelOf(it: TrackItem): string {
  if (it.kind === "text") return it.text;
  if (it.kind === "sticker") return it.assetId;
  if (it.kind === "vfx") return it.effectId;
  return it.filterId;
}
```

（本 task 若發現 `moveItems` 的「center-follow」手感不佳，可改成「delta = 指標位移 / pxPerSec」的增量式 —— 兩種都行，實作者擇一並在瀏覽器確認拖動跟手。`labelOf` 對 sticker/vfx/filter 顯示 id，若要顯示中文名可用 `useCatalogs` 對照，但非必要。）

- [ ] **Step 2: `SimpleTimeline.module.css`**

```css
.wrap { display: flex; flex-direction: column; height: 100%; }
.toolbar { height: 32px; flex: none; display: flex; align-items: center; gap: 12px; padding: 0 12px; border-bottom: 1px solid var(--line-thin); font-size: 11.5px; color: var(--text-3); }
.del { margin-left: auto; background: var(--card); color: var(--text-2); border: 1px solid var(--border-control); border-radius: 7px; padding: 4px 10px; font-size: 11px; cursor: pointer; }
.del:disabled { opacity: .4; cursor: default; }
.lanes { flex: 1; position: relative; overflow-y: auto; }
.lane { position: relative; height: 44px; border-bottom: 1px solid var(--line-thin); }
.block { position: absolute; top: 5px; bottom: 5px; border-radius: 7px; background: var(--accent-11); border: 1.5px solid transparent; color: var(--text); font-size: 11px; display: flex; align-items: center; padding: 0 8px; overflow: hidden; white-space: nowrap; cursor: grab; }
.block.on { background: var(--accent-24); border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); }
.seg { background: var(--accent-18); cursor: default; }
.blockLabel { overflow: hidden; text-overflow: ellipsis; }
.handle { position: absolute; top: 0; bottom: 0; width: 8px; cursor: ew-resize; }
.handleStart { left: 0; }
.handleEnd { right: 0; }
.handle:hover { background: var(--accent-40); }
.playhead { position: absolute; top: 0; bottom: 0; width: 2px; background: var(--accent); box-shadow: 0 0 8px var(--accent); z-index: 5; pointer-events: none; }
```

- [ ] **Step 3: 接進 `SimpleEditorPage.tsx`**

把 `.timeline` 佔位換成：

```tsx
          <div className={styles.timeline}>
            <SimpleTimeline
              clip={e.clip}
              total={e.total}
              playhead={e.playhead}
              selection={e.selection}
              onSelect={e.select}
              onSetPlayhead={e.setPlayhead}
              dispatch={e.dispatch}
            />
          </div>
```

import `SimpleTimeline`。

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/SimpleEditor
git commit -m "feat(web): simple timeline with drag, resize and delete"
```

---

## 完成條件（使用者在瀏覽器手動驗證）

1. 從備選片詳情 modal 的「簡易編輯」→ 進 `/simple-editor/...`（未登入會先被導去 /login）。
2. 左預覽可播放；播放頭掃過時預覽內容跟著換。
3. 右上左半逐字稿常駐，可改錯字；點列選中對應塊、播放頭跳過去。
4. 右上右半：選文字塊 → 出現「快速」樣式控制；選貼圖 → x/y/縮放＋換素材；選特效 → 強度＋換素材；選濾鏡 → 換濾鏡。改動即時反映在預覽。
5. 右下時間軸：塊可左右拖改時間、拉伸改長度、刪除選中塊；同軌不重疊；不出現加素材/換軌/縮放。
6. 在簡易編輯改完，開專業編輯（同一支）看得到改動（共用資料）。
7. 1280/1440/1680 三寬度不爆版；Console 無 error。
