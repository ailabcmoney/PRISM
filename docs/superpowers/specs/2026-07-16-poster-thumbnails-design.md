# 縮圖 (Poster) 產生設計

**日期:** 2026-07-16
**狀態:** 已核准，待實作

## 目標

瀏覽頁的「直播原檔」與「備選影片」卡片目前沒有預覽圖（PR #28 用前端 `<video>` seek 當縮圖，但來源是 ~4GB 非 faststart mp4，首載太慢）。本設計改由**後端在處理時抽一張 JPEG 存到 blob storage**，前端改用 `<img>` 秒開（CloudFront 邊緣快取）。

## 背景（現況）

- **Storage 抽象**（`backend/store/blobs.py`）：`Storage` protocol 有 `put(key, local_path)`、`materialize(key)`、`presigned_url(key)`、`local_path(key)`、`exists(key)`、`delete(key)`。正式機是 `S3Storage`（bucket `prism-data-519286399668`），本機/測試是 `LocalStorage`（`data_dir`）。既有的 `source.mp4`、`renders/{clip_id}.mp4` 都走這套。
- **process job**（`backend/jobs/process.py`）：source 從 `storage.materialize` 下載成本機檔給 whisper/ffmpeg，跑 `analyse()` 產出 clips，並在 `_render_previews()` 內**對每支候選 inline render** → `renders/{clip.id}.mp4`（render 時 temp 檔還在本機）。
- **render job**（`backend/jobs/render.py`）：使用者編輯後重 render 一支 clip → 重新產生 `renders/{clip.id}.mp4`。
- **既有抽幀 pattern**：`backend/planning/placement.py:39` 已用 `ffmpeg -ss {t} -i {video} ...` 抽單幀給 LLM 看畫面。
- **服務 pattern**：`sessions.py` 的 `/source` 與 `clips.py` 的 `/video` 都是「S3 → `presigned_url` 轉址；local → `FileResponse`」。
- **前端**：`SessionList.tsx`、`ClipList.tsx` 目前用 `VideoPoster`（PR #28）。`Clip` 型別已帶 `sessionId`。

## 架構

新增一個抽幀模組，兩個 job 掛鉤呼叫它，兩個新端點服務產物，前端換成 `<img>`，外加一支一次性補圖腳本。

```
process job ─┬─ 開頭：extract_poster(source)      → posters/{session_id}.jpg ─┐
             └─ 每支 render 完：extract_poster(clip.mp4) → posters/{clip_id}.jpg ─┤
render job ──── 重 render 完：extract_poster(clip.mp4)   → posters/{clip_id}.jpg ─┼─→ Storage (S3/local)
backfill ─────── 逐場/逐 clip 補抽                                                ─┘
                                                                                   │
web <img src="/api/{sessions|clips}/{id}/poster"> ──→ 端點 ──→ presigned 轉址 / FileResponse
```

## 元件

### 1. 抽幀模組 `backend/render/poster.py`

單一職責：給一支影片，抽一張代表幀 JPEG。不碰 Storage、不碰 DB，純 ffmpeg + 檔案路徑，好獨立測。

```python
POSTER_WINDOW = 4.0  # 秒；thumbnail 掃描窗

def poster_time(duration: float, seed: str) -> float:
    """用 seed（session/clip id）挑一個可重現的隨機起點，落在 [10%, 90%]。
    duration 太短（< ~1s）時回 0.0。"""

def extract_poster(video: Path, out: Path, at: float, window: float = POSTER_WINDOW) -> None:
    """從 video 的 at 秒起、window 秒窗內用 ffmpeg thumbnail 濾鏡挑代表幀，
    寫成 JPEG 到 out。ffmpeg 失敗會 raise CalledProcessError（呼叫端決定降級）。"""
```

ffmpeg 指令（實測 ~0.12–0.15s）：
```
ffmpeg -y -v error -ss {at} -i {video} -t {window} -vf thumbnail -frames:v 1 -q:v 3 {out}
```
- `-ss` 放在 `-i` 前 → 快速 keyframe 輸入 seek；`-t {window}` 只解一小段；`thumbnail` 在窗內挑代表幀（避開黑/糊）；`-frames:v 1` 出一張。
- `-q:v 3` → 高品質 JPEG（實測 ~150–200KB）。

一個薄 helper 把「量長度 + 挑時間 + 抽 + 存」串起來，給 job/backfill 共用：

```python
def probe_duration(video: Path) -> float:
    """ffprobe format=duration。（與 sessions.py 的 _probe_duration 同法，抽到這裡共用。）"""

def make_poster(video: Path, storage: Storage, key: str, seed: str, duration: float | None = None) -> None:
    """duration 給 None 時自己 probe（clip 用；source 直接帶 session.duration_sec 省一次 probe）。
    poster_time(duration, seed) → extract_poster → storage.put(key)。用 tempfile 存中繼 JPEG。"""
```
probe 真實檔長（而非用 segment 總長估）→ `at` 一定落在檔內，`-ss` 不會超過 EOF。

### 2. process job 掛鉤（`backend/jobs/process.py`）

- **原檔 poster**：進 `with storage.materialize(session.video_path) as video:` 後、ASR 之前，呼叫
  `make_poster(Path(video), storage, f"posters/{session.id}.jpg", session.id, session.duration_sec)`。
  失敗只記 warning，不擋 job（比照 `_render_previews` 的降級）。
- **clip poster**：`_render_previews()` 內，每支 `compile_clip` 產出 `out`（temp mp4）後、於 `storage.put(renders/...)` 之後，用**同一個本機 `out`** 呼叫
  `make_poster(out, storage, f"posters/{clip.id}.jpg", clip.id)`（duration 省略 → 由 `out` 自己 probe，最準）。單支失敗記 warning、續跑。

### 3. render job 掛鉤（`backend/jobs/render.py`）

`storage.put(f"renders/{clip.id}.mp4", out)` 之後，用同一個 `out` 補一張 `make_poster(...)`。讓使用者編輯重 render 後縮圖跟著更新。失敗記 warning、不擋。

### 4. 服務端點

- `backend/api/routes/sessions.py`：`GET /api/sessions/{session_id}/poster`
- `backend/api/routes/clips.py`：`GET /api/clips/{clip_id}/poster`

兩者邏輯一致（比照 `/source`、`/video`）：
```python
key = f"posters/{id}.jpg"
if not storage.exists(key):
    raise HTTPException(404, "尚無縮圖")
url = storage.presigned_url(key)
if url is not None:
    return RedirectResponse(url)
return FileResponse(storage.local_path(key), media_type="image/jpeg")
```
session 端點先確認 session 存在（404）；clip 端點先確認 `repo.clip_session(id)` 存在（404）。

### 5. 前端 `Poster` 元件

新增 `web/src/components/Poster.tsx`（取代 `VideoPoster`）：
```tsx
type Props = { src: string; ratio: "16/9" | "9/16" };
```
- `<img src={src} onError=隱藏>` 疊在斜紋底上；圖載入成功才顯示，失敗/尚無圖 → 保留斜紋（永不空白）。
- 保留置中播放鍵。`object-fit: cover`。
- CSS 沿用 PR #28 `VideoPoster.module.css` 的斜紋 + 播放鍵樣式（改成 `<img>`）。

接線：
- `SessionList.tsx`：`<Poster src={posterUrl(s.id)} ratio="16/9" />`（`posterUrl` 見下）。
- `ClipList.tsx`：`<Poster src={clipPosterUrl(c.id)} ratio="9/16" />`，移除 PR #28 的 `posterAt`/`topSeg` 計算。
- `web/src/lib/api.ts` 新增 `posterUrl(sessionId)` = `/api/sessions/{id}/poster`、`clipPosterUrl(clipId)` = `/api/clips/{id}/poster`。
- 移除 `web/src/components/VideoPoster.tsx`、`VideoPoster.module.css`。

### 6. 補圖腳本 `scripts/backfill_posters.py`

一次性、idempotent，補既有兩場 langlive（已處理過、`renders/*.mp4` 都在 S3、但沒有 poster）。
- 從 settings 建 `Storage` + `Repo`。
- 逐 session：`materialize(video_path)` → `make_poster` → `posters/{session_id}.jpg`。
- 逐 clip（`repo.get_clips(session_id)`）：`materialize(f"renders/{clip_id}.mp4")` → `make_poster` → `posters/{clip_id}.jpg`；render 不存在就跳過並印警告。
- 預設 skip 已存在的 poster；`--force` 可覆蓋。
- 跑法比照 `scripts/seed_langlive_cast.sql`：對正式機環境跑一次。

## 資料流

1. 上片 → process job：原檔 poster（開頭）+ 每支 clip poster（render 後）落 S3。
2. 使用者編輯某 clip → render job：該 clip poster 更新。
3. 前端 browse：`<img src=".../poster">` → 端點 → S3 presigned 轉址（CloudFront 快取）→ 秒開。
4. 既有兩場：backfill 腳本補齊。

## 錯誤處理

- 抽幀失敗（ffmpeg 非零）→ job 內記 warning、續跑；缺的 poster 端點回 404 → 前端顯示斜紋。永不擋 job、永不空白崩版。
- 端點：找不到 session/clip 或無 poster → 404。
- backfill：單場/單 clip 失敗印警告續跑；render 缺檔跳過。

## 測試

- **`tests/test_poster.py`**（新）
  - `extract_poster` 對 `tests/fixtures/tiny.mp4` 產出**合法 JPEG**（開頭 magic bytes `\xff\xd8\xff`、檔案非空）。
  - `poster_time` 有界：回傳落在 `[0.1*duration, 0.9*duration]`；同 seed 可重現（呼叫兩次相等）；`duration` 極短 → 0.0。
- **端點**（`tests/test_*` 用既有 `api` fixture）
  - 無 poster → 404。
  - `storage.put` 放一張 jpg 後 → 200、`content-type: image/jpeg`、回傳 bytes。
  - session/clip 不存在 → 404。
- **process job**（既有 process 測試延伸）
  - 跑完後 `storage.exists("posters/{session_id}.jpg")` 與每支 `posters/{clip_id}.jpg` 為真。
- **前端**：`npm run build`（tsc + vite）通過。

## 決策紀錄

1. **備選卡抽已 render 的 9:16 成品**（非原始 16:9 裁切）——比例對、花字/字幕/特效都烤在裡面（實測縮圖已驗證），且 pipeline 本就 render 了。
2. **隨機幀 + thumbnail 濾鏡**——用 id 當種子的隨機起點給變化與可重現性，`thumbnail` 在 4 秒窗挑代表幀避開黑/糊。實測 ~0.12–0.15s，秒級以下。
3. **eager 產生 + 一次性 backfill**（非 lazy on-demand）——照使用者「處理時就抽」的意圖，端點保持單純（serve-or-404）；既有資料用腳本補。

## 不做（YAGNI）

- 不做 lazy on-demand 生成（端點不跑 ffmpeg）。
- 不做多張候選讓使用者選封面。
- 不改 DB schema（poster 是慣例 key，不入表；不動 `Session`/`Clip` 契約）。
- 不動被 ~15 處引用的 `VideoPlaceholder`。
