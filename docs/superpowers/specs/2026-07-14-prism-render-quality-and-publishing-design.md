# PRISM Render, Quality, and Publishing Design

日期：2026-07-14

父規格：[Backend Architecture Overview](./2026-07-14-prism-backend-architecture-overview-design.md)

依賴：[Editable Project and Treatment](./2026-07-14-prism-editable-project-and-treatment-design.md)

## 1. 目的

把 frozen `ProjectVariant revision` 轉為短區段精確預覽、正式成片、QualityReport 與可設定發布結果。Partner 負責瀏覽器快速近似預覽；後端負責 canonical render semantics、不可變 manifest、正式 QA 與平台 side effects。

## 2. Hybrid preview contract

### 2.1 Partner fast preview

後端提供：

- source/proxy locators and metadata
- ProjectGraph schema
- catalog preview assets
- layout/safe-zone/render parameter contracts
- waveform、thumbnail/contact sheet artifacts

前端可用 Web technologies 做低延遲互動，但複雜字型、filter、transition 或 audio mix 若只近似，UI 必須標示。瀏覽器預覽不是 QualityGate 的輸入。

### 2.2 ExactPreviewJob

```text
POST /v1/variants/{variantId}/exact-previews
```

Request 固定 `revision` 與 source range/program range，使用正式 renderer 產生短片。`RenderFingerprint` 至少包含：

- ProjectGraph content hash and revision
- selected preview range
- source/proxy asset hashes
- font/asset versions
- render adapter and renderer version
- output preset/color/audio config

相同 fingerprint 回用 artifact；只改某 clip/cue 時，其他 preview cache 不失效。

## 3. RenderManifest

正式 render 前執行 preflight 並建立 immutable manifest：

- variant/profile/revision and ProjectGraph hash
- source media/track/proxy references and hashes
- compiled program timeline
- subtitles/lyrics/speaker/audience/treatment tracks
- pinned fonts/assets/render adapters
- audio graph and automation
- platform output preset
- renderer/toolchain versions
- privacy/rights decisions and expected warnings
- manifest content hash

ProjectVariant 在 render 中途產生新 revision 不影響既有 job；新 revision 需要新 RenderJob。

## 4. Render pipeline

```text
Preflight
  -> Decode / select tracks
  -> Trim / crop / transform / transition
  -> Graphics: subtitles, lyrics, labels, comments, stickers, effects
  -> Filters and color operations
  -> Audio mix: original, BGM, SFX, automation, ducking
  -> Encode platform preset
  -> Technical QA
  -> immutable output artifacts
```

Renderer 可分 chunk/scene 平行工作，但 stitch 後必須檢查 boundary、audio continuity 與 timestamps。Chunking 是執行細節，不能改 ProjectGraph 的 program semantics。

## 5. Output profiles

第一版預設輸出：

- 1080 × 1920, 9:16。
- MP4 with H.264 video and AAC audio。
- burned-in styled captions/lyrics 的成片。
- original/refined/translated SRT or VTT sidecars（依專案可用 text variants）。
- exact Project JSON/revision reference。

Frame rate、bitrate、loudness、safe zone 與 encode parameters 由版本化 `PlatformOutputPreset` 決定，可依平台規格更新而不改 domain model。Preset 更新不回頭改舊 manifest。

## 6. RenderJob 與 failure isolation

- 每個 variant revision 建立獨立 RenderJob。
- Batch 可以一次建立九個 renders；單支失敗不取消其他八支。
- transient decode/storage/worker failure 有界 retry並可從已驗證 chunk 續跑。
- 主 source、必要字型、必要已核准 asset、manifest 或 timeline 缺失為 hard failure。
- 非必要 treatment asset 若 catalog 明定 no-effect fallback，可降級並在 manifest/output/QualityReport 留 warning；未宣告 fallback 時不得自行忽略。
- canceled/stale attempts 不能提交 output pointer。

## 7. QualityReport

每個 frozen revision/output 有一份版本化 report；Issue 包含 `issueId`、category、severity、range/entity IDs、evidence、rule version 與 remediation hint。

### 7.1 Severity

- `info`：可觀察、不影響 release。
- `warning`：可由 ReleasePolicy threshold 決定是否自動發布。
- `blocker`：永遠禁止 publish，直到產生新 revision/output 並重跑 QA。

### 7.2 Checks

內容與分析：

- ASR/lyrics/identity confidence 與 unsupported labels。
- 事件完整性、斷句、因果/對話順序。
- 目標片長、短片 warning、重複/filler。

畫面與文字：

- black/frozen/severe blur frames。
- crop 遺失重要人物、OCR 或動作。
- subtitle/lyrics overflow、collision、safe-zone、readability。
- treatment collision、未核准或 hash mismatch asset。

聲音：

- A/V sync drift、clipping、silence/dropout、loudness/preset。
- transition discontinuity、BGM/SFX 遮蔽 speech/lyrics。
- singing 段非明確 override 卻疊 BGM。

隱私與權利：

- 未遮蔽 personal data/comment。
- `needs_review`/`unknown` 卻顯示真實人名。
- asset/license/consent validity。
- 歌詞、音樂與演出內容的允許使用狀態。
- generated draft asset 進正式 manifest。

`unknown` 人物本身不是 blocker；錯誤或未授權的真實姓名才是 blocker。

## 8. ReleasePolicy

不含登入或角色。Effective policy 依優先順序合併：

```text
single variant override > platform override > system default
```

模式：

- `disabled`：只輸出檔案，不允許建立 PublishJob。
- `manual`：QA pass 後進 `ready_for_review`，由 API command 建立 PublishJob。
- `auto_if_passed`：沒有 blocker 且 warnings 符合門檻時自動建立 PublishJob。

Policy snapshot 固定在 publish decision 中。修改 policy 不會對過去 revision 追溯發布；必須對指定最新 revision 發出新的 release evaluation。

無論 policy 如何，privacy、identity mislabel、rights/license、invalid/corrupt output blocker 不可略過。

## 9. PublishJob

### 9.1 PublisherAdapter

每平台 adapter 宣告 capability、credential requirements、metadata schema、media constraints、rate-limit/retry behavior 與 remote status mapping。平台 API 不支援某能力時回 typed `unsupported_capability`，仍保留 export artifact。

`PublisherDestination` 是後端設定，不是 PRISM 使用者帳號；它保存 platform、remote destination ID、secret reference、enabled state 與非敏感 metadata。API 只引用 destination ID，永不回傳 secret。系統不提供登入或角色管理。

### 9.2 Idempotency

Publish operation key 至少為：

```text
(variantId, revision, platform, publisherDestinationId, publicationIntentId)
```

同 intent retry 不得建立第二則貼文。若平台提供 remote idempotency key就傳遞；否則保存 attempt/request fingerprint、查核 remote result 並在不確定時進 `needs_reconciliation`，不能盲目重送。

### 9.3 State machine

```text
queued -> publishing -> published
                     -> publish_failed
                     -> needs_reconciliation
queued/publishing -> cancel_requested -> canceled_when_possible
```

平台已接受後通常無法可靠取消；本系統的 cancel 不等於刪除遠端貼文。刪文/更新能力若未來需要，必須另立明確 command 與 adapter capability，不包含在第一版。

### 9.4 Credentials

憑證由 backend secret port 取得，不進 ProjectGraph、SSE、logs 或前端。實際 AWS secret service 在 CLI 盤點與確認後決定。

## 10. Batch/SSE behavior

Render、Quality 與 Publish events 併入同一 Batch stream：

- `render.started/progress/completed/failed`
- `quality.completed/blocked`
- `release.ready_for_review/auto_triggered`
- `publish.started/completed/failed/needs_reconciliation`

沿用 foundation 的 event ID、replay、heartbeat、Last-Event-ID 與 resync；前端離線不影響 render/publish 執行。

## 11. API contract

```text
POST /v1/variants/{variantId}/exact-previews
POST /v1/variants/{variantId}/renders
GET  /v1/render-jobs/{renderJobId}
POST /v1/render-jobs/{renderJobId}/cancel

GET  /v1/variants/{variantId}/quality-reports/{revision}
POST /v1/variants/{variantId}/release-evaluations

POST /v1/variants/{variantId}/publishes
GET  /v1/publish-jobs/{publishJobId}
POST /v1/publish-jobs/{publishJobId}/retry
```

所有建立 endpoint 接受 Idempotency-Key。Render/publish request 必須指定 revision；不接受隱含「當下 latest」後在 worker 內再次查詢，以免 race。

## 12. Offline regression evaluation

Promotion gate 比較 pipeline/model/prompt/rule/renderer versions：

- ASR WER/CER、diarization DER/JER。
- identity auto-name precision，至少 99% gate。
- singing segment F1、lyrics accuracy/timing。
- OCR accuracy/privacy recall。
- candidate/variant 人工接受率、boundary edit distance、deletion/replacement rate。
- render golden-frame/perceptual difference、A/V sync、subtitle safe-zone。
- end-to-end usable-output rate、partial failure/retry recovery。
- cost per source hour and stage duration（監測而非硬 SLA）。

Dataset 包含已取得適當使用權的多語、多人、mixed/multitrack、唱歌/對唱、直播 UI 與重疊內容。Provider/model 升級若破壞已核准 quality gate，不進 production config。

## 13. Testing strategy

### Render

- Manifest determinism 與 hash pinning。
- Golden frames/short clips，使用 perceptual tolerance 而非假設跨硬體 bit-identical encode。
- Chunk/stitch boundary、audio continuity、subtitle/treatment layout。
- Exact preview 與正式 renderer 使用同 semantics。
- Cache fingerprint invalidation。

### Quality

- 每個 rule 的 info/warning/blocker fixtures。
- Unknown speaker allowed、mislabel blocked。
- Revision 改變使舊 QA/render/release eligibility 失效。
- Soft warning thresholds 與不可 override blockers。

### Publishing

- Adapter contract tests 使用 sandbox/fake，不在 unit CI 發真實內容。
- timeout、429、5xx、ambiguous response、retry、reconciliation。
- 相同 intent 不重複發布。
- 九支部分成功/失敗互不回滾。

### End-to-end

Fake/fixture pipeline 從一個 Batch 產生九個 variants、renders、reports；manual 與 auto policies 各走一遍，SSE 斷線後補齊所有 terminal events。

## 14. Observability

- Render queue wait、speed factor、cache hit、chunk retry、output size。
- QA issue distribution、blocker rate、auto release rate。
- Platform publish latency、rate limit、failure/reconciliation、duplicate-prevention count。
- 所有 logs 以 batch/variant/revision/render/publish IDs 關聯，不記錄 secret 或 signed URL。

## 15. AWS gate

本規格不選定 render compute、object storage、queue/pubsub、database 或 secret 的 AWS 實作。開始 production adapter 或 provisioning 前，用 AWS CLI 唯讀盤點既有環境並向使用者確認服務、region、成本與營運方案；未確認前不得建立或修改 AWS 資源。

## 16. 驗收條件

- Partner 可要求指定 revision 的精確預覽與正式 render。
- 相同 RenderFingerprint 回用結果；新 revision 不污染舊 job。
- 九支 render/quality/publish 狀態獨立並透過同一 Batch SSE stream 觀察。
- ReleasePolicy 可設 disabled/manual/auto；hard blockers 永不自動發布。
- 重試不重複建立遠端貼文；不確定結果進 reconciliation。
- MP4、SRT/VTT 與 Project JSON 都可追溯至 immutable revision/manifest/report。
