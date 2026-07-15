# PRISM 前端整合實作計畫（資料層接後端）

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 web 剪輯台的資料層從 mock 換成真後端 fetch，並接上輸出按鈕（存檔→render→下載），跑通 編輯→render→下載；**只動資料層、不動版面**。

**Architecture:** 加一層 fetch client + vite proxy；Browse／Editor／素材目錄改用 async hooks／context 取代 mock 的同步 import（JSX 不變）；輸出按鈕串 `PUT /clips/{id}` → `POST /render` → 輪詢 job → 下載 `/video`。後端只補一個 `GET /api/sessions/{id}`。

**Tech Stack:** React 18 + Vite 8 + react-router-dom 6（前端無測試框架 → 前端每個 task 以 `cd web && npm run build`（tsc 型別檢查 + vite build）為關卡，行為由最後的瀏覽器實走驗收）。後端 FastAPI + pytest。

**設計文件：** `docs/superpowers/specs/2026-07-15-prism-frontend-integration-design.md`
**前置：** 分支 `feat/frontend-integration`（已建、spec 已提交、已 rebase 到含 3b 的 main）。後端端點皆在（streamers/sessions/process/clips PUT/render/video/catalogs）。

## Global Constraints

- **不動版面／樣式／元件外觀**：只改「抓資料」的邏輯與既有輸出按鈕的行為；不新增 UI 元件（含分析按鈕、進度條、真縮圖、內嵌 `<video>`）。
- **前端一律相對路徑**（`/api/...`、`/assets/...`），由 vite dev proxy 轉發到 `http://localhost:8000`。
- **存檔時機**：只在按輸出時 `PUT`，不做逐次自動存。
- **分析後端 seed**，不做前端觸發。
- **前端不加測試框架**；後端新端點走既有 pytest。
- 型別以 `web/src/types/index.ts` 為準（已 camelCase、與後端契約對齊）。
- 靜態 UI 常數（`TEMPLATE_COLOR_TAGS`、`FILTER_FAMILY_LABEL`、`TRANSITIONS`）不是後端資料 → 保留成前端常數。

## File Structure

```
backend/
  api/routes/sessions.py   改：加 GET /api/sessions/{id} → Session
web/
  vite.config.ts           改：dev proxy /api /assets → :8000
  src/lib/api.ts           新：fetch client（getJSON/putJSON/postJSON/videoUrl）
  src/data/useBrowse.ts    新：useStreamers / useSessions / useClips
  src/data/catalogs.tsx    新：CatalogsProvider + useCatalogs()
  src/data/uiConstants.ts  新：TEMPLATE_COLOR_TAGS / FILTER_FAMILY_LABEL / TRANSITIONS
  src/data/useRenderExport.ts 新：exportClip（存檔→render→輪詢→下載）
  src/pages/Browse/BrowsePage.tsx     改：useSessions/useClips
  src/pages/Browse/StreamerList.tsx   改：useStreamers
  src/pages/Editor/state/useEditorState.ts  改：async 抓 session+clips + loading
  src/pages/Editor/EditorPage.tsx     改：loading 分支 + 包 CatalogsProvider + 接輸出
  src/pages/Editor/TopBar.tsx         改：onExport + 進度 label
  src/pages/Editor/inspector/{StickerTab,VfxTab,FilterTab,TemplatePicker}.tsx  改：useCatalogs
  src/pages/Editor/PreviewStage.tsx   改：useCatalogs 的 finders
  src/pages/Editor/timeline/TrackLane.tsx  改：useCatalogs 的 finders
scripts/
  seed_demo.py             新：建 streamer+session、跑 process，seed demo 資料
```

---

### Task 1: 後端補 `GET /api/sessions/{id}`

**Files:**
- Modify: `backend/api/routes/sessions.py`
- Modify: `tests/test_api_sessions.py`、`tests/test_contract_export.py`、`contracts/openapi/prism-backend-v1.json`

**Interfaces:**
- Produces: `GET /api/sessions/{session_id}` → `Session`（camelCase，不含 video_path/log_path）；未知 → 404

- [ ] **Step 1: 寫測試**

`tests/test_api_sessions.py` 追加（用既有 `api` / `create_session` fixture）：

```python
def test_get_single_session(api, create_session):
    client, repo, worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    r = client.get(f"/api/sessions/{sid}")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == sid
    assert "streamerId" in body and "durationSec" in body
    assert "videoPath" not in body  # 內部路徑不外洩


def test_get_unknown_session_is_404(api):
    client, *_ = api
    assert client.get("/api/sessions/nope").status_code == 404
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_sessions.py -k single_session -q`
Expected: FAIL（404，因為端點尚未存在）

- [ ] **Step 3: 實作端點**

`backend/api/routes/sessions.py` 檔首 import 補 `from backend.store.models import Session`。在 `get_clips` 之前（或之後）加：

```python
@router.get("/{session_id}", response_model=Session, response_model_by_alias=True)
def get_session(session_id: str, repo: Repo = Depends(get_repo)) -> Session:
    row = repo.get_session(session_id)
    if row is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    return Session(
        id=row.id,
        streamer_id=row.streamer_id,
        title=row.title,
        duration_sec=row.duration_sec,
        comment_count=row.comment_count,
        gift_count=row.gift_count,
        highlight_count=row.highlight_count,
    )
```

**注意路由順序**：`/{session_id}` 是較寬鬆的 path，要放在 `/{session_id}/clips`、`/{session_id}/source`、`/{session_id}/process` 這些更具體的路由**之後**不影響（FastAPI 依宣告順序 + 具體度比對；`/{session_id}` 不會吃掉 `/{session_id}/clips`，因為後者多一段）。放檔尾即可。

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_sessions.py -q`
Expected: 全過

- [ ] **Step 5: 重匯契約 + 契約測試**

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
```

`tests/test_contract_export.py` 的 `test_contract_has_the_2b_endpoints` 的 path 元組加一行 `"/api/sessions/{session_id}",`。

- [ ] **Step 6: 跑契約 + 全套**

Run: `uv run pytest tests/test_contract_export.py tests/test_api_sessions.py -q`
Expected: 全過

- [ ] **Step 7: Commit**

```bash
git add backend/api/routes/sessions.py tests/test_api_sessions.py tests/test_contract_export.py contracts/openapi/prism-backend-v1.json
git commit -m "feat(api): GET /api/sessions/{id} (single session metadata)

前端編輯台需要單支 session 的 title/durationSec；回公開 Session（不含內部路徑）。"
```

---

### Task 2: fetch client + vite proxy + npm 基線

**Files:**
- Create: `web/src/lib/api.ts`
- Modify: `web/vite.config.ts`

**Interfaces:**
- Produces:
  - `getJSON<T>(path: string): Promise<T>`
  - `putJSON<T>(path: string, body: unknown): Promise<T>`
  - `postJSON<T>(path: string, body?: unknown): Promise<T>`
  - `videoUrl(clipId: string): string`

- [ ] **Step 1: 建立 npm 基線（確認現況能 build）**

```bash
cd web && npm install && npm run build
```
Expected: build 成功（tsc + vite）。若現況就 build 不過，先記錄錯誤再處理 —— 後續每個前端 task 都靠這個關卡。

- [ ] **Step 2: 寫 fetch client**

```ts
// web/src/lib/api.ts
async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* 非 JSON 錯誤，用 statusText */
    }
    throw new Error(`${res.status} ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const getJSON = <T>(path: string) => req<T>(path);
export const putJSON = <T>(path: string, body: unknown) =>
  req<T>(path, { method: "PUT", body: JSON.stringify(body) });
export const postJSON = <T>(path: string, body?: unknown) =>
  req<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const videoUrl = (clipId: string) => `/api/clips/${clipId}/video`;
```

- [ ] **Step 3: 加 vite dev proxy**

`web/vite.config.ts` 改為：

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: true },
      "/assets": { target: "http://localhost:8000", changeOrigin: true },
    },
  },
});
```

- [ ] **Step 4: 型別檢查通過**

Run: `cd web && npm run build`
Expected: build 成功

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/api.ts web/vite.config.ts
git commit -m "feat(web): fetch client + vite dev proxy to backend

相對路徑 /api /assets 由 dev proxy 轉發到 :8000；api.ts 提供 getJSON/putJSON/postJSON/videoUrl。"
```

---

### Task 3: Browse 改吃真資料

**Files:**
- Create: `web/src/data/useBrowse.ts`
- Modify: `web/src/pages/Browse/BrowsePage.tsx`、`web/src/pages/Browse/StreamerList.tsx`

**Interfaces:**
- Consumes: Task 2 `getJSON`；`Streamer`/`Session`/`Clip`（`web/src/types`）
- Produces:
  - `useStreamers(): { data: Streamer[]; loading: boolean; error: string | null }`
  - `useSessions(streamerId: string | null): { data: Session[]; loading; error }`
  - `useClips(sessionId: string | null): { data: Clip[]; loading; error }`

- [ ] **Step 1: 寫 hooks**

```ts
// web/src/data/useBrowse.ts
import { useEffect, useState } from "react";
import type { Clip, Session, Streamer } from "../types";
import { getJSON } from "../lib/api";

type State<T> = { data: T; loading: boolean; error: string | null };

function useFetch<T>(path: string | null, empty: T): State<T> {
  const [state, setState] = useState<State<T>>({ data: empty, loading: path !== null, error: null });
  useEffect(() => {
    if (path === null) {
      setState({ data: empty, loading: false, error: null });
      return;
    }
    let alive = true;
    setState({ data: empty, loading: true, error: null });
    getJSON<T>(path)
      .then((data) => alive && setState({ data, loading: false, error: null }))
      .catch((e) => alive && setState({ data: empty, loading: false, error: String(e) }));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path]);
  return state;
}

export const useStreamers = () => useFetch<Streamer[]>("/api/streamers", []);
export const useSessions = (streamerId: string | null) =>
  useFetch<Session[]>(streamerId ? `/api/streamers/${streamerId}/sessions` : null, []);
export const useClips = (sessionId: string | null) =>
  useFetch<Clip[]>(sessionId ? `/api/sessions/${sessionId}/clips` : null, []);
```

- [ ] **Step 2: 換 BrowsePage 的資料來源**

`web/src/pages/Browse/BrowsePage.tsx`：把第 3 行 `import { clipsOf, sessionsOf } from "../../mock";` 刪掉，改成 `import { useSessions, useClips } from "../../data/useBrowse";`。把第 18–19 行：

```ts
  const sessions = streamer ? sessionsOf(streamer.id) : [];
  const clips = session ? clipsOf(session.id) : [];
```

改為：

```ts
  const sessions = useSessions(streamer?.id ?? null).data;
  const clips = useClips(session?.id ?? null).data;
```

（其餘 JSX 不動。）

- [ ] **Step 3: 換 StreamerList 的資料來源**

`web/src/pages/Browse/StreamerList.tsx`：把第 3 行 `import { MOCK_STREAMERS } from "../../mock";` 改成 `import { useStreamers } from "../../data/useBrowse";`。把第 10–13 行：

```ts
  const [q, setQ] = useState("");
  const list = MOCK_STREAMERS.filter(
    (s) => s.name.includes(q) || s.id.includes(q) || s.skills.some((k) => k.includes(q)),
  );
```

改為：

```ts
  const [q, setQ] = useState("");
  const streamers = useStreamers().data;
  const list = streamers.filter(
    (s) => s.name.includes(q) || s.id.includes(q) || s.skills.some((k) => k.includes(q)),
  );
```

（其餘 JSX 不動。）

- [ ] **Step 4: 型別檢查通過**

Run: `cd web && npm run build`
Expected: build 成功

- [ ] **Step 5: Commit**

```bash
git add web/src/data/useBrowse.ts web/src/pages/Browse/BrowsePage.tsx web/src/pages/Browse/StreamerList.tsx
git commit -m "feat(web): Browse reads real streamers/sessions/clips via API

useStreamers/useSessions/useClips 取代 mock 同步 helper；版面不動。"
```

---

### Task 4: 素材目錄改用 CatalogsProvider

**Files:**
- Create: `web/src/data/catalogs.tsx`、`web/src/data/uiConstants.ts`
- Modify: `web/src/pages/Editor/EditorPage.tsx`（包 provider）、四個 inspector 分頁、`PreviewStage.tsx`、`timeline/TrackLane.tsx`

**Interfaces:**
- Consumes: Task 2 `getJSON`；型別 `StickerAsset/VfxAsset/FilterAsset/TextTemplate`
- Produces:
  - `<CatalogsProvider>`（掛在 Editor 樹外層，掛載時 `GET /api/catalogs` 抓一次）
  - `useCatalogs(): { textTemplates: TextTemplate[]; filters: FilterAsset[]; stickers: StickerAsset[]; vfx: VfxAsset[]; findTemplate; findFilter; findSticker; findVfx }`（載入前陣列為 `[]`、finder 回 `undefined`）
  - `uiConstants.ts`：`TEMPLATE_COLOR_TAGS`、`FILTER_FAMILY_LABEL`、`TRANSITIONS`

- [ ] **Step 1: 建 uiConstants.ts（把靜態常數搬出 mock）**

```ts
// web/src/data/uiConstants.ts
export const TEMPLATE_COLOR_TAGS = ["全部", "暖色", "冷色", "螢光", "黑白"];

export const FILTER_FAMILY_LABEL: Record<string, string> = {
  color: "色調",
  mono: "黑白／反轉",
  beauty: "美顏",
  rhythm: "節奏",
};

export const TRANSITIONS = ["硬切", "淡入淡出", "白閃", "推移", "縮放"];
```

- [ ] **Step 2: 建 CatalogsProvider + useCatalogs**

```tsx
// web/src/data/catalogs.tsx
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { FilterAsset, StickerAsset, TextTemplate, VfxAsset } from "../types";
import { getJSON } from "../lib/api";

type Catalogs = {
  textTemplates: TextTemplate[];
  filters: FilterAsset[];
  stickers: StickerAsset[];
  vfx: VfxAsset[];
};

type CatalogsValue = Catalogs & {
  findTemplate: (id: string) => TextTemplate | undefined;
  findFilter: (id: string) => FilterAsset | undefined;
  findSticker: (id: string) => StickerAsset | undefined;
  findVfx: (id: string) => VfxAsset | undefined;
};

const EMPTY: Catalogs = { textTemplates: [], filters: [], stickers: [], vfx: [] };
const Ctx = createContext<CatalogsValue | null>(null);

export function CatalogsProvider({ children }: { children: ReactNode }) {
  const [cat, setCat] = useState<Catalogs>(EMPTY);
  useEffect(() => {
    let alive = true;
    getJSON<Catalogs>("/api/catalogs")
      .then((c) => alive && setCat(c))
      .catch(() => alive && setCat(EMPTY));
    return () => {
      alive = false;
    };
  }, []);

  const value = useMemo<CatalogsValue>(
    () => ({
      ...cat,
      findTemplate: (id) => cat.textTemplates.find((t) => t.id === id),
      findFilter: (id) => cat.filters.find((f) => f.id === id),
      findSticker: (id) => cat.stickers.find((s) => s.id === id),
      findVfx: (id) => cat.vfx.find((v) => v.id === id),
    }),
    [cat],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useCatalogs(): CatalogsValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useCatalogs 必須在 CatalogsProvider 內使用");
  return v;
}
```

- [ ] **Step 3: EditorPage 外層包 CatalogsProvider**

`web/src/pages/Editor/EditorPage.tsx`：檔首加 `import { CatalogsProvider } from "../../data/catalogs";`。把 `EditorPage` 改成：

```tsx
export function EditorPage() {
  const { sessionId, clipId } = useParams();
  return (
    <CatalogsProvider>
      <EditorView sessionId={sessionId!} clipId={clipId!} />
    </CatalogsProvider>
  );
}
```

- [ ] **Step 4: 換 StickerTab**

`web/src/pages/Editor/inspector/StickerTab.tsx`：刪第 2 行 `import { STICKER_ASSETS } from "../../../mock";`，改 `import { useCatalogs } from "../../../data/catalogs";`。第 11 行的 module 級 `const CATEGORIES = ["全部", ...Array.from(new Set(STICKER_ASSETS.map((a) => a.category)))];` 要移進元件（因為現在資料是動態的）：刪掉該行；在元件函式內、用到 `assets` 之前加：

```ts
  const { stickers } = useCatalogs();
  const CATEGORIES = ["全部", ...Array.from(new Set(stickers.map((a) => a.category)))];
```

第 27 行 `const assets = STICKER_ASSETS.filter(` 改成 `const assets = stickers.filter(`。

- [ ] **Step 5: 換 VfxTab**（同 StickerTab 模式）

`web/src/pages/Editor/inspector/VfxTab.tsx`：刪第 2 行 mock import，改 `import { useCatalogs } from "../../../data/catalogs";`。刪第 11 行 module 級 `const CATEGORIES = [...]`。在元件內加：

```ts
  const { vfx } = useCatalogs();
  const CATEGORIES = ["全部", ...Array.from(new Set(vfx.map((a) => a.category)))];
```

第 27 行 `const assets = VFX_ASSETS.filter(` 改成 `const assets = vfx.filter(`。

- [ ] **Step 6: 換 FilterTab**

`web/src/pages/Editor/inspector/FilterTab.tsx`：把第 2 行 `import { FILTER_ASSETS, FILTER_FAMILY_LABEL, TRANSITIONS } from "../../../mock";` 改成兩行：

```ts
import { FILTER_FAMILY_LABEL, TRANSITIONS } from "../../../data/uiConstants";
import { useCatalogs } from "../../../data/catalogs";
```

module 級 `const ALL_FAMILY = "全部";`（第 11 行）**保留**（不用到 catalog）。module 級 `const FAMILY_OPTIONS = [...]`（第 12–18 行，用到 `FILTER_ASSETS`）**刪掉**，改在元件內用 `filters` 重算。在 `FilterTab` 元件內、第 27 行 `const [family, setFamily] = useState(ALL_FAMILY);` 之後加：

```ts
  const { filters } = useCatalogs();
  const FAMILY_OPTIONS = [
    { value: ALL_FAMILY, label: ALL_FAMILY },
    ...Array.from(new Set(filters.map((a) => a.family))).map((f) => ({
      value: f,
      label: FILTER_FAMILY_LABEL[f] ?? f,
    })),
  ];
```

第 37 行 `const assets = FILTER_ASSETS.filter((a) => family === ALL_FAMILY || a.family === family);` 改成 `const assets = filters.filter((a) => family === ALL_FAMILY || a.family === family);`。`FAMILY_OPTIONS`（家族下拉）與 `TRANSITIONS`（第 49–50 行）用法不變（`FILTER_FAMILY_LABEL`/`TRANSITIONS` 改從 uiConstants 來）。

- [ ] **Step 7: 換 TemplatePicker**

`web/src/pages/Editor/inspector/TemplatePicker.tsx`：把第 2 行 `import { TEXT_TEMPLATES, TEMPLATE_COLOR_TAGS } from "../../../mock";` 改成：

```ts
import { TEMPLATE_COLOR_TAGS } from "../../../data/uiConstants";
import { useCatalogs } from "../../../data/catalogs";
```

元件內、第 21 行 `const templates = TEXT_TEMPLATES.filter(` 之前加 `const { textTemplates } = useCatalogs();`，並把該行改成 `const templates = textTemplates.filter(`。`TEMPLATE_COLOR_TAGS`（第 19、30 行）用法不變（改從 uiConstants 來）。

- [ ] **Step 8: 換 PreviewStage 的 finders**

`web/src/pages/Editor/PreviewStage.tsx`：刪第 6 行 `import { findFilter, findSticker, findTemplate, findVfx } from "../../mock";`，改 `import { useCatalogs } from "../../data/catalogs";`。在用到 finder 的元件函式頂端加 `const { findFilter, findSticker, findTemplate, findVfx } = useCatalogs();`（其餘 84/204/260/269 行的呼叫寫法不變）。

- [ ] **Step 9: 換 TrackLane 的 finders**

`web/src/pages/Editor/timeline/TrackLane.tsx` 的 finders 用在**模組級 helper `labelFor(item)`**（不是元件），hook 不能在那裡呼叫 → 把 finders 當參數傳進去。

- 刪第 3 行 `import { findFilter, findSticker, findVfx } from "../../../mock";`，改 `import { useCatalogs } from "../../../data/catalogs";`。
- 把 `labelFor` 改成收 catalogs 參數（第 24–36 行）：

```ts
type CatalogFinders = Pick<ReturnType<typeof useCatalogs>, "findSticker" | "findVfx" | "findFilter">;

function labelFor(item: TrackItem, cat: CatalogFinders): string {
  switch (item.kind) {
    case "text":
      return item.text;
    case "sticker":
      return cat.findSticker(item.assetId)?.name ?? item.assetId;
    case "vfx":
      return cat.findVfx(item.effectId)?.name ?? item.effectId;
    case "filter":
      return cat.findFilter(item.filterId)?.name ?? item.filterId;
  }
}
```

- 在 `TrackLane` 元件內（第 39 行 `const isOn = ...` 之前或之後）加 `const cat = useCatalogs();`。
- 第 81 行 `const label = labelFor(item);` 改成 `const label = labelFor(item, cat);`。

- [ ] **Step 10: 型別檢查通過**

Run: `cd web && npm run build`
Expected: build 成功

- [ ] **Step 11: Commit**

```bash
git add web/src/data/catalogs.tsx web/src/data/uiConstants.ts web/src/pages/Editor/EditorPage.tsx \
        web/src/pages/Editor/inspector/StickerTab.tsx web/src/pages/Editor/inspector/VfxTab.tsx \
        web/src/pages/Editor/inspector/FilterTab.tsx web/src/pages/Editor/inspector/TemplatePicker.tsx \
        web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/timeline/TrackLane.tsx
git commit -m "feat(web): editor catalogs from GET /api/catalogs via CatalogsProvider

四個 inspector 分頁 + PreviewStage + TrackLane 改用 useCatalogs()；靜態 UI 常數搬到 uiConstants。版面不動。"
```

---

### Task 5: Editor 讀真 clip（async）

**Files:**
- Modify: `web/src/pages/Editor/state/useEditorState.ts`、`web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: Task 2 `getJSON`
- Produces: `useEditorState` 回傳新增 `loading: boolean`；`session` 型別為 `Session | undefined`

- [ ] **Step 1: 改 useEditorState 為 async 抓資料**

`web/src/pages/Editor/state/useEditorState.ts`：
- 第 2 行型別 import 補 `Session`：`import type { Clip, Selection, Session, TextStyle, TrackKind } from "../../../types";`
- 刪第 3 行 `import { clipsOf, findSession } from "../../../mock";`，改 `import { getJSON } from "../../../lib/api";`
- 把第 15–20 行：

```ts
  const session = findSession(sessionId);
  const [history, setHistory] = useState<History<EditorData>>(() =>
    createHistory({
      clips: clipsOf(sessionId).map((c) => structuredClone(c)),
    }),
  );
```

改為：

```ts
  const [session, setSession] = useState<Session | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [history, setHistory] = useState<History<EditorData>>(() => createHistory({ clips: [] }));

  useEffect(() => {
    let alive = true;
    setLoading(true);
    Promise.all([
      getJSON<Session>(`/api/sessions/${sessionId}`),
      getJSON<Clip[]>(`/api/sessions/${sessionId}/clips`),
    ])
      .then(([s, clips]) => {
        if (!alive) return;
        setSession(s);
        setHistory(createHistory({ clips: clips.map((c) => structuredClone(c)) }));
        setLoading(false);
      })
      .catch(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [sessionId]);
```

- 在最後 `return { session, clips, clip, total, ... }` 物件裡加入 `loading,`。

（`dispatch`/`addAssetItem`/`history` 等其餘邏輯不變 —— 它們都從 `history.present.clips` 衍生，載入前是空陣列。）

- [ ] **Step 2: EditorPage 加 loading 分支**

`web/src/pages/Editor/EditorPage.tsx`：把 `EditorView` 裡的：

```tsx
  if (!e.session || !e.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }
```

改為（沿用同一個 `styles.missing` 容器，只換文案 —— 不新增版面）：

```tsx
  if (e.loading) {
    return <div className={styles.missing}>載入中…</div>;
  }
  if (!e.session || !e.clip) {
    return (
      <div className={styles.missing}>
        找不到這支備選影片。<Link to="/">回入口頁</Link>
      </div>
    );
  }
```

- [ ] **Step 3: 型別檢查通過**

Run: `cd web && npm run build`
Expected: build 成功

- [ ] **Step 4: Commit**

```bash
git add web/src/pages/Editor/state/useEditorState.ts web/src/pages/Editor/EditorPage.tsx
git commit -m "feat(web): editor loads real clips + session via API

useEditorState 改 async 抓 GET /sessions/{id} + /clips，載入中沿用既有容器顯示『載入中…』。"
```

---

### Task 6: 存檔 + render + 下載（接輸出按鈕）

**Files:**
- Create: `web/src/data/useRenderExport.ts`
- Modify: `web/src/pages/Editor/TopBar.tsx`、`web/src/pages/Editor/EditorPage.tsx`

**Interfaces:**
- Consumes: Task 2 `putJSON`/`postJSON`/`getJSON`/`videoUrl`；型別 `Clip`
- Produces:
  - `useRenderExport(): { exportClip: (clip: Clip) => Promise<void>; status: ExportStatus }`
  - `ExportStatus = { phase: "idle" | "saving" | "rendering" | "done" | "error"; message: string }`
  - `TopBar` 新增 props：`onExport: () => void`、`exportLabel: string`、`exporting: boolean`

- [ ] **Step 1: 寫 useRenderExport**

```ts
// web/src/data/useRenderExport.ts
import { useCallback, useRef, useState } from "react";
import type { Clip } from "../types";
import { getJSON, postJSON, putJSON, videoUrl } from "../lib/api";

type Phase = "idle" | "saving" | "rendering" | "done" | "error";
export type ExportStatus = { phase: Phase; message: string };

const POLL_MS = 1500;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function useRenderExport() {
  const [status, setStatus] = useState<ExportStatus>({ phase: "idle", message: "" });
  const busy = useRef(false);

  const exportClip = useCallback(async (clip: Clip) => {
    if (busy.current) return;
    busy.current = true;
    try {
      setStatus({ phase: "saving", message: "儲存中…" });
      await putJSON(`/api/clips/${clip.id}`, clip);

      setStatus({ phase: "rendering", message: "輸出中…" });
      const { jobId } = await postJSON<{ jobId: string }>(`/api/clips/${clip.id}/render`);

      // 輪詢 job 直到 done / error
      for (;;) {
        await sleep(POLL_MS);
        const job = await getJSON<{ status: string }>(`/api/jobs/${jobId}`);
        if (job.status === "done") break;
        if (job.status === "error") throw new Error("render 失敗");
      }

      // 觸發瀏覽器下載
      const a = document.createElement("a");
      a.href = videoUrl(clip.id);
      a.download = `${clip.title || clip.id}.mp4`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setStatus({ phase: "done", message: "下載完成" });
    } catch (e) {
      setStatus({ phase: "error", message: "輸出失敗，請重試" });
      // eslint-disable-next-line no-console
      console.error(e);
    } finally {
      busy.current = false;
    }
  }, []);

  return { exportClip, status };
}
```

- [ ] **Step 2: TopBar 接受 onExport + 進度 label**

`web/src/pages/Editor/TopBar.tsx` 改為：

```tsx
import styles from "./TopBar.module.css";

type Props = {
  clipTitle: string;
  onExport: () => void;
  exportLabel: string;
  exporting: boolean;
};

export function TopBar({ clipTitle, onExport, exportLabel, exporting }: Props) {
  return (
    <header className={styles.bar}>
      <div className={styles.title}>編輯影片 · {clipTitle}</div>
      <div className={styles.actions}>
        <button type="button" className={styles.primary} onClick={onExport} disabled={exporting}>
          {exportLabel}
        </button>
      </div>
    </header>
  );
}
```

（按鈕樣式 `styles.primary` 不變，只是文字/disabled 反映狀態 —— 同 recut 按鈕模式。）

- [ ] **Step 3: EditorView 接線**

`web/src/pages/Editor/EditorPage.tsx`：檔首加 `import { useRenderExport } from "../../data/useRenderExport";`。在 `EditorView` 內（`const e = useEditorState(...)` 之後）加：

```tsx
  const { exportClip, status } = useRenderExport();
  const exporting = status.phase === "saving" || status.phase === "rendering";
  const exportLabel =
    status.phase === "idle" || status.phase === "done"
      ? "完成 · 輸出 9:16 ›"
      : status.phase === "error"
        ? "輸出失敗，請重試"
        : status.message;
```

把第 70 行 `<TopBar clipTitle={e.clip.title} />` 改為：

```tsx
      <TopBar
        clipTitle={e.clip.title}
        onExport={() => exportClip(e.clip)}
        exportLabel={exportLabel}
        exporting={exporting}
      />
```

- [ ] **Step 4: 型別檢查通過**

Run: `cd web && npm run build`
Expected: build 成功

- [ ] **Step 5: Commit**

```bash
git add web/src/data/useRenderExport.ts web/src/pages/Editor/TopBar.tsx web/src/pages/Editor/EditorPage.tsx
git commit -m "feat(web): wire 輸出 button to save + render + download

存檔(PUT) → render(POST) → 輪詢 job → 下載 /video；只用既有按鈕的 label 反映進度。"
```

---

### Task 7: demo seed 腳本 + 瀏覽器實走驗收

**Files:**
- Create: `scripts/seed_demo.py`

- [ ] **Step 1: 寫 seed 腳本**

```python
# scripts/seed_demo.py
"""Seed 一支可 demo 的 streamer + session + 精華片段。

用真實素材（.local/testdata/clip8min.mp4）+ 既有快取逐字稿 → 幾秒跑完 process。
demo 前跑一次：uv run python scripts/seed_demo.py
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from backend.config import get_settings
from backend.jobs.process import make_process_handler
from backend.jobs.worker import JobWorker
from backend.jobs.render import make_render_handler
from backend.store.db import init_schema
from backend.store.repo import Repo, SessionRow

VIDEO = Path(".local/testdata/clip8min.mp4")


def main() -> None:
    settings = get_settings()
    init_schema(settings.db_path)
    repo = Repo(settings.db_path)

    repo.upsert_streamer("3654414", "村莊妮")
    sid = uuid.uuid4().hex
    repo.create_session(
        SessionRow(
            id=sid, streamer_id="3654414", title="南北粽大戰 端午特別直播",
            duration_sec=480.0, comment_count=0, gift_count=0, highlight_count=0,
            video_path=str(VIDEO.resolve()), log_path=None,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    repo.create_job(uuid.uuid4().hex, sid, "process")

    worker = JobWorker(repo, {
        "process": make_process_handler(repo, settings),
        "render": make_render_handler(repo, settings),
    })
    print(f"seeding session {sid} … 跑 process（有快取逐字稿約數秒）")
    worker.run_next()
    clips = repo.get_clips(sid)
    print(f"✅ done：session={sid}，產出 {len(clips)} 支精華片段")
    print("啟動： uv run uvicorn backend.api.app:app --port 8000   +   (cd web && npm run dev)")


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 跑 seed（真的產出 demo 資料）**

Run: `uv run python scripts/seed_demo.py`
Expected: 印出 `✅ done：session=…，產出 N 支精華片段`（N ≥ 1）。若逐字稿無快取會較久（真跑 ASR）。

- [ ] **Step 3: 起服務**

```bash
uv run uvicorn backend.api.app:app --port 8000 &
cd web && npm run dev &
```

- [ ] **Step 4: 瀏覽器實走（Claude-in-Chrome）**

開 `http://localhost:5173`，走一遍並逐項確認：
- [ ] Browse：主播列表出現「村莊妮」（真資料）→ 點進去看到 session →點 session 看到備選影片（真精華片段）。
- [ ] 進編輯台：clip 載入（多軌）、素材分頁的貼圖/濾鏡/特效/花字目錄有資料（真 catalog）。
- [ ] 改一個東西（例如移動貼圖、改標題文字）。
- [ ] 按「完成 · 輸出 9:16」→ 按鈕變「儲存中…」→「輸出中…」→ 瀏覽器下載 mp4 → 按鈕「下載完成」。
- [ ] 打開下載的 mp4：1080×1920、內容反映剛剛的編輯、字幕/貼圖/花字都在。

- [ ] **Step 5: Commit**

```bash
git add scripts/seed_demo.py
git commit -m "feat: demo seed script + frontend integration acceptance

seed 一支真實 session（clip8min + 快取逐字稿）供 demo；瀏覽器實走 編輯→render→下載 通過。"
```

---

## 完成後的狀態

web 剪輯台吃真後端資料、版面不動：
- Browse 真 streamers/sessions/clips；Editor 真 clip + 真 catalog。
- 輸出按鈕：存檔(PUT) → render(POST) → 輪詢 job → 下載 mp4。
- 分析由 `scripts/seed_demo.py` 後端 seed（幾秒，含快取逐字稿）。

**還沒有的：** 前端「分析」觸發、真縮圖、內嵌 `<video>` 預覽、recut（Phase 4）、前端測試框架 —— 皆為明確非目標。

## 已知的風險與限制

- **demo 需先 seed + 起後端**；沒 seed 時 Browse 是空的（現有空狀態，不會壞）。
- **PUT 存檔的相容性**：前端編輯後的 `clip` 序列化必須通過後端 `Clip`（`extra="forbid"`）驗證。型別已對齊；若有殘留欄位會回 422 —— 瀏覽器實走時若輸出失敗，先查 network 的 PUT 回應。
- **render 耗時**（~1–2 分，含花字 +15s/標題）：按鈕會停在「輸出中…」較久，屬預期。
- **載入空窗**：async 取代 sync 有短暫無資料期，用既有空狀態呈現，不做骨架屏。
- **filter family 標籤**：`FILTER_FAMILY_LABEL` 對不到的 family 顯示原始字串（非阻斷）。
