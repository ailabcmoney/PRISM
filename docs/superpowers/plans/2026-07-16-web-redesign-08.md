# web-redesign-08 · Browse selection persistence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Persist the entry page's streamer/session selection in the URL query so it survives navigating to the editor/export pages and back (and a full page refresh).

**Architecture:** `BrowsePage` currently holds `streamer`/`session` in local `useState`, which is destroyed when the page unmounts on navigation. Move that selection into the URL query (`?streamer=<id>&session=<id>`) via `useSearchParams`, making the URL the single source of truth. Only `BrowsePage.tsx` changes; every child component keeps its existing props (they already take an id `selectedId` or a full object).

**Tech Stack:** React 18 + TypeScript + Vite + react-router-dom (`useSearchParams`) + CSS Modules.

## Global Constraints

- Scope is `web/` only; do not touch `backend/`.
- Code comments in English; reply/commit description language per `CONTRIBUTING.md` (commit descriptions in English).
- No new third-party dependency (`useSearchParams` is already provided by the installed `react-router-dom`).
- No frontend test framework exists — verify with `npx tsc --noEmit`, `npm run build`, and manual browser checks. Per CLAUDE.md, do not claim done without seeing the rendered result in a browser.
- Restore scope: streamer + session only. The viewer drawer (`transcript`/`comments`/`stream`) and scroll position stay transient (local `useState`).
- Write query updates with `replace: true` so selection clicks do not pollude browser history.

---

### Task 1: Drive BrowsePage selection from the URL query

**Files:**
- Modify: `web/src/pages/Browse/BrowsePage.tsx` (full rewrite of the component body; imports + selection state + the two `onSelect` handlers + the three prop sites that read `streamer`/`session`).

**Interfaces (unchanged — do NOT edit these child files):**
- `StreamerList`: `Props = { selectedId: string | null; onSelect: (s: Streamer) => void }` (fetches its own list; highlights by `selectedId`).
- `SessionList`: `Props = { sessions: Session[]; selectedId: string | null; onSelect: (s: Session) => void }`.
- `SourceDrawer`: `Props = { kind: "transcript" | "comments"; session: Session; onClose: () => void }` (uses `session.id` + `session.title`).
- `FullStreamModal`: `Props = { session: Session; onClose: () => void }` (uses `session.id` + `session.title`).
- `useSessions(streamerId: string | null)` / `useClips(clipSessionId: string | null)` from `../../data/useBrowse` — both return `{ data }` and treat `null` as "fetch nothing" (`data` = `[]`).
- `useSearchParams()` from `react-router-dom` returns `[URLSearchParams, (init, opts?) => void]`; `.get(key)` returns `string | null`; the setter accepts a `Record<string, string>` and an options object `{ replace?: boolean }`.

- [ ] **Step 1: Read the current file to confirm the starting point**

Run: `sed -n '1,99p' web/src/pages/Browse/BrowsePage.tsx`
Expected: the component holds `const [streamer, setStreamer] = useState<Streamer | null>(null)` and `const [session, setSession] = useState<Session | null>(null)`, and renders `StreamerList` / `SessionList` / `ClipList` / `SourceDrawer` / `FullStreamModal`. This is what Step 2 replaces.

- [ ] **Step 2: Rewrite `BrowsePage.tsx` to source selection from the URL query**

Replace the entire contents of `web/src/pages/Browse/BrowsePage.tsx` with:

```tsx
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import type { Session, Streamer } from "../../types";
import { useSessions, useClips } from "../../data/useBrowse";
import { logout } from "../../auth/auth";
import { StreamerList } from "./StreamerList";
import { SessionList } from "./SessionList";
import { ClipList } from "./ClipList";
import { SourceDrawer } from "./SourceDrawer";
import { FullStreamModal } from "./FullStreamModal";
import styles from "./BrowsePage.module.css";

export function BrowsePage() {
  const navigate = useNavigate();
  // Selection lives in the URL (?streamer=<id>&session=<id>) so it survives navigating to the
  // editor/export pages and back (navigate(-1) returns to this exact URL) and a full refresh.
  const [searchParams, setSearchParams] = useSearchParams();
  const streamerId = searchParams.get("streamer");
  const sessionId = searchParams.get("session");
  const [viewer, setViewer] = useState<"transcript" | "comments" | "stream" | null>(null);

  const sessions = useSessions(streamerId).data;
  // Resolve the full session object from the fetched list; SourceDrawer / FullStreamModal need
  // its title. Null while the list is still loading, or when the id no longer matches a session.
  const session = sessions.find((s) => s.id === sessionId) ?? null;
  const clips = useClips(session?.id ?? null).data;

  function selectStreamer(s: Streamer) {
    // Picking a streamer drops any session carried over from another streamer.
    setSearchParams({ streamer: s.id }, { replace: true });
  }

  function selectSession(s: Session) {
    const next: Record<string, string> = { session: s.id };
    if (streamerId) next.streamer = streamerId;
    setSearchParams(next, { replace: true });
  }

  return (
    <div className={styles.page}>
      <header className={styles.topbar}>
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

      <div className={styles.cols}>
        <aside className={styles.colStreamers}>
          <div className={styles.colHead}>主播</div>
          <div className={styles.scroll}>
            <StreamerList selectedId={streamerId} onSelect={selectStreamer} />
          </div>
        </aside>

        <aside className={styles.colSessions}>
          <div className={styles.colHead}>直播原檔</div>
          <div className={styles.scroll}>
            {streamerId ? (
              <SessionList sessions={sessions} selectedId={sessionId} onSelect={selectSession} />
            ) : (
              <p className={styles.empty}>先在左側選一位主播</p>
            )}
          </div>
        </aside>

        <section className={styles.colClips}>
          <div className={styles.colHead}>備選影片</div>
          <div className={styles.sourceBar}>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("transcript")}>查看逐字稿</button>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("comments")}>查看留言紀錄</button>
            <button type="button" className={styles.sourceBtn} disabled={!session} onClick={() => setViewer("stream")}>查看完整直播</button>
          </div>
          <div className={styles.scroll}>
            {session ? (
              <ClipList clips={clips} />
            ) : (
              <p className={styles.empty}>選一場直播，看 AI 產出的備選影片</p>
            )}
          </div>
        </section>
      </div>

      {viewer && session && viewer !== "stream" && (
        <SourceDrawer kind={viewer} session={session} onClose={() => setViewer(null)} />
      )}
      {viewer === "stream" && session && (
        <FullStreamModal session={session} onClose={() => setViewer(null)} />
      )}
    </div>
  );
}
```

Notes on what changed vs. the original (all inside this one file):
- `useState` for `streamer`/`session` is gone; `streamerId`/`sessionId` are read from `searchParams`. `viewer` stays local `useState`.
- `session` is derived from the fetched `sessions` list by id (needed because `SourceDrawer`/`FullStreamModal` use `session.title`).
- `selectStreamer` writes `{ streamer }` only (clears session); `selectSession` writes `{ streamer, session }`; both use `replace: true`.
- Prop sites now read `streamerId` (session-column gate + `StreamerList selectedId`) and `sessionId` (`SessionList selectedId`). The `session` object still gates the clip column, the source-bar buttons, and the drawers/modal.

- [ ] **Step 3: Type-check**

Run: `cd web && npx tsc --noEmit`
Expected: 0 errors. (If it complains that `kind={viewer}` is not narrowed to `"transcript" | "comments"`, confirm the surrounding condition is exactly `viewer && session && viewer !== "stream"` — that narrowing was present in the original and must be preserved.)

- [ ] **Step 4: Build**

Run: `cd web && npm run build`
Expected: build succeeds, 0 errors.

- [ ] **Step 5: Browser verification (start the dev server if not already running)**

If no dev server is up, start it pointed at the deployed backend (it has real streamers/sessions):
`cd web && PRISM_API_TARGET=https://d12m0pzhm8b2wp.cloudfront.net npm run dev`

Then in the browser (hard-refresh first), verify all four scenarios:
1. Pick a streamer + a session → the URL becomes `/?streamer=<id>&session=<id>` and the 備選影片 list shows. Open a clip → 專業編輯 (or 簡易編輯 / 發布). Press the editor's back button → you land back on the entry page with the **same streamer + session still selected** and the clip list still shown.
2. Repeat, but while on the editor page do a **full page refresh**, then press back (or just open `/?streamer=<id>&session=<id>` directly) → selection is restored.
3. With a streamer + session selected, pick a **different streamer** → the session selection clears (session column returns to unselected; clip column shows "選一場直播…").
4. Manually edit the URL's `session` to a non-existent id → no crash; the clip column shows "選一場直播…".

Record: which streamer/session you used and that all four passed.

- [ ] **Step 6: Commit**

```bash
git add web/src/pages/Browse/BrowsePage.tsx
git commit -m "fix(web): persist entry-page streamer/session selection in the URL

BrowsePage held the selection in local useState, so navigating to the
editor/export pages unmounted it and returning (navigate(-1)) reset the
selection to empty. Source streamer/session from the URL query
(?streamer&session) via useSearchParams so it survives back-navigation and
full refresh; the session object is resolved from the fetched list by id.

Co-Authored-By: Claude Opus 4.8 (1M context) <noreply@anthropic.com>"
```

---

## Self-Review

**1. Spec coverage:**
- URL query as single source of truth (`?streamer&session`) → Task 1 Step 2. ✓
- `replace: true` on writes → Step 2 (`selectStreamer`/`selectSession`). ✓
- session resolved from list by id → Step 2 (`sessions.find`). ✓
- streamer needs only id (StreamerList works off `selectedId`) → Step 2 (`StreamerList selectedId={streamerId}`). ✓
- Only `BrowsePage.tsx` changes; children untouched → Files + Interfaces blocks. ✓
- `viewer` stays local → Step 2 (kept as `useState`). ✓
- Edge cases (stale session id, invalid streamer id, streamer switch clears session, back, refresh) → Step 5 scenarios 1–4. ✓
- No new dependency → Global Constraints. ✓

**2. Placeholder scan:** No TBD/TODO; the full file contents are in Step 2; commands and expected outputs are concrete. ✓

**3. Type consistency:** `streamerId`/`sessionId` are `string | null` (from `searchParams.get`), matching `StreamerList`/`SessionList` `selectedId: string | null`. `selectStreamer(s: Streamer)` / `selectSession(s: Session)` match the child `onSelect` signatures. `session` is `Session | null`, matching `SourceDrawer`/`FullStreamModal` (rendered only when truthy) and the `!session` disabled guards. ✓
