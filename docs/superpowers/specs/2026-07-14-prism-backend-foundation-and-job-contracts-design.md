# PRISM Backend Foundation and Job Contracts

日期：2026-07-14

父規格：[Backend Architecture Overview](./2026-07-14-prism-backend-architecture-overview-design.md)

實作順序：第一個子專案

## 1. 目的與範圍

本子專案建立其餘分析、Director、Project、Render 與 Publish 模組共用的可靠底座：

- 模組化單體的 package boundaries。
- REST/OpenAPI contract 與 versioning。
- `GenerationBatch`、`AnalysisRun`、九個 `VariantJob` 的持久化狀態。
- Durable task dispatch、重試、取消、idempotency 與 transactional outbox。
- 一個 Batch 一條 SSE stream，包含斷線重連與事件補送。
- Artifact metadata、content addressing 與 object-storage port。
- 前端可立即使用的 schema、範例 fixture 與 contract tests。

本子專案不執行真正 ASR、Vision、LLM、Render 或 Publish。它以 deterministic fake workers 走通相同 Job 與 artifact contract，使 Partner 不需要等模型接好才能串接。

## 2. 架構邊界

```text
backend/
  domain/          pure invariants and value objects
  application/     use cases and orchestration
  ports/           repositories, queue, object store, clock, providers
  adapters/        DB, HTTP, queue, storage and test fakes
  api/             FastAPI routes, presenters, OpenAPI and SSE
  workers/         task entrypoints; no business rules in transport handlers
```

依賴方向只能由外往內：`api/adapters/workers -> application -> domain`。Domain 不知道 FastAPI、SQL、queue payload、provider SDK、FFmpeg 或前端 DTO。

現有 `backend/domain`、`backend/application` 與 `backend/adapters` 的垂直切片保留並逐步映射，不為了新框架重寫已驗證的 `TimeRange`、clip-relative cue 與 timeline semantics。

### 2.1 Foundation 本機執行形態

第一個 implementation plan 不需要先選 AWS 服務：

- Docker Compose PostgreSQL 保存 aggregate、job、attempt、event 與 outbox，驗證 production 所需的 transaction/locking semantics。
- 本機 filesystem object adapter 保存 fake/fixture artifacts，介面與未來 object-storage adapter 相同。
- `TaskDispatcher` 先提供 PostgreSQL outbox/claim-loop 的 durable adapter 與測試 fake；未來是否改接 managed queue，由 AWS CLI 盤點後確認。
- SSE 以持久化 JobEvent 為真相，可用 DB notification 或有界 polling 喚醒；喚醒方式不改 replay contract。

這些是開發/contract 驗證方式，不代表已選定任何 AWS database、queue 或 object-storage 產品。

## 3. 核心識別與時間規則

- Entity ID 使用 opaque string；API client 不推測格式。
- Wall-clock timestamp 使用 UTC RFC 3339。
- Media time 使用 integer milliseconds。
- Media range 使用半開區間 `[start_ms, end_ms)`。
- `createdAt`、`updatedAt` 不是排序 Job 事件的 cursor；事件使用獨立單調遞增 `eventId`。
- 所有 public resources 回傳 `schemaVersion` 或 `apiVersion`。

## 4. Domain aggregates

### 4.1 SourceMedia

至少包含：

- `sourceMediaId`
- `originalLocator`
- `contentSha256`；未完成 upload 前可為 `null`，一旦封存不可改
- `sizeBytes`
- `probeStatus`
- `durationMs`、video/audio track summaries
- optional `chatLogArtifactId`
- lifecycle state

來源內容相同且分析設定相容時可重用 artifacts，但不得只依檔名判斷相同。

### 4.2 GenerationBatch

Batch 是 UI/API 的 parent aggregate，不是把所有工作壓成單一成功或失敗狀態。至少包含：

- `batchId`
- `sourceMediaId`
- selected `profileIds`；省略時固定展開九個 profiles
- `defaultTargetDurationMs = 120_000`
- optional per-profile duration overrides
- normalized analysis/editorial configuration snapshot
- `analysisRunId`
- child `variantJobIds`
- aggregate counts and derived progress
- `eventCursor`

Batch progress 由已知 stage weights 與 child summaries 衍生，只供 UX；不可拿 progress 百分比判斷是否成功。

### 4.3 AnalysisRun

一支 source 與一組 analysis configuration 對應一個可重用 run。它保存 stage jobs 與輸出 artifact references。相容性 key 至少包括 source content hash、track selection、provider/model versions、language policy、roster version、detector versions 與 pipeline schema version。

### 4.4 Job

共用 state machine：

```text
queued -> running -> succeeded
                  -> succeeded_with_warnings
                  -> failed
                  -> blocked
queued/running -> cancel_requested -> canceled
failed/blocked/canceled -> queued  (explicit retry creates a new attempt)
```

`blocked` 表示依賴或 policy 阻擋，不用自動 retry；`failed` 表示 execution error。Job resource 至少包含：

- `jobId`, `batchId`, optional `parentJobId`
- `jobType`, `stage`, `state`
- `progress` with completed/total units when knowable
- `attemptNumber`, `maxAttempts`
- dependency IDs
- input/output artifact IDs
- typed warnings and typed terminal error
- timestamps and cancellation metadata

重試保留同一 logical `jobId` 並新增 `JobAttempt`，讓前端的 child identity 穩定。已成功 job 不因 parent retry 被重跑，除非 input compatibility key 改變。

### 4.5 Artifact

大型 payload 不放進 queue 或 SSE。Artifact metadata 至少包含：

- `artifactId`, `artifactType`, `schemaVersion`
- immutable object locator
- `contentSha256`, `sizeBytes`, media/content type
- producer job/attempt
- provider/model/prompt/rules versions when applicable
- input artifact lineage
- lifecycle and retention class

任何 refined artifact 都不能覆蓋 raw/canonical artifact；它們是不同 IDs。

## 5. Queue 與一致性

### 5.1 At-least-once delivery

Queue 只保證至少一次；worker 必須以 logical operation key 冪等。Worker 開始前先取得 execution lease，完成時以 compare-and-set 確認 attempt 仍有效。逾時 lease 可恢復，舊 worker 晚到的結果不能覆蓋新 attempt。

### 5.2 Transactional outbox

任何會改 Job state 並發事件的 use case，在同一 DB transaction 中：

1. 更新 aggregate/job state。
2. append `JobEvent`。
3. append queue/SSE outbox record。

Outbox dispatcher 可重送；consumer 以 event/operation ID 去重。這避免 DB 已成功但 queue 或 SSE 遺失的 dual-write 問題。

### 5.3 Cancellation

- Cancel Batch 會把尚未開始的 child jobs 標成 `cancel_requested`，並向執行中 worker 發合作式取消。
- 外部 provider 不支援取消時，回應可以被丟棄但不可覆寫 canceled job。
- 已完成 artifacts 保留，可供診斷或後續明確 retry；不自動刪除。

## 6. REST/OpenAPI contract

API prefix 為 `/v1`。錯誤使用一致 envelope，包含 `code`、`message`、`details`、`traceId`，但不洩漏 provider secret 或 raw stack trace。

### 6.1 Foundation endpoints

```text
POST   /v1/source-media
GET    /v1/source-media/{sourceMediaId}

POST   /v1/generation-batches
GET    /v1/generation-batches/{batchId}
POST   /v1/generation-batches/{batchId}/cancel
GET    /v1/generation-batches/{batchId}/events

GET    /v1/jobs/{jobId}
POST   /v1/jobs/{jobId}/retry
POST   /v1/jobs/{jobId}/cancel

GET    /v1/artifacts/{artifactId}
```

Source upload 可以是 object locator 或由部署 adapter 提供的 upload session；大型影音不得直接常駐 API process 記憶體。具體 AWS upload 方式留給 AWS 規格確認。

### 6.2 Idempotency

所有建立資源或產生 side effect 的 POST 接受 `Idempotency-Key`：

- 同 key、同 normalized request 回傳原結果。
- 同 key、不同 normalized request 回傳 `409 idempotency_conflict`。
- key 與 response mapping 的保存期至少涵蓋對應 Job/Batch 的存活期。

### 6.3 Optimistic concurrency

Foundation 為後續 Project API 預留 `baseRevision` 語意。Mismatch 回傳 `409 revision_conflict`，同時附最新 revision reference，不做隱性 merge。

## 7. SSE contract 與斷線重連

### 7.1 單一 stream

`GET /v1/generation-batches/{batchId}/events` 使用 `text/event-stream`，聚合 Analysis、九個 Variant、Render 與 Publish child events。每個 client 對一個正在觀看的 Batch 維持一條連線；多個 viewers 可以各自連線，但任何 viewer 都不需要為九個 jobs 建九條連線。

### 7.2 Event envelope

```json
{
  "eventId": 184,
  "eventType": "variant.progress",
  "batchId": "batch_...",
  "jobId": "job_...",
  "occurredAt": "2026-07-14T08:00:00Z",
  "schemaVersion": "prism.job-event/1",
  "payload": {
    "state": "running",
    "stage": "director.platform-cut",
    "progress": {"completed": 2, "total": 5}
  }
}
```

`eventId` 在同一 Batch 內單調遞增。SSE frame 的 `id:` 等於 `eventId`，`event:` 等於 `eventType`。Server 可送 `retry:` 建議值；heartbeat 使用 comment frame，不製造 domain event。

### 7.3 Reconnect protocol

1. 初次載入 `GET batch` 取得完整 job summary 與 `eventCursor`。
2. 初次開 SSE 使用 `?after={eventCursor}`；瀏覽器自動重連時送 `Last-Event-ID`，header 值優先於 query cursor。
3. Server replay 所有 `eventId > cursor` 的 retained events，再切到 live stream。
4. Client 以 eventId 去重；重播不造成二次 side effect。
5. 若 cursor 已超出保留範圍或出現 gap，server 發 `resync_required`，附目前 cursor。
6. Client 關閉 stream、重新 GET Batch snapshot，再以新 cursor 開 stream。
7. SSE 不可用時可 polling `GET batch`；Job 執行完全不依賴連線存活。

Foundation v1 不自動刪除 Batch 或 JobEvent；只有未來另行核准的 retention/cleanup command 或 policy 才能移除。Terminal event 後 server 可關閉連線；重新連線仍能取得 snapshot/replay。`resync_required` 仍保留給未來 retention、schema migration 或偵測到 event gap 的情況。

### 7.4 Event taxonomy

- `batch.started`, `batch.progress`, `batch.completed`, `batch.canceled`
- `analysis.progress`, `analysis.completed`
- `variant.progress`, `variant.completed`
- `render.progress`, `render.completed`
- `publish.progress`, `publish.completed`
- `job.warning`, `job.failed`, `job.blocked`, `job.canceled`
- `resync_required`

Event payload 只放狀態摘要與 artifact IDs，不放 transcript、ProjectGraph 或 binary URL credentials。

## 8. Error model

錯誤分類必須可由程式判斷：

| Category | Retry | 例子 |
|---|---:|---|
| `invalid_input` | 否 | 無效 media range、未知 profile |
| `dependency_blocked` | 依賴修復後 | Analysis 尚未成功 |
| `provider_transient` | 是 | timeout、429、短暫 5xx |
| `provider_permanent` | 否 | 不支援格式、credential rejected |
| `resource_exhausted` | 退避後 | worker capacity 或 quota |
| `revision_conflict` | client reload | baseRevision 過期 |
| `policy_blocked` | 修正內容/設定 | privacy、rights、quality blocker |
| `internal_error` | 有界 retry | 未分類 execution failure |

Retry 使用 bounded exponential backoff 與 jitter。超過上限後變成 terminal `failed`；不能無限消耗 provider 費用。

## 9. Partner handoff artifacts

Foundation 完成時提供：

- 可版本化 OpenAPI document。
- Batch、Job、Event、Artifact、Error 的 JSON schemas。
- 標準九 Job、部分失敗、取消、retry、SSE replay、resync 的 fixtures。
- deterministic fake worker，可在不呼叫外部 AI 的情況走完整生命週期。
- contract test command，讓 Partner 可在自己的前端 CI 驗證 fixture/parser。

API schema 變更遵守 additive-first；breaking change 使用新的 `/vN` 或 schema version，不靜默改欄位語意。

## 10. Observability

- 每個 request、Batch、JobAttempt、provider call 有可關聯 trace ID。
- 指標包含 queue wait、stage duration、attempt count、failure category、provider latency/cost、SSE connection/replay/resync 次數。
- Log 不記錄完整 transcript、chat personal data、signed object URL、credential 或 provider raw payload。
- JobEvent 是產品狀態紀錄，不取代 debug log；兩者需以 trace ID 關聯。

## 11. 測試策略

### Unit

- Job state machine 與 invalid transition。
- Batch progress aggregation。
- idempotency conflict。
- lease、stale attempt 與 cancellation。
- event cursor/replay/gap detection。

### Integration

- DB transaction + outbox atomicity。
- 至少一次重送不重複建立 resource。
- API process 重啟後 Batch/Jobs 可恢復。
- SSE 斷線、`Last-Event-ID` 補送、去重、heartbeat 與 resync。
- object metadata/hash round-trip。

### Contract

- OpenAPI/schema fixtures 在 backend CI 驗證。
- Partner fixture consumer 可解析標準、warning、partial failure 與 terminal states。

### Acceptance

一個 fake source request 預設建立一個 Batch、一個 AnalysisRun 與九個 VariantJobs；共享分析只執行一次。中斷 API、worker 或 SSE 後，重新啟動可以從持久化狀態繼續；單一 child failure 不破壞其他已完成結果。

## 12. AWS gate

本子專案只建立 ports 與 local/test adapters。Production adapter 選擇與 infrastructure provisioning 不在此範圍。開始相關工作前，依父規格使用 AWS CLI 唯讀盤點並取得使用者確認；未確認前不呼叫任何具修改效果的 AWS CLI/API。
