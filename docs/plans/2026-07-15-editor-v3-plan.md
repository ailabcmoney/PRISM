# 剪輯台 v3 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 依 `docs/plans/2026-07-15-editor-v3-design.md` 實作 7 項回饋：回上一頁、`+軌`插在該軌下方、左欄重建、新輸出頁、放大框 portal、逐字稿只改錯字、樣式頁四子分頁（含文字樣式與 span 的資料模型擴充）。

**Architecture:** 先擴充資料模型（`TextStyle` 加 bold/italic/strikethrough/background，`TextSpan` 由 `{color}` 改成 `{style: Partial<TextStyle>}`），reducer 與 mock 同步；再逐一改各 UI。預覽文字合成改成支援新欄位與 span 的樣式覆寫。輸出頁是新 route，內容全為 `TODO(api)` 佔位。

**Tech Stack:** 既有的 Vite + React 18 + TypeScript + react-router-dom + CSS Modules。不新增套件。

## Global Constraints

- 依 `docs/plans/2026-07-15-editor-v3-design.md`；衝突時以 spec 為準。
- 程式碼註解英文；commit message 英文、Conventional Commits。
- 不改 `backend/`、不接 API、不新增第三方套件、不寫自動化測試。
- 色值只用 `web/src/styles/tokens.css` 的 CSS variables（假資料與預設樣式裡的色碼是資料，可用字面值）。
- 影像一律灰階 CSS 佔位，不得用 emoji 當 icon／素材縮圖、不得用 `<video>` 或外部圖檔。
- 假文中文。
- 每個 task 以 `cd web && npx tsc --noEmit && npm run build` 收尾（Task 1 例外，見該任務說明）。
- 需要後端的地方一律 `// TODO(api): ...`，不得假造 AI／渲染／發布行為。
- 輸出頁預覽比例用 **9:16**（與成品一致；草圖的 16:9 視為隨手畫）。

---

### Task 1: 資料模型 v3、reducer、mock、編譯收斂

**Files:**
- Modify: `web/src/types/index.ts`
- Modify: `web/src/pages/Editor/state/editorReducer.ts`
- Modify: `web/src/mock/clips.ts`
- Modify: `web/src/pages/Editor/PreviewStage.tsx`（只做 compile-fix，一行）
- Modify: `web/src/pages/Editor/inspector/TextTab.tsx`（只做 compile-fix，addSpan 呼叫改形狀）

**Interfaces:**
- Produces（types）：`TextStyle`（+`bold` `italic` `strikethrough` `background`）、`TextSpan = { start; length; style: Partial<TextStyle> }`
- Produces（reducer）：`DEFAULT_TEXT_STYLE`（含新欄位）、`SUBTITLE_PRESETS`、`addTrack` 支援 `afterTrackId`、`addSpan` 的 `span.style`
- Consumes：無

- [ ] **Step 1: `types/index.ts` — 擴充 `TextStyle`**

把 `TextStyle` 換成：

```ts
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
```

- [ ] **Step 2: `types/index.ts` — `TextSpan` 改成帶樣式覆寫**

```ts
/** A styled character range within one text item. `style` overrides only character-level fields
 * (color / bold / italic / strikethrough / strokeWidth / strokeColor / background); item-level
 * fields (align / scale / templateId / fontFamily / fontSize) in the patch are ignored at render. */
export type TextSpan = { start: number; length: number; style: Partial<TextStyle> };
```

- [ ] **Step 3: `editorReducer.ts` — `DEFAULT_TEXT_STYLE` 補新欄位**

在既有 `DEFAULT_TEXT_STYLE` 的 `scale: 100,` 後面加：

```ts
  bold: false,
  italic: false,
  strikethrough: false,
  background: null,
```

- [ ] **Step 4: `editorReducer.ts` — 新增 `SUBTITLE_PRESETS` 常數**

在 `DEFAULT_TEXT_STYLE` 定義之後加：

```ts
/** The four subtitle presets shown as sample "A" swatches in the 快速 style tab. Each is a
 * bundle of style-field overrides applied on click. */
export const SUBTITLE_PRESETS: { id: string; label: string; patch: Partial<TextStyle> }[] = [
  { id: "black-bg", label: "黑底白字", patch: { background: "#000000", color: "#ffffff", strokeWidth: 0 } },
  { id: "white-bg", label: "白底黑字", patch: { background: "#ffffff", color: "#000000", strokeWidth: 0 } },
  { id: "black-stroke", label: "黑邊白字", patch: { strokeColor: "#000000", strokeWidth: 3, color: "#ffffff", background: null } },
  { id: "white-stroke", label: "白邊黑字", patch: { strokeColor: "#ffffff", strokeWidth: 3, color: "#000000", background: null } },
];
```

- [ ] **Step 5: `editorReducer.ts` — `addTrack` 支援 `afterTrackId`**

action 型別由：

```ts
  | { type: "addTrack"; kind: TrackKind }
```

改成：

```ts
  | { type: "addTrack"; kind: TrackKind; afterTrackId?: string }
```

reducer body 換成：

```ts
    case "addTrack": {
      const id = uid(`${clip.id}-tk-${action.kind}`, allIds(clip));
      const newTrack = { id, kind: action.kind, hidden: false, locked: false, items: [] };
      if (!action.afterTrackId) return { ...clip, tracks: [...clip.tracks, newTrack] };
      const at = clip.tracks.findIndex((tr) => tr.id === action.afterTrackId);
      if (at < 0) return { ...clip, tracks: [...clip.tracks, newTrack] };
      const tracks = [...clip.tracks];
      tracks.splice(at + 1, 0, newTrack);
      return { ...clip, tracks };
    }
```

- [ ] **Step 6: `mock/clips.ts` — span 資料改形狀**

找到 headline 的 `spans: [{ start: headline.start, length: headline.length, color: headline.color }],`，改成：

```ts
          spans: [{ start: headline.start, length: headline.length, style: { color: headline.color } }],
```

（其餘 `spans: []` 不變。）

- [ ] **Step 7: `PreviewStage.tsx` — compile-fix（span 讀 style.color）**

`renderSpans` 內把 `style={{ color: s.color }}` 改成 `style={{ color: s.style.color }}`。
（完整的 span 樣式渲染在 Task 3 做，這裡只讓它編譯得過。）

- [ ] **Step 8: `TextTab.tsx` — compile-fix（addSpan 呼叫改形狀）**

TextTab 目前有呼叫 `dispatch({ type: "addSpan", ..., span: { start, length, color } })` 的地方
（重點字上色）。把 `color` 改成 `style: { color }`：

```ts
      span: { start: selRange.start, length: selRange.end - selRange.start, style: { color } },
```

（整個重點字 UI 會在 Task 2 移除，這裡只讓它編譯得過。）

- [ ] **Step 9: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。（若仍有 `TextSpan.color` 的殘留 error，代表還有沒改到的消費端，用
`grep -rn "\.color" web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/inspector/TextTab.tsx`
與 `grep -rn "span:.*color" web/src` 找出來補。）

- [ ] **Step 10: Commit**

```bash
git add web/src/types web/src/pages/Editor/state/editorReducer.ts web/src/mock/clips.ts web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/inspector/TextTab.tsx
git commit -m "refactor(web): extend text style and make spans carry a style patch"
```

---

### Task 2: 逐字稿只改錯字（item 6）

**Files:**
- Modify: `web/src/pages/Editor/inspector/TextTab.tsx`
- Modify: `web/src/pages/Editor/inspector/InspectorPanel.module.css`（清掉只剩重點字用的 class，可選）

**Interfaces:**
- Consumes：`TabProps`（`clip` / `selection` / `dispatch` / `onSelect`）、`setTextContent` action
- Produces：`<TextTab>` 只顯示可編輯的逐字稿列，點列選中該塊

- [ ] **Step 1: 改寫 `TextTab.tsx`**

移除全部重點字相關（顏色鈕、唯讀預覽、還原樣式、`captureSelection` / `selRange` / `applyColor` /
`clearSpans` 呼叫、`inputRefs`）。留下：每列＝時間碼 ＋ 可編輯 `<input>`（改錯字），點列選中該塊。

```tsx
import type { Clip, Selection, TextItem } from "../../../types";
import { fmtClock } from "../../../lib/format";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

type Row = { trackId: string; item: TextItem };

/** 逐字稿分頁: fix typos only. Every text item across all text tracks, sorted by start time;
 * each row is an editable input. Clicking a row selects that item (style tab + preview follow). */
export function TextTab({ clip, selection, dispatch, onSelect }: TabProps) {
  const sel = primarySelection(selection);

  const rows: Row[] = clip.tracks
    .filter((t) => t.kind === "text")
    .flatMap((t) => t.items.filter((i): i is TextItem => i.kind === "text").map((item) => ({ trackId: t.id, item })))
    .sort((a, b) => a.item.start - b.item.start);

  if (!rows.length) return <div className={styles.empty}>這支備選片還沒有文字。到「樣式」分頁可以新增。</div>;

  return (
    <div className={styles.textRows}>
      {rows.map(({ trackId, item }) => {
        const on = sel?.trackId === trackId && sel?.itemId === item.id;
        return (
          <div
            key={item.id}
            className={`${styles.textRow} ${on ? styles.on : ""}`}
            onClick={() => onSelect([{ trackId, itemId: item.id }], false)}
          >
            <span className={styles.timecode}>{fmtClock(item.start)}</span>
            <input
              className={styles.textInput}
              type="text"
              value={item.text}
              onFocus={() => onSelect([{ trackId, itemId: item.id }], false)}
              onChange={(e) => dispatch({ type: "setTextContent", sel: { trackId, itemId: item.id }, text: e.target.value })}
            />
          </div>
        );
      })}
    </div>
  );
}
```

（未使用的 import — 例如 `Clip` / `Selection` — 若 tsc 報 `noUnusedLocals` 就移除。）

- [ ] **Step 2: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 3: Commit**

```bash
git add web/src/pages/Editor/inspector/TextTab.tsx web/src/pages/Editor/inspector/InspectorPanel.module.css
git commit -m "feat(web): make the transcript tab typo-only"
```

---

### Task 3: 預覽合成支援新樣式與 span patch（item 7 的預覽部分）

**Files:**
- Modify: `web/src/pages/Editor/PreviewStage.tsx`
- Modify: `web/src/pages/Editor/PreviewStage.module.css`（如需 background 樣式）

**Interfaces:**
- Consumes：`TextItem` / `TextStyle` / `TextSpan`（新形狀）
- Produces：文字塊渲染 `bold` / `italic` / `strikethrough` / `background`，並依 span 的 `style` patch 逐段覆寫字元級欄位

- [ ] **Step 1: 改寫 `renderSpans` 支援樣式 patch**

把 `renderSpans(text, spans)` 改成 `renderSpans(text, spans, baseStyle)`，每段依 span 的 `style`
覆寫字元級欄位（未被 span 覆蓋的段落用 `baseStyle`）：

```tsx
import type { CSSProperties } from "react";
import type { TextSpan, TextStyle } from "../../types";

/** Character-level CSS for a text run: base item style, optionally overridden by a span patch. */
function runCss(base: TextStyle, patch?: Partial<TextStyle>): CSSProperties {
  const s = { ...base, ...(patch ?? {}) };
  const deco = [s.strikethrough ? "line-through" : ""].filter(Boolean).join(" ");
  return {
    color: s.color,
    fontWeight: s.bold ? 700 : 400,
    fontStyle: s.italic ? "italic" : "normal",
    textDecoration: deco || undefined,
    WebkitTextStroke: s.strokeWidth > 0 ? `${s.strokeWidth}px ${s.strokeColor}` : undefined,
    background: s.background ?? undefined,
    // A visible box only when there is a background color.
    padding: s.background ? "0 .15em" : undefined,
    borderRadius: s.background ? "3px" : undefined,
  };
}

/** Split `text` into runs per `spans` (character index ranges). Base runs use the item style;
 * covered ranges layer the span's style patch on top. Defensive against unsorted / out-of-range /
 * overlapping spans. */
function renderSpans(text: string, spans: TextSpan[], base: TextStyle): ReactNode {
  const sorted = [...spans]
    .map((s) => ({ start: Math.max(0, Math.min(s.start, text.length)), length: Math.max(0, s.length), style: s.style }))
    .sort((a, b) => a.start - b.start);
  const nodes: ReactNode[] = [];
  let cursor = 0;
  sorted.forEach((s, i) => {
    const start = Math.max(cursor, s.start);
    const end = Math.min(text.length, start + s.length);
    if (start >= end) return;
    if (start > cursor) nodes.push(<span key={`t${i}`} style={runCss(base)}>{text.slice(cursor, start)}</span>);
    nodes.push(<span key={`s${i}`} style={runCss(base, s.style)}>{text.slice(start, end)}</span>);
    cursor = end;
  });
  if (cursor < text.length) nodes.push(<span key="tail" style={runCss(base)}>{text.slice(cursor)}</span>);
  return nodes;
}
```

（`ReactNode` 已 import 就沿用；若無則從 `react` import。）

- [ ] **Step 2: 文字塊本體套整塊新欄位**

在文字塊的 `style={{ ... }}` 裡，把原本寫死的 `color` / `WebkitTextStroke` 交給 `renderSpans` 的
run 去處理（避免整塊與 run 重複套），本體只留版面相關（位置、對齊、大小、陰影），並加上 `background`
的整塊底（當 item 級有 background 時）。實作：把 `color`、`WebkitTextStroke` 從本體 `style` 移除，
改由 `renderSpans(item.text, item.spans, item.style)` 內的 run 提供；本體加：

```tsx
                fontWeight: item.style.bold ? 700 : 400,
                fontStyle: item.style.italic ? "italic" : "normal",
```

並把 `{renderSpans(item.text, item.spans)}` 改為 `{renderSpans(item.text, item.spans, item.style)}`。

（若沒有任何 span，`renderSpans` 會回單一 run 套 `item.style`，行為與整塊一致。）

- [ ] **Step 3: 瀏覽器無關的建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 4: Commit**

```bash
git add web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/PreviewStage.module.css
git commit -m "feat(web): render bold/italic/strike/background and per-span style in preview"
```

---

### Task 4: 小修 — 回上一頁、`+軌`插下方、放大框 portal（items 1/2/5）

**Files:**
- Modify: `web/src/pages/Editor/TopBar.tsx`, `web/src/pages/Editor/TopBar.module.css`
- Modify: `web/src/pages/Editor/timeline/TrackHead.tsx`
- Modify: `web/src/pages/Editor/PreviewModal.tsx`

**Interfaces:**
- Consumes：`useNavigate`、`createPortal`、`addTrack` 的 `afterTrackId`
- Produces：頂欄返回鍵；`+軌`插在該軌下方；放大框脫離父層 stacking

- [ ] **Step 1: `TopBar.tsx` 加返回鍵**

```tsx
import { useNavigate } from "react-router-dom";
import styles from "./TopBar.module.css";

type Props = {
  clipTitle: string;
};

export function TopBar({ clipTitle }: Props) {
  const navigate = useNavigate();
  return (
    <header className={styles.bar}>
      <button type="button" className={styles.back} title="返回" onClick={() => navigate(-1)}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M15 18l-6-6 6-6" />
        </svg>
      </button>
      <div className={styles.title}>編輯影片 · {clipTitle}</div>
      <div className={styles.actions}>
        <button type="button" className={styles.primary}>
          完成 · 輸出 9:16 ›
        </button>
      </div>
    </header>
  );
}
```

（「完成·輸出」按鈕的導向在 Task 7 接上。）

- [ ] **Step 2: `TopBar.module.css` 加 `.back` 樣式**

```css
.back {
  display: grid;
  place-items: center;
  width: 32px;
  height: 32px;
  flex: none;
  margin-right: 10px;
  border-radius: 8px;
  background: transparent;
  border: 1px solid var(--border-control);
  color: var(--text-2);
  cursor: pointer;
}
.back:hover { border-color: var(--accent-45); color: var(--text); }
```

- [ ] **Step 3: `TrackHead.tsx` — `+軌` 帶入 `afterTrackId`**

把 `onClick={() => dispatch({ type: "addTrack", kind: track.kind })}` 改成：

```tsx
          onClick={() => dispatch({ type: "addTrack", kind: track.kind, afterTrackId: track.id })}
```

- [ ] **Step 4: `PreviewModal.tsx` — 用 createPortal**

```tsx
import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { Clip } from "../../types";
import { PreviewStage } from "./PreviewStage";
import styles from "./PreviewModal.module.css";

type Props = {
  clip: Clip;
  playhead: number;
  onClose: () => void;
};

/** Fullscreen, read-only preview. Rendered into document.body via a portal so it escapes the
 * editor's stacking/overflow contexts (otherwise it gets clipped by a parent). */
export function PreviewModal({ clip, playhead, onClose }: Props) {
  useEffect(() => {
    function onKeyDown(ev: KeyboardEvent) {
      if (ev.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <button type="button" className={styles.close} title="關閉" onClick={onClose}>
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden>
          <path d="M6 6l12 12M18 6L6 18" />
        </svg>
      </button>
      <div className={styles.stageWrap} onClick={(ev) => ev.stopPropagation()}>
        <PreviewStage clip={clip} playhead={playhead} className={styles.stage} />
      </div>
    </div>,
    document.body,
  );
}
```

- [ ] **Step 5: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 6: Commit**

```bash
git add web/src/pages/Editor/TopBar.tsx web/src/pages/Editor/TopBar.module.css web/src/pages/Editor/timeline/TrackHead.tsx web/src/pages/Editor/PreviewModal.tsx
git commit -m "feat(web): add back button, insert tracks below, portal the fullscreen preview"
```

---

### Task 5: 左欄重建（item 3）

**Files:**
- Create: `web/src/mock/aiTemplates.ts`
- Modify: `web/src/mock/index.ts`
- Modify: `web/src/pages/Editor/left/LeftPanel.tsx`, `web/src/pages/Editor/left/LeftPanel.module.css`

**Interfaces:**
- Consumes：`AI_TEMPLATES`、`AssetThumb`（灰階佔位）
- Produces：`<LeftPanel>` — 備選片段清單 ＋ 生成更多片段 ＋ AI 模版庫 ＋ AI 重新編輯

- [ ] **Step 1: 寫 `web/src/mock/aiTemplates.ts`**

```ts
// TODO(api): replace with GET /api/ai-templates — editing-style templates; mock until the contract lands
export type AiTemplate = { id: string; name: string; desc: string };

export const AI_TEMPLATES: AiTemplate[] = [
  { id: "fast", name: "快節奏", desc: "短切快剪、重拍點" },
  { id: "emotional", name: "抒情慢剪", desc: "長鏡、留白、情緒堆疊" },
  { id: "meme", name: "迷因梗", desc: "誇張花字、梗點放大" },
  { id: "unbox", name: "開箱介紹", desc: "重點條列、資訊字卡" },
  { id: "hype", name: "熱血高能", desc: "強節奏、特效衝擊" },
  { id: "clean", name: "簡約乾淨", desc: "極簡字幕、少特效" },
];
```

- [ ] **Step 2: `mock/index.ts` 匯出**

加一行：

```ts
export { AI_TEMPLATES } from "./aiTemplates";
export type { AiTemplate } from "./aiTemplates";
```

- [ ] **Step 3: 改寫 `LeftPanel.tsx`**

```tsx
import { useEffect, useRef, useState } from "react";
import type { Clip } from "../../../types";
import { AI_TEMPLATES } from "../../../mock";
import { AssetThumb } from "../../../components/AssetThumb";
import { totalDur } from "../state/derive";
import { fmtClock } from "../../../lib/format";
import styles from "./LeftPanel.module.css";

const WAIT_MS = 3000;

type Props = {
  clips: Clip[];
  clipId: string;
  onSelectClip: (id: string) => void;
};

export function LeftPanel({ clips, clipId, onSelectClip }: Props) {
  const [templateId, setTemplateId] = useState<string | null>(null);
  const [pending, setPending] = useState<"" | "more" | "recut">("");
  const [unavailable, setUnavailable] = useState("");
  const timerRef = useRef<ReturnType<typeof setTimeout>>();

  useEffect(() => () => clearTimeout(timerRef.current), []);

  function runPlaceholder(which: "more" | "recut", msg: string) {
    setPending(which);
    setUnavailable("");
    timerRef.current = setTimeout(() => {
      setPending("");
      setUnavailable(msg);
    }, WAIT_MS);
  }

  return (
    <div className={styles.panel}>
      <div className={styles.list}>
        <div className={styles.head}>備選片段</div>
        <div className={styles.items}>
          {clips.map((c) => {
            const on = c.id === clipId;
            return (
              <button
                key={c.id}
                type="button"
                className={`${styles.card} ${on ? styles.on : ""}`}
                onClick={() => onSelectClip(c.id)}
              >
                <span className={styles.dot}>
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
                  </svg>
                </span>
                <span className={styles.meta}>
                  <span className={styles.name}>{c.title}</span>
                  <span className={styles.sub}>{c.segments.length} 段 · 約 {fmtClock(totalDur(c))}</span>
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className={styles.actions}>
        {/* TODO(api): POST /api/clips/{id}/generate-more — placeholder, no backend yet */}
        <button
          type="button"
          className={styles.ghostBtn}
          disabled={pending === "more"}
          onClick={() => runPlaceholder("more", "後端尚未提供生成片段的 API")}
        >
          {pending === "more" ? "等待後端…" : "生成更多片段"}
        </button>

        <div className={styles.head}>AI 模版</div>
        <div className={styles.templates}>
          {AI_TEMPLATES.map((t) => (
            <button
              key={t.id}
              type="button"
              className={`${styles.tpl} ${templateId === t.id ? styles.tplOn : ""}`}
              title={t.desc}
              onClick={() => setTemplateId(t.id)}
            >
              <AssetThumb label={t.name} selected={templateId === t.id} />
            </button>
          ))}
        </div>

        {/* TODO(api): POST /api/clips/{id}/recut { templateId } — placeholder, no backend yet */}
        <button
          type="button"
          className={styles.primaryBtn}
          disabled={!templateId || pending === "recut"}
          onClick={() => runPlaceholder("recut", "後端尚未提供重新編輯的 API")}
        >
          {pending === "recut" ? "等待後端…" : "AI 重新編輯"}
        </button>

        {unavailable && <div className={styles.hint}>{unavailable}</div>}
      </div>
    </div>
  );
}
```

- [ ] **Step 4: `LeftPanel.module.css` — 更新樣式**

移除舊的 `.recut` / `.prompt` / `.recutBtn`（textarea 樣式），新增：

```css
.actions { display: flex; flex-direction: column; gap: 10px; padding: 12px; border-top: 1px solid var(--line); }

.ghostBtn {
  width: 100%;
  padding: 9px 0;
  border-radius: 9px;
  background: var(--card);
  color: var(--text);
  border: 1px solid var(--border-control);
  font-size: 13px;
  cursor: pointer;
}
.ghostBtn:hover:not(:disabled) { border-color: var(--accent-45); }
.ghostBtn:disabled { opacity: .5; cursor: default; }

.templates { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.tpl { padding: 0; background: none; border: none; cursor: pointer; border-radius: 10px; }
.tplOn { outline: 1px solid var(--accent); outline-offset: 1px; border-radius: 10px; }

.primaryBtn {
  width: 100%;
  padding: 10px 0;
  border-radius: 9px;
  background: var(--accent);
  color: var(--accent-on);
  border: none;
  font-size: 13px;
  font-weight: 700;
  cursor: pointer;
}
.primaryBtn:disabled { opacity: .5; cursor: default; }

.hint { font-size: 11.5px; color: var(--text-4); }
```

（`.panel` / `.list` / `.head` / `.items` / `.card` / `.dot` / `.meta` / `.name` / `.sub` 沿用既有。）

- [ ] **Step 5: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 6: Commit**

```bash
git add web/src/mock/aiTemplates.ts web/src/mock/index.ts web/src/pages/Editor/left/LeftPanel.tsx web/src/pages/Editor/left/LeftPanel.module.css
git commit -m "feat(web): rebuild left panel with generate-more and ai template actions"
```

---

### Task 6: 樣式頁四子分頁 ＋ 快速分頁（item 7）

**Files:**
- Create: `web/src/pages/Editor/inspector/style/QuickStyle.tsx`
- Modify: `web/src/pages/Editor/inspector/StyleTab.tsx`
- Modify: `web/src/pages/Editor/inspector/InspectorPanel.module.css`（子分頁 nav、快速分頁控件）

**Interfaces:**
- Consumes：`SUBTITLE_PRESETS` / `DEFAULT_TEXT_STYLE`、`TemplatePicker`、`TextStyleFields`、
  `findItem`、`primarySelection`、`addSpan` / `setTextStyle` / `applyStyleToTrack` / `setTextContent` / `setTextPosition` actions、`addTextItem`
- Produces：`<StyleTab>` 內含四子分頁（快速/自訂/花字/位置）；`<QuickStyle>`（快速分頁）

- [ ] **Step 1: 寫 `inspector/style/QuickStyle.tsx`**

快速分頁：樣式預覽框 ＋ 可選可輸入文字框 ＋ 粗體/斜體/刪除線 ＋ 字幕四預設 ＋ 顏色。
選取字元 → `addSpan`；未選 → `setTextStyle`；另有「套用到整軌」。

```tsx
import { useRef, useState } from "react";
import type { Selection, TextItem, TextStyle } from "../../../../types";
import { SUBTITLE_PRESETS } from "../../state/editorReducer";
import type { EditorAction } from "../../state/editorReducer";
import styles from "../InspectorPanel.module.css";

const COLORS = ["#ffffff", "#000000", "#ff5a5f", "#ffcf33", "#5be0a0", "#57d9ff", "#a855f7", "#ff8fb8"];

type Props = {
  trackId: string;
  item: TextItem;
  dispatch: (a: EditorAction) => void;
};

/** 快速 sub-tab: quick formatting. Applies to the selected character range (a span) when the
 * text box has a selection, otherwise to the whole item. */
export function QuickStyle({ trackId, item, dispatch }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [range, setRange] = useState<{ start: number; end: number } | null>(null);
  const sel: Selection = { trackId, itemId: item.id };

  function captureRange() {
    const el = inputRef.current;
    if (!el || el.selectionStart == null || el.selectionEnd == null) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    setRange(end > start ? { start, end } : null);
  }

  /** Apply a style patch: to the selected range as a span, or to the whole item if nothing selected. */
  function apply(patch: Partial<TextStyle>) {
    if (range) {
      dispatch({ type: "addSpan", sel, span: { start: range.start, length: range.end - range.start, style: patch } });
    } else {
      dispatch({ type: "setTextStyle", sel, patch });
    }
  }

  return (
    <>
      <div className={styles.section}>
        <div className={styles.sectionTitle}>樣式預覽</div>
        <div
          className={styles.stylePreview}
          style={{
            color: item.style.color,
            fontWeight: item.style.bold ? 700 : 400,
            fontStyle: item.style.italic ? "italic" : "normal",
            textDecoration: item.style.strikethrough ? "line-through" : undefined,
            WebkitTextStroke: item.style.strokeWidth > 0 ? `${item.style.strokeWidth}px ${item.style.strokeColor}` : undefined,
            background: item.style.background ?? undefined,
          }}
        >
          {item.text || "範例文字"}
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>文字（選取要套樣式的字，或直接編輯）</div>
        <input
          ref={inputRef}
          className={styles.textInput}
          type="text"
          value={item.text}
          onChange={(e) => dispatch({ type: "setTextContent", sel, text: e.target.value })}
          onSelect={captureRange}
          onKeyUp={captureRange}
          onMouseUp={captureRange}
        />
        <div className={styles.hint}>{range ? `已選取第 ${range.start + 1}–${range.end} 字` : "未選取：套用到整句"}</div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>快速格式</div>
        <div className={styles.quickRow}>
          <button type="button" className={styles.quickBtn} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ bold: !item.style.bold })} style={{ fontWeight: 700 }}>B</button>
          <button type="button" className={styles.quickBtn} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ italic: !item.style.italic })} style={{ fontStyle: "italic" }}>I</button>
          <button type="button" className={styles.quickBtn} onMouseDown={(e) => e.preventDefault()} onClick={() => apply({ strikethrough: !item.style.strikethrough })} style={{ textDecoration: "line-through" }}>S</button>
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>字幕預設</div>
        <div className={styles.quickRow}>
          {SUBTITLE_PRESETS.map((p) => (
            <button
              key={p.id}
              type="button"
              className={styles.presetBtn}
              title={p.label}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => apply(p.patch)}
              style={{
                color: p.patch.color,
                background: p.patch.background ?? "transparent",
                WebkitTextStroke: p.patch.strokeWidth ? `${p.patch.strokeWidth}px ${p.patch.strokeColor}` : undefined,
              }}
            >
              A
            </button>
          ))}
        </div>
      </div>

      <div className={styles.section}>
        <div className={styles.sectionTitle}>顏色</div>
        <div className={styles.colorRow}>
          {COLORS.map((c) => (
            <button
              key={c}
              type="button"
              className={styles.colorDot}
              style={{ background: c }}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => apply({ color: c })}
              aria-label={c}
            />
          ))}
          <input
            type="color"
            className={styles.colorPicker}
            onChange={(e) => apply({ color: e.target.value })}
            onMouseDown={(e) => e.stopPropagation()}
            title="自訂顏色"
          />
        </div>
      </div>

      <div className={styles.section}>
        <button
          type="button"
          className={styles.applyBtn}
          onClick={() => dispatch({ type: "applyStyleToTrack", trackId, style: item.style })}
        >
          套用到整軌
        </button>
      </div>
    </>
  );
}
```

- [ ] **Step 2: 改寫 `StyleTab.tsx` 成四子分頁容器**

保留「未選取文字時的新增文字」入口（沿用現有 `addTextItem` 流程）；選取時顯示四子分頁。

```tsx
import { useState } from "react";
import type { TextStyle } from "../../../types";
import { DEFAULT_TEXT_STYLE } from "../state/editorReducer";
import { findItem } from "../state/derive";
import { TemplatePicker } from "./TemplatePicker";
import { TextStyleFields } from "./TextStyleFields";
import { QuickStyle } from "./style/QuickStyle";
import type { TabProps } from "./InspectorPanel";
import { primarySelection } from "./InspectorPanel";
import styles from "./InspectorPanel.module.css";

type Sub = "quick" | "custom" | "fancy" | "pos";
const SUBS: { id: Sub; label: string }[] = [
  { id: "quick", label: "快速" },
  { id: "custom", label: "自訂" },
  { id: "fancy", label: "花字" },
  { id: "pos", label: "位置" },
];

export function StyleTab({ clip, selection, playhead, dispatch, addTextItem }: TabProps) {
  const [sub, setSub] = useState<Sub>("quick");
  const [newText, setNewText] = useState("新文字");
  const [newStyle, setNewStyle] = useState<Partial<TextStyle>>({});

  const sel = primarySelection(selection);
  const item = sel ? findItem(clip, sel) : undefined;
  const textItem = item && item.kind === "text" ? item : undefined;

  // Nothing selected: show the add-text entry (pick style, then add at the playhead).
  if (!sel || !textItem) {
    const previewStyle: TextStyle = { ...DEFAULT_TEXT_STYLE, ...newStyle };
    const patchNewStyle = (patch: Partial<TextStyle>) => setNewStyle((s) => ({ ...s, ...patch }));
    return (
      <>
        <div className={styles.section}>
          <div className={styles.sectionTitle}>新增文字</div>
          <input className={styles.textInput} type="text" value={newText} onChange={(e) => setNewText(e.target.value)} />
          <div className={styles.empty}>先挑好花字模板與樣式再新增，或到「逐字稿」分頁選既有文字。</div>
        </div>
        <TemplatePicker templateId={previewStyle.templateId} onChange={(templateId) => patchNewStyle({ templateId })} />
        <TextStyleFields style={previewStyle} onChange={patchNewStyle} />
        <div className={styles.section}>
          <button
            type="button"
            className={styles.applyBtn}
            onClick={() => {
              addTextItem(newText.trim() || "新文字", playhead, newStyle);
              setNewText("新文字");
              setNewStyle({});
            }}
          >
            新增到目前播放頭
          </button>
        </div>
      </>
    );
  }

  const trackId = sel.trackId;
  return (
    <>
      <div className={styles.subnav}>
        {SUBS.map((s) => (
          <button
            key={s.id}
            type="button"
            className={`${styles.subTab} ${sub === s.id ? styles.on : ""}`}
            onClick={() => setSub(s.id)}
          >
            {s.label}
          </button>
        ))}
      </div>

      {sub === "quick" && <QuickStyle trackId={trackId} item={textItem} dispatch={dispatch} />}
      {sub === "custom" && (
        <TextStyleFields style={textItem.style} onChange={(patch) => dispatch({ type: "setTextStyle", sel, patch })} />
      )}
      {sub === "fancy" && (
        <TemplatePicker
          templateId={textItem.style.templateId}
          onChange={(templateId) => dispatch({ type: "setTextStyle", sel, patch: { templateId } })}
        />
      )}
      {sub === "pos" && (
        <div className={styles.section}>
          <div className={styles.sliderField}>
            <div className={styles.sliderHead}><span>水平 x</span><b>{textItem.x}</b></div>
            <input type="range" min={0} max={100} value={textItem.x} onChange={(e) => dispatch({ type: "setTextPosition", sel, x: Number(e.target.value), y: textItem.y })} />
          </div>
          <div className={styles.sliderField}>
            <div className={styles.sliderHead}><span>垂直 y</span><b>{textItem.y}</b></div>
            <input type="range" min={0} max={100} value={textItem.y} onChange={(e) => dispatch({ type: "setTextPosition", sel, x: textItem.x, y: Number(e.target.value) })} />
          </div>
        </div>
      )}
    </>
  );
}
```

（`setTextPosition` action 已存在於 reducer；`sliderField` / `sliderHead` class 沿用 StickerTab 用過的樣式。若無則在 CSS 補。）

- [ ] **Step 3: `InspectorPanel.module.css` — 補子分頁與快速控件樣式**

```css
.subnav { display: flex; gap: 4px; padding: 4px; margin-bottom: 8px; background: var(--card); border-radius: 9px; }
.subTab { flex: 1; padding: 6px 0; border: none; border-radius: 7px; background: transparent; color: var(--text-3); font-size: 12px; cursor: pointer; }
.subTab.on { background: var(--accent-18); color: var(--accent); }

.stylePreview { min-height: 44px; display: grid; place-items: center; border-radius: 9px; background: var(--input-bg); border: 1px solid var(--border-control); font-size: 20px; padding: 8px; }

.quickRow { display: flex; gap: 8px; }
.quickBtn { width: 40px; height: 34px; border-radius: 8px; background: var(--input-bg); color: var(--text); border: 1px solid var(--border-control); font-size: 15px; cursor: pointer; }
.quickBtn:hover { border-color: var(--accent-45); }

.presetBtn { width: 44px; height: 34px; border-radius: 8px; border: 1px solid var(--border-control); font-size: 16px; font-weight: 700; cursor: pointer; display: grid; place-items: center; }

.colorRow { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
.colorDot { width: 26px; height: 26px; border-radius: 50%; border: 1px solid var(--border-control); cursor: pointer; padding: 0; }
.colorPicker { width: 34px; height: 26px; border: 1px solid var(--border-control); border-radius: 6px; background: none; padding: 0; cursor: pointer; }
```

- [ ] **Step 4: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor/inspector
git commit -m "feat(web): split the style tab into quick/custom/fancy/position sub-tabs"
```

---

### Task 7: 輸出頁（item 4）

**Files:**
- Create: `web/src/pages/Export/ExportPage.tsx`, `web/src/pages/Export/ExportPage.module.css`
- Modify: `web/src/App.tsx`
- Modify: `web/src/pages/Editor/EditorPage.tsx`（把 clip/session 傳給 TopBar 以便導向）、`web/src/pages/Editor/TopBar.tsx`

**Interfaces:**
- Consumes：`findSession` / `findClip`、`PreviewStage`、`useNavigate` / `useParams`
- Produces：`/export/:sessionId/:clipId` route；`<ExportPage>`

- [ ] **Step 1: `TopBar.tsx` — 「完成·輸出」導向輸出頁**

`TopBar` 加 `sessionId` / `clipId` props，按鈕導向：

```tsx
type Props = {
  clipTitle: string;
  sessionId: string;
  clipId: string;
};

export function TopBar({ clipTitle, sessionId, clipId }: Props) {
  const navigate = useNavigate();
  return (
    <header className={styles.bar}>
      <button type="button" className={styles.back} title="返回" onClick={() => navigate(-1)}>
        {/* ...back arrow svg (unchanged from Task 4)... */}
      </button>
      <div className={styles.title}>編輯影片 · {clipTitle}</div>
      <div className={styles.actions}>
        <button type="button" className={styles.primary} onClick={() => navigate(`/export/${sessionId}/${clipId}`)}>
          完成 · 輸出 9:16 ›
        </button>
      </div>
    </header>
  );
}
```

- [ ] **Step 2: `EditorPage.tsx` — 傳 sessionId / clipId**

把 `<TopBar clipTitle={e.clip.title} />` 改成：

```tsx
      <TopBar clipTitle={e.clip.title} sessionId={sessionId} clipId={e.clip.id} />
```

（`sessionId` 來自 `EditorView` 的 props；`EditorPage` 用 `useParams` 已取得。若 `EditorView`
拿不到 `sessionId`，從 `useParams` 傳入。）

- [ ] **Step 3: 寫 `ExportPage.tsx`**

```tsx
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { findClip, findSession } from "../../mock";
import { PreviewStage } from "../Editor/PreviewStage";
import styles from "./ExportPage.module.css";

const PLATFORMS = [
  { id: "instagram", label: "Instagram" },
  { id: "facebook", label: "Facebook" },
  { id: "threads", label: "Threads" },
  { id: "youtube", label: "YouTube Shorts" },
];

export function ExportPage() {
  const { sessionId, clipId } = useParams();
  const navigate = useNavigate();
  const session = sessionId ? findSession(sessionId) : undefined;
  const clip = clipId ? findClip(clipId) : undefined;

  const [platforms, setPlatforms] = useState<string[]>(["instagram"]);
  // TODO(api): copy generation — placeholder mock copy until the backend contract lands
  const [title, setTitle] = useState("這什麼超巨額抖內啦？！全場都驚呆了");
  const [body, setBody] = useState("週五深夜雜談抽獎場，抖內暴衝的名場面全收錄。追蹤開通知，精華不錯過！");

  if (!clip || !session) {
    return <div className={styles.missing}>找不到這支備選片。<Link to="/">回入口頁</Link></div>;
  }

  const toggle = (id: string) =>
    setPlatforms((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <div className={styles.page}>
      <header className={styles.bar}>
        <button type="button" className={styles.back} onClick={() => navigate(-1)}>‹ 返回編輯</button>
        <div className={styles.title}>輸出 · {clip.title}</div>
      </header>

      <div className={styles.body}>
        <section className={styles.previewCol}>
          <div className={styles.stageWrap}>
            <PreviewStage clip={clip} playhead={0} className={styles.stage} />
            {/* TODO(api): render pipeline — this overlay stands in for the rendered 9:16 output */}
            <div className={styles.rendering}>
              <span className={styles.spinner} />
              渲染中…（後端尚未接上）
            </div>
          </div>
        </section>

        <section className={styles.publishCol}>
          <div className={styles.sectionTitle}>發布平台</div>
          <div className={styles.platforms}>
            {PLATFORMS.map((p) => (
              <button
                key={p.id}
                type="button"
                className={`${styles.platform} ${platforms.includes(p.id) ? styles.on : ""}`}
                onClick={() => toggle(p.id)}
              >
                {p.label}
              </button>
            ))}
          </div>

          <div className={styles.sectionTitle}>AI 文案<span className={styles.badge}>AI 生成</span></div>
          <input className={styles.input} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="標題" />
          <textarea className={styles.textarea} rows={4} value={body} onChange={(e) => setBody(e.target.value)} placeholder="內文" />

          {/* TODO(api): publish — no backend; button is a placeholder */}
          <button type="button" className={styles.publishBtn} disabled>發布（後端尚未提供）</button>
        </section>
      </div>
    </div>
  );
}
```

- [ ] **Step 4: 寫 `ExportPage.module.css`**

```css
.page { height: 100vh; display: flex; flex-direction: column; overflow: hidden; background: var(--bg); }
.bar { height: var(--topbar-h); flex: none; display: flex; align-items: center; gap: 14px; padding: 0 18px; border-bottom: 1px solid var(--line); background: var(--panel); }
.back { background: transparent; border: 1px solid var(--border-control); color: var(--text-2); border-radius: 8px; padding: 6px 12px; font-size: 13px; cursor: pointer; }
.back:hover { border-color: var(--accent-45); color: var(--text); }
.title { font-size: 14px; font-weight: 700; color: var(--accent); }

.body { flex: 1; display: flex; min-height: 0; overflow-y: auto; padding: 24px; gap: 24px; }

.previewCol { flex: none; display: flex; justify-content: center; }
.stageWrap { position: relative; height: 60vh; aspect-ratio: 9 / 16; border-radius: 14px; overflow: hidden; border: 2px solid var(--accent); }
.stage { width: 100%; height: 100%; }
.rendering {
  position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px;
  background: rgba(11, 13, 19, .55); backdrop-filter: blur(2px);
  color: var(--text-2); font-size: 13px;
}
.spinner { width: 32px; height: 32px; border-radius: 50%; border: 3px solid var(--accent-28); border-top-color: var(--accent); animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }

.publishCol { flex: 1; min-width: 0; max-width: 480px; display: flex; flex-direction: column; gap: 12px; }
.sectionTitle { font-size: 12px; font-weight: 700; letter-spacing: 1px; color: var(--text-4); display: flex; align-items: center; gap: 8px; }
.badge { font-size: 10px; color: var(--accent); border: 1px solid var(--accent-45); border-radius: 6px; padding: 1px 6px; }

.platforms { display: flex; flex-wrap: wrap; gap: 8px; }
.platform { background: var(--card); color: var(--text-2); border: 1px solid var(--line-soft); border-radius: 20px; padding: 7px 14px; font-size: 12.5px; cursor: pointer; }
.platform.on { background: var(--accent-18); color: var(--accent); border-color: var(--accent-45); }

.input, .textarea { width: 100%; background: var(--input-bg); color: var(--text); border: 1px solid var(--border-control); border-radius: 9px; padding: 10px 11px; font-size: 13px; box-sizing: border-box; }
.textarea { resize: vertical; }

.publishBtn { margin-top: 4px; background: var(--accent); color: var(--accent-on); border: none; border-radius: 9px; padding: 11px 0; font-size: 13px; font-weight: 700; cursor: pointer; }
.publishBtn:disabled { opacity: .5; cursor: default; }

.missing { padding: 24px; color: var(--text-2); }
```

- [ ] **Step 5: `App.tsx` — 加 route**

```tsx
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { BrowsePage } from "./pages/Browse/BrowsePage";
import { EditorPage } from "./pages/Editor/EditorPage";
import { ExportPage } from "./pages/Export/ExportPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<BrowsePage />} />
        <Route path="/editor/:sessionId/:clipId" element={<EditorPage />} />
        <Route path="/export/:sessionId/:clipId" element={<ExportPage />} />
      </Routes>
    </BrowserRouter>
  );
}
```

- [ ] **Step 6: 型別與建置檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 7: Commit**

```bash
git add web/src/pages/Export web/src/App.tsx web/src/pages/Editor/EditorPage.tsx web/src/pages/Editor/TopBar.tsx
git commit -m "feat(web): add the export page with platform picker and ai copy placeholders"
```

---

### Task 8: 收尾

**Files:**
- Modify: `docs/plans/backend-requests.md`（未進版控，給後端的說明稿）
- Modify: `README.md`

- [ ] **Step 1: `docs/plans/backend-requests.md` 補新需求**

在既有清單後加：
1. `POST /api/clips/{id}/generate-more` — 生成更多備選片段。
2. `POST /api/clips/{id}/recut { templateId }` — 依 AI 模版重新剪輯。
3. AI 模版目錄（編輯風格），目前 mock。
4. 輸出頁的渲染管線（成品 9:16 影片）。
5. 各平台發布 API ＋ AI 文案生成（標題/內文/hashtags）。

- [ ] **Step 2: `README.md` 前端段落更新**

補一句 v3：新增輸出頁（`/export/...`）、樣式頁四子分頁（快速/自訂/花字/位置）、文字支援粗體/斜體/刪除線/底色與逐字選取套色；需後端契約者見 `docs/plans/backend-requests.md`。

- [ ] **Step 3: 全面檢查**

Run: `cd web && npx tsc --noEmit && npm run build`
Expected: 0 error。

- [ ] **Step 4: Commit**

```bash
git add README.md
git commit -m "docs: describe the v3 editor and export page"
```

---

## 完成條件（使用者在瀏覽器手動驗證）

1. 頂欄返回鍵 → 回入口頁；輸出頁「返回編輯」→ 回剪輯台。
2. 某軌按 `+` → 新軌出現在該軌**正下方**，不是最底。
3. 左欄：備選片段清單、「生成更多片段」、AI 模版可選、「AI 重新編輯」選模版後可按（皆顯示「後端尚未提供」）。
4. 放大框 → 不被任何父層裁切，Esc／點外部可關。
5. 逐字稿分頁只能改字（無重點字 UI）；點列選中該塊。
6. 樣式頁四子分頁可切；快速分頁：粗體/斜體/刪除線、字幕四預設、顏色；**選取文字框裡的字再套 → 只有那幾個字變**；未選 → 整句變；「套用到整軌」有效；預覽即時反映（含底色）。
7. 頂欄「完成·輸出」→ 到輸出頁；平台可多選、文案可編輯、渲染中佔位顯示。
8. 1280 / 1440 / 1680 三寬度不爆版、無水平捲軸。
9. Console 無 error。
