# Plan 2 — Durable blobs → Amazon S3 (Implementation Plan)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the durable large files (source video + log, ASR transcripts, rendered
clips) off the instance's local disk into an S3 bucket, so the compute instance becomes
stateless. fx-cache stays local (regenerable).

**Architecture:** A `Storage` abstraction (`backend/store/blobs.py`) with two
implementations — `S3Storage` (boto3) for prod and `LocalStorage` (filesystem) for
tests/offline — selected by whether `PRISM_BLOB_BUCKET` is set. ffmpeg/whisper require
local paths, so reads go through `materialize(key)` (downloads to a temp path, cleaned up
after use) and writes go through `put(key, local_path)`. `session.video_path` /
`session.log_path` change meaning from a local filesystem path to a **storage key**.
Serving a video returns a presigned S3 URL redirect under S3Storage, or a `FileResponse`
under LocalStorage.

**Tech Stack:** Python 3.12, FastAPI, boto3, Amazon S3, Terraform, moto (S3 mock for tests).

**Spec:** `docs/superpowers/specs/2026-07-15-durable-storage-migration-design.md`
(Plan 2 of 3; Plan 1 = Postgres [done], Plan 3 = one-time data migration).

## Global Constraints

- Builds on Plan 1: the branch already runs on Postgres. Do **not** re-open Plan 1 files
  except as noted.
- `Storage` has one interface; `LocalStorage` and `S3Storage` behave identically except
  serving (`presigned_url` returns `None` for local; `local_path` returns `None` for S3).
- **Key scheme:** `sessions/{session_id}/source.mp4`, `sessions/{session_id}/log.csv`,
  `renders/{clip_id}.mp4`, `transcripts/{sha256}.json`. `session.video_path` /
  `session.log_path` now store these keys, not filesystem paths.
- Tests leave `PRISM_BLOB_BUCKET` unset → `LocalStorage` rooted at `data_dir`. This keeps
  `FileResponse` Range/200 behaviour so `test_source_supports_range` and
  `test_render_job_produces_video` stay valid. S3Storage is tested separately with `moto`.
- fx-cache (`backend/render/fancytext.py`, `settings.fancy_cache_dir`) stays on local disk
  — do not touch it.
- Tests still need Docker (Plan 1's testcontainers Postgres). Bucket name in prod is
  `prism-data-519286399668` (account `519286399668`, region `us-east-1`).
- Do **not** `git push` this branch (matches the `worktree-feat*` deploy trigger).
- Vendored `assets/` must be present in the worktree (see Plan 1 note) for the pipeline
  tests: `cp -R <main-checkout>/assets/. assets/`.

## File map

| File | Change |
|---|---|
| `backend/store/blobs.py` | **new** — `Storage`, `LocalStorage`, `S3Storage`, `make_storage` |
| `backend/config.py` | add `blob_bucket`, `blob_region` |
| `backend/api/deps.py` | add `get_storage` |
| `backend/api/app.py` | build storage, expose on `app.state`, pass into handlers |
| `backend/api/routes/sessions.py` | upload → temp+put keys; `get_source` → storage |
| `backend/api/routes/clips.py` | `get_video` → storage |
| `backend/asr/cache.py` | transcript cache → storage-backed, `transcript_key` |
| `backend/jobs/process.py` | materialize video+log; storage-backed cache |
| `backend/jobs/render.py` | materialize source; put render output |
| `infra/app/storage.tf` | **new** — S3 bucket + public-access-block + versioning + SSE |
| `infra/app/iam.tf` | add RW policy on the app bucket |
| `infra/app/outputs.tf` | add `app_data_bucket` |
| `.github/workflows/deploy.yml` | write `PRISM_BLOB_BUCKET` / `PRISM_BLOB_REGION` |
| `scripts/dev/db-tunnel.sh` | **new** — dev SSH tunnel to the Postgres |
| `.env.example`, `README.md` | document blob + tunnel env |
| tests | `test_blobs.py` (new); update `test_asr_cache`, `test_api_sessions`, `test_api_clips_and_jobs`, `test_api_e2e`, `test_api_render`, `test_process_job` |

---

### Task 1: Storage abstraction + config + deps + unit tests

**Files:**
- Create: `backend/store/blobs.py`
- Modify: `backend/config.py`
- Modify: `pyproject.toml` (add `boto3`; add `moto[s3]` to dev)
- Create: `tests/test_blobs.py`

**Interfaces:**
- Produces:
  - `backend.store.blobs.Storage` (Protocol): `put(key, local_path)`,
    `materialize(key) -> ContextManager[Path]`, `presigned_url(key, expires=3600) -> str | None`,
    `local_path(key) -> Path | None`, `exists(key) -> bool`, `delete(key) -> None`.
  - `LocalStorage(root: Path)`, `S3Storage(bucket: str, region: str)`,
    `make_storage(settings) -> Storage`.
  - `Settings.blob_bucket: str` (env `PRISM_BLOB_BUCKET`, empty → local),
    `Settings.blob_region: str` (env `PRISM_BLOB_REGION`, default `us-east-1`).

Additive — nothing else imports it yet, so the suite stays green.

- [ ] **Step 1: Add dependencies**

In `pyproject.toml`, add `boto3` to `[project].dependencies` (keep alphabetical-ish order,
after `pydantic-settings` is fine) and `moto[s3]` to the `dev` group:

```toml
  "openai>=2.45.0",
  "psycopg[binary,pool]>=3.2,<4",
  "boto3>=1.35,<2",
  "pydantic>=2.12,<3",
```

```toml
dev = [
  "httpx>=0.28,<1",
  "moto[s3]>=5.0,<6",
  "pytest>=8.4,<9",
  "testcontainers[postgres]>=4.8,<5",
]
```

Run: `uv sync`
Expected: installs `boto3`, `botocore`, `moto` with no error.

- [ ] **Step 2: Write the failing blob tests**

Create `tests/test_blobs.py`:

```python
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from backend.store.blobs import LocalStorage, S3Storage, make_storage

_BUCKET = "prism-data-test"


# ── LocalStorage ──────────────────────────────────────────────


def test_local_put_exists_materialize_delete(tmp_path: Path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"hello")
    store = LocalStorage(tmp_path / "root")

    assert store.exists("a/b.bin") is False
    store.put("a/b.bin", src)
    assert store.exists("a/b.bin") is True

    with store.materialize("a/b.bin") as local:
        assert local.read_bytes() == b"hello"

    assert store.presigned_url("a/b.bin") is None
    assert store.local_path("a/b.bin") == (tmp_path / "root" / "a" / "b.bin")

    store.delete("a/b.bin")
    assert store.exists("a/b.bin") is False


# ── S3Storage (moto) ──────────────────────────────────────────


@pytest.fixture
def s3_store():
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket=_BUCKET)
        yield S3Storage(_BUCKET, "us-east-1")


def test_s3_put_exists_materialize_delete(s3_store, tmp_path: Path):
    src = tmp_path / "src.bin"
    src.write_bytes(b"world")

    assert s3_store.exists("k/v.bin") is False
    s3_store.put("k/v.bin", src)
    assert s3_store.exists("k/v.bin") is True

    with s3_store.materialize("k/v.bin") as local:
        assert local.read_bytes() == b"world"

    s3_store.delete("k/v.bin")
    assert s3_store.exists("k/v.bin") is False


def test_s3_presigned_url_points_at_key(s3_store):
    url = s3_store.presigned_url("k/v.bin", expires=60)
    assert _BUCKET in url and "k/v.bin" in url
    assert s3_store.local_path("k/v.bin") is None


# ── factory ───────────────────────────────────────────────────


def test_make_storage_selects_local_when_no_bucket(tmp_path: Path):
    from backend.config import Settings

    store = make_storage(Settings(data_dir=tmp_path, blob_bucket=""))
    assert isinstance(store, LocalStorage)


def test_make_storage_selects_s3_when_bucket_set(tmp_path: Path):
    from backend.config import Settings

    with mock_aws():
        store = make_storage(Settings(data_dir=tmp_path, blob_bucket=_BUCKET))
    assert isinstance(store, S3Storage)
```

Run: `uv run pytest tests/test_blobs.py -v`
Expected: FAIL with `ModuleNotFoundError: backend.store.blobs`.

- [ ] **Step 3: Create `backend/store/blobs.py`**

```python
"""Blob 儲存抽象。一個介面、兩個實作：
- S3Storage（prod）：大檔存 S3，durable、與 instance 解耦。
- LocalStorage（測試/離線）：存本機 data_dir，行為等同遷移前。

ffmpeg / whisper 只能吃本機路徑，所以 materialize(key) 會把物件下載到 temp、交出本機
路徑、用完清掉。serving 時 S3 用 presigned_url、local 用 local_path + FileResponse。
"""

from __future__ import annotations

from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
import shutil
import tempfile
from typing import Iterator, Protocol, runtime_checkable

import boto3
from botocore.exceptions import ClientError


@runtime_checkable
class Storage(Protocol):
    def put(self, key: str, local_path: Path) -> None: ...
    def materialize(self, key: str) -> AbstractContextManager[Path]: ...
    def presigned_url(self, key: str, expires: int = 3600) -> str | None: ...
    def local_path(self, key: str) -> Path | None: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


class LocalStorage:
    """檔案系統實作。key 就是 root 底下的相對路徑。"""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _p(self, key: str) -> Path:
        return self.root / key

    def put(self, key: str, local_path: Path) -> None:
        dest = self._p(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if Path(local_path).resolve() != dest.resolve():
            shutil.copyfile(local_path, dest)

    @contextmanager
    def materialize(self, key: str) -> Iterator[Path]:
        yield self._p(key)  # 已是本機檔，不必下載也不必清

    def presigned_url(self, key: str, expires: int = 3600) -> str | None:
        return None  # local 用 local_path + FileResponse 服務

    def local_path(self, key: str) -> Path | None:
        return self._p(key)

    def exists(self, key: str) -> bool:
        return self._p(key).exists()

    def delete(self, key: str) -> None:
        self._p(key).unlink(missing_ok=True)


class S3Storage:
    """S3 實作。credentials 由環境（instance .env / dev AWS profile）提供。"""

    def __init__(self, bucket: str, region: str) -> None:
        self.bucket = bucket
        self.client = boto3.client("s3", region_name=region)

    def put(self, key: str, local_path: Path) -> None:
        self.client.upload_file(str(local_path), self.bucket, key)

    @contextmanager
    def materialize(self, key: str) -> Iterator[Path]:
        with tempfile.TemporaryDirectory() as td:
            local = Path(td) / Path(key).name
            self.client.download_file(self.bucket, key, str(local))
            yield local

    def presigned_url(self, key: str, expires: int = 3600) -> str | None:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires,
        )

    def local_path(self, key: str) -> Path | None:
        return None

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except ClientError:
            return False

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)


def make_storage(settings) -> Storage:
    """PRISM_BLOB_BUCKET 有設 → S3，否則 → 本機 data_dir。"""
    if settings.blob_bucket:
        return S3Storage(settings.blob_bucket, settings.blob_region)
    return LocalStorage(settings.data_dir)
```

- [ ] **Step 4: Add the blob settings to `backend/config.py`**

Add the two fields right after `database_url`:

```python
    database_url: str = "postgresql://prism:prism@localhost:5432/prism"
    # PRISM_BLOB_BUCKET — S3 bucket for durable blobs. Empty → LocalStorage (tests/offline).
    blob_bucket: str = ""
    blob_region: str = "us-east-1"
```

- [ ] **Step 5: Run the blob tests**

Run: `uv run pytest tests/test_blobs.py -v`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock backend/store/blobs.py backend/config.py tests/test_blobs.py
git commit -m "feat(store): add Storage abstraction (LocalStorage + S3Storage)"
```

---

### Task 2: Source blobs → S3 (upload, serve, process, transcripts, render source)

**Files:**
- Modify: `backend/api/deps.py`
- Modify: `backend/api/app.py`
- Modify: `backend/api/routes/sessions.py`
- Modify: `backend/asr/cache.py`
- Modify: `backend/jobs/process.py`
- Modify: `backend/jobs/render.py` (materialize source; output still local this task)
- Modify: `tests/test_asr_cache.py`, `tests/test_api_sessions.py`,
  `tests/test_api_clips_and_jobs.py`, `tests/test_api_e2e.py`, `tests/test_process_job.py`

**Interfaces:**
- Consumes: `make_storage`, `Storage`, `LocalStorage` (Task 1).
- Produces:
  - `backend.api.deps.get_storage(request) -> Storage`
  - `app.state.storage`; handler factories now take storage:
    `make_process_handler(repo, settings, storage, llm=None, asr=None)`,
    `make_render_handler(repo, settings, storage)`.
  - `backend.asr.cache.transcript_key(video: Path) -> str`,
    `load_cached_transcript(storage, video: Path)`, `save_transcript(storage, video, transcript)`.
  - Upload stores keys in `video_path`/`log_path`; `GET /source` serves via storage.

This is one task: `video_path` semantics change ripples through upload → serve → process →
transcripts → render-source simultaneously; splitting further would leave red tests.

- [ ] **Step 1: Add `get_storage` to `backend/api/deps.py`**

```python
"""依賴注入：Repo / JobWorker / Storage 掛在 app.state，路由從這裡取。"""

from __future__ import annotations

from fastapi import Request

from backend.jobs.worker import JobWorker
from backend.store.blobs import Storage
from backend.store.repo import Repo


def get_repo(request: Request) -> Repo:
    return request.app.state.repo


def get_worker(request: Request) -> JobWorker:
    return request.app.state.worker


def get_storage(request: Request) -> Storage:
    return request.app.state.storage
```

- [ ] **Step 2: Build storage in the app lifespan (`backend/api/app.py`)**

Add the import and construct storage; pass it into the handlers and `app.state`:

```python
from backend.store.blobs import make_storage
from backend.store.db import init_schema, make_pool
from backend.store.repo import Repo


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    pool = make_pool(settings.database_url)
    init_schema(pool)
    repo = Repo(pool)
    storage = make_storage(settings)
    worker = JobWorker(repo, {
        "process": make_process_handler(repo, settings, storage),
        "render": make_render_handler(repo, settings, storage),
    })
    app.state.repo = repo
    app.state.storage = storage
    app.state.worker = worker
    worker.start()  # 內含 recover()：把上次被砍在 running 的 job 重排
    try:
        yield
    finally:
        worker.stop()
        pool.close()
```

- [ ] **Step 3: Rewrite `backend/asr/cache.py` to be storage-backed**

```python
"""逐字稿 sidecar 快取。key = 影片內容的 sha256 —— 重跑 job 不必重付 30-60 分鐘 ASR。

用內容而非檔名當 key：同一支影片就算改名或重新上傳，也命中同一份逐字稿。
逐字稿本身存進 Storage（prod 在 S3、測試在本機）。
"""

from __future__ import annotations

import hashlib
from pathlib import Path
import tempfile

from backend.asr.models import AnnotatedTranscript
from backend.store.blobs import Storage

_CHUNK = 1 << 20  # 1 MiB


def _sha256(video: Path) -> str:
    h = hashlib.sha256()
    with video.open("rb") as fh:
        while chunk := fh.read(_CHUNK):
            h.update(chunk)
    return h.hexdigest()


def transcript_key(video: Path) -> str:
    return f"transcripts/{_sha256(video)}.json"


def load_cached_transcript(storage: Storage, video: Path) -> AnnotatedTranscript | None:
    key = transcript_key(video)
    if not storage.exists(key):
        return None
    with storage.materialize(key) as path:
        return AnnotatedTranscript.model_validate_json(path.read_text(encoding="utf-8"))


def save_transcript(storage: Storage, video: Path, transcript: AnnotatedTranscript) -> None:
    key = transcript_key(video)
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "transcript.json"
        tmp.write_text(transcript.model_dump_json(indent=2), encoding="utf-8")
        storage.put(key, tmp)
```

- [ ] **Step 4: Rewrite the upload + serve in `backend/api/routes/sessions.py`**

Replace the imports block (lines 6–21), the `create_session` body, and `get_source`.
Add `tempfile` + `RedirectResponse` + storage imports:

```python
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import subprocess
import tempfile
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response

from backend.api.deps import get_repo, get_storage, get_worker
from backend.config import Settings, get_settings
from backend.ingest.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.jobs.worker import JobWorker
from backend.store.blobs import Storage
from backend.store.models import Session
from backend.store.repo import Repo, SessionRow
```

Replace `create_session` (from `@router.post("", status_code=201)` through its `return`)
with the temp-then-put version that stores keys:

```python
@router.post("", status_code=201)
def create_session(
    video: UploadFile = File(...),
    streamerId: str = Form(...),
    streamerName: str = Form(...),
    title: str = Form(...),
    log: UploadFile | None = File(None),
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> dict[str, str]:
    session_id = uuid.uuid4().hex
    video_key = f"sessions/{session_id}/source.mp4"
    log_key: str | None = None

    with tempfile.TemporaryDirectory() as td:
        tmp_video = Path(td) / "source.mp4"
        _save_upload(video, tmp_video)
        try:
            duration = _probe_duration(tmp_video)
        except (subprocess.CalledProcessError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"無法讀取影片長度：{exc}") from exc

        comment_count = 0
        if log is not None:
            tmp_log = Path(td) / "log.csv"
            _save_upload(log, tmp_log)
            try:
                result = AutoDetectChatLogReader().read(
                    str(tmp_log), video_duration_ms=int(duration * 1000)
                )
                comment_count = len(result.events)
                log_key = f"sessions/{session_id}/log.csv"
                storage.put(log_key, tmp_log)
            except ChatLogFormatError:
                log_key = None  # log 壞掉不擋建立 session，只是沒有反應型訊號

        storage.put(video_key, tmp_video)

    repo.upsert_streamer(streamerId, streamerName)
    repo.create_session(
        SessionRow(
            id=session_id,
            streamer_id=streamerId,
            title=title,
            duration_sec=duration,
            comment_count=comment_count,
            gift_count=0,
            highlight_count=0,
            video_path=video_key,
            log_path=log_key,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
    )
    return {"sessionId": session_id}
```

Replace `get_source` with the storage-aware version:

```python
@router.get("/{session_id}/source")
def get_source(
    session_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    session = repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    url = storage.presigned_url(session.video_path)
    if url is not None:  # S3：轉址到 presigned URL（原生支援 Range，且卸掉 instance 流量）
        return RedirectResponse(url)
    # LocalStorage：FileResponse 原生支援 Range（Starlette 會處理 206）
    return FileResponse(storage.local_path(session.video_path), media_type="video/mp4")
```

(The `settings` parameter is no longer used by these two handlers — remove it from their
signatures as shown. `get_settings` import stays for other handlers.)

- [ ] **Step 5: Materialize source + log in `backend/jobs/process.py`**

Replace the factory signature and `handle` body:

```python
from __future__ import annotations

from contextlib import nullcontext
from pathlib import Path

from backend.asr.cache import load_cached_transcript, save_transcript
from backend.asr.whisper import ASRProvider, FasterWhisperASR
from backend.config import Settings
from backend.jobs.worker import JobHandler
from backend.llm.client import LLMProvider
from backend.pipeline import analyse
from backend.store.blobs import Storage
from backend.store.models import Job
from backend.store.repo import Repo


def make_process_handler(
    repo: Repo,
    settings: Settings,
    storage: Storage,
    llm: LLMProvider | None = None,
    asr: ASRProvider | None = None,
) -> JobHandler:
    def handle(job: Job) -> list[str]:
        session = repo.get_session(job.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{job.session_id}")

        with storage.materialize(session.video_path) as video:
            log_cm = (
                storage.materialize(session.log_path)
                if session.log_path
                else nullcontext(None)
            )
            with log_cm as log:
                # 1. 逐字稿：先查快取
                repo.set_job_progress(job.id, 0.05, "檢查逐字稿快取")
                transcript = load_cached_transcript(storage, video)
                if transcript is None:
                    repo.set_job_progress(job.id, 0.1, "轉錄中（首次，約需數分鐘）")
                    provider = asr or FasterWhisperASR()
                    transcript = provider.transcribe(video)
                    save_transcript(storage, video, transcript)

                # 2. 分析（沿用 Phase 2a 的 pipeline；逐字稿已備好，注入避免重轉）
                repo.set_job_progress(job.id, 0.5, "分析選段與導演")
                clips = analyse(
                    video=video,
                    log=Path(log) if log else None,
                    duration_sec=session.duration_sec,
                    session_id=session.id,
                    llm=llm,
                    transcript=transcript,
                )

        # 3. 落 DB（重跑先清舊）
        repo.set_job_progress(job.id, 0.9, "寫入結果")
        repo.clear_clips(session.id)
        for clip in clips:
            repo.save_clip(clip.id, session.id, clip.model_dump_json(by_alias=True))
        repo.set_session_counts(session.id, highlight_count=len(clips))

        if not clips:
            return ["這支直播沒有產出任何精華片段（可能候選過稀或全被審片閘門退件）"]
        return []

    return handle
```

- [ ] **Step 6: Materialize source in `backend/jobs/render.py` (output stays local this task)**

```python
"""render job：clip → mp4。來源影片從 Storage materialize 下來給 ffmpeg。

= Phase 3a 的 compile_clip，外加：讀 clip 與其來源影片、進度回報、warnings 落 job。
本任務只改「讀來源」；render 產物仍寫本機 renders_dir（Task 3 才搬 S3）。
"""
from __future__ import annotations

from backend.config import Settings
from backend.domain.clip import Clip
from backend.jobs.worker import JobHandler
from backend.render.compiler import compile_clip
from backend.store.blobs import Storage
from backend.store.models import Job
from backend.store.repo import Repo


def make_render_handler(repo: Repo, settings: Settings, storage: Storage) -> JobHandler:
    def handle(job: Job) -> list[str]:
        if not job.clip_id:
            raise ValueError("render job 沒有 clip_id")
        data = repo.get_clip(job.clip_id)
        if data is None:
            raise ValueError(f"clip 不存在：{job.clip_id}")
        clip = Clip.model_validate(data)
        session = repo.get_session(clip.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{clip.session_id}")

        repo.set_job_progress(job.id, 0.1, "切段拼接")
        out = settings.renders_dir / f"{clip.id}.mp4"
        with storage.materialize(session.video_path) as source:
            result = compile_clip(clip, source, out, settings.renders_dir / f"work-{clip.id}")
        repo.set_job_progress(job.id, 0.95, "完成")
        return result.warnings

    return handle
```

- [ ] **Step 7: Add a `storage` fixture to `tests/conftest.py`**

After the `repo` fixture:

```python
@pytest.fixture
def storage(tmp_path):
    from backend.store.blobs import LocalStorage

    return LocalStorage(tmp_path / "blobs")
```

(The `api` fixture already builds its own `LocalStorage` via the app lifespan rooted at the
tmp `data_dir`; tests that need to pre-seed use `client.app.state.storage`.)

- [ ] **Step 8: Rewrite `tests/test_asr_cache.py`**

```python
from pathlib import Path

from backend.asr.cache import load_cached_transcript, save_transcript, transcript_key
from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.store.blobs import LocalStorage


def test_cache_key_follows_content_not_name(tmp_path: Path):
    a = tmp_path / "a.mp4"
    a.write_bytes(b"video-bytes")
    b = tmp_path / "b.mp4"
    b.write_bytes(b"video-bytes")  # 同內容不同檔名
    assert transcript_key(a) == transcript_key(b)


def test_save_then_load_round_trip(tmp_path: Path):
    store = LocalStorage(tmp_path / "blobs")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"xyz")
    t = AnnotatedTranscript(
        segments=[TranscriptSegment(start=0.0, end=1.0, speaker="主播", text="哈囉")]
    )
    save_transcript(store, video, t)
    loaded = load_cached_transcript(store, video)
    assert loaded is not None
    assert loaded.segments[0].text == "哈囉"


def test_miss_returns_none(tmp_path: Path):
    store = LocalStorage(tmp_path / "blobs")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"xyz")
    assert load_cached_transcript(store, video) is None
```

- [ ] **Step 9: Update `tests/test_api_sessions.py` persistence assertion**

Replace the last assertion of `test_create_session_returns_id_and_persists`:

```python
def test_create_session_returns_id_and_persists(api, create_session):
    client, repo, _ = api
    resp = create_session(client)
    assert resp.status_code == 201
    sid = resp.json()["sessionId"]
    session = repo.get_session(sid)
    assert session is not None
    assert session.title == "測試直播"
    assert session.duration_sec > 0
    assert session.video_path == f"sessions/{sid}/source.mp4"  # 存的是 storage key
    assert client.app.state.storage.exists(session.video_path)  # 檔案真的進 storage
```

- [ ] **Step 10: Update the pre-seed in `test_api_clips_and_jobs.py`, `test_api_e2e.py`, `test_process_job.py`**

In each file, the pre-seed must hash the *materialized* source and pass `storage`. Update
`_seed_and_process` in `tests/test_api_clips_and_jobs.py`:

- Replace `from backend.config import get_settings` usage so the handler gets storage.
- Replace the `save_transcript(...)` block and the `make_process_handler(...)` call:

```python
    client, repo, worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    session = repo.get_session(sid)

    settings = get_settings()
    storage = client.app.state.storage
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    with storage.materialize(session.video_path) as video:
        save_transcript(storage, video, transcript)
    repo.set_session_duration(sid, transcript.segments[-1].end)
```

and:

```python
    worker.handlers = {"process": make_process_handler(repo, settings, storage, llm=llm)}
```

Remove the now-unused `from pathlib import Path` only if nothing else uses it (it is still
used elsewhere in the file — keep it).

Apply the same two edits to `tests/test_api_e2e.py` (`test_full_http_lifecycle`): materialize
the source to pre-seed, and pass `storage` into `make_process_handler`:

```python
    settings = get_settings()
    storage = client.app.state.storage
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    session = repo.get_session(sid)
    with storage.materialize(session.video_path) as video:
        save_transcript(storage, video, transcript)
    repo.set_session_duration(sid, transcript.segments[-1].end)
```

```python
        "process": make_process_handler(
            repo,
            settings,
            storage,
            llm=FakeLLM(
```

In `tests/test_process_job.py`, the `ctx` fixture builds its own `Settings`/`Repo`/local
files, so give it a `LocalStorage` and pass it through. Replace the `ctx` fixture and the
handler construction:

```python
from backend.store.blobs import LocalStorage
```

```python
@pytest.fixture
def ctx(tmp_path: Path, pool):
    settings = Settings(data_dir=tmp_path)
    storage = LocalStorage(tmp_path / "blobs")
    repo = Repo(pool)
    repo.upsert_streamer("3654414", "村莊妮")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"fake-video")
    video_key = "sessions/sess1/source.mp4"
    storage.put(video_key, video)
    transcript = AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))
    with storage.materialize(video_key) as v:
        save_transcript(storage, v, transcript)  # 預先塞快取
    repo.create_session(
        SessionRow(
            id="sess1",
            streamer_id="3654414",
            title="測試",
            duration_sec=transcript.segments[-1].end,
            comment_count=0,
            gift_count=0,
            highlight_count=0,
            video_path=video_key,
            log_path=None,
            created_at="2026-01-01T00:00:00Z",
        )
    )
    return settings, storage, repo, transcript
```

and update both test bodies to unpack + pass storage:

```python
def test_process_job_uses_cache_and_stores_clips(ctx):
    settings, storage, repo, transcript = ctx
    ...
    handler = make_process_handler(repo, settings, storage, llm=llm, asr=_ExplodingASR())
```

```python
def test_process_job_reruns_cleanly(ctx):
    settings, storage, repo, transcript = ctx
    ...
        handler = make_process_handler(
            repo, settings, storage, llm=FakeLLM(replies()), asr=_ExplodingASR()
        )
```

- [ ] **Step 11: Run the affected suites**

Run:
```bash
uv run pytest tests/test_blobs.py tests/test_asr_cache.py tests/test_api_sessions.py \
  tests/test_api_clips_and_jobs.py tests/test_api_e2e.py tests/test_process_job.py \
  tests/test_api_render.py -v
```
Expected: all PASS. `test_api_render` still passes because render output stays in the local
`renders_dir` and `get_video` still serves it (unchanged this task); `test_source_supports_range`
passes because `get_source` returns a `FileResponse` under LocalStorage.

- [ ] **Step 12: Run the full suite**

Run: `uv run pytest`
Expected: all PASS (2 deselected).

- [ ] **Step 13: Commit**

```bash
git add backend/api/deps.py backend/api/app.py backend/api/routes/sessions.py \
        backend/asr/cache.py backend/jobs/process.py backend/jobs/render.py \
        tests/conftest.py tests/test_asr_cache.py tests/test_api_sessions.py \
        tests/test_api_clips_and_jobs.py tests/test_api_e2e.py tests/test_process_job.py
git commit -m "feat(blobs): store source video/log + transcripts in Storage (S3/local)"
```

---

### Task 3: Render output → S3

**Files:**
- Modify: `backend/jobs/render.py`
- Modify: `backend/api/routes/clips.py`
- Modify: `tests/test_api_render.py` (assertions only if needed)

**Interfaces:**
- Consumes: `Storage`, `get_storage`.
- Produces: render writes `renders/{clip_id}.mp4` to storage; `GET /api/clips/{id}/video`
  serves it via storage (presigned redirect for S3, `FileResponse` for local).

- [ ] **Step 1: Write render output to storage in `backend/jobs/render.py`**

Replace the `handle` body so the ffmpeg output goes to a temp file and is `put` to storage
under `renders/{clip.id}.mp4`:

```python
    def handle(job: Job) -> list[str]:
        if not job.clip_id:
            raise ValueError("render job 沒有 clip_id")
        data = repo.get_clip(job.clip_id)
        if data is None:
            raise ValueError(f"clip 不存在：{job.clip_id}")
        clip = Clip.model_validate(data)
        session = repo.get_session(clip.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{clip.session_id}")

        repo.set_job_progress(job.id, 0.1, "切段拼接")
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / f"{clip.id}.mp4"
            with storage.materialize(session.video_path) as source:
                result = compile_clip(clip, source, out, Path(td) / f"work-{clip.id}")
            storage.put(f"renders/{clip.id}.mp4", out)
        repo.set_job_progress(job.id, 0.95, "完成")
        return result.warnings
```

Update the imports at the top of `render.py` to add `tempfile` and `Path`:

```python
from __future__ import annotations

from pathlib import Path
import tempfile

from backend.config import Settings
from backend.domain.clip import Clip
from backend.jobs.worker import JobHandler
from backend.render.compiler import compile_clip
from backend.store.blobs import Storage
from backend.store.models import Job
from backend.store.repo import Repo
```

(`settings` stays in the factory signature — `compile_clip` and other call sites may still
read `settings`; the `renders_dir` output path is no longer used.)

- [ ] **Step 2: Serve render output via storage in `backend/api/routes/clips.py`**

Replace the imports and `get_video`:

```python
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, RedirectResponse, Response

from backend.api.deps import get_repo, get_storage
from backend.domain.clip import Clip
from backend.store.blobs import Storage
from backend.store.repo import Repo
```

```python
@router.get("/{clip_id}/video")
def get_video(
    clip_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    key = f"renders/{clip_id}.mp4"
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="clip 尚未 render，先 POST /render")
    url = storage.presigned_url(key)
    if url is not None:
        return RedirectResponse(url)
    return FileResponse(storage.local_path(key), media_type="video/mp4")
```

(Remove the now-unused `Settings` / `get_settings` imports from `clips.py` if nothing else
uses them — `save_clip`/`start_render` do not.)

- [ ] **Step 3: Run the render + full suite**

Run: `uv run pytest tests/test_api_render.py -v`
Expected: PASS — `test_render_before_run_video_is_404` (storage has no key yet → 404),
`test_render_job_produces_video` (render puts to LocalStorage, `get_video` serves via
`FileResponse` → 200, `video/mp4`).

Run: `uv run pytest`
Expected: all PASS (2 deselected).

- [ ] **Step 4: Commit**

```bash
git add backend/jobs/render.py backend/api/routes/clips.py
git commit -m "feat(blobs): store rendered clips in Storage and serve via presigned URL"
```

---

### Task 4: Infra — S3 bucket + IAM + deploy env

**Files:**
- Create: `infra/app/storage.tf`
- Modify: `infra/app/iam.tf`
- Modify: `infra/app/outputs.tf`
- Modify: `.github/workflows/deploy.yml`

**Interfaces:**
- Produces: `aws_s3_bucket.data` (`prism-data-<account_id>`), instance IAM RW on it,
  and the deployed instance `.env` gets `PRISM_BLOB_BUCKET` / `PRISM_BLOB_REGION`.

- [ ] **Step 1: Create `infra/app/storage.tf`**

```hcl
# Durable blob bucket for app data (source video/log, transcripts, rendered clips).
# Separate from the organizer-provided seed bucket (var.data_bucket) and the frontend site
# bucket. Private, versioned, encrypted — its lifecycle is independent of the instance.
resource "aws_s3_bucket" "data" {
  bucket = "prism-data-${var.account_id}"
}

resource "aws_s3_bucket_public_access_block" "data" {
  bucket                  = aws_s3_bucket.data.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "data" {
  bucket = aws_s3_bucket.data.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "data" {
  bucket = aws_s3_bucket.data.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}
```

- [ ] **Step 2: Grant the instance RW on the app bucket (`infra/app/iam.tf`)**

Append a second inline policy on the existing `prism-s3-reader` user (keep the existing
read-only `read-data-bucket` policy for the seed bucket):

```hcl
resource "aws_iam_user_policy" "data_rw" {
  name = "rw-app-data-bucket"
  user = aws_iam_user.s3_reader.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject", "s3:ListBucket"]
      Resource = [
        aws_s3_bucket.data.arn,
        "${aws_s3_bucket.data.arn}/*",
      ]
    }]
  })
}
```

- [ ] **Step 3: Output the bucket name (`infra/app/outputs.tf`)**

Append:

```hcl
output "app_data_bucket" {
  value = aws_s3_bucket.data.bucket
}
```

- [ ] **Step 4: Validate Terraform**

Run: `terraform -chdir=infra/app validate`
Expected: `Success! The configuration is valid.`
(If `init` complains about the new resources, run `terraform -chdir=infra/app init -backend=false` first.)

- [ ] **Step 5: Wire the deploy env (`.github/workflows/deploy.yml`)**

In the "Capture Terraform outputs" `{ ... } >> "$GITHUB_OUTPUT"` block add:

```bash
            echo "blob_bucket=$(terraform output -raw app_data_bucket)"
```

In the "Ship backend to the instance" step `env:` add:

```yaml
          BLOB_BUCKET: ${{ steps.tf.outputs.blob_bucket }}
```

Add two lines to the `/tmp/prism.env` heredoc (after `PRISM_DATABASE_URL`):

```bash
          PRISM_BLOB_BUCKET=${BLOB_BUCKET}
          PRISM_BLOB_REGION=us-east-1
```

- [ ] **Step 6: Verify YAML parses**

Run: `uv run python -c "import yaml; yaml.safe_load(open('.github/workflows/deploy.yml')); print('yaml ok')"`
Expected: `yaml ok`.

- [ ] **Step 7: Commit**

```bash
git add infra/app/storage.tf infra/app/iam.tf infra/app/outputs.tf .github/workflows/deploy.yml
git commit -m "infra(blobs): add prism-data S3 bucket + instance RW IAM + deploy env"
```

---

### Task 5: Developer DB tunnel + docs

**Files:**
- Create: `scripts/dev/db-tunnel.sh`
- Modify: `.env.example`
- Modify: `README.md`

**Interfaces:**
- Produces: a one-command SSH tunnel from `localhost:5432` to the private Lightsail
  Postgres through the `prism-backend` instance, plus the local env a developer exports.

- [ ] **Step 1: Create `scripts/dev/db-tunnel.sh`**

```bash
#!/usr/bin/env bash
# Open an SSH tunnel from localhost:5432 to the private Lightsail Postgres, using the
# prism-backend instance as the bastion/proxy. Reads endpoints + creds from Terraform.
#
# Usage:  ./scripts/dev/db-tunnel.sh
# Then, in another shell, point the backend at the tunnel:
#   export PRISM_DATABASE_URL="$(./scripts/dev/db-tunnel.sh --print-url)"
set -euo pipefail

TF_DIR="$(cd "$(dirname "$0")/../../infra/app" && pwd)"

ip=$(terraform -chdir="$TF_DIR" output -raw instance_ip)
db_ep=$(terraform -chdir="$TF_DIR" output -raw db_endpoint)
db_user=$(terraform -chdir="$TF_DIR" output -raw db_master_username)
db_pw=$(terraform -chdir="$TF_DIR" output -raw db_password)
key=$(mktemp)
trap 'rm -f "$key"' EXIT
terraform -chdir="$TF_DIR" output -raw lightsail_private_key > "$key"
chmod 600 "$key"

if [ "${1:-}" = "--print-url" ]; then
  echo "postgresql://${db_user}:${db_pw}@localhost:5432/prism"
  exit 0
fi

echo "Tunnelling localhost:5432 -> ${db_ep}:5432 via ubuntu@${ip}"
echo "Local DSN:  postgresql://${db_user}:***@localhost:5432/prism"
echo "Ctrl-C to close."
exec ssh -i "$key" -o StrictHostKeyChecking=no -N \
  -L "5432:${db_ep}:5432" "ubuntu@${ip}"
```

Run: `chmod +x scripts/dev/db-tunnel.sh`

- [ ] **Step 2: Document env in `.env.example`**

Append:

```bash
# Postgres DSN (prod: Lightsail managed DB; local: run scripts/dev/db-tunnel.sh then use localhost)
PRISM_DATABASE_URL=postgresql://prism:REPLACE@localhost:5432/prism
# Durable blob storage. Leave PRISM_BLOB_BUCKET empty for local filesystem (data_dir).
PRISM_BLOB_BUCKET=
PRISM_BLOB_REGION=us-east-1
```

- [ ] **Step 3: Document the workflow in `README.md`**

Add a short "Connecting a dev machine to the shared DB" section describing:
`./scripts/dev/db-tunnel.sh` in one shell; in another,
`export PRISM_DATABASE_URL="$(./scripts/dev/db-tunnel.sh --print-url)"` then run the backend.
Note that this connects to the **same production `prism` database** (dev writes hit prod).

- [ ] **Step 4: Shellcheck / syntax check the script**

Run: `bash -n scripts/dev/db-tunnel.sh && echo "syntax ok"`
Expected: `syntax ok`.

- [ ] **Step 5: Commit**

```bash
git add scripts/dev/db-tunnel.sh .env.example README.md
git commit -m "docs(dev): add DB tunnel script + blob/tunnel env docs"
```

---

## Self-Review

**Spec coverage (Plan 2 slice):**
- S3 bucket `prism-data` private + versioning + SSE → Task 4. ✅
- Instance RW IAM on the bucket → Task 4. ✅
- `Storage` abstraction, `S3Storage` + `LocalStorage`, `make_storage` → Task 1. ✅
- `blob_bucket` / `blob_region` config → Task 1. ✅
- Upload → key; `get_source` presigned/local → Task 2. ✅
- Process + ASR-cache materialize/store via storage → Task 2. ✅
- Render source materialize (Task 2) + output to S3 (Task 3); `get_video` presigned/local → Task 3. ✅
- fx-cache untouched → Global Constraints. ✅
- Deploy writes `PRISM_BLOB_BUCKET`/`PRISM_BLOB_REGION` → Task 4. ✅
- Dev tunnel script + docs → Task 5. ✅
- Deferred: one-time file→S3 + DB `video_path` rewrite migration → Plan 3.

**Placeholder scan:** Task 5 Step 3 (README prose) is descriptive, not code — acceptable.
All code steps show complete files or exact replacement blocks. No TBD/TODO.

**Type consistency:** `make_process_handler(repo, settings, storage, llm=None, asr=None)` and
`make_render_handler(repo, settings, storage)` are used identically in `app.py` and every
test that constructs them; `save_transcript(storage, video, transcript)` /
`load_cached_transcript(storage, video)` / `transcript_key(video)` are consistent across
`cache.py`, `process.py`, and the tests; `Storage.presigned_url` returns `str | None` and
`local_path` returns `Path | None`, and both route handlers branch on `url is not None`.

**Risk note:** `get_source`/`get_video` change their declared return type from `FileResponse`
to `Response`; `test_contract_export` only asserts the paths exist, so it stays valid.
