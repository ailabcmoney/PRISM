# Browse 後端串接 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 補齊 Browse／後台管理頁的後端缺口——逐字稿/留言端點、Clip tags+reason、候選片預先 render、主播 metadata——讓整條「主播 → 場次 → 備選影片 → 查看來源 → 候選預覽」動線都吃真資料。

**Architecture:** 後端 FastAPI + psycopg Postgres + Storage（S3/Local）blob。新增兩支唯讀端點（逐字稿/留言，讀既有 blob）、一支 upsert 端點（主播 metadata）；在 domain `Clip` 補兩個欄位並於 `plan_to_clip` 接線；在 process job 內對每支候選 inline render。前端只改 `useSourceViews.ts` 由 mock 改真 fetch。

**Tech Stack:** Python 3、FastAPI、pydantic v2、psycopg/psycopg_pool、pytest + testcontainers(Postgres)、React + TypeScript + Vite。

## Global Constraints

- **Contract-first**：改了 route 或 schema 後，必重新匯出契約並確保契約測試過：
  `uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json`
  然後 `uv run pytest tests/test_contract_export.py -v`。該任務的 commit 必含更新後的契約檔。
- **JSON 一律 camelCase**；契約基準是前端型別（`web/src/types/index.ts`、`web/src/data/useSourceViews.ts`）。
- **契約不得含** signed URL、憑證、開發者本機絕對路徑。
- **Commit** 用 Conventional Commits（`feat`/`fix`/`test`/`docs`/`chore`）。
- **測試前置**：`api`/`pool`/`repo` fixtures 需要 Docker（testcontainers 起 Postgres）。render 相關測試以 monkeypatch 取代 `compile_clip`，不需要 ffmpeg。
- **降級原則**：後端能力不足時「回空／降級並記 warning」，不要求前端改型別。

---

### Task 1: domain `Clip` 補 tags/reason，`plan_to_clip` 接線

把 Director 已產出、卻被丟棄的 `reason`/`hashtags` 帶進 `Clip`。

**Files:**
- Modify: `backend/domain/clip.py`（`Clip` 加兩欄）
- Modify: `backend/planning/to_clip.py:217-231`（`plan_to_clip` 回傳帶入）
- Test: `tests/test_to_clip.py`
- Regenerate: `contracts/openapi/prism-backend-v1.json`

**Interfaces:**
- Produces: `Clip.tags: list[str]`、`Clip.reason: str`（camelCase JSON：`tags`/`reason`）。後續任務與前端 `Clip` 型別依賴這兩欄。

- [ ] **Step 1: 寫失敗測試**

在 `tests/test_to_clip.py` 末尾加：

```python
def test_clip_carries_plan_reason_and_hashtags_as_tags():
    clip = _clip()
    assert clip.reason == "完整事件弧"   # 來自 PLAN.reason
    assert clip.tags == ["#扯"]          # 來自 PLAN.hashtags
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_to_clip.py::test_clip_carries_plan_reason_and_hashtags_as_tags -v`
Expected: FAIL（`AttributeError: 'Clip' object has no attribute 'reason'` 或 tags/reason 為預設空值）

- [ ] **Step 3: domain `Clip` 加欄位**

在 `backend/domain/clip.py` 的 `class Clip(_Model):`（約 line 154）欄位區加：

```python
class Clip(_Model):
    id: str
    session_id: str
    title: str
    cover_at: float | None = None
    tags: list[str] = Field(default_factory=list)
    reason: str = ""
    segments: list[VideoSegment] = Field(default_factory=list)
    tracks: list[Track] = Field(default_factory=list)
```

- [ ] **Step 4: `plan_to_clip` 帶入**

在 `backend/planning/to_clip.py` 的 `return Clip(` 區塊（約 line 217）補兩個 kwarg：

```python
    return Clip(
        id=clip_id,
        session_id=session_id,
        title=plan.title,
        tags=plan.hashtags,
        reason=plan.reason,
        cover_at=min(1.0, total / 2),
        segments=segments,
        tracks=[
            Track(id="tr-caption", kind="text", items=subtitles),
            Track(id="tr-headline", kind="text", items=[title]),
            Track(id="tr-fancy", kind="text", items=_fancy_items(plan.fancy_cues, total)),
            Track(id="tr-sticker", kind="sticker", items=stickers),
            Track(id="tr-vfx", kind="vfx", items=vfx),
            Track(id="tr-filter", kind="filter", items=filters),
        ],
    )
```

- [ ] **Step 5: 跑測試確認通過（含既有 to_clip 測試不回歸）**

Run: `uv run pytest tests/test_to_clip.py -v`
Expected: PASS（新測試 + 既有測試全過）

- [ ] **Step 6: 重新匯出契約並驗證**

Run:
```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
uv run pytest tests/test_contract_export.py -v
```
Expected: 契約檔更新（`Clip` schema 多 `tags`/`reason`），契約測試 PASS。

- [ ] **Step 7: Commit**

```bash
git add backend/domain/clip.py backend/planning/to_clip.py tests/test_to_clip.py contracts/openapi/prism-backend-v1.json
git commit -m "feat(clips): carry director reason and hashtags into Clip as reason/tags"
```

---

### Task 2: process job 存 session-scoped 逐字稿 blob

讓逐字稿端點能 O(1) 反查（不用重算影片 sha256）。

**Files:**
- Modify: `backend/asr/cache.py`（加 session-scoped helper）
- Modify: `backend/jobs/process.py`（transcript 就緒後多存一份）
- Test: `tests/test_process_job.py`、`tests/test_asr_cache.py`

**Interfaces:**
- Produces：
  - `session_transcript_key(session_id: str) -> str`（回 `f"sessions/{session_id}/transcript.json"`）
  - `save_session_transcript(storage: Storage, session_id: str, transcript: AnnotatedTranscript) -> None`
  - `load_session_transcript(storage: Storage, session_id: str) -> AnnotatedTranscript | None`
  - Task 3 的端點依賴 `load_session_transcript`。

- [ ] **Step 1: 寫 cache helper 的失敗測試**

在 `tests/test_asr_cache.py` 末尾加：

```python
def test_session_scoped_transcript_round_trip(tmp_path):
    from backend.asr.cache import (
        load_session_transcript,
        save_session_transcript,
        session_transcript_key,
    )
    from backend.asr.models import AnnotatedTranscript, TranscriptSegment
    from backend.store.blobs import LocalStorage

    storage = LocalStorage(tmp_path / "blobs")
    t = AnnotatedTranscript(segments=[TranscriptSegment(start=1.0, end=2.0, speaker="主播", text="嗨")])
    assert load_session_transcript(storage, "sess1") is None
    save_session_transcript(storage, "sess1", t)
    assert storage.exists(session_transcript_key("sess1"))
    got = load_session_transcript(storage, "sess1")
    assert got is not None and got.segments[0].text == "嗨"
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_asr_cache.py::test_session_scoped_transcript_round_trip -v`
Expected: FAIL（`ImportError: cannot import name 'save_session_transcript'`）

- [ ] **Step 3: 加 cache helper**

在 `backend/asr/cache.py` 末尾加：

```python
def session_transcript_key(session_id: str) -> str:
    return f"sessions/{session_id}/transcript.json"


def save_session_transcript(
    storage: Storage, session_id: str, transcript: AnnotatedTranscript
) -> None:
    """存一份 session-scoped 逐字稿，供 transcript 端點 O(1) 反查（免重算影片 sha256）。"""
    key = session_transcript_key(session_id)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "transcript.json"
        tmp.write_text(transcript.model_dump_json(indent=2), encoding="utf-8")
        storage.put(key, tmp)


def load_session_transcript(
    storage: Storage, session_id: str
) -> AnnotatedTranscript | None:
    key = session_transcript_key(session_id)
    if not storage.exists(key):
        return None
    with storage.materialize(key) as path:
        return AnnotatedTranscript.model_validate_json(path.read_text(encoding="utf-8"))
```

（`cache.py` 已 import `Path`、`tempfile`、`AnnotatedTranscript`、`Storage`，無需新增 import。）

- [ ] **Step 4: 跑 cache 測試確認通過**

Run: `uv run pytest tests/test_asr_cache.py -v`
Expected: PASS

- [ ] **Step 5: 寫 process job 的失敗測試**

在 `tests/test_process_job.py` 末尾加：

```python
def test_process_saves_session_scoped_transcript(ctx):
    settings, storage, repo, transcript = ctx
    llm = FakeLLM(
        [
            *_analyst_and_scout(transcript),
            _director_reply(transcript),
            {"passed": True, "issues": [], "notes": ""},
        ]
    )
    handler = make_process_handler(repo, settings, storage, llm=llm, asr=_ExplodingASR())
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())
    assert storage.exists("sessions/sess1/transcript.json")
```

- [ ] **Step 6: 跑測試確認失敗**

Run: `uv run pytest tests/test_process_job.py::test_process_saves_session_scoped_transcript -v`
Expected: FAIL（blob 不存在）

- [ ] **Step 7: process job 存 session-scoped 逐字稿**

在 `backend/jobs/process.py`：import 區加 `save_session_transcript`：

```python
from backend.asr.cache import load_cached_transcript, save_session_transcript, save_transcript
```

在步驟 1（逐字稿就緒）之後、步驟 2（分析）之前插入（約 line 58 後）：

```python
                # 1.5 存一份 session-scoped 逐字稿，給 transcript 端點反查。
                save_session_transcript(storage, session.id, transcript)
```

- [ ] **Step 8: 跑測試確認通過**

Run: `uv run pytest tests/test_process_job.py -v`
Expected: PASS（新測試 + 既有 process 測試全過）

- [ ] **Step 9: Commit**

```bash
git add backend/asr/cache.py backend/jobs/process.py tests/test_asr_cache.py tests/test_process_job.py
git commit -m "feat(sessions): persist session-scoped transcript blob during process"
```

---

### Task 3: `GET /api/sessions/{id}/transcript` 端點

**Files:**
- Modify: `backend/api/routes/sessions.py`（加 `Sentence` model + route）
- Test: `tests/test_api_sessions.py`
- Regenerate: `contracts/openapi/prism-backend-v1.json`

**Interfaces:**
- Consumes: `load_session_transcript`（Task 2）、`get_storage`/`get_repo` deps。
- Produces: `GET /api/sessions/{session_id}/transcript` → `list[Sentence]`，`Sentence = {start: float, end: float, text: str}`。前端 `useTranscript` 依賴它（Task 7）。

- [ ] **Step 1: 寫失敗測試**

在 `tests/test_api_sessions.py` 末尾加：

```python
def test_transcript_endpoint_returns_sentences(api, create_session):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    # 直接種一份 session-scoped 逐字稿 blob（模擬 process 已跑過）
    from backend.asr.cache import save_session_transcript
    from backend.asr.models import AnnotatedTranscript, TranscriptSegment
    save_session_transcript(
        client.app.state.storage,
        sid,
        AnnotatedTranscript(
            segments=[TranscriptSegment(start=5.0, end=8.0, speaker="主播", text="大家晚安")]
        ),
    )
    r = client.get(f"/api/sessions/{sid}/transcript")
    assert r.status_code == 200
    body = r.json()
    assert body == [{"start": 5.0, "end": 8.0, "text": "大家晚安"}]  # 丟棄 speaker


def test_transcript_endpoint_empty_before_process(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    assert client.get(f"/api/sessions/{sid}/transcript").json() == []


def test_transcript_endpoint_unknown_session_is_404(api):
    client, *_ = api
    assert client.get("/api/sessions/nope/transcript").status_code == 404
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_sessions.py -k transcript -v`
Expected: FAIL（404 for all，因為 route 不存在）

- [ ] **Step 3: 加 `Sentence` model 與 route**

在 `backend/api/routes/sessions.py`：import 區加

```python
from pydantic import BaseModel

from backend.asr.cache import load_session_transcript
```

在 module 內（router 定義後）加 model 與 route：

```python
class Sentence(BaseModel):
    start: float
    end: float
    text: str


@router.get("/{session_id}/transcript", response_model=list[Sentence])
def get_transcript(
    session_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> list[Sentence]:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    transcript = load_session_transcript(storage, session_id)
    if transcript is None:  # 尚未跑過 process
        return []
    return [Sentence(start=s.start, end=s.end, text=s.text) for s in transcript.segments]
```

（`get_storage`、`Storage`、`Depends`、`HTTPException` 已在 sessions.py import。）

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_sessions.py -k transcript -v`
Expected: PASS（3 個測試全過）

- [ ] **Step 5: 重新匯出契約並驗證**

Run:
```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
uv run pytest tests/test_contract_export.py -v
```
Expected: 契約多 `/api/sessions/{session_id}/transcript` path 與 `Sentence` schema，契約測試 PASS。

- [ ] **Step 6: Commit**

```bash
git add backend/api/routes/sessions.py tests/test_api_sessions.py contracts/openapi/prism-backend-v1.json
git commit -m "feat(sessions): add GET transcript endpoint"
```

---

### Task 4: `GET /api/sessions/{id}/comments` 端點

parse-on-read：materialize log blob → `AutoDetectChatLogReader` → 映射。

**Files:**
- Modify: `backend/api/routes/sessions.py`（加 `CommentEvent` model + route）
- Test: `tests/test_api_sessions.py`
- Regenerate: `contracts/openapi/prism-backend-v1.json`

**Interfaces:**
- Consumes: `AutoDetectChatLogReader`、`AudienceEventKind`、`ChatLogFormatError`、`get_storage`/`get_repo`。
- Produces: `GET /api/sessions/{session_id}/comments` → `list[CommentEvent]`，
  `CommentEvent = {t: float, type: "chat"|"gift", user: str, text: str, value?: float}`。前端 `useComments` 依賴它（Task 7）。

- [ ] **Step 1: 寫失敗測試**

在 `tests/test_api_sessions.py` 末尾加（`tiny_log.csv` 有 3 則 Lang Live CSV 聊天）：

```python
def test_comments_endpoint_returns_chat_events(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=True).json()["sessionId"]
    r = client.get(f"/api/sessions/{sid}/comments")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 3                       # tiny_log.csv 3 則
    assert all(c["type"] == "chat" for c in body)  # Lang Live CSV 只有 chat
    assert all({"t", "type", "user", "text"} <= set(c) for c in body)


def test_comments_endpoint_empty_without_log(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    assert client.get(f"/api/sessions/{sid}/comments").json() == []


def test_comments_endpoint_unknown_session_is_404(api):
    client, *_ = api
    assert client.get("/api/sessions/nope/comments").status_code == 404
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_sessions.py -k comments -v`
Expected: FAIL（route 不存在 → 404）

- [ ] **Step 3: 加 `CommentEvent` model 與 route**

在 `backend/api/routes/sessions.py`：import 區加

```python
from typing import Literal

from backend.ingest.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.ingest.events import AudienceEventKind
```

（`AutoDetectChatLogReader`、`ChatLogFormatError` 已在檔頭 import，若已存在勿重複；`AudienceEventKind`、`Literal` 需新增。`from pydantic import BaseModel` 已由 Task 3 加入；若尚未有則補上。）

加 model 與 route：

```python
class CommentEvent(BaseModel):
    t: float
    type: Literal["chat", "gift"]
    user: str
    text: str
    value: float | None = None


@router.get("/{session_id}/comments", response_model=list[CommentEvent])
def get_comments(
    session_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> list[CommentEvent]:
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    if session.log_path is None:
        return []
    with storage.materialize(session.log_path) as path:
        try:
            result = AutoDetectChatLogReader().read(
                str(path), video_duration_ms=int(session.duration_sec * 1000)
            )
        except ChatLogFormatError:
            return []  # log 壞掉不擋，回空（比照上片時的降級）
    out: list[CommentEvent] = []
    for e in result.events:
        if e.kind == AudienceEventKind.CHAT:
            out.append(
                CommentEvent(t=e.at_ms / 1000, type="chat", user=e.author or "", text=e.text or "")
            )
        elif e.kind == AudienceEventKind.GIFT:
            label = f"{e.gift_name or '禮物'} ×{e.gift_units}" if e.gift_units else (e.gift_name or "禮物")
            out.append(
                CommentEvent(
                    t=e.at_ms / 1000, type="gift", user=e.author or "", text=label, value=e.gift_value
                )
            )
    return out
```

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_api_sessions.py -k comments -v`
Expected: PASS（3 個測試全過）

- [ ] **Step 5: 重新匯出契約並驗證**

Run:
```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
uv run pytest tests/test_contract_export.py -v
```
Expected: 契約多 `/api/sessions/{session_id}/comments` 與 `CommentEvent` schema，PASS。

- [ ] **Step 6: Commit**

```bash
git add backend/api/routes/sessions.py tests/test_api_sessions.py contracts/openapi/prism-backend-v1.json
git commit -m "feat(sessions): add GET comments endpoint parsing the chat log"
```

---

### Task 5: process job 內對每支候選 inline render

影片還 materialize 著時 render，`renders/{clip.id}.mp4` 就緒供 browse 預覽；單支失敗降級。

**Files:**
- Modify: `backend/jobs/process.py`（加 `_render_previews` helper + 呼叫）
- Test: `tests/test_process_job.py`

**Interfaces:**
- Consumes: `compile_clip`（`backend.render.compiler`）、materialize 的本機影片路徑、`storage.put`。
- Produces: process job 完成後，每支成功 render 的 clip 有 `renders/{clip.id}.mp4`；失敗者記 warning。

- [ ] **Step 1: 寫失敗測試（成功接線 + 降級）**

在 `tests/test_process_job.py` 末尾加：

```python
def _process_replies(transcript):
    return [
        *_analyst_and_scout(transcript),
        _director_reply(transcript),
        {"passed": True, "issues": [], "notes": ""},
    ]


def test_process_renders_a_preview_per_clip(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx
    rendered: list[str] = []

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        rendered.append(clip.id)
        return type("R", (), {"warnings": []})()

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())

    cid = repo.get_clips("sess1")[0]["id"]
    assert cid in rendered
    assert storage.exists(f"renders/{cid}.mp4")


def test_process_preview_render_degrades_on_failure(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx

    def boom(clip, source, out, workdir):
        raise RuntimeError("ffmpeg 掛了")

    monkeypatch.setattr("backend.jobs.process.compile_clip", boom)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    warnings = handler(repo.claim_next_job())

    assert any("預覽 render 失敗" in w for w in warnings)
    clips = repo.get_clips("sess1")
    assert len(clips) == 1                                   # 出片不受影響
    assert not storage.exists(f"renders/{clips[0]['id']}.mp4")
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_process_job.py -k "preview" -v`
Expected: FAIL（render 未接線；成功測試找不到 blob、降級測試無 warning）

- [ ] **Step 3: 加 render helper 與呼叫**

在 `backend/jobs/process.py`：import 區加

```python
import tempfile

from backend.render.compiler import compile_clip
```

在 `make_process_handler` 之前加 module-level helper：

```python
def _render_previews(clips, source: Path, storage: Storage) -> list[str]:
    """對每支候選 inline render → renders/{id}.mp4。影片只下載一次；單支失敗降級成 warning。"""
    warnings: list[str] = []
    for clip in clips:
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / f"{clip.id}.mp4"
                result = compile_clip(clip, source, out, Path(td) / f"work-{clip.id}")
                storage.put(f"renders/{clip.id}.mp4", out)
                warnings += result.warnings
        except Exception as exc:  # noqa: BLE001 — 單支 render 失敗不擋其餘與整個 job
            warnings.append(f"{clip.id} 預覽 render 失敗：{type(exc).__name__}: {exc}")
    return warnings
```

在 `handle` 內、placement 之後、`with storage.materialize(...) as video:` 區塊**仍開著**時（步驟 2.5 之後、離開 `with log_cm` 之前）插入：

```python
                # 2.6 預先 render 每支候選：影片還 materialize 著，只下載一次。
                repo.set_job_progress(job.id, 0.85, "預覽 render")
                place_warnings += _render_previews(clips, Path(video), storage)
```

（`video` 是 `storage.materialize(session.video_path)` 產出的本機路徑；`place_warnings` 已在 `handle` 開頭宣告並最終回傳。）

- [ ] **Step 4: 跑測試確認通過**

Run: `uv run pytest tests/test_process_job.py -v`
Expected: PASS（新 2 測試 + 既有 process 測試全過；既有測試因 render 降級而多 warning，但斷言不受影響）

- [ ] **Step 5: Commit**

```bash
git add backend/jobs/process.py tests/test_process_job.py
git commit -m "feat(process): eagerly render a preview per candidate clip"
```

---

### Task 6: 主播 metadata upsert 端點 + 種子腳本

**Files:**
- Modify: `backend/store/repo.py`（加 `upsert_streamer_meta`）
- Modify: `backend/api/routes/streamers.py`（加 `StreamerMeta` model + `PUT` route）
- Create: `scripts/seed_streamers.py`
- Test: `tests/test_store_repo.py`、`tests/test_api_streamers.py`
- Regenerate: `contracts/openapi/prism-backend-v1.json`

**Interfaces:**
- Produces:
  - `repo.upsert_streamer_meta(id: str, contract: str, rookie: bool, skills: list[str], name: str | None = None) -> None`
  - `PUT /api/streamers/{streamer_id}`，body `{name?, contract, rookie, skills}` → `Streamer`。

- [ ] **Step 1: 寫 repo 失敗測試**

在 `tests/test_store_repo.py` 末尾加：

```python
def test_upsert_streamer_meta_sets_and_upload_does_not_clobber(repo):
    repo.upsert_streamer_meta("3654414", "簽約", True, ["雜談", "唱歌"], name="村莊妮")
    s = repo.list_streamers()[0]
    assert s.contract == "簽約" and s.rookie is True and s.skills == ["雜談", "唱歌"]
    # 之後上片（只帶 id+name）不該把 metadata 洗回預設
    repo.upsert_streamer("3654414", "村莊妮改名")
    s = repo.list_streamers()[0]
    assert s.name == "村莊妮改名"
    assert s.contract == "簽約" and s.rookie is True and s.skills == ["雜談", "唱歌"]
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `uv run pytest tests/test_store_repo.py::test_upsert_streamer_meta_sets_and_upload_does_not_clobber -v`
Expected: FAIL（`AttributeError: 'Repo' object has no attribute 'upsert_streamer_meta'`）

- [ ] **Step 3: 加 repo 方法**

在 `backend/store/repo.py` 的 streamers 區塊（`list_streamers` 後）加：

```python
    def upsert_streamer_meta(
        self,
        id: str,
        contract: str,
        rookie: bool,
        skills: list[str],
        name: str | None = None,
    ) -> None:
        """後台維護主播 metadata。ON CONFLICT 更新 contract/rookie/skills；
        name 給 None 時保留既有（不覆寫）。與上片路徑的 upsert_streamer 分開，
        後者只碰 name、永不動 metadata。"""
        with self.pool.connection() as conn:
            conn.execute(
                "INSERT INTO streamers (id, name, contract, rookie, skills, created_at)"
                " VALUES (%s,%s,%s,%s,%s,%s)"
                " ON CONFLICT (id) DO UPDATE SET"
                " name = COALESCE(%s, streamers.name),"
                " contract = EXCLUDED.contract,"
                " rookie = EXCLUDED.rookie,"
                " skills = EXCLUDED.skills",
                (id, name or id, contract, rookie, Jsonb(skills), name),
            )
```

- [ ] **Step 4: 跑 repo 測試確認通過**

Run: `uv run pytest tests/test_store_repo.py -k streamer -v`
Expected: PASS（新測試 + 既有 `test_streamer_upsert_and_list` 全過）

- [ ] **Step 5: 寫 API 失敗測試**

在 `tests/test_api_streamers.py` 末尾加：

```python
def test_put_streamer_upserts_metadata(api):
    client, repo, _ = api
    r = client.put(
        "/api/streamers/3654414",
        json={"name": "村莊妮", "contract": "簽約", "rookie": True, "skills": ["雜談"]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "3654414"
    assert body["contract"] == "簽約" and body["rookie"] is True and body["skills"] == ["雜談"]
    # 也真的落 DB
    assert repo.list_streamers()[0].contract == "簽約"
```

- [ ] **Step 6: 跑測試確認失敗**

Run: `uv run pytest tests/test_api_streamers.py::test_put_streamer_upserts_metadata -v`
Expected: FAIL（405/404，PUT route 不存在）

- [ ] **Step 7: 加 `StreamerMeta` model 與 PUT route**

在 `backend/api/routes/streamers.py`：import 區加 `from pydantic import BaseModel`，並加：

```python
class StreamerMeta(BaseModel):
    name: str | None = None
    contract: str = "非簽約"
    rookie: bool = False
    skills: list[str] = []


@router.put("/streamers/{streamer_id}", response_model=Streamer, response_model_by_alias=True)
def put_streamer(
    streamer_id: str, body: StreamerMeta, repo: Repo = Depends(get_repo)
) -> Streamer:
    repo.upsert_streamer_meta(
        streamer_id, body.contract, body.rookie, body.skills, name=body.name
    )
    return next(s for s in repo.list_streamers() if s.id == streamer_id)
```

- [ ] **Step 8: 跑 API 測試確認通過**

Run: `uv run pytest tests/test_api_streamers.py -v`
Expected: PASS

- [ ] **Step 9: 建種子腳本**

Create `scripts/seed_streamers.py`：

```python
"""種子：手動維護主播 metadata（簽約/新人/才藝）。

用法（指向共用或 tunnel 的 Postgres）：
    PRISM_DATABASE_URL=postgresql://... uv run python scripts/seed_streamers.py
"""

from __future__ import annotations

from backend.config import get_settings
from backend.store.db import init_schema, make_pool
from backend.store.repo import Repo

STREAMERS = [
    {"id": "3654414", "name": "村莊妮", "contract": "簽約", "rookie": False, "skills": ["雜談", "唱歌"]},
    {"id": "7000001", "name": "新人小美", "contract": "非簽約", "rookie": True, "skills": ["遊戲"]},
]


def main() -> None:
    settings = get_settings()
    pool = make_pool(settings.database_url)
    init_schema(pool)
    repo = Repo(pool)
    for s in STREAMERS:
        repo.upsert_streamer_meta(
            s["id"], s["contract"], s["rookie"], s["skills"], name=s["name"]
        )
        print(f"upserted streamer {s['id']} ({s['name']})")
    pool.close()


if __name__ == "__main__":
    main()
```

- [ ] **Step 10: 重新匯出契約並驗證**

Run:
```bash
uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json
uv run pytest tests/test_contract_export.py -v
```
Expected: 契約多 `PUT /api/streamers/{streamer_id}` 與 `StreamerMeta` schema，PASS。

- [ ] **Step 11: Commit**

```bash
git add backend/store/repo.py backend/api/routes/streamers.py scripts/seed_streamers.py \
        tests/test_store_repo.py tests/test_api_streamers.py contracts/openapi/prism-backend-v1.json
git commit -m "feat(streamers): add PUT streamer metadata endpoint and seed script"
```

---

### Task 7: 前端 `useSourceViews` 由 mock 改真 fetch

**Files:**
- Modify: `web/src/data/useSourceViews.ts`

**Interfaces:**
- Consumes: `GET /api/sessions/{id}/transcript`（Task 3）、`GET /api/sessions/{id}/comments`（Task 4）、`getJSON`（`web/src/lib/api.ts`）。
- Produces: `useTranscript(sessionId)`/`useComments(sessionId)` **維持回陣列**（`Sentence[]`/`CommentEvent[]`），呼叫端 `SourceDrawer` 不用改。

- [ ] **Step 1: 改寫 `useSourceViews.ts`**

整檔改為：

```typescript
import { useEffect, useState } from "react";
import { getJSON } from "../lib/api";

export type Sentence = { start: number; end: number; text: string };
export type CommentEvent = { t: number; type: "chat" | "gift"; user: string; text: string; value?: number };

/** 回陣列（未載入 → []），內部管理 loading，呼叫端不變。 */
function useSource<T>(path: string | null): T[] {
  const [data, setData] = useState<T[]>([]);
  useEffect(() => {
    if (path === null) {
      setData([]);
      return;
    }
    let alive = true;
    getJSON<T[]>(path)
      .then((d) => alive && setData(d))
      .catch(() => alive && setData([]));
    return () => {
      alive = false;
    };
  }, [path]);
  return data;
}

export const useTranscript = (sessionId: string | null): Sentence[] =>
  useSource<Sentence>(sessionId ? `/api/sessions/${sessionId}/transcript` : null);

export const useComments = (sessionId: string | null): CommentEvent[] =>
  useSource<CommentEvent>(sessionId ? `/api/sessions/${sessionId}/comments` : null);
```

- [ ] **Step 2: typecheck + build（前端無單元測試框架，用 build 當驗證）**

Run: `cd web && npm run build`
Expected: PASS（`tsc` 型別過、`vite build` 成功；`SourceDrawer` 的 `transcript.map`/`comments.map` 因簽章不變而無型別錯誤）

- [ ] **Step 3: Commit**

```bash
git add web/src/data/useSourceViews.ts
git commit -m "feat(web): wire Browse source drawer transcript/comments to real API"
```

---

## 收尾驗證（全部任務後）

- [ ] **後端全測**：`uv run pytest -q`（需 Docker）Expected: 全過。
- [ ] **契約無 diff**：`uv run pytest tests/test_contract_export.py -v` Expected: PASS。
- [ ] **前端建置**：`cd web && npm run build` Expected: PASS。
- [ ] **端到端手動驗證（/verify）**：起後端（指向 tunnel DB）+ `npm run dev`，Browse 頁選主播/場次 → 查看逐字稿/留言（真資料）、候選片卡有 tags/選擇原因、點卡預覽播得出 render 成品；`PRISM_DATABASE_URL=... uv run python scripts/seed_streamers.py` 後 StreamerList 顯示簽約/新人/才藝。

## 自我檢查（spec 覆蓋）

- A 逐字稿端點 → Task 2（持久化）+ Task 3（端點）✓
- B 留言端點 → Task 4 ✓
- C Clip tags+reason → Task 1 ✓
- D 候選片預先 render → Task 5 ✓
- E 主播 metadata → Task 6 ✓
- 契約 re-export → Task 1/3/4/6 各含 ✓
- 前端收尾 → Task 7 ✓
