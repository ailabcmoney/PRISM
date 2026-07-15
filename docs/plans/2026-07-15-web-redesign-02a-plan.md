# Web Redesign 02a：登入、後台檢視器、備選片卡與詳情 modal Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 依 `docs/plans/2026-07-15-web-redesign-02-design.md` 實作第一組：假登入／登出、後台三個 session 檢視器（逐字稿/留言 drawer ＋ 完整直播 modal）、備選片卡擴充（tags／選擇原因／下載）、點卡的詳情 modal（發布／簡易編輯／專業編輯）。

**Architecture:** 假登入用 `sessionStorage` 旗標 ＋ `RequireAuth` route guard。後台 BrowsePage 加登出、檢視器工具列、詳情 modal。逐字稿/留言用本地 mock（標 `TODO(api)`），完整直播用既有的 `sourceUrl` 真來源。備選片卡的 tags/reason 為 Clip 的選填欄位（後端未回傳前以 fallback 呈現）。

**Tech Stack:** 既有 Vite + React 18 + TypeScript + react-router-dom + CSS Modules。不新增套件。

## Global Constraints

- 依 `docs/plans/2026-07-15-web-redesign-02-design.md`；衝突時以 spec 為準。分支 `feat/web-redesign-02`。
- 程式碼註解英文；commit message 英文、Conventional Commits。
- 不改 `backend/`、不新增第三方套件、不寫自動化測試。
- 色值只用 `web/src/styles/tokens.css` 的 CSS variables。
- 影像／icon 用純 SVG 或既有佔位，不得用 emoji 當 icon。
- 假文中文。
- 每個 task 以 `cd web && npx tsc --noEmit && npm run build` 收尾，必須 0 error。
- 後端未提供的資料一律 `// TODO(api): ...` ＋ 本地 mock 佔位，不假造成功行為。
- 登入為**假驗證**：任意輸入即登入，不做任何驗證。

---

### Task 1: 假登入、route guard、登出

**Files:**
- Create: `web/src/auth/auth.ts`, `web/src/auth/RequireAuth.tsx`
- Create: `web/src/pages/Login/LoginPage.tsx`, `web/src/pages/Login/LoginPage.module.css`
- Modify: `web/src/App.tsx`
- Modify: `web/src/pages/Browse/BrowsePage.tsx`, `web/src/pages/Browse/BrowsePage.module.css`

**Interfaces:**
- Produces：`isAuthed()` / `login()` / `logout()`（`auth.ts`）；`<RequireAuth>`（guard）；`/login` route

- [ ] **Step 1: `web/src/auth/auth.ts`**

```ts
// Fake auth for the redesign: any login succeeds, gated only by a sessionStorage flag.
// TODO(api): replace with a real session/token check once auth lands.
const KEY = "prism-auth";

export const isAuthed = () => sessionStorage.getItem(KEY) === "1";
export const login = () => sessionStorage.setItem(KEY, "1");
export const logout = () => sessionStorage.removeItem(KEY);
```

- [ ] **Step 2: `web/src/auth/RequireAuth.tsx`**

```tsx
import type { ReactNode } from "react";
import { Navigate } from "react-router-dom";
import { isAuthed } from "./auth";

/** Redirects to /login when the fake-auth flag is absent. */
export function RequireAuth({ children }: { children: ReactNode }) {
  return isAuthed() ? <>{children}</> : <Navigate to="/login" replace />;
}
```

- [ ] **Step 3: `web/src/pages/Login/LoginPage.tsx`**

```tsx
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { login } from "../../auth/auth";
import styles from "./LoginPage.module.css";

export function LoginPage() {
  const navigate = useNavigate();
  const [account, setAccount] = useState("");
  const [password, setPassword] = useState("");

  function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    // Fake auth: no validation — any input logs in.
    login();
    navigate("/", { replace: true });
  }

  return (
    <div className={styles.page}>
      <form className={styles.card} onSubmit={onSubmit}>
        <div className={styles.brand}>PRISM 後台管理</div>
        <label className={styles.field}>
          <span>帳號</span>
          <input className={styles.input} value={account} onChange={(e) => setAccount(e.target.value)} placeholder="輸入帳號" />
        </label>
        <label className={styles.field}>
          <span>密碼</span>
          <input className={styles.input} type="password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="輸入密碼" />
        </label>
        <button type="submit" className={styles.submit}>登入</button>
        <div className={styles.hint}>示範環境：任意帳號密碼皆可登入</div>
      </form>
    </div>
  );
}
```

- [ ] **Step 4: `web/src/pages/Login/LoginPage.module.css`**

```css
.page { height: 100vh; display: grid; place-items: center; background: radial-gradient(120% 90% at 50% 0%, #111420, var(--bg)); }
.card { width: 320px; display: flex; flex-direction: column; gap: 14px; padding: 28px 26px; border-radius: 16px; background: var(--panel); border: 1px solid var(--line); }
.brand { font-size: 18px; font-weight: 900; color: var(--accent); text-align: center; margin-bottom: 4px; }
.field { display: flex; flex-direction: column; gap: 6px; font-size: 12px; color: var(--text-3); }
.input { background: var(--input-bg); color: var(--text); border: 1px solid var(--border-control); border-radius: 9px; padding: 10px 11px; font-size: 13px; }
.input:focus { outline: none; border-color: var(--accent-45); }
.submit { margin-top: 6px; background: var(--accent); color: var(--accent-on); border: none; border-radius: 9px; padding: 11px 0; font-size: 14px; font-weight: 700; cursor: pointer; }
.hint { font-size: 11px; color: var(--text-4); text-align: center; }
```

- [ ] **Step 5: `App.tsx` — 加 /login 與 guard**

```tsx
import { BrowserRouter, Routes, Route } from "react-router-dom";
import { CatalogsProvider } from "./data/catalogs";
import { RequireAuth } from "./auth/RequireAuth";
import { LoginPage } from "./pages/Login/LoginPage";
import { BrowsePage } from "./pages/Browse/BrowsePage";
import { EditorPage } from "./pages/Editor/EditorPage";
import { ExportPage } from "./pages/Export/ExportPage";

export function App() {
  return (
    <BrowserRouter>
      <CatalogsProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<RequireAuth><BrowsePage /></RequireAuth>} />
          <Route path="/editor/:sessionId/:clipId" element={<RequireAuth><EditorPage /></RequireAuth>} />
          <Route path="/export/:sessionId/:clipId" element={<RequireAuth><ExportPage /></RequireAuth>} />
        </Routes>
      </CatalogsProvider>
    </BrowserRouter>
  );
}
```

（Task 4-of-plan-02b 會再加 `/simple-editor` route，屆時一併包 `RequireAuth`。）

- [ ] **Step 6: `BrowsePage.tsx` — 頂欄右上登出 icon**

`import { useNavigate } from "react-router-dom";` 與 `import { logout } from "../../auth/auth";`。
把 `<header className={styles.topbar}>` 改成：

```tsx
      <header className={styles.topbar}>
        <div>
          <div className={styles.title}>後台管理</div>
          <div className={styles.subtitle}>選擇主播 · 直播場次 · 備選影片</div>
        </div>
        <button
          type="button"
          className={styles.logout}
          title="登出"
          onClick={() => { logout(); navigate("/login", { replace: true }); }}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4M10 17l5-5-5-5M15 12H3" />
          </svg>
        </button>
      </header>
```

（`BrowsePage` 內加 `const navigate = useNavigate();`。）

- [ ] **Step 7: `BrowsePage.module.css` — topbar/logout**

`.topbar` 加 `justify-content: space-between; align-items: center;`（若原本沒有）。新增：

```css
.logout {
  display: grid; place-items: center; width: 34px; height: 34px; flex: none;
  border-radius: 9px; background: transparent; color: var(--text-3);
  border: 1px solid var(--border-control); cursor: pointer;
}
.logout:hover { border-color: var(--accent-45); color: var(--text); }
```

- [ ] **Step 8: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/auth web/src/pages/Login web/src/App.tsx web/src/pages/Browse/BrowsePage.tsx web/src/pages/Browse/BrowsePage.module.css
git commit -m "feat(web): fake login, route guard and logout"
```

---

### Task 2: 備選片卡擴充（tags／選擇原因／下載）

**Files:**
- Modify: `web/src/types/index.ts`（`Clip` 加選填 `tags` / `reason`）
- Modify: `web/src/pages/Browse/ClipList.tsx`, `web/src/pages/Browse/ClipList.module.css`

**Interfaces:**
- Consumes：`Clip`
- Produces：卡片顯示 tags chips ＋ 選擇原因（100 字可展開）＋ 下載 icon

- [ ] **Step 1: `types/index.ts` — Clip 加選填欄位**

在 `Clip` 型別內加（放在 `title` 附近）：

```ts
  // TODO(api): backend to add these on /api/sessions/{id}/clips
  tags?: string[]; // AI-generated tags
  reason?: string; // AI selection reason
```

- [ ] **Step 2: `ClipList.tsx` — 卡片加 tags/reason/下載**

改寫卡片（每張卡多 tags、reason 展開、下載 icon；卡片主體點擊改為開 modal —— 但 modal 在 Task 4，
本 task 先維持導向專業編輯，Task 4 再換成開 modal）：

```tsx
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import type { Clip } from "../../types";
import { VideoPlaceholder } from "../../components/VideoPlaceholder";
import { fmtClock } from "../../lib/format";
import styles from "./ClipList.module.css";

type Props = { clips: Clip[] };

const REASON_LIMIT = 100;

export function ClipList({ clips }: Props) {
  const navigate = useNavigate();
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const toggle = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });

  return (
    <div className={styles.grid}>
      {clips.map((c) => {
        const total = c.segments.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0);
        const topScore = Math.max(...c.segments.map((s) => s.score));
        const tags = c.tags ?? [];
        const reason = c.reason ?? "";
        const isOpen = expanded.has(c.id);
        const longReason = reason.length > REASON_LIMIT;
        const shownReason = isOpen || !longReason ? reason : reason.slice(0, REASON_LIMIT) + "…";
        return (
          <div key={c.id} className={styles.card}>
            <button type="button" className={styles.preview} onClick={() => navigate(`/editor/${c.sessionId}/${c.id}`)}>
              <VideoPlaceholder ratio="9/16" />
              {/* TODO(api): download the rendered clip once the file URL is available */}
              <span className={styles.download} role="button" title="下載" onClick={(e) => e.stopPropagation()}>
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                  <path d="M12 3v12m0 0l-4-4m4 4l4-4M5 21h14" />
                </svg>
              </span>
            </button>
            <div className={styles.body}>
              <div className={styles.title}>{c.title}</div>
              <div className={styles.chips}>
                <span className={styles.chip}>⏱ {fmtClock(total)}</span>
                <span className={styles.chip}>✂ {c.segments.length} 段</span>
                <span className={`${styles.chip} ${styles.chipScore}`}>
                  <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                    <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
                  </svg>
                  {topScore}
                </span>
              </div>
              {/* TODO(api): tags come from the clip API */}
              {tags.length > 0 && (
                <div className={styles.tags}>
                  {tags.map((t) => <span key={t} className={styles.tag}>{t}</span>)}
                </div>
              )}
              {/* TODO(api): reason comes from the clip API */}
              {reason && (
                <div className={styles.reason}>
                  <span className={styles.reasonLabel}>選擇原因</span>
                  <p className={styles.reasonText}>{shownReason}</p>
                  {longReason && (
                    <button type="button" className={styles.reasonToggle} onClick={() => toggle(c.id)}>
                      {isOpen ? "隱藏" : "查看全部"}
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
```

- [ ] **Step 3: `ClipList.module.css` — tags/reason/download 樣式**

`.card` 由 `<button>` 改為容器，新增：

```css
.preview { position: relative; display: block; width: 100%; padding: 0; border: none; background: none; cursor: pointer; }
.download { position: absolute; top: 8px; right: 8px; display: grid; place-items: center; width: 30px; height: 30px; border-radius: 8px; background: rgba(0,0,0,.55); backdrop-filter: blur(3px); color: #fff; }
.download:hover { background: var(--accent); }

.tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 8px; }
.tag { font-size: 10px; padding: 2px 7px; border-radius: 12px; background: var(--accent-16); color: var(--accent); border: 1px solid var(--accent-40); }

.reason { margin-top: 8px; }
.reasonLabel { font-size: 10px; font-weight: 700; letter-spacing: .5px; color: var(--text-4); }
.reasonText { margin: 4px 0 0; font-size: 11.5px; line-height: 1.5; color: var(--text-2); }
.reasonToggle { margin-top: 2px; background: none; border: none; color: var(--accent); font-size: 11px; cursor: pointer; padding: 0; }
```

（`.card:hover` 的 transform 移到 `.card:has(.preview:hover)` 或保留在 `.card` 上皆可；確保卡片仍有 hover 邊框。）

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。
（tags/reason 目前後端未回傳 → 卡片不顯示這兩塊，屬預期；mock 可在瀏覽器驗證時暫時塞值確認樣式。）

```bash
git add web/src/types/index.ts web/src/pages/Browse/ClipList.tsx web/src/pages/Browse/ClipList.module.css
git commit -m "feat(web): show ai tags, selection reason and download on clip cards"
```

---

### Task 3: session 檢視器（逐字稿/留言 drawer ＋ 完整直播 modal）

**Files:**
- Create: `web/src/pages/Browse/SourceDrawer.tsx`, `web/src/pages/Browse/SourceDrawer.module.css`
- Create: `web/src/pages/Browse/FullStreamModal.tsx`, `web/src/pages/Browse/FullStreamModal.module.css`
- Create: `web/src/data/useSourceViews.ts`（mock 逐字稿/留言）
- Modify: `web/src/pages/Browse/BrowsePage.tsx`, `web/src/pages/Browse/BrowsePage.module.css`

**Interfaces:**
- Consumes：`sourceUrl`（`lib/api`）、`Session`
- Produces：`<SourceDrawer kind session onClose />`、`<FullStreamModal session onClose />`、`useTranscript` / `useComments`

- [ ] **Step 1: `web/src/data/useSourceViews.ts`（mock）**

```ts
// TODO(api): GET /api/sessions/{id}/transcript and /api/sessions/{id}/comments.
// Local mock until those endpoints exist — shape mirrors the intended response.
export type Sentence = { start: number; end: number; text: string };
export type CommentEvent = { t: number; type: "chat" | "gift"; user: string; text: string; value?: number };

const MOCK_TRANSCRIPT: Sentence[] = [
  { start: 5, end: 8, text: "大家晚安，今天是週五深夜雜談抽獎場" },
  { start: 8, end: 12, text: "先來看看今天要抽什麼獎品" },
  { start: 30, end: 34, text: "這什麼超巨額抖內啦？！我真的不敢相信" },
  { start: 62, end: 66, text: "不是我真的手在抖你們看" },
  { start: 90, end: 95, text: "今天就是要寵粉懂不懂，全部都給我留下來" },
];

const MOCK_COMMENTS: CommentEvent[] = [
  { t: 30, type: "gift", user: "阿哲_大戶", text: "火箭 ×10", value: 3000 },
  { t: 31, type: "chat", user: "嵐嵐", text: "太真實了吧哈哈哈" },
  { t: 62, type: "chat", user: "小綿羊", text: "主播最棒！！！" },
  { t: 90, type: "gift", user: "老粉阿明", text: "城堡 ×1", value: 5000 },
  { t: 95, type: "chat", user: "新來的", text: "已追蹤＋開鈴鐺" },
];

export const useTranscript = (_sessionId: string | null): Sentence[] => MOCK_TRANSCRIPT;
export const useComments = (_sessionId: string | null): CommentEvent[] => MOCK_COMMENTS;
```

- [ ] **Step 2: `SourceDrawer.tsx`（逐字稿/留言共用，右側滑出）**

```tsx
import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { Session } from "../../types";
import { fmtClock } from "../../lib/format";
import { useComments, useTranscript } from "../../data/useSourceViews";
import styles from "./SourceDrawer.module.css";

type Props = { kind: "transcript" | "comments"; session: Session; onClose: () => void };

export function SourceDrawer({ kind, session, onClose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const transcript = useTranscript(session.id);
  const comments = useComments(session.id);

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <aside className={styles.drawer} onClick={(e) => e.stopPropagation()}>
        <div className={styles.head}>
          <span>{kind === "transcript" ? "逐字稿" : "留言紀錄"} · {session.title}</span>
          <button type="button" className={styles.close} onClick={onClose}>✕</button>
        </div>
        <div className={styles.body}>
          {kind === "transcript"
            ? transcript.map((s, i) => (
                <div key={i} className={styles.row}>
                  <span className={styles.time}>{fmtClock(s.start)}</span>
                  <span className={styles.text}>{s.text}</span>
                </div>
              ))
            : comments.map((c, i) => (
                <div key={i} className={styles.row}>
                  <span className={styles.time}>{fmtClock(c.t)}</span>
                  <span className={styles.user}>{c.user}</span>
                  <span className={styles.text}>
                    {c.text}{c.type === "gift" && c.value ? `（${c.value}）` : ""}
                  </span>
                </div>
              ))}
        </div>
      </aside>
    </div>,
    document.body,
  );
}
```

- [ ] **Step 3: `SourceDrawer.module.css`**

```css
.overlay { position: fixed; inset: 0; background: var(--overlay, rgba(10,14,24,.72)); z-index: 50; display: flex; justify-content: flex-end; }
.drawer { width: 380px; max-width: 90vw; height: 100%; background: var(--panel); border-left: 1px solid var(--line); display: flex; flex-direction: column; }
.head { flex: none; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 14px 16px; border-bottom: 1px solid var(--line); font-size: 13px; font-weight: 700; color: var(--text); }
.close { background: transparent; border: none; color: var(--text-3); font-size: 15px; cursor: pointer; }
.body { flex: 1; overflow-y: auto; padding: 8px 12px; }
.row { display: flex; gap: 8px; align-items: baseline; padding: 7px 4px; border-bottom: 1px solid var(--line-thin); font-size: 12.5px; }
.time { font-family: var(--font-mono); font-size: 10.5px; color: var(--text-4); flex: none; }
.user { color: var(--chat-user); font-weight: 700; flex: none; }
.text { color: var(--text-2); }
```

- [ ] **Step 4: `FullStreamModal.tsx`（真來源影片）**

```tsx
import { useEffect } from "react";
import { createPortal } from "react-dom";
import type { Session } from "../../types";
import { sourceUrl } from "../../lib/api";
import styles from "./FullStreamModal.module.css";

type Props = { session: Session; onClose: () => void };

export function FullStreamModal({ session, onClose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <button type="button" className={styles.close} onClick={onClose}>✕</button>
      <div className={styles.body} onClick={(e) => e.stopPropagation()}>
        <div className={styles.title}>{session.title}</div>
        {/* Real source stream is already served by the backend. */}
        <video className={styles.video} src={sourceUrl(session.id)} controls preload="metadata" />
      </div>
    </div>,
    document.body,
  );
}
```

- [ ] **Step 5: `FullStreamModal.module.css`**

```css
.overlay { position: fixed; inset: 0; background: var(--overlay, rgba(10,14,24,.82)); z-index: 50; display: grid; place-items: center; }
.close { position: absolute; top: 16px; right: 18px; background: transparent; border: none; color: #fff; font-size: 20px; cursor: pointer; }
.body { width: min(80vw, 900px); display: flex; flex-direction: column; gap: 12px; }
.title { font-size: 14px; font-weight: 700; color: var(--text); }
.video { width: 100%; max-height: 78vh; border-radius: 12px; background: #000; border: 1px solid var(--line); }
```

- [ ] **Step 6: `BrowsePage.tsx` — 備選影片欄上方工具列**

在 `<section className={styles.colClips}>` 內、`colHead` 之後，`scroll` 之前插入工具列（只在選了場次時可用）：

```tsx
        <section className={styles.colClips}>
          <div className={styles.colHead}>備選影片</div>
          <div className={styles.sourceBar}>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("transcript")}>查看逐字稿</button>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("comments")}>查看留言紀錄</button>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("stream")}>查看完整直播</button>
          </div>
          <div className={styles.scroll}>
            {session ? <ClipList clips={clips} /> : <p className={styles.empty}>選一場直播，看 AI 產出的備選影片</p>}
          </div>
        </section>
```

`BrowsePage` 加 state 與渲染：

```tsx
  const [viewer, setViewer] = useState<"transcript" | "comments" | "stream" | null>(null);
  // ...在 return 的最外層 div 內尾端：
  {viewer && session && viewer !== "stream" && (
    <SourceDrawer kind={viewer} session={session} onClose={() => setViewer(null)} />
  )}
  {viewer === "stream" && session && (
    <FullStreamModal session={session} onClose={() => setViewer(null)} />
  )}
```

import `SourceDrawer`、`FullStreamModal`。

- [ ] **Step 7: `BrowsePage.module.css` — sourceBar**

```css
.sourceBar { display: flex; gap: 8px; padding: 0 18px 10px; flex-wrap: wrap; }
.sourceBtn { background: var(--card); color: var(--text-2); border: 1px solid var(--border-control); border-radius: 8px; padding: 6px 11px; font-size: 12px; cursor: pointer; }
.sourceBtn:hover:not(:disabled) { border-color: var(--accent-45); color: var(--text); }
.sourceBtn:disabled { opacity: .45; cursor: default; }
```

- [ ] **Step 8: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/Browse/SourceDrawer.tsx web/src/pages/Browse/SourceDrawer.module.css web/src/pages/Browse/FullStreamModal.tsx web/src/pages/Browse/FullStreamModal.module.css web/src/data/useSourceViews.ts web/src/pages/Browse/BrowsePage.tsx web/src/pages/Browse/BrowsePage.module.css
git commit -m "feat(web): session transcript/comment drawers and full-stream modal"
```

---

### Task 4: 備選片詳情 modal（點卡 → 預覽＋發布/簡易/專業）

**Files:**
- Create: `web/src/pages/Browse/ClipActionModal.tsx`, `web/src/pages/Browse/ClipActionModal.module.css`
- Modify: `web/src/pages/Browse/ClipList.tsx`

**Interfaces:**
- Consumes：`Clip`、`videoUrl`（`lib/api`）
- Produces：`<ClipActionModal clip onClose />`

- [ ] **Step 1: `ClipActionModal.tsx`**

左預覽（用成品影片 `videoUrl(clip.id)`），右三動作。

```tsx
import { useEffect } from "react";
import { createPortal } from "react-dom";
import { useNavigate } from "react-router-dom";
import type { Clip } from "../../types";
import { videoUrl } from "../../lib/api";
import styles from "./ClipActionModal.module.css";

type Props = { clip: Clip; onClose: () => void };

export function ClipActionModal({ clip, onClose }: Props) {
  const navigate = useNavigate();
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const go = (path: string) => { onClose(); navigate(path); };

  return createPortal(
    <div className={styles.overlay} onClick={onClose}>
      <div className={styles.body} onClick={(e) => e.stopPropagation()}>
        <div className={styles.previewCol}>
          {/* Rendered clip preview (real backend video). */}
          <video className={styles.video} src={videoUrl(clip.id)} controls preload="metadata" />
        </div>
        <div className={styles.actionCol}>
          <div className={styles.clipTitle}>{clip.title}</div>
          <button type="button" className={styles.primary} onClick={() => go(`/export/${clip.sessionId}/${clip.id}`)}>發布</button>
          <button type="button" className={styles.action} onClick={() => go(`/simple-editor/${clip.sessionId}/${clip.id}`)}>簡易編輯</button>
          <button type="button" className={styles.action} onClick={() => go(`/editor/${clip.sessionId}/${clip.id}`)}>專業編輯</button>
          <button type="button" className={styles.close} onClick={onClose}>關閉</button>
        </div>
      </div>
    </div>,
    document.body,
  );
}
```

（`/simple-editor` route 在 plan 02b 建立前，這顆按鈕會導向一個尚不存在的路徑 —— 在 02b 完成前它會是空白頁；可接受，因為兩份 plan 會接續完成。）

- [ ] **Step 2: `ClipActionModal.module.css`**

```css
.overlay { position: fixed; inset: 0; background: var(--overlay, rgba(10,14,24,.82)); z-index: 50; display: grid; place-items: center; }
.body { display: flex; gap: 24px; padding: 24px; background: var(--panel); border: 1px solid var(--line); border-radius: 16px; }
.previewCol { flex: none; }
.video { height: 66vh; aspect-ratio: 9 / 16; border-radius: 12px; background: #000; border: 1px solid var(--line); }
.actionCol { width: 240px; display: flex; flex-direction: column; gap: 10px; justify-content: center; }
.clipTitle { font-size: 15px; font-weight: 700; color: var(--text); margin-bottom: 8px; }
.primary { background: var(--accent); color: var(--accent-on); border: none; border-radius: 10px; padding: 12px 0; font-size: 14px; font-weight: 700; cursor: pointer; }
.action { background: var(--card); color: var(--text); border: 1px solid var(--border-control); border-radius: 10px; padding: 12px 0; font-size: 14px; cursor: pointer; }
.action:hover { border-color: var(--accent-45); }
.close { background: none; border: none; color: var(--text-4); font-size: 12px; cursor: pointer; margin-top: 4px; }
```

- [ ] **Step 3: `ClipList.tsx` — 點卡改成開 modal**

`ClipList` 加 `const [active, setActive] = useState<Clip | null>(null);`；把 `preview` 按鈕的
`onClick` 由 `navigate(...)` 改成 `setActive(c)`；在 grid 後渲染：

```tsx
{active && <ClipActionModal clip={active} onClose={() => setActive(null)} />}
```

import `ClipActionModal`。（下載 icon 的 `stopPropagation` 維持，不觸發開 modal。）

- [ ] **Step 4: 驗證與 Commit**

Run: `cd web && npx tsc --noEmit && npm run build` → 0 error。

```bash
git add web/src/pages/Browse/ClipActionModal.tsx web/src/pages/Browse/ClipActionModal.module.css web/src/pages/Browse/ClipList.tsx
git commit -m "feat(web): clip detail modal with publish/simple/pro edit actions"
```

---

## 完成條件（使用者在瀏覽器手動驗證）

1. 未登入直接開 `/` → 導去 `/login`；任意帳密按登入 → 進後台。
2. 後台右上登出 icon → 回 `/login`。
3. 備選影片欄上方三顆：查看逐字稿／留言紀錄 → 右側 drawer；查看完整直播 → modal 播放真來源。
4. 備選片卡顯示 tags（後端有回傳時）、選擇原因（>100 字可展開/隱藏）、下載 icon（hover）。
5. 點卡 → 全畫面 modal：左預覽、右發布／簡易編輯／專業編輯，導向正確；Esc/點外部關閉。
6. 1280/1440/1680 三寬度不爆版；Console 無 error。
