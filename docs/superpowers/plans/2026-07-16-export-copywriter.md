# Export 頁 AI 文案生成（Copywriter）Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Export 頁的 AI 文案從寫死示意變成真 LLM 生成：進頁自動生成＋存 DB、可重新生成（帶平台語氣）、手改 debounce 存檔。

**Architecture:** 文案是 clips 表的獨立欄位 `copy TEXT`（不進 clip JSON → render hash / autosave / undo 零影響），三條 `/api/clips/{id}/copy` 端點（GET 讀檔、POST 生成覆寫、PUT 手改）。新 `Copywriter` agent 照 `Stylist` pattern；LLM 失敗走保底拼裝，端點永遠回得出文案。

**Tech Stack:** FastAPI + psycopg（既有 repo pattern）、`backend.llm.agents.base.Agent` + `FakeLLM` 測試、React hook + debounce（前端無測試框架，驗證靠 `tsc` + `vite build`）。

**Spec:** `docs/superpowers/specs/2026-07-16-export-copywriter-design.md`

## Global Constraints

- 文案**不得**進 Clip model / clip JSON / `clip_hash`（改文案不能觸發重新輸出）。
- 首次進頁的文案也必須是 LLM 生成——`MOCK_COPY` 與相關 TODO 註解全刪，不留任何寫死文案。
- PUT 空白字串（strip 後為空）＝清空存 NULL，下次進頁自動重新生成。
- PUT 文案長度上限 2000 字（超過 422）。
- 三端點對不存在的 clip 一律 404 `clip 不存在`。
- POST 的 `platforms` 只認 `instagram/facebook/threads/youtube`，未知值忽略不報錯。
- pydantic body model 不可宣告名為 `copy` 的欄位（shadow BaseModel 屬性會噴 UserWarning）——用 `text: str = Field(alias="copy")`。
- 「發布」按鈕維持 disabled，本輪不碰。
- 測試命令一律 `uv run pytest`；測試沿用既有 fixture（`api`、`create_session`、`repo`）。
- 後端測試檔案跑過後，收尾要跑全套 `uv run pytest -q` 並重輸出 openapi contract。

---

### Task 0: 分支

- [ ] **Step 1: 從 main 開分支**

```bash
cd /Users/a04-0214-0370/dev/cmoney/Hackathon/PRISM-CLAUDE
git checkout main && git checkout -b feat/export-copywriter
```

（local main 上已有 spec commit，會一起帶進 PR，符合本 repo 慣例。）

---

### Task 1: Copywriter agent

**Files:**
- Create: `backend/llm/agents/copywriter.py`
- Test: `tests/test_copywriter.py`

**Interfaces:**
- Consumes: `backend.llm.agents.base.Agent`（`self.ask(user) -> dict`，內建單次重試）、`backend.llm.client.FakeLLM`（測試）。
- Produces: `Copywriter(llm).write(title: str, tags: list[str], reason: str, excerpt: str, trig_texts: list[str], platforms: list[str]) -> str | None`；常數 `PLATFORM_HINTS: dict[str, str]`。Task 3 的 route 依賴這個簽名。

- [ ] **Step 1: 寫失敗測試**

```python
# tests/test_copywriter.py
"""Copywriter：組三行貼文文案；截長、hashtag 補 #、缺 hook 或 LLM 掛回 None。"""
from backend.llm.agents.copywriter import Copywriter
from backend.llm.client import FakeLLM


class _Boom:
    def complete_json(self, system, user):
        raise RuntimeError("gateway down")


def test_composes_three_line_copy():
    llm = FakeLLM([{"hook": "這抖內也太狂", "body": "全場驚呆的瞬間，追蹤不錯過",
                    "hashtags": ["直播精華", "#抖內"]}])
    out = Copywriter(llm).write("標題", ["#t"], "原因", "逐字稿…", ["666", ""], ["youtube"])
    assert out == "這抖內也太狂\n全場驚呆的瞬間，追蹤不錯過\n#直播精華 #抖內"
    system, user = llm.calls[0]
    assert "YouTube Shorts" in user   # 平台語氣提示進了 prompt
    assert "666" in user              # 觸發訊息進了 prompt（空字串被濾掉）
    assert "原因" in user and "標題" in user


def test_truncates_and_caps():
    llm = FakeLLM([{"hook": "Ａ" * 40, "body": "Ｂ" * 80,
                    "hashtags": [f"t{i}" for i in range(8)]}])
    out = Copywriter(llm).write("t", [], "", "", [], [])
    hook, body, tags = out.split("\n")
    assert len(hook) == 30 and len(body) == 60
    assert tags.split() == ["#t0", "#t1", "#t2", "#t3", "#t4"]  # 至多 5 個、逐一補 #


def test_missing_hook_returns_none():
    assert Copywriter(FakeLLM([{"body": "x", "hashtags": []}])).write("t", [], "", "", [], []) is None


def test_llm_error_returns_none():
    assert Copywriter(_Boom()).write("t", [], "", "", [], []) is None


def test_no_platform_defaults_generic():
    llm = FakeLLM([{"hook": "鉤子", "body": "", "hashtags": []}])
    assert Copywriter(llm).write("t", [], "", "", [], ["unknown-platform"]) == "鉤子"
    assert "通用短影音平台" in llm.calls[0][1]  # 未知平台被忽略 → 走通用語氣
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_copywriter.py -q`
Expected: FAIL（`ModuleNotFoundError: backend.llm.agents.copywriter`）

- [ ] **Step 3: 實作 agent**

```python
# backend/llm/agents/copywriter.py
"""貼文文案 agent：依 clip 素材與平台語氣寫三行貼文。失敗一律回 None——由呼叫端 fallback。"""
from __future__ import annotations

from backend.llm.agents.base import Agent

SYSTEM = """你是短影音社群小編。你會收到一支直播精華片的標題、亮點原因、逐字稿摘要、觸發聊天訊息與目標平台語氣。
寫一份貼文文案，繁體中文，固定三部分：
- hook：一句抓眼球的鉤子（30 字內，可帶 emoji，不放 hashtag）
- body：一到兩句描述亮點並號召追蹤（60 字內）
- hashtags：3~5 個繁中 hashtag（各以 # 開頭）
要貼片子實際內容，不要編造沒發生的事。
回傳 JSON：{"hook": "...", "body": "...", "hashtags": ["#...", ...]}"""

PLATFORM_HINTS = {
    "instagram": "Instagram Reels：hashtag 可以多、可帶 emoji",
    "facebook": "Facebook：口語親切、句子可稍長",
    "threads": "Threads：對話感、像跟朋友聊天",
    "youtube": "YouTube Shorts：鉤子要強、前三秒抓人",
}
EXCERPT_CHARS = 2000
HOOK_MAX = 30
BODY_MAX = 60
TAGS_MAX = 5


class Copywriter(Agent):
    system = SYSTEM

    def write(
        self,
        title: str,
        tags: list[str],
        reason: str,
        excerpt: str,
        trig_texts: list[str],
        platforms: list[str],
    ) -> str | None:
        hints = "；".join(PLATFORM_HINTS[p] for p in platforms if p in PLATFORM_HINTS)
        trigs = "／".join(t for t in trig_texts if t)
        user = (
            f"標題：{title}\n"
            f"亮點原因：{reason or '（無）'}\n"
            f"既有標籤：{' '.join(tags) or '（無）'}\n"
            f"目標平台語氣：{hints or '通用短影音平台'}\n"
            f"觸發聊天訊息：{trigs or '（無）'}\n\n"
            f"逐字稿摘要：\n{excerpt[:EXCERPT_CHARS]}"
        )
        try:
            result = self.ask(user)
        except Exception:  # noqa: BLE001 — 文案生成失敗由呼叫端 fallback，不擋輸出頁
            return None
        hook = str(result.get("hook", "")).strip()[:HOOK_MAX]
        if not hook:
            return None
        body = str(result.get("body", "")).strip()[:BODY_MAX]
        hashtags = []
        for t in (result.get("hashtags") or [])[:TAGS_MAX]:
            t = str(t).strip()
            if t:
                hashtags.append(t if t.startswith("#") else f"#{t}")
        lines = [hook]
        if body:
            lines.append(body)
        if hashtags:
            lines.append(" ".join(hashtags))
        return "\n".join(lines)
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_copywriter.py -q`
Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/llm/agents/copywriter.py tests/test_copywriter.py
git commit -m "feat(llm): Copywriter agent——依 clip 素材與平台語氣寫三行貼文文案"
```

---

### Task 2: DB 欄位與 repo 存取

**Files:**
- Modify: `backend/store/db.py`（`_SCHEMA_STATEMENTS`，在 `ALTER TABLE jobs ADD COLUMN IF NOT EXISTS payload JSONB` 那行之後）
- Modify: `backend/store/repo.py`（clips 區段，`get_clip` 之後）
- Test: `tests/test_store_repo.py`（檔尾追加）

**Interfaces:**
- Consumes: 既有 `repo` fixture、`_session_row()` helper（同檔已有）。
- Produces: `Repo.get_clip_copy(clip_id: str) -> str | None`、`Repo.set_clip_copy(clip_id: str, copy: str | None) -> None`。Task 3 的三條 route 依賴。

- [ ] **Step 1: 寫失敗測試（追加到 `tests/test_store_repo.py` 檔尾）**

```python
def test_clip_copy_roundtrip(repo):
    repo.upsert_streamer("3654414", "村莊妮")
    repo.create_session(_session_row())
    repo.save_clip("c1", "sess1", '{"id": "c1"}')
    assert repo.get_clip_copy("c1") is None       # 沒生成過
    repo.set_clip_copy("c1", "三行文案")
    assert repo.get_clip_copy("c1") == "三行文案"
    repo.save_clip("c1", "sess1", '{"id": "c1", "v": 2}')  # editor autosave 不得清掉文案
    assert repo.get_clip_copy("c1") == "三行文案"
    repo.set_clip_copy("c1", None)                # 清空
    assert repo.get_clip_copy("c1") is None
    assert repo.get_clip_copy("ghost") is None    # 不存在也回 None（404 由 route 把關）
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_store_repo.py::test_clip_copy_roundtrip -q`
Expected: FAIL（`AttributeError: 'Repo' object has no attribute 'get_clip_copy'`）

- [ ] **Step 3: schema 語句 + repo 方法**

`backend/store/db.py` 的 `_SCHEMA_STATEMENTS`，緊接 jobs payload 那行之後加：

```python
    "ALTER TABLE clips ADD COLUMN IF NOT EXISTS copy TEXT",
```

`backend/store/repo.py`，`get_clip` 方法之後加（同 clips 區段）：

```python
    def get_clip_copy(self, clip_id: str) -> str | None:
        with self.pool.connection() as conn:
            r = conn.execute("SELECT copy FROM clips WHERE id=%s", (clip_id,)).fetchone()
        return r["copy"] if r else None

    def set_clip_copy(self, clip_id: str, copy: str | None) -> None:
        """文案是獨立欄位，不進 data JSON——改文案不影響 render hash 與 editor 存檔。"""
        with self.pool.connection() as conn:
            conn.execute(
                "UPDATE clips SET copy=%s, updated_at=%s WHERE id=%s",
                (copy, _now(), clip_id),
            )
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_store_repo.py -q`
Expected: 全數 passed（既有測試不受影響）

- [ ] **Step 5: Commit**

```bash
git add backend/store/db.py backend/store/repo.py tests/test_store_repo.py
git commit -m "feat(store): clips.copy 欄位與 get/set——文案獨立於 clip JSON"
```

---

### Task 3: 三條 copy 端點 + contract

**Files:**
- Modify: `backend/api/routes/clips.py`
- Test: `tests/test_api_copy.py`（新檔）
- Modify: `contracts/openapi/prism-backend-v1.json`（重輸出）

**Interfaces:**
- Consumes: Task 1 `Copywriter.write(...)`、Task 2 `get_clip_copy/set_clip_copy`、既有 `load_session_transcript(storage, session_id)`、`Clip.model_validate`、`transcript.excerpt(src_start, src_end)`。
- Produces: `GET/POST/PUT /api/clips/{clip_id}/copy`（回應形狀見下）。Task 4 前端依賴。

- [ ] **Step 1: 寫失敗測試（新檔 `tests/test_api_copy.py`）**

```python
"""clip 文案端點：GET 讀存檔、POST 生成落庫（agent 假掉）、PUT 手改、空字串清空、404。"""
import json

import pytest

import backend.api.routes.clips as clips_routes


@pytest.fixture
def seeded_clip(api, create_session):
    """session + 已落 DB 的 clip c1，回 (client, repo)。"""
    client, repo, _worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    clip = {
        "id": "c1", "sessionId": sid, "title": "原標題", "coverAt": None,
        "tags": ["直播精華"], "reason": "抖內爆量",
        "segments": [{"id": "seg0", "srcStart": 0.0, "srcEnd": 10.0,
                      "transitionOut": None, "score": 0.0, "signalLabel": "",
                      "trigUser": "", "trigText": "666"}],
        "tracks": [],
    }
    repo.save_clip("c1", sid, json.dumps(clip, ensure_ascii=False))
    return client, repo


class _FakeCopywriter:
    def __init__(self, *a, **k): ...

    def write(self, title, tags, reason, excerpt, trig_texts, platforms):
        return f"鉤子{''.join(platforms)}\n描述\n#tag"


class _NoneCopywriter:
    def __init__(self, *a, **k): ...

    def write(self, *a, **k):
        return None


def test_copy_null_before_generated(seeded_clip):
    client, _ = seeded_clip
    assert client.get("/api/clips/c1/copy").json() == {"copy": None}


def test_generate_stores_and_returns(seeded_clip, monkeypatch):
    client, _ = seeded_clip
    monkeypatch.setattr(clips_routes, "Copywriter", _FakeCopywriter)
    r = client.post("/api/clips/c1/copy", json={"platforms": ["instagram"]})
    assert r.status_code == 200
    assert r.json()["copy"] == "鉤子instagram\n描述\n#tag"
    assert client.get("/api/clips/c1/copy").json()["copy"] == "鉤子instagram\n描述\n#tag"


def test_generate_falls_back_when_llm_fails(seeded_clip, monkeypatch):
    client, _ = seeded_clip
    monkeypatch.setattr(clips_routes, "Copywriter", _NoneCopywriter)
    r = client.post("/api/clips/c1/copy", json={"platforms": []})
    assert r.status_code == 200
    copy = r.json()["copy"]
    assert copy.startswith("原標題\n")               # 保底文案帶標題
    assert "抖內爆量" in copy and "#直播精華" in copy  # reason + tags 補 #


def test_put_roundtrip_and_empty_clears(seeded_clip):
    client, _ = seeded_clip
    assert client.put("/api/clips/c1/copy", json={"copy": "手改文案"}).status_code == 200
    assert client.get("/api/clips/c1/copy").json()["copy"] == "手改文案"
    client.put("/api/clips/c1/copy", json={"copy": "  "})
    assert client.get("/api/clips/c1/copy").json() == {"copy": None}  # 清空＝下次自動重生


def test_put_too_long_is_422(seeded_clip):
    client, _ = seeded_clip
    assert client.put("/api/clips/c1/copy", json={"copy": "x" * 2001}).status_code == 422


def test_unknown_clip_is_404(api):
    client, *_ = api
    assert client.get("/api/clips/nope/copy").status_code == 404
    assert client.post("/api/clips/nope/copy", json={"platforms": []}).status_code == 404
    assert client.put("/api/clips/nope/copy", json={"copy": "x"}).status_code == 404
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_copy.py -q`
Expected: FAIL（404/405——路由尚不存在）

- [ ] **Step 3: 實作端點（`backend/api/routes/clips.py`）**

import 區調整：`from pydantic import BaseModel, ConfigDict, Field, ValidationError`，
並加 `from backend.llm.agents.copywriter import Copywriter`。

在 `restyle_clip` 之後、`start_render` 之前加：

```python
class CopyGenBody(BaseModel):
    platforms: list[str] = []


class CopySaveBody(BaseModel):
    # 欄位不能叫 copy（shadow BaseModel.copy 會噴 UserWarning）→ 用 alias
    model_config = ConfigDict(populate_by_name=True)
    text: str = Field(alias="copy", max_length=2000)


def _fallback_copy(clip: Clip) -> str:
    """LLM 掛掉的保底文案：拿既有素材拼三行，demo 不開天窗。"""
    tags = " ".join(t if t.startswith("#") else f"#{t}" for t in clip.tags[:5]) or "#直播精華"
    body = clip.reason or "精華片段完整收錄，追蹤開通知不錯過！"
    return f"{clip.title}\n{body}\n{tags}"


@router.get("/{clip_id}/copy")
def get_copy(clip_id: str, repo: Repo = Depends(get_repo)) -> dict:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    return {"copy": repo.get_clip_copy(clip_id)}


@router.post("/{clip_id}/copy")
def generate_copy(
    clip_id: str,
    body: CopyGenBody | None = None,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> dict:
    """生成貼文文案並覆寫存檔（首次與「重新生成」都走這條，同步、數秒內回）。"""
    data = repo.get_clip(clip_id)
    if data is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    clip = Clip.model_validate(data)
    excerpt = ""
    transcript = load_session_transcript(storage, clip.session_id)
    if transcript is not None:  # 讀不到就 excerpt 留空照樣生成（title/tags 還在）
        excerpt = "\n".join(transcript.excerpt(s.src_start, s.src_end) for s in clip.segments)
    platforms = body.platforms if body else []
    text = Copywriter().write(
        clip.title, clip.tags, clip.reason, excerpt,
        [s.trig_text for s in clip.segments], platforms,
    )
    if not text:
        text = _fallback_copy(clip)
    repo.set_clip_copy(clip_id, text)
    return {"copy": text}


@router.put("/{clip_id}/copy")
def save_copy(clip_id: str, body: CopySaveBody, repo: Repo = Depends(get_repo)) -> dict:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    # 空白字串＝清空（存 NULL）→ 下次進 export 頁自動重新生成
    repo.set_clip_copy(clip_id, body.text if body.text.strip() else None)
    return {"status": "saved"}
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_copy.py -q`
Expected: 7 passed

- [ ] **Step 5: 重輸出 openapi contract 並確認 contract 測試過**

```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
uv run pytest tests/test_contract_export.py -q
```

Expected: passed

- [ ] **Step 6: Commit**

```bash
git add backend/api/routes/clips.py tests/test_api_copy.py contracts/openapi/prism-backend-v1.json
git commit -m "feat(api): clip 文案端點——GET 讀檔/POST 生成覆寫/PUT 手改，LLM 失敗走保底"
```

---

### Task 4: 前端接線

**Files:**
- Modify: `web/src/lib/api.ts`（helper 區，`clipPosterUrl` 之後）
- Create: `web/src/data/useClipCopy.ts`
- Modify: `web/src/pages/Export/ExportPage.tsx`
- Modify: `web/src/pages/Export/ExportPage.module.css`（檔尾加 `.hint`）

**Interfaces:**
- Consumes: Task 3 端點；既有 `getJSON/postJSON/putJSON`。
- Produces: `useClipCopy(clipId, platforms) -> { copy, setCopy, regenerate, phase, saveFailed }`。

- [ ] **Step 1: api helper（`web/src/lib/api.ts`）**

```ts
export const getClipCopy = (clipId: string) =>
  getJSON<{ copy: string | null }>(`/api/clips/${clipId}/copy`);
export const generateClipCopy = (clipId: string, platforms: string[]) =>
  postJSON<{ copy: string }>(`/api/clips/${clipId}/copy`, { platforms });
export const saveClipCopy = (clipId: string, copy: string) =>
  putJSON<{ status: string }>(`/api/clips/${clipId}/copy`, { copy });
```

- [ ] **Step 2: hook（新檔 `web/src/data/useClipCopy.ts`）**

```ts
import { useCallback, useEffect, useRef, useState } from "react";
import { generateClipCopy, getClipCopy, saveClipCopy } from "../lib/api";

const SAVE_DEBOUNCE_MS = 800;

export type CopyPhase = "loading" | "generating" | "ready" | "error";

/** Export 頁 AI 文案：進頁讀存檔（無則自動生成）、手改 debounce 存檔、重新生成覆寫。
 * regenerate 前會取消 pending 的手改存檔，避免舊值蓋掉新生成的文案。 */
export function useClipCopy(clipId: string, platforms: string[]) {
  const [copy, setCopyState] = useState("");
  const [phase, setPhase] = useState<CopyPhase>("loading");
  const [saveFailed, setSaveFailed] = useState(false);
  const alive = useRef(true);
  const saveTimer = useRef<number | undefined>(undefined);
  const platformsRef = useRef(platforms); // regenerate 永遠帶「當下」勾選，不重建 callback
  platformsRef.current = platforms;

  useEffect(() => () => {
    alive.current = false;
    window.clearTimeout(saveTimer.current);
  }, []);

  const regenerate = useCallback(async () => {
    window.clearTimeout(saveTimer.current);
    setPhase("generating");
    try {
      const { copy: text } = await generateClipCopy(clipId, platformsRef.current);
      if (!alive.current) return;
      setCopyState(text);
      setSaveFailed(false);
      setPhase("ready");
    } catch {
      if (alive.current) setPhase("error");
    }
  }, [clipId]);

  useEffect(() => {
    let cancelled = false;
    setPhase("loading");
    getClipCopy(clipId)
      .then(({ copy: saved }) => {
        if (cancelled || !alive.current) return;
        if (saved !== null) {
          setCopyState(saved);
          setPhase("ready");
        } else {
          void regenerate(); // 首次進頁：沒存檔就直接真生成（沒有寫死的示意文案）
        }
      })
      .catch(() => {
        if (!cancelled && alive.current) setPhase("error");
      });
    return () => {
      cancelled = true;
    };
  }, [clipId, regenerate]);

  const setCopy = useCallback(
    (text: string) => {
      setCopyState(text);
      window.clearTimeout(saveTimer.current);
      saveTimer.current = window.setTimeout(() => {
        saveClipCopy(clipId, text)
          .then(() => alive.current && setSaveFailed(false))
          .catch(() => alive.current && setSaveFailed(true)); // 存檔失敗不擋輸入
      }, SAVE_DEBOUNCE_MS);
    },
    [clipId],
  );

  return { copy, setCopy, regenerate, phase, saveFailed };
}
```

- [ ] **Step 3: `ExportPage.tsx` 接線**

1. 刪掉 `MOCK_COPY` 常數與其上方 `// TODO(SP4): AI 平台文案生成 …` 註解。
2. import 加 `import { useClipCopy } from "../../data/useClipCopy";`。
3. `ExportView` 內，把 `const [copy, setCopy] = useState(MOCK_COPY);` 換成：

```tsx
  const { copy, setCopy, regenerate, phase: copyPhase, saveFailed } = useClipCopy(clip.id, platforms);
  const copyBusy = copyPhase === "loading" || copyPhase === "generating";
```

4. AI 文案區塊整段換成（badge 拿掉「示意，後端未接」、按鈕啟用、textarea 接相位）：

```tsx
          <div className={styles.sectionTitle}>
            AI 文案<span className={styles.badge}>AI 生成</span>
            <button
              type="button"
              className={styles.linkBtn}
              disabled={copyBusy}
              onClick={() => void regenerate()}
            >
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d="M4 4v5h5M20 20v-5h-5" />
                <path d="M19 9a8 8 0 0 0-14-3M5 15a8 8 0 0 0 14 3" />
              </svg>
              {copyPhase === "generating" ? "生成中…" : "重新生成"}
            </button>
          </div>
          <textarea
            className={styles.textarea}
            rows={6}
            value={copy}
            disabled={copyBusy}
            onChange={(e) => setCopy(e.target.value)}
            placeholder={
              copyPhase === "generating"
                ? "AI 文案生成中…"
                : copyPhase === "error"
                  ? "生成失敗，請按重新生成再試"
                  : "貼文文案"
            }
          />
          {saveFailed && <div className={styles.hint}>文案存檔失敗，繼續編輯會再重試</div>}
```

（「發布」按鈕與其 TODO 註解保持原樣。）

5. `ExportPage.module.css` 檔尾加：

```css
.hint { font-size: 11px; color: var(--text-4); }
```

- [ ] **Step 4: 型別與 build 驗證**

```bash
cd web && npx tsc --noEmit && npx vite build && cd ..
```

Expected: 無型別錯誤、build 成功

- [ ] **Step 5: Commit**

```bash
git add web/src/lib/api.ts web/src/data/useClipCopy.ts web/src/pages/Export/ExportPage.tsx web/src/pages/Export/ExportPage.module.css
git commit -m "feat(web): export 頁 AI 文案接真後端——自動生成/重新生成/手改自動存"
```

---

### Task 5: 全套驗證

- [ ] **Step 1: 全套後端測試**

Run: `uv run pytest -q`
Expected: 全數 passed（435 + 新增 13 條）

- [ ] **Step 2: 收尾**

用 superpowers:finishing-a-development-branch（預期走 Push + PR；merge 後 CI 自動部署，
再照 spec 的驗證清單在 prod 實測：真 clip 首次 GET null → POST 生出繁中三行文案 →
GET 讀回 → PUT 手改 → GET 讀回）。
