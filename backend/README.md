# PRISM backend

目前後端包含兩個可獨立執行的部分：

- Foundation API／Worker：把一個 Source 建成一個 GenerationBatch、一次共用 Analysis 與
  九個固定角度 × 平台 Variant Job，並以 PostgreSQL 保存 Job、事件、outbox 與 artifact
  metadata。
- Editable-highlight core：既有的本機影片＋聊天室 Log deterministic vertical slice，輸出
  可編輯 project JSON。

## Foundation 本機啟動

需要 Python 3.11+、[uv](https://docs.astral.sh/uv/) 與 Docker。啟動與驗證命令如下：

```bash
uv sync --dev
docker compose up -d --wait postgres
uv run alembic upgrade head
uv run python -m backend api
uv run python -m backend worker
uv run python scripts/export-openapi.py contracts/openapi/prism-backend-v1.json
uv run python -m unittest discover -s tests -v
```

也可以用 `./scripts/verify-backend-foundation.sh` 一次完成 PostgreSQL 啟動、migration、全測試、
OpenAPI freshness 與 scoped whitespace 檢查。

API 預設在 `127.0.0.1:8000`，可用 `python -m backend api --host ... --port ...`
調整；Worker 可用 `python -m backend worker --once` 只取一個 task。Migration 是明確的獨立
步驟，不會在 API 啟動時暗中執行。環境變數範例見專案根目錄 `.env.example`。

正式的 Partner 契約是 `contracts/openapi/prism-backend-v1.json`，穩定範例在
`contracts/fixtures/`。修改 API 後必須重新匯出契約並提交。SSE endpoint 支援 `after`
query cursor 與 `Last-Event-ID` header；header 優先，因此瀏覽器或 client 斷線後可以從最後
確認的 event ID 重播，不必重收整個 Batch。

目前邊界如下：

- 內部行銷工具不做登入、RBAC 或角色授權。
- Worker 目前只產生 deterministic fixture analysis／project-variant artifact，用來驗證
  durable Job、重試、取消、事件與 1→9 fan-out；真正的 ASR、語者分離／辨識、唱歌偵測、
  OCR、Vision、LLM 選段／特效、花字、貼圖、render 與 publish 尚未接入。
- Object store 目前是本機 content-addressed filesystem；尚未選定 AWS production mapping，
  也沒有建立或修改任何 AWS 資源。
- 瀏覽器 UI 由 Partner 負責；本 repository 這一階段只實作後端與共享契約。

## Editable-highlight core

這個 vertical slice 完成第一個後端 User Story：

```text
本機影片（必填）＋聊天室 Log（選配）
  -> 正規化與規則式精華規劃
  -> EditableHighlightProject JSON
```

它是既有的後端內部 artifact，不是 Foundation HTTP response。Domain 不依賴目前的 React
view model；對外資料由 API presenter 與 OpenAPI 契約明確隔離。

剪輯訊號、選段公式、上游來源版本與採用狀態的唯一正式來源是
[EDITORIAL_RULES_SSOT.md](./EDITORIAL_RULES_SSOT.md)。不得只改程式常數而不同步更新該文件與
測試。

## 執行

需要 Python 3.11+ 與 `ffprobe`。此 legacy core 的 domain 邏輯本身不依賴 framework。

```bash
python3 -m backend generate \
  --video /path/to/source.mp4 \
  --chat-log /path/to/comments.jsonl \
  --output /tmp/highlight-project.json

python3 -m backend validate /tmp/highlight-project.json
python3 -m unittest discover -s tests -v
```

真實素材不進版控，也不需要每次從 S3 下載。若已放在預設的
`$HOME/langlive-hackathon-data`，可重跑完整本機 smoke test：

```bash
./scripts/smoke-test-local-highlight-data.sh
```

也可用第一個參數或 `PRISM_TESTDATA_DIR` 指定其他目錄。目錄內每組資料必須命名為
`<dataset>_video.mp4` 與 `<dataset>_log.csv`；產出的 project 預設留在系統暫存目錄，
或以 `PRISM_SMOKE_OUTPUT_DIR` 指定。此測試只讀來源資料，不複製影片進 PRISM。

`--chat-log` 可省略；目前接受：

- Clark `commentlog` 的 JSONL（`video_time_s`）
- Anri 的 `{ "events": [{ "t": ... }] }` JSON
- Lang Live Kibana CSV；只採用 display chat。它的時間是絕對 UTC，parser 以
  `owner_leave - ffprobe duration` 推回影片 `0ms`；對齊方法、offset 與 origin 都會寫入
  project provenance，落在影片範圍外的事件不會進入專案。

## Domain 語意

- 所有時間使用 integer milliseconds 與半開區間 `[start_ms, end_ms)`。
- `video_clips` 是底層來源片段序列，保存可渲染的 source range。
- 字幕、特效、觀眾留言與額外音訊都是 clip-relative cue；重新排序片段時 cue 會跟著
  clip 移動。濾鏡則綁定 clip。
- program time 是衍生值，由 `TimelineCompiler` 計算，不接受 client 當作真相。
- project 保存 angle policy snapshot、evidence、stable entity IDs、revision、輸入 Log hash
  與時間對齊方式。
- 現階段 planner 是 deterministic baseline：Clark `commentlog` 的 15 秒視窗／5 秒步長、
  chat/gift/laugh population z-score，再套 Clark `dcut` 的 greedy non-overlap 與 top 3。
- 沒有 Log 或沒有有效 chat/gift 時，建立來源開頭 12 秒的 `manual_seed`；它只供人工調整，
  不標示為 AI 精華。ASR、影像理解與 LLM planner 可透過 application port 替換。

生成的 JSON 會包含 `source`、完整 `angle` snapshot、底層 `video_clips`、各類
`tracks`、選段 `evidence`、9:16 `output` 設定、`revision` 與 `generation` provenance。
它可以重新載入並驗證；刪除或重排 clip、修改 transform／cue／filter 後，只要仍符合
Domain invariant，就能再次編譯成 program timeline。

## 這一版刻意不做

- 尚未用 ASR 或影像模型理解影片內容；有 Log 時先做觀眾反應切角，無 Log 時只產生
  可人工處理的 fallback，不宣稱它已找出真正的 video-only highlight。
- `audience-reaction` baseline 不自行推測特效或濾鏡，因此這兩種 track 目前可以是空的；
  asset catalog 與 FFmpeg mapping 也尚未建立。
- Foundation 已加入 HTTP API、持久化 Job 與共享契約；project edit commands、實際 render
  與對外發布仍未實作。
