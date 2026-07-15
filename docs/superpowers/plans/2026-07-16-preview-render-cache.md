# 編輯器成品預覽 + 內容雜湊快取 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 編輯內容 PUT 落地（dirty 才送、30s 自動、播放/放大時），播放/放大改播 render 成品，成品用內容雜湊 key 去重並走 CloudFront 邊緣快取。

**Architecture:** `clip_hash(data)` canonical-JSON SHA-256 前 16 碼；成品 key `renders/{clip_id}/{hash}.mp4` 同時是去重判斷與 CDN 快取鍵。`/video` 優先 307 到同網域 `/renders/...`（新 CloudFront behavior → data bucket OAC），舊平面 key 退回 presigned。前端 dirty-check 存檔 + `usePreviewRender`（save→render→poll）+ 成品模式 `<video>`。

**Tech Stack:** Python/FastAPI、boto3、Terraform(CloudFront/S3 OAC)、React+TS。測試 `uv run pytest`、`npm run build`。

## Global Constraints

- hash canonical 化固定為：`json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)` → sha256 → 前 16 hex。
- 成品 key：`renders/{clip_id}/{digest}.mp4`；**平面 key `renders/{clip_id}.mp4` 續寫**（下載/backfill/poster 掛鉤不動）。
- mp4 一律 `content_type="video/mp4"`、jpg 一律 `"image/jpeg"`。
- render/poster 失敗只記 warning 不擋 job（沿用現行慣例）。
- CloudFront `/renders/*` 用 `cache_optimized`；bucket policy 只開 `renders/*` 前綴。
- 前端：沒 dirty 不發 PUT；任何編輯 dispatch 退出成品模式。

---

### Task 1: `backend/render/cliphash.py`

**Files:** Create `backend/render/cliphash.py`；Test `tests/test_cliphash.py`

**Interfaces:** Produces `clip_hash(data: dict) -> str`（16 hex）、`render_key(clip_id: str, digest: str) -> str`。

- [ ] **Step 1: 失敗測試** `tests/test_cliphash.py`：

```python
from backend.render.cliphash import clip_hash, render_key


def test_same_content_different_key_order_same_hash():
    a = {"id": "c1", "title": "嗨", "segments": [{"srcStart": 1.5, "srcEnd": 9.0}]}
    b = {"segments": [{"srcEnd": 9.0, "srcStart": 1.5}], "title": "嗨", "id": "c1"}
    assert clip_hash(a) == clip_hash(b)
    assert len(clip_hash(a)) == 16


def test_any_field_change_changes_hash():
    a = {"id": "c1", "title": "嗨"}
    assert clip_hash(a) != clip_hash({"id": "c1", "title": "嗨嗨"})


def test_render_key_format():
    assert render_key("c1", "abc123") == "renders/c1/abc123.mp4"
```

- [ ] **Step 2:** `uv run pytest tests/test_cliphash.py -q` → FAIL（ModuleNotFoundError）
- [ ] **Step 3: 實作** `backend/render/cliphash.py`：

```python
"""clip 的內容指紋。同內容（不論鍵序）→ 同 hash → 同成品 key：
去重判斷、CDN 快取鍵、與「改動即換 URL」三件事共用這一個機制。"""
from __future__ import annotations

import hashlib
import json


def clip_hash(data: dict) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def render_key(clip_id: str, digest: str) -> str:
    return f"renders/{clip_id}/{digest}.mp4"
```

- [ ] **Step 4:** `uv run pytest tests/test_cliphash.py -q` → 3 passed
- [ ] **Step 5:** `git add backend/render/cliphash.py tests/test_cliphash.py && git commit -m "feat(render): clip 內容雜湊（canonical JSON sha256）"`

---

### Task 2: `Storage.put` 加 content_type

**Files:** Modify `backend/store/blobs.py`（protocol、LocalStorage.put、S3Storage.put）、`backend/render/poster.py`（make_poster 的 put）、`backend/api/routes/streamers.py`（avatar put）；Test `tests/test_blobs.py`

**Interfaces:** Produces `put(key, local_path, content_type: str | None = None)`（既有呼叫端不帶參數照舊）。

- [ ] **Step 1: 失敗測試** 加到 `tests/test_blobs.py` 末尾：

```python
def test_put_accepts_content_type(tmp_path):
    from backend.store.blobs import LocalStorage
    src = tmp_path / "a.jpg"
    src.write_bytes(b"x")
    st = LocalStorage(tmp_path / "root")
    st.put("k/a.jpg", src, content_type="image/jpeg")  # Local 忽略、不炸
    assert st.exists("k/a.jpg")


def test_s3_put_passes_content_type(monkeypatch, tmp_path):
    from backend.store.blobs import S3Storage
    src = tmp_path / "v.mp4"
    src.write_bytes(b"x")
    calls = {}

    class _Client:
        def upload_file(self, filename, bucket, key, ExtraArgs=None):
            calls["extra"] = ExtraArgs

    st = S3Storage.__new__(S3Storage)
    st.bucket = "b"
    st.client = _Client()
    st.put("k/v.mp4", src, content_type="video/mp4")
    assert calls["extra"] == {"ContentType": "video/mp4"}
    st.put("k/v.mp4", src)
    assert calls["extra"] is None
```

- [ ] **Step 2:** `uv run pytest tests/test_blobs.py -q` → FAIL（unexpected keyword）
- [ ] **Step 3: 實作** `backend/store/blobs.py`——protocol 行改：

```python
    def put(self, key: str, local_path: Path, content_type: str | None = None) -> None: ...
```

LocalStorage.put 簽名加 `content_type: str | None = None`（body 不變）。S3Storage.put 改：

```python
    def put(self, key: str, local_path: Path, content_type: str | None = None) -> None:
        extra = {"ContentType": content_type} if content_type else None
        self.client.upload_file(str(local_path), self.bucket, key, ExtraArgs=extra)
```

呼叫端補標：`backend/render/poster.py` `make_poster` 內 `storage.put(key, out)` → `storage.put(key, out, content_type="image/jpeg")`；`backend/api/routes/streamers.py` avatar 上傳 `storage.put(f"avatars/{streamer_id}.jpg", Path(tmp.name))` → 加 `content_type="image/jpeg"`。

- [ ] **Step 4:** `uv run pytest tests/test_blobs.py tests/test_poster.py -q` → passed
- [ ] **Step 5:** `git add backend/store/blobs.py backend/render/poster.py backend/api/routes/streamers.py tests/test_blobs.py && git commit -m "feat(store): Storage.put 支援 content_type"`

---

### Task 3: render job 去重 + hash key

**Files:** Modify `backend/jobs/render.py`；Test `tests/test_api_render.py`

**Interfaces:** Consumes `clip_hash`/`render_key`(T1)、`put(content_type)`(T2)。Produces：render 後 hash key 與平面 key 都在；同內容重跑秒完成。

- [ ] **Step 1: 失敗測試** 加到 `tests/test_api_render.py`（沿用檔內 `_seed_clip`）：

```python
def test_render_writes_hash_key_and_dedupes(api, create_session, monkeypatch):
    client, repo, worker, sid, clip_id = _seed_clip(api, create_session)
    calls = []
    import backend.jobs.render as render_mod
    real = render_mod.compile_clip
    monkeypatch.setattr(render_mod, "compile_clip", lambda *a, **k: calls.append(1) or real(*a, **k))

    from backend.render.cliphash import clip_hash, render_key
    client.post(f"/api/clips/{clip_id}/render")
    worker.run_next()
    digest = clip_hash(repo.get_clip(clip_id))
    storage = client.app.state.storage
    assert storage.exists(render_key(clip_id, digest))   # hash key
    assert storage.exists(f"renders/{clip_id}.mp4")       # 平面 key 續寫
    assert len(calls) == 1

    client.post(f"/api/clips/{clip_id}/render")           # 內容沒變 → 去重
    worker.run_next()
    assert len(calls) == 1                                # compile 沒有第二次
```

- [ ] **Step 2:** `uv run pytest tests/test_api_render.py::test_render_writes_hash_key_and_dedupes -q` → FAIL（hash key 不存在）
- [ ] **Step 3: 實作** `backend/jobs/render.py`——import 加 `from backend.render.cliphash import clip_hash, render_key`；`handle` 取得 `data`（`repo.get_clip`）後：

```python
        digest = clip_hash(data)
        hkey = render_key(clip.id, digest)
        if storage.exists(hkey):
            repo.set_job_progress(job.id, 0.95, "快取命中，跳過 render")
            return []
```

原本 `storage.put(f"renders/{clip.id}.mp4", out)` 改成：

```python
            storage.put(hkey, out, content_type="video/mp4")
            storage.put(f"renders/{clip.id}.mp4", out, content_type="video/mp4")
```

（poster 掛鉤原樣保留在其後。）

- [ ] **Step 4:** `uv run pytest tests/test_api_render.py -q` → 全 passed
- [ ] **Step 5:** `git add backend/jobs/render.py tests/test_api_render.py && git commit -m "feat(render): 內容雜湊去重＋hash key 成品"`

---

### Task 4: process job 也寫 hash key

**Files:** Modify `backend/jobs/process.py`；Test `tests/test_process_job.py`

- [ ] **Step 1: 失敗測試** 加到 `tests/test_process_job.py`：

```python
def test_process_preview_writes_hash_key(ctx, monkeypatch):
    settings, storage, repo, transcript = ctx

    def fake_compile(clip, source, out, workdir):
        out.write_bytes(b"rendered")
        return type("R", (), {"warnings": []})()

    monkeypatch.setattr("backend.jobs.process.compile_clip", fake_compile)
    monkeypatch.setattr("backend.jobs.process.make_poster", lambda *a, **k: None)
    handler = make_process_handler(
        repo, settings, storage, llm=FakeLLM(_process_replies(transcript)), asr=_ExplodingASR()
    )
    repo.create_job("j1", "sess1", "process")
    handler(repo.claim_next_job())

    from backend.render.cliphash import clip_hash, render_key
    data = repo.get_clips("sess1")[0]
    assert storage.exists(render_key(data["id"], clip_hash(data)))
```

- [ ] **Step 2:** `uv run pytest tests/test_process_job.py::test_process_preview_writes_hash_key -q` → FAIL
- [ ] **Step 3: 實作** `backend/jobs/process.py`——import 加 `import json` 與 `from backend.render.cliphash import clip_hash, render_key`；`_render_previews` 中 `storage.put(f"renders/{clip.id}.mp4", out)` 改為：

```python
                data = json.loads(clip.model_dump_json(by_alias=True))  # 與落 DB 同形
                storage.put(render_key(clip.id, clip_hash(data)), out, content_type="video/mp4")
                storage.put(f"renders/{clip.id}.mp4", out, content_type="video/mp4")
```

- [ ] **Step 4:** `uv run pytest tests/test_process_job.py -q` → 全 passed
- [ ] **Step 5:** `git add backend/jobs/process.py tests/test_process_job.py && git commit -m "feat(process): 預覽 render 同步寫 hash key"`

---

### Task 5: `/video` 優先 hash key、走 CDN 路徑

**Files:** Modify `backend/api/routes/clips.py`（get_video）；Test `tests/test_api_clips_and_jobs.py`；重匯契約（若 schema 有異動）

**Interfaces:** S3 環境：hash key 存在 → `RedirectResponse(f"/renders/{clip_id}/{digest}.mp4")`；local → FileResponse(hash key)。缺 hash 有平面 → 現行邏輯。都缺 → 404。

- [ ] **Step 1: 失敗測試** 加到 `tests/test_api_clips_and_jobs.py`：

```python
def test_video_prefers_hash_key(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    repo.save_clip("c1", sid, '{"id":"c1"}')
    from backend.render.cliphash import clip_hash, render_key
    digest = clip_hash(repo.get_clip("c1"))
    old = tmp_path / "old.mp4"; old.write_bytes(b"OLD")
    new = tmp_path / "new.mp4"; new.write_bytes(b"NEW")
    storage = client.app.state.storage
    storage.put("renders/c1.mp4", old)
    storage.put(render_key("c1", digest), new)
    r = client.get("/api/clips/c1/video")
    assert r.status_code == 200 and r.content == b"NEW"   # hash 版優先


def test_video_falls_back_to_flat_key(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    repo.save_clip("c1", sid, '{"id":"c1"}')
    old = tmp_path / "old.mp4"; old.write_bytes(b"OLD")
    client.app.state.storage.put("renders/c1.mp4", old)
    r = client.get("/api/clips/c1/video")
    assert r.status_code == 200 and r.content == b"OLD"
```

- [ ] **Step 2:** `uv run pytest tests/test_api_clips_and_jobs.py -q -k video` → 第一個 FAIL（回 OLD）
- [ ] **Step 3: 實作** `backend/api/routes/clips.py`——import 加 `from backend.render.cliphash import clip_hash, render_key`；`get_video` 改：

```python
@router.get("/{clip_id}/video")
def get_video(
    clip_id: str,
    repo: Repo = Depends(get_repo),
    storage: Storage = Depends(get_storage),
) -> Response:
    data = repo.get_clip(clip_id)
    if data is None:
        raise HTTPException(status_code=404, detail="clip 不存在")
    digest = clip_hash(data)
    hkey = render_key(clip_id, digest)
    if storage.exists(hkey):
        if storage.presigned_url(hkey) is not None:  # S3：307 到同網域 CDN 路徑（cache_optimized）
            return RedirectResponse(f"/renders/{clip_id}/{digest}.mp4")
        return FileResponse(storage.local_path(hkey), media_type="video/mp4")
    key = f"renders/{clip_id}.mp4"  # 相容：hash 版尚未生成的舊資料
    if not storage.exists(key):
        raise HTTPException(status_code=404, detail="clip 尚未 render，先 POST /render")
    url = storage.presigned_url(key)
    if url is not None:
        return RedirectResponse(url)
    return FileResponse(storage.local_path(key), media_type="video/mp4")
```

- [ ] **Step 4:** `uv run pytest tests/test_api_clips_and_jobs.py tests/test_api_render.py tests/test_contract_export.py -q` → 全 passed（route schema 未變，契約不需重匯；若 fail 先 `find backend -name __pycache__ -exec rm -rf {} +` 再跑 `uv run python scripts/export_openapi.py contracts/openapi/prism-backend-v1.json`）
- [ ] **Step 5:** `git add backend/api/routes/clips.py tests/test_api_clips_and_jobs.py && git commit -m "feat(api): /video 內容定址＋CDN 轉址"`

---

### Task 6: Infra——data bucket 上 CloudFront

**Files:** Modify `infra/app/frontend.tf`

- [ ] **Step 1: 實作**（無單元測試；驗證在 Step 2）。`frontend.tf`：

locals 加 `data_origin_id = "s3-data"`。site OAC 資源後加：

```hcl
resource "aws_cloudfront_origin_access_control" "data" {
  name                              = "prism-data-oac"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}
```

distribution 內第三個 origin（放在 lb origin 之後）：

```hcl
  origin {
    origin_id                = local.data_origin_id
    domain_name              = aws_s3_bucket.data.bucket_regional_domain_name
    origin_access_control_id = aws_cloudfront_origin_access_control.data.id
  }
```

`/api/*` behavior 之後加（順序在 /api/* 之後即可，路徑不重疊）：

```hcl
  # 成品影片：內容雜湊 key（renders/{clip_id}/{hash}.mp4）→ 邊緣快取。
  # 改動即換 URL，所以永遠不需要 invalidation；舊 URL 自然沒人再要。
  ordered_cache_behavior {
    path_pattern           = "/renders/*"
    target_origin_id       = local.data_origin_id
    viewer_protocol_policy = "redirect-to-https"
    allowed_methods        = ["GET", "HEAD"]
    cached_methods         = ["GET", "HEAD"]
    cache_policy_id        = local.cache_optimized
  }
```

檔尾加 data bucket policy（只開 renders/* 前綴）：

```hcl
resource "aws_s3_bucket_policy" "data" {
  bucket = aws_s3_bucket.data.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "cloudfront.amazonaws.com" }
      Action    = "s3:GetObject"
      Resource  = "${aws_s3_bucket.data.arn}/renders/*"
      Condition = { StringEquals = { "AWS:SourceArn" = aws_cloudfront_distribution.app.arn } }
    }]
  })
}
```

- [ ] **Step 2: 驗證** `cd infra/app && terraform fmt -check && terraform init -backend=false -input=false >/dev/null && terraform validate` → Success
- [ ] **Step 3:** `git add infra/app/frontend.tf && git commit -m "feat(infra): /renders/* CloudFront behavior（data bucket OAC）"`

---

### Task 7: 前端 dirty 存檔 + 30s 自動存

**Files:** Modify `web/src/pages/Editor/state/useEditorState.ts`

- [ ] **Step 1: 實作**——import 加 `putJSON`（自 `../../../lib/api`）。`useEditorState` 內：

載入 seed 時記快照（`.then(([clips, ses]) => {` 區塊內加）：

```ts
        savedRef.current = Object.fromEntries(clips.map((c) => [c.id, JSON.stringify(c)]));
```

hook 頂部加：

```ts
  const savedRef = useRef<Record<string, string>>({});

  // dirty 才 PUT：30s 自動存與播放/放大前置存檔共用。回傳是否成功（無需存也算成功）。
  const saveClip = useCallback(async (): Promise<boolean> => {
    const cur = history.present.clips.find((c) => c.id === clipId);
    if (!cur) return false;
    const json = JSON.stringify(cur);
    if (savedRef.current[cur.id] === json) return true;
    try {
      await putJSON(`/api/clips/${cur.id}`, cur);
      savedRef.current[cur.id] = json;
      return true;
    } catch (e) {
      console.error("自動存檔失敗", e);
      return false;
    }
  }, [history, clipId]);

  const saveRef = useRef(saveClip);
  saveRef.current = saveClip;
  useEffect(() => {
    const iv = setInterval(() => void saveRef.current(), 30_000);
    return () => clearInterval(iv);
  }, []);
```

回傳物件加 `saveClip,`。

- [ ] **Step 2:** `cd web && npm run build` → 通過
- [ ] **Step 3:** `git add web/src/pages/Editor/state/useEditorState.ts && git commit -m "feat(web): 編輯內容 dirty 落地＋30s 自動存檔"`

---

### Task 8: 成品預覽（播放/放大 → render → 播成品）

**Files:** Create `web/src/pages/Editor/state/usePreviewRender.ts`；Modify `web/src/pages/Editor/Preview.tsx`、`web/src/pages/Editor/PreviewModal.tsx`、`web/src/pages/Editor/EditorPage.tsx`

**Interfaces:** Consumes `saveClip`(T7)、`postJSON/getJSON/videoUrl`（lib/api）。

- [ ] **Step 1: 建 `usePreviewRender.ts`**：

```ts
import { useCallback, useRef, useState } from "react";
import { getJSON, postJSON, videoUrl } from "../../../lib/api";

export type PreviewPhase = "idle" | "preparing" | "error";
const POLL_MS = 1500;
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** 存檔→render→poll。沒改動時後端以內容雜湊去重，整鏈 1~3 秒；改過才真跑 ffmpeg。 */
export function usePreviewRender(saveClip: () => Promise<boolean>) {
  const [phase, setPhase] = useState<PreviewPhase>("idle");
  const busy = useRef(false);

  const ensure = useCallback(
    async (clipId: string): Promise<string | null> => {
      if (busy.current) return null;
      busy.current = true;
      setPhase("preparing");
      try {
        if (!(await saveClip())) throw new Error("save failed");
        const { jobId } = await postJSON<{ jobId: string }>(`/api/clips/${clipId}/render`);
        for (;;) {
          const job = await getJSON<{ status: string }>(`/api/jobs/${jobId}`);
          if (job.status === "done") break;
          if (job.status === "error") throw new Error("render failed");
          await sleep(POLL_MS);
        }
        setPhase("idle");
        // ?v= 只防 /api 這一跳被瀏覽器 heuristic 快取；真正的快取鍵是 307 後的 /renders/{hash} 路徑
        return `${videoUrl(clipId)}?v=${Date.now()}`;
      } catch (e) {
        console.error(e);
        setPhase("error");
        return null;
      } finally {
        busy.current = false;
      }
    },
    [saveClip],
  );

  return { ensure, phase };
}
```

- [ ] **Step 2: `Preview.tsx` 成品模式**——Props 加 `saveClip: () => Promise<boolean>`。元件內：

```ts
  const { ensure, phase } = usePreviewRender(saveClip);
  const [renderedUrl, setRenderedUrl] = useState<string | null>(null);
```

播放鍵 onClick 改（原 `onTogglePlay` 保留給成品模式中暫停離開）：

```ts
  async function onPlayClick() {
    if (renderedUrl) { setRenderedUrl(null); return; }   // 成品模式中再按 → 回編輯
    const url = await ensure(clip.id);
    if (url) setRenderedUrl(url);
  }
```

- 播放鈕 `onClick={onPlayClick}`，label：`phase === "preparing" ? "…" : renderedUrl ? "✕" : "▶"`。
- 放大鈕 onClick 改 async：`const url = await ensure(clip.id); if (url) { setRenderedUrl(url); setExpanded(true); }`。
- transport 列 phase 提示：`{phase === "preparing" && <span className={styles.time}>輸出預覽中…（首次或有改動需 1~3 分鐘）</span>}`、`{phase === "error" && <span className={styles.time}>輸出失敗，請重試</span>}`。
- Stage 區塊：`renderedUrl` 非 null 時以 `<video className={styles.renderedVideo} src={renderedUrl} controls autoPlay ref={(v) => { if (v && v.currentTime === 0 && playhead > 0) v.currentTime = playhead; }} />` 取代 `<PreviewStage …>`（外層容器沿用）。`Preview.module.css` 加：

```css
.renderedVideo { width: 100%; height: 100%; max-height: 62vh; object-fit: contain; background: #000; border-radius: 12px; }
```

- **編輯即過期**：`useEffect(() => { setRenderedUrl(null); }, [clip]);`（clip 物件是 immutable 更新，任何 dispatch 都換新 reference —— 涵蓋 inspector/timeline/畫布所有編輯入口；切 clip 亦重置）。
- `PreviewModal` 呼叫改傳 `videoSrc={renderedUrl}`。

- [ ] **Step 3: `PreviewModal.tsx`**——Props 加 `videoSrc?: string | null`，stageWrap 內改：

```tsx
        {videoSrc ? (
          <video className={styles.stage} src={videoSrc} controls autoPlay />
        ) : (
          <PreviewStage clip={clip} playhead={playhead} className={styles.stage} />
        )}
```

- [ ] **Step 4: `EditorPage.tsx`**——`<Preview …>` 加 `saveClip={e.saveClip}`。
- [ ] **Step 5:** `cd web && npm run build` → 通過
- [ ] **Step 6:** `git add web/src/pages/Editor && git commit -m "feat(web): 播放/放大改播 render 成品（含輸出中提示）"`

---

## 全套驗證

- [ ] `uv run pytest -q` 全綠；`cd web && npm run build` 通過。
- [ ] PR → merge → deploy（pipeline 會 terraform apply + 前後端重建）。
- [ ] 部署後 curl 驗證：對既有 clip `POST /render` 跑完 → `GET /api/clips/{id}/video` 應 307 `Location: /renders/{id}/{hash}.mp4`；跟隨後 200 `video/mp4`；第二次 GET 同 URL 出現 `x-cache: Hit from cloudfront`。
- [ ] 編輯器實測：改字 → 30s 內自動 PUT（Network 面板）→ 按播放出現「輸出預覽中…」→ 成品有聲播放；不改再按 → 秒播。

## Self-Review 紀錄

- Spec coverage：hash(T1)、content_type(T2)、render 去重(T3)、process(T4)、/video CDN(T5)、infra(T6)、dirty 存檔(T7)、成品預覽(T8)＋全套驗證涵蓋 curl 檢查。✓
- Placeholder scan：無。✓
- Type consistency：`clip_hash(data: dict)->str`、`render_key(clip_id, digest)`、`saveClip(): Promise<boolean>`、`ensure(clipId): Promise<string|null>` 全程一致；`renders/{clip_id}/{digest}.mp4` 格式 T1/T3/T5/T6 一致。✓
