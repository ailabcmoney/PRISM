# Backend editable-highlight core

這個 vertical slice 完成第一個後端 User Story：

```text
本機影片（必填）＋聊天室 Log（選配）
  -> 正規化與規則式精華規劃
  -> EditableHighlightProject JSON
```

它是後端內部 artifact，不是前端 API 契約。Domain 不依賴目前的 React view model；之後
可在最外層用 presenter/mapper 轉成雙方確認過的 OpenAPI response。

剪輯訊號、選段公式、上游來源版本與採用狀態的唯一正式來源是
[EDITORIAL_RULES_SSOT.md](./EDITORIAL_RULES_SSOT.md)。不得只改程式常數而不同步更新該文件與
測試。

## 執行

需要 Python 3.11+ 與 `ffprobe`。核心邏輯沒有第三方 Python dependency。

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
- 尚未加入 HTTP API、前端 DTO、project edit commands、持久化 repository、實際 render
  與 render job。API 開始實作前仍須依 `CONTRIBUTING.md` 先完成共同契約。
