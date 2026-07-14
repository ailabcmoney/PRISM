# PRISM 影片與 Log 轉可編輯精華：後端架構總覽

日期：2026-07-14

狀態：設計已由產品討論核准，等待書面規格複核

範圍：後端；前端由另一位開發者獨立實作

## 1. 目標

PRISM 接收一般多人直播影片與選配聊天室 Log，分析說話、唱歌、人物、畫面與觀眾反應，產生可追溯、可編輯、可渲染的直式精華專案。標準批次會生成三種剪輯角度與三個平台策略的九個版本：

| 剪輯角度 | 定義 |
|---|---|
| `hot` | 高潮、驚喜、名場面與高張力片段 |
| `fun` | 笑點、玩梗、互動與迷因感片段 |
| `warm` | 情感、金句、唱歌與粉絲連結片段 |

| 平台策略 | 目標 |
|---|---|
| `tiktok` | 立即 hook、高密度節奏、聲音與直式安全區優先 |
| `youtube_shorts` | 快速 hook 後仍保有完整事件弧與獨立可理解性 |
| `facebook_reels` | 清楚脈絡、可讀性與分享情境優先 |

九個 `EditorialProfile` 只決定 hook、節奏、敘事與 treatment 傾向，不持有固定片長。每次 generation request 決定目標片長，預設為 `120_000ms`；當素材不足時，輸出較短但完整的版本並附警告，不以 filler 湊長度。

## 2. 已確認的產品邊界

### 2.1 輸入

- 一支來源影片，可為單一混音或多音軌。
- 選配聊天室、禮物與其他直播 Log。
- 內容可能含多人同時說話、對唱、背景音樂、code-switch 與多語言。
- Speaker identification 只比對已授權的封閉 roster；不從人工修正自動註冊新聲紋或人臉。

### 2.2 輸出

- 九個預設 `ProjectVariant`，或 request 明確指定的 profile 子集。
- 每個版本是可修改的 `ProjectGraph` revision，不只是不可逆 MP4。
- 正式輸出為 9:16 MP4、SRT/VTT sidecar 與可重新載入的 Project JSON。
- 第一版不支援 OTIO、FCPXML、EDL 或以外部 NLE 作為真相來源。

### 2.3 使用情境與安全邊界

- 工具只供內部行銷人員使用。
- 應用層不實作登入、帳號、RBAC 或角色概念。
- 部署不得因「不登入」而假設可以公開暴露；網路可達性與來源限制屬部署責任，需在 AWS 規格階段確認。
- 平台發布憑證只存在後端的 secret source，不傳給前端。
- 自動發布是 `ReleasePolicy`，不是略過隱私、身分、版權或素材授權 blocker 的權限。

### 2.4 本次不做

- 前端編輯器、瀏覽器 timeline、快速預覽 renderer 與前端 SSE client。
- 外部 NLE round-trip。
- 從人工修正自動 enrollment 人臉或聲紋。
- 未經核准的生成式資產直接進正式成片。
- 未先經 AWS CLI 唯讀盤點與使用者確認，就選定、建立或修改 AWS 服務。

## 3. 整體架構

採模組化單體與 Worker Pool：所有模組位於同一 Python codebase，共用 domain types、artifact contracts 與 validation rules；HTTP API、長任務 worker 與 render worker 分成不同 process，可獨立擴縮。

```text
Partner Frontend
  | REST/OpenAPI                     | one SSE stream per batch
  v                                  v
API Process ---------------------------------------------------+
  | validate / persist / enqueue / query / exact preview        |
  v                                                             |
Durable Queue / PubSub                                          |
  |                                                             |
  +--> Analysis Workers                                         |
  +--> Editorial Director Workers                               |
  +--> Render Workers                                            |
  +--> Publisher Workers                                         |
                                                                |
Relational Store <------ transactional state + outbox ----------+
Object Storage <------- immutable media and artifacts ----------+
Secret Source <-------- provider and platform credentials
```

邏輯能力如下；實際 AWS 服務不在本規格預先決定：

- PostgreSQL-compatible relational store：Batch、Job、revision、事件、設定與 metadata 的唯一狀態真相。
- Object storage：原片、proxy、provider raw、canonical/refined artifacts、preview 與成片。
- Durable queue/pubsub：至少一次派送工作與即時事件喚醒；不能取代資料庫狀態。
- Compute pools：API、一般 worker、可能需要特殊 CPU/GPU 的 render/vision worker。
- Secret source：AI provider 與平台發布憑證。

## 4. 端到端資料流

### Stage 1：媒體驗證與 TrackManifest

`MediaProbe` 檢查容器、duration、解析度、幀率、音軌、可解碼性與完整性。原始軌道不可覆寫；系統建立可重建的 proxy 與分析 derivative。

### Stage 2：音訊理解

VAD、speech/singing/music/overlap classification、語言辨識、多語 ASR、diarization、lyrics ASR、翻譯與 temporal reconciliation 並行或分階段執行。保留 provider raw、canonical normalized 與 refined 三層 artifact。

### Stage 3：語者與歌者辨識

Voice、face、lip-sync、track metadata 與 session roster 多模態融合。只有達到校準門檻才自動命名；設計目標為自動命名 precision 至少 99%，不足時輸出 `needs_review` 或 `unknown`。重疊與對唱可同時綁定多個人物。

### Stage 4：視覺理解

採階層式自適應 sampling：低成本全片掃描，在 shot/layout change、Log 或音訊 spike、gift/action 附近提高取樣率。產出 OCR `TextTrack`、人臉/人物軌跡、active speaker、layout、quality issue 與 9:16 crop guidance。

### Stage 5：Evidence-first 候選池

Reaction、Dialogue、Singing、Visual、Interaction detectors 各自產生 `SignalEvent`，再合併與擴張為 `CandidateWindow`。LLM 只能從已存在的 candidate/evidence ID 選擇，不得發明 timestamp、人物或訊號。素材足夠時，候選總覆蓋至少為所選 profiles 中最大單支目標片長的三倍；九支共用候選池，不把九支片長相加。

### Stage 6：AI Director

`AngleStoryPlanner` 先產生 hot/fun/warm 三個 `StoryBundle`，每個以一個最強 anchor event 加零至三個 supporting events 構成；再由 `PlatformDirector` 依平台獨立調整 hook、支持段順序、邊界與 treatment。事件內的因果或對話順序不得顛倒。

### Stage 7：Treatment

`AssetCatalog` 管理核准版本的字幕樣式、花字、貼圖、留言卡、SFX、轉場與濾鏡。生成式資產只能先成為 draft，通過版本、權利與人工核准後才能使用。文字 treatment 必須來自真實 transcript、lyrics、Log 或已驗證事件。

### Stage 8：可編輯專案

九個 `VariantJob` 各自產生一份 `ProjectVariant`。所有 edit command 攜帶 `baseRevision` 與 `operationId`；後端以單一編輯者、多人可讀、樂觀版本鎖處理。AI reroll 先輸出 `ProposedPatch`，不得直接覆寫人工 revision。

### Stage 9：預覽與渲染

Partner 前端實作低延遲近似預覽；後端提供 proxy、共用 layout/render contract，以及使用正式 renderer 的短區段精確預覽。正式輸出由 immutable `RenderManifest` 驅動，固定 revision、媒體、字型、asset version、平台 preset 與 renderer version。

### Stage 10：品質與發布

每個 variant revision 產生 `QualityReport`。`info` 與 `warning` 可依 ReleasePolicy 門檻處理；隱私、錯誤身分標示、權利/授權與不可播放輸出為 blocker。`disabled`、`manual`、`auto_if_passed` 三種 policy 可由系統、平台或單次 variant 覆寫。

## 5. Batch 與 Job 拓樸

標準 request 建立一個 `GenerationBatch`、一個共享 `AnalysisRun` 與九個 `VariantJob`。若 request 明確選 profile 子集，只建立所選 child jobs；預設仍是九個。

```text
GenerationBatch
└── AnalysisRun                         shared once
    ├── media / audio / vision / log artifacts
    ├── SourceAnalysis + CandidatePool
    ├── StoryBundle(hot)
    │   ├── VariantJob(tiktok)
    │   ├── VariantJob(youtube_shorts)
    │   └── VariantJob(facebook_reels)
    ├── StoryBundle(fun)  -> 3 VariantJobs
    └── StoryBundle(warm) -> 3 VariantJobs

ProjectVariant revision
├── zero or more ExactPreviewJobs
├── zero or more RenderJobs
└── zero or more PublishJobs
```

共享分析失敗會阻擋依賴它的 variants；單一 variant、render 或 publish 失敗只影響該支。人工修改後只重建必要的 render/publish，不重跑昂貴的 source analysis。

## 6. 全域不變量

- 媒體時間使用 integer milliseconds 與半開區間 `[start_ms, end_ms)`。
- Source time 是分析與 evidence 的真相；clip-relative time 讓 cue 跟隨 clip；program time 由 compiler 衍生，client 不得提交為真相。
- 所有 artifact、模型、prompt、規則、資產與 renderer 都必須有版本或 content hash。
- Missing modality 表示 `unavailable`，不能被當成分數 0。
- LLM 輸出必須是 ID-based plan，再由 deterministic validator/compiler 轉成真正時間軸。
- 每個可對外輸出的檔案可追溯至 source、analysis artifact、candidate、director plan、project revision、quality report 與 render manifest。
- 所有 queue 工作視為至少一次執行；side effect 必須冪等。
- 任何降級、fallback、短片長或部分失敗都必須以 machine-readable warning 保留。

## 7. 前後端契約

- REST 與 OpenAPI 是 command/query 的正式介面。
- 一個 Batch 使用一條 SSE stream 聚合所有 child job 事件，不建立九條連線。
- SSE 每則事件有單調遞增 `eventId`，支援 `Last-Event-ID`、重播、heartbeat、去重與 `resync_required`。
- SSE 只承載狀態摘要；ProjectGraph 與大型 artifacts 由 REST/object URL 取得。
- HTTP/API DTO 與內部 domain artifact 分離；目前 `EditableHighlightProject` JSON 是內部 artifact，不直接視為前端契約。

## 8. AWS 決策閘門

本規格只確認所需能力，不預選 RDS、Aurora、SQS、SNS、EventBridge、ECS、Batch、Lambda、ElastiCache 或其他具體服務。進入任何 AWS infrastructure 工作前必須：

1. 使用 AWS CLI 進行唯讀盤點，包括 caller、region、既有 network、database、bucket、queue、compute、secret 與預算/標籤慣例。
2. 不輸出 secret value，不建立、修改或刪除資源。
3. 根據現有資源提出最少服務方案、替代方案、成本與營運取捨。
4. 取得使用者明確確認後，才撰寫 `aws-deployment` 規格與後續實作計畫。

## 9. 規格與實作順序

1. [Foundation and Job Contracts](./2026-07-14-prism-backend-foundation-and-job-contracts-design.md)
2. [Multimodal Analysis](./2026-07-14-prism-multimodal-analysis-design.md)
3. [Editorial Director](./2026-07-14-prism-editorial-director-design.md)
4. [Editable Project and Treatment](./2026-07-14-prism-editable-project-and-treatment-design.md)
5. [Render, Quality, and Publishing](./2026-07-14-prism-render-quality-and-publishing-design.md)
6. AWS deployment：完成 CLI 盤點與確認後另立規格

每個子專案有自己的 implementation plan 與驗收；不把整套系統塞進一次大改動。第一個計畫只處理 foundation 與 contracts。

## 10. 整體成功條件

- 一支有效來源影片與選配 Log 能建立可恢復的 Batch。
- 昂貴分析只做一次，預設產生九個有獨立狀態的可編輯 variants。
- 唱歌、歌詞、多人與重疊內容在 artifact 中有明確表示，不被普通 speech transcript 吞掉。
- 每個片段、人物、字幕、OCR 與 treatment 都能回到 evidence。
- Partner 可只依 OpenAPI、JSON schema、範例 fixture 與 SSE 契約獨立開發前端。
- 任一 job、連線或平台發布暫時失敗後可以安全重試，不重複發布且不破壞已完成結果。
- 自動發布只在最新 frozen revision 通過 QualityGate 時發生。
