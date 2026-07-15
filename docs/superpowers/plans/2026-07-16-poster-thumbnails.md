# 縮圖 (Poster) 產生 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 後端在處理時抽一張 JPEG 存 blob storage（原檔開頭抽、備選 render 完抽），前端改用 `<img>` 秒開。

**Architecture:** 新增純 ffmpeg 抽幀模組 `backend/render/poster.py`；process/render job 掛鉤呼叫它把 JPEG `put` 進既有 Storage（S3/local）；兩個新端點比照 `/source`、`/video` 服務（presigned 轉址 / FileResponse）；前端 `Poster` 元件用 `<img onError→斜紋>` 取代 PR #28 的 `VideoPoster`；既有兩場用一次性 backfill 腳本補齊。

**Tech Stack:** Python 3 / FastAPI / psycopg / ffmpeg+ffprobe / boto3(S3) / React+TS(Vite)。測試 `uv run pytest`（testcontainers Postgres）、前端 `npm run build`。

## Global Constraints

- 抽幀指令固定：`ffmpeg -y -v error -ss {at} -i {video} -t {window} -vf thumbnail -frames:v 1 -q:v 3 {out}`；`window` 預設 `4.0` 秒。
- Storage key 慣例：原檔縮圖 `posters/{session_id}.jpg`、備選縮圖 `posters/{clip_id}.jpg`（與 `renders/{clip_id}.mp4`、`sessions/{id}/source.mp4` 同 bucket）。
- 抽幀時間用 **id 當種子**（`seed=session.id` / `seed=clip.id`）→ 可重現；落在 `[10%, 90%]` 時長區間。
- 縮圖產生失敗一律 **只記 warning、不擋 job**（比照既有 `_render_previews` 降級）。
- 不改 DB schema、不動 `Session`/`Clip` 契約、不動被 ~15 處引用的 `VideoPlaceholder`。
- 端點缺圖回 **404**（前端 fallback 斜紋）；不做 lazy on-demand 生成。
- JPEG 合法性檢查用 magic bytes `\xff\xd8\xff`。

---

### Task 1: 抽幀模組 `backend/render/poster.py`

核心、自足單元：給影片抽一張代表幀 JPEG，不碰 DB。

**Files:**
- Create: `backend/render/poster.py`
- Test: `tests/test_poster.py`

**Interfaces:**
- Consumes: `backend.store.blobs.Storage`（protocol：`put(key, local_path)`）；系統 `ffmpeg`/`ffprobe`。
- Produces:
  - `POSTER_WINDOW: float = 4.0`
  - `probe_duration(video: Path) -> float`
  - `poster_time(duration: float, seed: str) -> float`
  - `extract_poster(video: Path, out: Path, at: float, window: float = POSTER_WINDOW) -> None`
  - `make_poster(video: Path, storage: Storage, key: str, seed: str, duration: float | None = None) -> None`

- [ ] **Step 1: Write the failing test**

`tests/test_poster.py`:
```python
from pathlib import Path

from backend.render.poster import POSTER_WINDOW, extract_poster, make_poster, poster_time
from backend.store.blobs import LocalStorage

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"  # 1s h264+aac


def test_extract_poster_writes_valid_jpeg(tmp_path):
    out = tmp_path / "p.jpg"
    extract_poster(TINY, out, at=0.0)
    data = out.read_bytes()
    assert data[:3] == b"\xff\xd8\xff"   # JPEG magic bytes
    assert len(data) > 100


def test_poster_time_is_bounded_and_reproducible():
    d = 100.0
    t1 = poster_time(d, "clip-abc")
    assert t1 == poster_time(d, "clip-abc")   # 同 seed 可重現
    assert 0.1 * d <= t1 <= 0.9 * d            # 有界
    assert poster_time(d, "other-seed") != t1  # 不同 seed 多半不同


def test_poster_time_short_duration_is_zero():
    assert poster_time(POSTER_WINDOW, "x") == 0.0
    assert poster_time(1.0, "x") == 0.0


def test_make_poster_probes_and_puts(tmp_path):
    storage = LocalStorage(tmp_path / "blobs")
    make_poster(TINY, storage, "posters/x.jpg", seed="x")  # duration=None → 自己 probe
    assert storage.exists("posters/x.jpg")
    assert storage.local_path("posters/x.jpg").read_bytes()[:3] == b"\xff\xd8\xff"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_poster.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'backend.render.poster'`

- [ ] **Step 3: Write minimal implementation**

`backend/render/poster.py`:
```python
"""從影片抽一張代表幀 JPEG 當縮圖。純 ffmpeg + 檔案路徑，不碰 DB。

thumbnail 濾鏡在一小段窗內挑「代表幀」（避開黑/糊），配合用 id 當種子的隨機起點
給變化與可重現性。實測抽一張 ~0.12–0.15s。
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import tempfile

from backend.store.blobs import Storage

POSTER_WINDOW = 4.0  # 秒；thumbnail 掃描窗


def probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(video)],
        capture_output=True, text=True, check=True,
    )
    return float(out.stdout.strip())


def poster_time(duration: float, seed: str) -> float:
    """用 seed 挑一個可重現的隨機起點，落在 [10%, 90%]。duration <= 窗長 → 0.0。"""
    if duration <= POSTER_WINDOW:
        return 0.0
    lo, hi = 0.1 * duration, 0.9 * duration
    frac = int(hashlib.sha256(seed.encode("utf-8")).hexdigest(), 16) / (16 ** 64)
    return round(lo + frac * (hi - lo), 3)


def extract_poster(video: Path, out: Path, at: float, window: float = POSTER_WINDOW) -> None:
    """從 at 秒起、window 秒窗內用 thumbnail 濾鏡挑代表幀，寫成 JPEG。ffmpeg 失敗會 raise。"""
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video),
         "-t", str(window), "-vf", "thumbnail", "-frames:v", "1", "-q:v", "3", str(out)],
        check=True, capture_output=True,
    )


def make_poster(
    video: Path, storage: Storage, key: str, seed: str, duration: float | None = None
) -> None:
    """量長度（沒給就 probe）→ poster_time → extract_poster → storage.put(key)。"""
    if duration is None:
        duration = probe_duration(video)
    at = poster_time(duration, seed)
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "poster.jpg"
        extract_poster(video, out, at)
        storage.put(key, out)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_poster.py -v`
Expected: PASS（4 passed）

- [ ] **Step 5: Commit**

```bash
git add backend/render/poster.py tests/test_poster.py
git commit -m "feat(render): poster 抽幀模組（thumbnail 濾鏡 + 種子隨機起點）"
```

---

### Task 2: process job 掛鉤（原檔 + 每支 clip 縮圖）

**Files:**
- Modify: `backend/jobs/process.py`（`_render_previews` 內、`handle` 進 video 區塊處）
- Test: `tests/test_process_job.py`

**Interfaces:**
- Consumes: `backend.render.poster.make_poster`（Task 1）。
- Produces: process job 跑完後 storage 有 `posters/{session_id}.jpg` 與每支 `posters/{clip_id}.jpg`。

- [ ] **Step 1: Write the failing test**

在 `tests/test_process_job.py` 末尾新增（沿用檔案既有的 `ctx` fixture 與 `_process_replies` helper）：
```python
def test_process_makes_session_and_clip_posters(ctx, monkeypatch):
    """process 有掛鉤抽縮圖：原檔一張、每支 clip 一張。用 recorder 驗接線
    （真實抽幀在 test_poster.py 覆蓋，這裡的假 video 不是合法 mp4）。"""
    settings, storage, repo, transcript = ctx
    keys: list[str] = []

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        return type("R", (), {"warnings": []})()

    def fake_make_poster(video, storage, key, seed, duration=None):
        keys.append(key)

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    monkeypatch.setattr("backend.jobs.process.make_poster", fake_make_poster)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())

    cid = repo.get_clips("sess1")[0]["id"]
    assert "posters/sess1.jpg" in keys      # 原檔縮圖
    assert f"posters/{cid}.jpg" in keys      # 備選縮圖


def test_process_poster_failure_does_not_block(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        return type("R", (), {"warnings": []})()

    def boom_poster(video, storage, key, seed, duration=None):
        raise RuntimeError("ffmpeg 掛了")

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    monkeypatch.setattr("backend.jobs.process.make_poster", boom_poster)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    warnings = handler(repo.claim_next_job())

    assert any("縮圖產生失敗" in w for w in warnings)  # 有記 warning
    assert len(repo.get_clips("sess1")) == 1           # 出片不受影響
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_process_job.py::test_process_makes_session_and_clip_posters tests/test_process_job.py::test_process_poster_failure_does_not_block -v`
Expected: FAIL — `AttributeError: <module 'backend.jobs.process'> does not have the attribute 'make_poster'`（monkeypatch 找不到符號）

- [ ] **Step 3: Write minimal implementation**

在 `backend/jobs/process.py` 頂部 import 區加：
```python
from backend.render.poster import make_poster
```

`_render_previews` 內，`warnings += result.warnings` 之後（temp `out` 還在）加 clip 縮圖：
```python
                storage.put(f"renders/{clip.id}.mp4", out)
                warnings += result.warnings
                try:
                    make_poster(out, storage, f"posters/{clip.id}.jpg", seed=clip.id)
                except Exception as exc:  # noqa: BLE001 — 縮圖失敗不擋 render
                    warnings.append(f"{clip.id} 縮圖產生失敗：{type(exc).__name__}: {exc}")
```

`handle` 內，`with storage.materialize(session.video_path) as video:` 一進去（`log_cm = (` 之前）加原檔縮圖：
```python
        with storage.materialize(session.video_path) as video:
            # 0. 原檔縮圖：一開始就抽（source 已 materialize）。失敗只記 warning、不擋 job。
            try:
                make_poster(
                    Path(video), storage, f"posters/{session.id}.jpg",
                    seed=session.id, duration=session.duration_sec,
                )
            except Exception as exc:  # noqa: BLE001
                place_warnings.append(f"原檔縮圖產生失敗：{type(exc).__name__}: {exc}")
            log_cm = (
                storage.materialize(session.log_path)
                if session.log_path
                else nullcontext(None)
            )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_process_job.py -v`
Expected: PASS（新兩個 + 既有全部；既有測試用真 `compile_clip`/假 video 時縮圖會失敗但只多一則 warning，斷言不受影響）

- [ ] **Step 5: Commit**

```bash
git add backend/jobs/process.py tests/test_process_job.py
git commit -m "feat(process): 抽原檔與每支 clip 的縮圖"
```

---

### Task 3: render job 掛鉤（編輯重 render 更新 clip 縮圖）

**Files:**
- Modify: `backend/jobs/render.py`
- Test: `tests/test_api_render.py`

**Interfaces:**
- Consumes: `backend.render.poster.make_poster`（Task 1）。
- Produces: render job 跑完後 storage 有 `posters/{clip_id}.jpg`。

- [ ] **Step 1: Write the failing test**

在 `tests/test_api_render.py` 的 `test_render_job_produces_video` 之後新增（沿用檔案既有的 `_seed_clip`）：
```python
def test_render_job_also_makes_poster(api, create_session):
    client, repo, worker, sid, clip_id = _seed_clip(api, create_session)
    client.post(f"/api/clips/{clip_id}/render")
    worker.run_next()  # 真的跑一次 ffmpeg render + 抽幀
    assert client.app.state.storage.exists(f"posters/{clip_id}.jpg")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api_render.py::test_render_job_also_makes_poster -v`
Expected: FAIL — `AssertionError`（`posters/{clip_id}.jpg` 不存在）

- [ ] **Step 3: Write minimal implementation**

在 `backend/jobs/render.py` 頂部 import 區加：
```python
from backend.render.poster import make_poster
```

`handle` 內 `storage.put(f"renders/{clip.id}.mp4", out)` 之後（仍在 `with tempfile.TemporaryDirectory() as td:` 內、`out` 有效）加：
```python
            storage.put(f"renders/{clip.id}.mp4", out)
            try:
                make_poster(out, storage, f"posters/{clip.id}.jpg", seed=clip.id)
            except Exception as exc:  # noqa: BLE001 — 縮圖失敗不擋成品
                result.warnings.append(f"{clip.id} 縮圖產生失敗：{type(exc).__name__}: {exc}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_api_render.py -v`
Expected: PASS（含既有 render 測試）

- [ ] **Step 5: Commit**

```bash
git add backend/jobs/render.py tests/test_api_render.py
git commit -m "feat(render): 重 render 時更新 clip 縮圖"
```

---

### Task 4: 服務端點 `/poster`

**Files:**
- Modify: `backend/api/routes/sessions.py`（新 route）
- Modify: `backend/api/routes/clips.py`（新 route）
- Test: `tests/test_api_sessions.py`、`tests/test_api_clips_and_jobs.py`

**Interfaces:**
- Consumes: `Storage.exists`/`presigned_url`/`local_path`；`Repo.get_session`/`clip_session`。
- Produces: `GET /api/sessions/{id}/poster`、`GET /api/clips/{id}/poster`（`image/jpeg` / 404）。

- [ ] **Step 1: Write the failing test**

在 `tests/test_api_sessions.py` 末尾新增：
```python
def test_session_poster_serves_jpeg(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    jpg = tmp_path / "p.jpg"
    jpg.write_bytes(b"\xff\xd8\xff\xd9")
    client.app.state.storage.put(f"posters/{sid}.jpg", jpg)
    r = client.get(f"/api/sessions/{sid}/poster")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == b"\xff\xd8\xff\xd9"


def test_session_poster_404_before_generated(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    assert client.get(f"/api/sessions/{sid}/poster").status_code == 404


def test_session_poster_404_unknown_session(api):
    client, *_ = api
    assert client.get("/api/sessions/nope/poster").status_code == 404
```

在 `tests/test_api_clips_and_jobs.py` 末尾新增：
```python
def test_clip_poster_serves_jpeg(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    repo.save_clip("c1", sid, '{"id":"c1"}')  # clip_session("c1") → sid
    jpg = tmp_path / "p.jpg"
    jpg.write_bytes(b"\xff\xd8\xff\xd9")
    client.app.state.storage.put("posters/c1.jpg", jpg)
    r = client.get("/api/clips/c1/poster")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == b"\xff\xd8\xff\xd9"


def test_clip_poster_404_unknown_clip(api):
    client, *_ = api
    assert client.get("/api/clips/nope/poster").status_code == 404
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_api_sessions.py::test_session_poster_serves_jpeg tests/test_api_clips_and_jobs.py::test_clip_poster_serves_jpeg -v`
Expected: FAIL — 404（route 尚未存在）

- [ ] **Step 3: Write minimal implementation**

在 `backend/api/routes/sessions.py` 的 `get_source` 之後加（imports 已具備 `FileResponse`/`RedirectResponse`/`Response`/`HTTPException`/`Depends`/`get_storage`/`Storage`）：
```python
@router.get("/{session_id}/poster")
def get_poster(
    session_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    if repo.get_session(session_id) is None:
        raise HTTPException(status_code=404, detail="session 不存在")
    key = f"posters/{session_id}.jpg"
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="尚無縮圖")
    url = storage.presigned_url(key)
    if url is not None:
        return RedirectResponse(url)
    return FileResponse(storage.local_path(key), media_type="image/jpeg")
```

在 `backend/api/routes/clips.py` 的 `get_video` 之後加（imports 已具備所需）：
```python
@router.get("/{clip_id}/poster")
def get_poster(
    clip_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    if repo.clip_session(clip_id) is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    key = f"posters/{clip_id}.jpg"
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="尚無縮圖")
    url = storage.presigned_url(key)
    if url is not None:
        return RedirectResponse(url)
    return FileResponse(storage.local_path(key), media_type="image/jpeg")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_api_sessions.py tests/test_api_clips_and_jobs.py -v`
Expected: PASS（含既有）

- [ ] **Step 5: Commit**

```bash
git add backend/api/routes/sessions.py backend/api/routes/clips.py tests/test_api_sessions.py tests/test_api_clips_and_jobs.py
git commit -m "feat(api): /poster 端點（session + clip）"
```

---

### Task 5: 前端 `Poster` 元件與接線

前端沒有測試框架，把關是 `npm run build`（tsc + vite）。

**Files:**
- Create: `web/src/components/Poster.tsx`、`web/src/components/Poster.module.css`
- Delete: `web/src/components/VideoPoster.tsx`、`web/src/components/VideoPoster.module.css`
- Modify: `web/src/lib/api.ts`、`web/src/pages/Browse/SessionList.tsx`、`web/src/pages/Browse/ClipList.tsx`

**Interfaces:**
- Consumes: 端點 `GET /api/{sessions|clips}/{id}/poster`（Task 4）。
- Produces: `Poster({ src, ratio })`；`posterUrl(sessionId)`、`clipPosterUrl(clipId)`。

- [ ] **Step 1: 建 `web/src/components/Poster.tsx`**

```tsx
import { useState } from "react";
import styles from "./Poster.module.css";

type Props = { src: string; ratio: "16/9" | "9/16" };

/** 靜態縮圖：<img> 疊在斜紋底上 + 播放鍵。縮圖尚未產生(404)或載入失敗 → 保留斜紋，
 *  卡片永不空白。<img> click-through，卡片本身接點擊。 */
export function Poster({ src, ratio }: Props) {
  const [ok, setOk] = useState(false);
  return (
    <div className={`${styles.frame} ${ratio === "9/16" ? styles.r916 : styles.r169}`}>
      <img
        className={`${styles.img} ${ok ? styles.ready : ""}`}
        src={src}
        alt=""
        loading="lazy"
        onLoad={() => setOk(true)}
        onError={() => setOk(false)}
      />
      <div className={styles.play} aria-hidden>
        <div className={styles.playDisc}>
          <svg width="14" height="14" viewBox="0 0 24 24" fill="currentColor">
            <path d="M8 5v14l11-7z" />
          </svg>
        </div>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: 建 `web/src/components/Poster.module.css`**

```css
/* 斜紋底 + 播放鍵，與 VideoPlaceholder 共用 --ph-* 主題變數。 */
.frame {
  position: relative;
  overflow: hidden;
  background-color: var(--ph-bg);
  background-image: repeating-linear-gradient(
    135deg, var(--ph-stripe-a) 0 22px, var(--ph-stripe-b) 22px 44px
  );
}
.r169 { aspect-ratio: 16 / 9; }
.r916 { aspect-ratio: 9 / 16; }

.img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: cover;
  opacity: 0;
  transition: opacity .3s ease;
  pointer-events: none;
}
.img.ready { opacity: 1; }

.play { position: absolute; inset: 0; display: grid; place-items: center; pointer-events: none; }
.playDisc {
  width: 44px; height: 44px; border-radius: 50%;
  display: grid; place-items: center;
  background: rgba(0, 0, 0, .5); backdrop-filter: blur(3px);
  border: 1px solid rgba(255, 255, 255, .22); color: rgba(255, 255, 255, .85);
}
```

- [ ] **Step 3: `web/src/lib/api.ts` 加 URL helper**

在 `sourceUrl` 那行之後加：
```ts
export const posterUrl = (sessionId: string) => `/api/sessions/${sessionId}/poster`;

export const clipPosterUrl = (clipId: string) => `/api/clips/${clipId}/poster`;
```

- [ ] **Step 4: 接 `SessionList.tsx`**

改 import（第 2–3 行）：
```tsx
import { Poster } from "../../components/Poster";
import { posterUrl } from "../../lib/api";
```
把 `<VideoPoster src={sourceUrl(s.id)} at={1} ratio="16/9" />` 換成：
```tsx
          <Poster src={posterUrl(s.id)} ratio="16/9" />
```

- [ ] **Step 5: 接 `ClipList.tsx`**

改 import（第 3–4 行）：
```tsx
import { Poster } from "../../components/Poster";
import { clipPosterUrl } from "../../lib/api";
```
把 PR #28 加的 `topSeg`/`posterAt` 三行還原成單行 `topScore`：
```tsx
        const total = c.segments.reduce((a, s) => a + (s.srcEnd - s.srcStart), 0);
        const topScore = Math.max(...c.segments.map((s) => s.score));
```
把 `<VideoPoster src={sourceUrl(c.sessionId)} at={posterAt} ratio="9/16" />` 換成：
```tsx
              <Poster src={clipPosterUrl(c.id)} ratio="9/16" />
```

- [ ] **Step 6: 刪除 `VideoPoster`**

```bash
git rm web/src/components/VideoPoster.tsx web/src/components/VideoPoster.module.css
```

- [ ] **Step 7: Build 驗證**

Run: `cd web && npm run build`
Expected: `tsc` 無型別錯、`vite build` 成功（無殘留 `VideoPoster`/`sourceUrl`/`posterAt` 未使用參照）。

- [ ] **Step 8: Commit**

```bash
git add web/src/components/Poster.tsx web/src/components/Poster.module.css web/src/lib/api.ts web/src/pages/Browse/SessionList.tsx web/src/pages/Browse/ClipList.tsx
git commit -m "feat(web): 卡片改用 <img> poster（取代 VideoPoster）"
```

---

### Task 6: 補圖腳本 `scripts/backfill_posters.py`

補既有 session/clip 沒有 poster 的（正式機兩場 langlive）。核心邏輯抽成 `backfill(repo, storage, *, force)` 好測。

**Files:**
- Create: `scripts/backfill_posters.py`
- Test: `tests/test_backfill_posters.py`

**Interfaces:**
- Consumes: `make_poster`（Task 1）、`Repo.list_streamers`/`list_sessions`/`get_session`/`get_clips`、`Storage.exists`/`materialize`、`make_storage`、`make_pool`。
- Produces: `backfill(repo: Repo, storage: Storage, *, force: bool = False) -> None`。

- [ ] **Step 1: Write the failing test**

`tests/test_backfill_posters.py`：
```python
from pathlib import Path

from backend.store.blobs import LocalStorage
from backend.store.repo import SessionRow
from scripts.backfill_posters import backfill

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def _session(repo, sid="s1", streamer="3654414"):
    repo.upsert_streamer(streamer, "村莊妮")
    repo.create_session(SessionRow(
        id=sid, streamer_id=streamer, title="t", duration_sec=1.0,
        comment_count=0, gift_count=0, highlight_count=0,
        video_path=f"sessions/{sid}/source.mp4", log_path=None,
        created_at="2026-01-01T00:00:00Z"))


def test_backfill_generates_missing_posters(repo, tmp_path):
    storage = LocalStorage(tmp_path / "blobs")
    _session(repo)
    storage.put("sessions/s1/source.mp4", TINY)   # 真實 mp4 當來源
    repo.save_clip("c1", "s1", '{"id":"c1"}')
    storage.put("renders/c1.mp4", TINY)           # 真實 mp4 當成品

    backfill(repo, storage)

    assert storage.exists("posters/s1.jpg")
    assert storage.exists("posters/c1.jpg")


def test_backfill_skips_clip_without_render(repo, tmp_path):
    storage = LocalStorage(tmp_path / "blobs")
    _session(repo)
    storage.put("sessions/s1/source.mp4", TINY)
    repo.save_clip("c1", "s1", '{"id":"c1"}')     # 沒有 renders/c1.mp4

    backfill(repo, storage)

    assert storage.exists("posters/s1.jpg")        # 原檔照抽
    assert not storage.exists("posters/c1.jpg")    # 無 render → 跳過
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_backfill_posters.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'scripts.backfill_posters'`

- [ ] **Step 3: Write minimal implementation**

`scripts/backfill_posters.py`：
```python
"""一次性補圖：既有 session/clip 沒有 poster 的補抽。

用法：
    uv run python scripts/backfill_posters.py [--force]

環境（PRISM_DATABASE_URL / PRISM_BLOB_BUCKET…）從 .env / 環境變數讀。
"""
from __future__ import annotations

import argparse

from backend.config import get_settings
from backend.render.poster import make_poster
from backend.store.blobs import Storage, make_storage
from backend.store.db import make_pool
from backend.store.repo import Repo


def backfill(repo: Repo, storage: Storage, *, force: bool = False) -> None:
    seen: set[str] = set()
    for streamer in repo.list_streamers():
        for s in repo.list_sessions(streamer.id):
            if s.id in seen:
                continue
            seen.add(s.id)
            row = repo.get_session(s.id)
            skey = f"posters/{s.id}.jpg"
            if force or not storage.exists(skey):
                try:
                    with storage.materialize(row.video_path) as src:
                        make_poster(src, storage, skey, seed=s.id)
                    print(f"[session] {s.id} ✓")
                except Exception as exc:  # noqa: BLE001
                    print(f"[session] {s.id} ✗ {type(exc).__name__}: {exc}")
            for clip in repo.get_clips(s.id):
                cid = clip["id"]
                ckey = f"posters/{cid}.jpg"
                if not force and storage.exists(ckey):
                    continue
                rkey = f"renders/{cid}.mp4"
                if not storage.exists(rkey):
                    print(f"[clip] {cid} ✗ 無 render，跳過")
                    continue
                try:
                    with storage.materialize(rkey) as r:
                        make_poster(r, storage, ckey, seed=cid)
                    print(f"[clip] {cid} ✓")
                except Exception as exc:  # noqa: BLE001
                    print(f"[clip] {cid} ✗ {type(exc).__name__}: {exc}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="覆蓋已存在的 poster")
    args = ap.parse_args()
    settings = get_settings()
    backfill(Repo(make_pool(settings.database_url)), make_storage(settings), force=args.force)


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_backfill_posters.py -v`
Expected: PASS（2 passed）

- [ ] **Step 5: Commit**

```bash
git add scripts/backfill_posters.py tests/test_backfill_posters.py
git commit -m "feat(scripts): 一次性補既有 session/clip 縮圖"
```

---

## 全套驗證（所有 task 完成後）

- [ ] Run: `uv run pytest -q` — 全綠。
- [ ] Run: `cd web && npm run build` — 通過。
- [ ] 合併部署後，**對正式機跑一次** backfill 補既有兩場（環境變數指向 Lightsail DB + S3）：
      `uv run python scripts/backfill_posters.py`
- [ ] 硬刷新 `https://d12m0pzhm8b2wp.cloudfront.net/` → 卡片顯示 `<img>` 縮圖、秒開。

## Self-Review 紀錄

- **Spec coverage**：抽幀模組(T1)、process 掛鉤(T2)、render 掛鉤(T3)、端點(T4)、前端(T5)、backfill(T6) 對應 spec 全部元件。✓
- **Placeholder scan**：無 TBD/TODO；每個 code step 都有完整程式碼。✓
- **Type consistency**：`make_poster(video, storage, key, seed, duration=None)` 在 T2/T3/T6 與 fake 簽名一致；key 慣例 `posters/{id}.jpg` 全程一致；`poster_time`/`extract_poster` 只在 T1 定義並被 `make_poster` 內用。✓
