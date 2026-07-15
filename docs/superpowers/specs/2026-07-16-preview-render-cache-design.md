# 編輯器成品預覽 + 內容雜湊快取設計

**日期:** 2026-07-16
**狀態:** 已核准，待實作

## 目標

1. **編輯內容落地**：編輯器目前的改動只存在記憶體，「完成·輸出」導頁後全丟（ExportPage 重抓 API 原始 clip）。補上 PUT：30 秒自動存檔（dirty 才送）＋ 播放/放大時存檔。
2. **成品預覽**：按播放鍵或放大檢視 → 後端把當前 clip render 成 mp4 → 前端直接播成品（有聲音、真轉場、真花字）。
3. **去重 + CDN 快取**：同樣內容的 clip 不重 render；成品走 CloudFront 邊緣快取秒播；clip 有異動時新 URL 天然繞過快取（免 invalidation）。

## 核心機制：內容雜湊進 URL（content-addressed）

`clip_hash(clip_data) -> str`：canonical JSON（排序鍵、緊湊分隔）→ SHA-256 → 取前 16 hex。
成品 key 為 **`renders/{clip_id}/{hash}.mp4`**——key 即去重判斷（`exists()`），也即快取鍵：

- 沒改動 → 同 hash → 同 key/URL → render job 秒完成、CDN HIT。
- 有改動 → 新 hash → 新 key/URL → 全跑 render、CDN 天然 MISS。

hash 由後端算（render job / `/video` 端點各自從 clip JSON 算，來源同為 DB 的 jsonb data）。canonical 化：`json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)`，對 jsonb round-trip 的鍵序差異免疫。數字格式極端情況（5.0 vs 5）最壞只是多 render 一次，無正確性風險。

## 背景（現況）

- 全 app 唯一 PUT 在 `useRenderExport.exportClip`（ExportPage），但它 PUT 的是重抓的原始 clip——編輯內容從未落地。
- render job（`backend/jobs/render.py`）每次全跑，寫平面 key `renders/{clip_id}.mp4`；process job 的 `_render_previews` 同 key。兩處都在 render 後抽 poster。
- `GET /api/clips/{id}/video`：查平面 key → S3 presigned 307 / local FileResponse。
- CloudFront（`infra/app/frontend.tf`）：`/api/*` → Lightsail LB、`cache_disabled`；預設 behavior → site bucket（OAC）。data bucket（`prism-data-{account}`，`storage.tf` 的 `aws_s3_bucket.data`）**不是** CloudFront origin。
- `Storage.put(key, local_path)` 不設 content-type（S3 上全是 `binary/octet-stream`）。
- 正式機 render 一支 clip 實測 ~40 秒到 3 分鐘（段數決定）。
- 編輯器播放是 80ms timer + muted `<video>` seek-follow（無聲、無轉場）。

## 元件

### 1. `backend/render/cliphash.py`（新）

```python
def clip_hash(data: dict) -> str:
    """clip 的內容指紋。canonical JSON（sort_keys、緊湊、非 ASCII 保留）→ sha256 → 前 16 hex。"""

def render_key(clip_id: str, digest: str) -> str:
    """成品的 content-addressed blob key：renders/{clip_id}/{digest}.mp4"""
```

### 2. `Storage.put` 加 `content_type`（`backend/store/blobs.py`）

`put(self, key, local_path, content_type: str | None = None)`：
- `S3Storage`：`ExtraArgs={"ContentType": content_type}`（None 則不帶）。
- `LocalStorage`：忽略（檔案系統無此概念）。
呼叫端更新：render mp4 → `video/mp4`；poster/avatar jpg → `image/jpeg`。其餘呼叫端不變（參數可選）。

### 3. render job 去重（`backend/jobs/render.py`）

```
handle(job):
  data = repo.get_clip(job.clip_id)
  digest = clip_hash(data)
  key = render_key(clip_id, digest)
  if storage.exists(key): job 直接完成（進度「快取命中」）   # 去重
  else: compile_clip 全跑 → put(key, content_type="video/mp4")
        → 同時寫平面 key renders/{clip_id}.mp4（相容既有下載/export 流程與 backfill）
        → 抽 poster（沿用現有掛鉤）
```

### 4. process job（`backend/jobs/process.py` `_render_previews`）

每支 clip render 後：除了現有平面 key，也寫 hash key（clip 剛生成、data 即 `model_dump_json(by_alias=True)` 的 dict 形式——**必須與存 DB 的內容一致**，先 dump 再從同一份 dict 算 hash）。

### 5. `/video` 端點改走 CDN（`backend/api/routes/clips.py`）

```
GET /api/clips/{clip_id}/video:
  data = repo.get_clip(clip_id)（404 if none）
  key = render_key(clip_id, clip_hash(data))
  if storage.exists(key):
      if S3（presigned_url 非 None）: 307 → f"/renders/{clip_id}/{digest}.mp4"（同網域相對路徑 → CloudFront /renders/* behavior → 邊緣快取）
      else（local dev）: FileResponse(storage.local_path(key))
  elif storage.exists(f"renders/{clip_id}.mp4"):   # 相容：hash 版尚未生成的舊資料
      沿用現行：presigned 307 / FileResponse
  else: 404「clip 尚未 render」
```

### 6. Infra：data bucket 上 CDN（`infra/app/frontend.tf`）

比照 site bucket 的 OAC 模式：
- `aws_cloudfront_origin_access_control.data`（name `prism-data-oac`，s3/sigv4/always）。
- distribution 加第三個 origin：`origin_id = "s3-data"`，`domain_name = aws_s3_bucket.data.bucket_regional_domain_name`，掛上述 OAC。
- `ordered_cache_behavior`：`path_pattern = "/renders/*"` → `s3-data`，`cache_optimized`，GET/HEAD。路徑即 S3 key（`/renders/{clip_id}/{hash}.mp4` ↔ key `renders/...`），不需要 path rewrite。
- `aws_s3_bucket_policy.data`：允許此 distribution `s3:GetObject`，**Resource 限定 `${aws_s3_bucket.data.arn}/renders/*`**（其餘 key —— source 影片、transcript、poster —— 不透過 CDN 曝露）。
- SPA 路由無 `/renders` 前綴，不衝突。CloudFront+S3 原生支援 Range → `<video>` seek 正常。
- deploy pipeline 已會 `terraform apply`（.github/workflows/deploy.yml），不需手動操作。

### 7. 前端：dirty 存檔 + 成品預覽

**`useEditorState`**（`web/src/pages/Editor/state/useEditorState.ts`）：
- 記 `savedJson: Record<clipId, string>`（載入時 seed 為 API 回傳的 JSON.stringify）。
- `saveClip(): Promise<boolean>`：當前 clip 的 JSON ≠ savedJson → `PUT /api/clips/{id}` → 更新 savedJson；相同則直接 resolve（不發請求）。回傳「是否有存」。
- 30 秒 `setInterval` 呼叫 `saveClip()`（dirty 才送）。
- 卸載/切 clip 時不強制存（30s + 播放/放大已覆蓋；避免 unmount 競態）。

**新 hook `usePreviewRender`**（`web/src/pages/Editor/state/usePreviewRender.ts`）：
- `ensure(): Promise<string | null>`：`saveClip()` → `POST /api/clips/{id}/render` → poll `/api/jobs/{jobId}`（1.5s）→ done 回 `videoUrl(clipId)`、error 回 null。
- 狀態 `{phase: "idle"|"preparing"|"ready"|"error"}` 供 UI 顯示「輸出預覽中…」。
- 去重命中時後端 job 秒 done → 整鏈 1~3 秒。

**成品模式（`Preview.tsx` / `PreviewModal.tsx`）**：
- 播放鍵：`ensure()` 成功 → 中央畫布切換為 `<video src={videoUrl} controls autoPlay>`，`currentTime` 對齊當前 playhead；失敗 → 提示並維持 canvas。
- 放大檢視：同鏈路，modal 內播成品（取代現在的唯讀 PreviewStage）。
- **任何編輯 dispatch → 退出成品模式回 canvas**（成品已過期）；再按播放重走 `ensure()`。
- 成品 `<video>` 的 URL 帶 `?v={前端不知道 hash → 用 Date.now() 免瀏覽器記憶}`——實際快取鍵是 307 後的 `/renders/.../{hash}.mp4`，此參數僅防 `/api/.../video` 這一跳被瀏覽器 heuristic 快取。

## 資料流（沒改動的重播）

PUT 跳過（not dirty）→ render job 秒 done（hash key 已存在）→ `/video` 307 → `/renders/{id}/{hash}.mp4` CDN HIT → 體感秒播。

## 錯誤處理

- PUT 400（domain 不變量擋下）→ `saveClip` reject → 播放鍵顯示「儲存失敗」、不進 render。
- render job error → phase="error"，提示重試，維持 canvas 預覽。
- `/video` 在 hash 版與平面版皆缺時 404（前端已有處理）。
- 30s 自動存檔失敗：靜默（console.error），下輪重試——不打斷編輯。

## 測試

- `tests/test_cliphash.py`（新）：同內容不同鍵序 → 同 hash；改任一欄位 → 變；`render_key` 格式。
- `tests/test_api_render.py` 延伸：render 兩次同 clip → 第二次 job 秒 done 且 `compile_clip` 只被呼叫一次（monkeypatch recorder）；PUT 改 clip 後再 render → 重跑。
- `tests/test_api_clips_and_jobs.py` 延伸：`/video` 在 hash key 存在時（local）回 FileResponse；只有平面 key 時走舊路。
- S3 的 307 → `/renders/...` 路徑：單元測不到 CloudFront，部署後 curl 驗證（307 Location + `/renders/*` 回 200 video/mp4 + `x-cache` 出現 Hit）。
- `Storage.put` content_type：`tests/test_blobs.py` 延伸（LocalStorage 忽略不炸；S3 用 stub 驗 ExtraArgs）。
- 前端 `npm run build`。

## 取捨（接受）

- 每次編輯後第一次播放要等 render（40s~3min，UI 有進度）；未改動秒播。
- 舊 hash 的孤兒 mp4 留在 S3（bucket 有版本控制本來就會堆），黑客松規模不清理。
- 平面 key `renders/{clip_id}.mp4` 續寫，永遠指向最新一次 render——下載鈕、backfill、poster 掛鉤全不用改。
- 編輯器 canvas 預覽（無聲 seek-follow）保留為編輯時的即時回饋；成品模式是顯式動作（播放/放大）。

## 不做（YAGNI）

- 不做 CloudFront invalidation（content-addressed 天然免疫）。
- 不清孤兒 render。
- 不做前端 optimistic hash 計算（hash 只在後端算）。
- 不動 export 頁流程（它的 PUT+render 與新機制相容：PUT 後 hash 變 → render 全跑 → 下載最新）。
