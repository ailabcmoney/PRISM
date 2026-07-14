# PRISM Multimodal Analysis Design

日期：2026-07-14

父規格：[Backend Architecture Overview](./2026-07-14-prism-backend-architecture-overview-design.md)

依賴：[Foundation and Job Contracts](./2026-07-14-prism-backend-foundation-and-job-contracts-design.md)

## 1. 目的

將一般多人直播的影片、音軌與選配 Log 轉成可獨立重用的 `SourceAnalysis`。系統必須明確區分 speech、singing、music、overlap、speaker diarization 與真實人物 identification，並以統一 artifact contract 隔離外部 AI provider。

本規格的輸出是 source-time evidence，不決定最終精華順序或 treatment；Editorial Director 只消費這些 artifacts。

## 2. 主要原則

- Cloud-first provider，但所有 provider 都在 port 後方。
- Quality-first，沒有硬性 end-to-end SLA；低信心可使用第二 provider 或標記 review。
- 原始軌、分析 derivative 與 provider raw 不可被後處理覆寫。
- Transcript 保留 `raw -> canonical -> refined` 三層。
- 語言在 segment level 自動偵測，允許不限語言與同句 code-switch。
- 原文永遠保留；翻譯另存繁體中文版本與版本資訊。
- Missing modality 是 `unavailable`，不是分數 0。
- 任何人物名稱、文字、OCR 或事件都要有 source range、confidence 與 provenance。

## 3. Analysis DAG

```text
SourceMedia + optional Log
  -> MediaProbe / TrackManifest / LogAlignment
  -> immutable derivatives
     ├── AudioActivity: VAD + speech/singing/music/overlap
     ├── Speech ASR + language ID
     ├── Diarization
     ├── Lyrics ASR / singing phrase boundaries
     ├── Visual adaptive sampling
     │   ├── shot/layout
     │   ├── OCR
     │   └── face/person/active-speaker tracks
     └── Log signals
  -> TemporalReconciler
  -> SpeakerIdentityFusion
  -> Translation / refinement
  -> SourceAnalysis
```

各 branch 產生版本化 artifact；下游失敗不要求重做已成功且相容的上游工作。

## 4. Stage 1：MediaProbe 與 TrackManifest

### 4.1 Probe

Probe 驗證：

- object 可讀、content length 與 hash 可完成。
- container/codec 可辨識，duration 為正且 seek 可用。
- video dimensions、frame rate、rotation、pixel aspect、color metadata。
- audio stream count、channels、sample rate、language/title metadata。
- truncated/corrupt stream 與 duration disagreement。

不能解碼主影像或所有必要音訊時，AnalysisRun terminal failed；缺少音訊但存在影像時可產生 video-only analysis，並將 audio modality 標為 unavailable。

### 4.2 TrackManifest

每個軌道有 stable track ID、原始 stream index、metadata、time base、duration 與 content fingerprint。多音軌來源不得預先混成單軌後丟失 speaker hints。

Derivative 包括：

- analysis audio，依 provider 能力選擇格式；參數記錄在 manifest。
- 每個有語意音軌的獨立 derivative。
- 保留空間資訊的混音 derivative，供 overlap 與 music/speech classification。
- 低解析 proxy、thumbnail/contact sheet 與 waveform。

Derivative recipe 必須可重建，包含工具與版本、input hash、command/config hash、output hash。

### 4.3 Log alignment

Log parser 先保留原始 wall-clock/relative timestamp，再轉 source time。Alignment artifact 包含 method、offset、origin、confidence、discarded count 與 warnings。落在 `[0, durationMs)` 外的事件不得進入 canonical Log，但 raw artifact 保留。

## 5. Stage 2：音訊活動與文字

### 5.1 AudioActivity

獨立 classifier 以時間區段輸出：

- `speech`
- `singing`
- `music`
- `speech_over_music`
- `singing_over_music`
- `overlap_speech`
- `silence`
- `other`

每個 `AudioEvent` 包含 source range、label、confidence、track IDs 與 model provenance。Label 可重疊；例如同一段可同時是 singing 與 music。

### 5.2 Speech ASR

ASR provider port 接受 artifact locator 與 track/time selection，不把整段音訊載入 API memory。Canonical `TranscriptSegment` 至少包含：

- segment/word IDs
- source range 與 optional word timing
- original text
- language spans；code-switch 可有多個 spans
- text confidence
- provider speaker label（若有）
- overlap flag
- raw artifact reference 與 provider trace ID

Provider punctuation、speaker label 與 timestamps 不直接當 domain truth；Normalizer 需驗證 range、排序、空白、重疊與 source bounds。

### 5.3 Diarization

`SpeakerTurn` 表示單一 session 內的匿名 cluster，不代表跨影片真實人物。至少包含 speaker cluster ID、source range、confidence、overlap、track hints 與 embedding artifact reference（若 retention policy 允許）。

Overlap 必須能表示多位 speaker 同時活躍，不能強迫每毫秒只有一人。

### 5.4 Singing 與歌詞

唱歌不是普通 speech 的低信心結果。Singing pipeline 平行產出 `SingingSegment`：

- phrase range 與 word/syllable timing（provider 能力允許時）
- original lyrics text
- detected language spans
- singer cluster IDs，可為多人
- music/accompaniment state
- singing confidence、lyrics confidence、singer attribution confidence
- optional song-title candidate；低信心時保持 unknown，不猜測

若 lyrics provider 無法辨識但 singing detector 確認，仍保留無文字的 `SingingSegment`，讓 Director 能選唱歌段且 UI 可顯示歌詞待補。

### 5.5 Translation 與 refinement

- Original text 不可被翻譯覆寫。
- Traditional Chinese translation 使用獨立 `TextVariant`，保存 provider/model、input revision、prompt/config version 與 confidence。
- Refined text 只能修正 punctuation、分段或明確標示的文字問題；每次 refinement 產生新 artifact。
- 翻譯與 refinement 不改 source range；需要重切 segment 時由 TemporalReconciler 產生新的 canonical revision。

## 6. Stage 3：Speaker/Singer Identification

### 6.1 Closed roster

只使用已授權 `IdentityRoster`：

- `personId`, display name, consent status/version
- 可用 reference modalities（voice、face、track metadata 等）
- validity/revocation and retention metadata
- reference provenance

不存在、撤銷或過期 reference 不得參與新 analysis。人工修正 speaker name 不自動新增 reference。

### 6.2 Multimodal fusion

Fusion inputs 可包含：

- voice similarity
- face recognition confidence
- lip-sync / active-speaker correlation
- dedicated audio track metadata
- session roster priors
- source-time co-occurrence constraints

各 modality 保留原分數與可用狀態，再由校準器產生 `IdentityAssignment`。輸出狀態：

- `identified`：達自動命名門檻
- `needs_review`：有候選但未達門檻或 modalities 衝突
- `unknown`：沒有足夠證據

自動命名校準目標是 precision 至少 99%，允許較低 recall。Conflict 不以投票硬猜，預設降成 `needs_review` 或 `unknown`。Duet/overlap 可同時綁定多個 `personId`。

### 6.3 Labeling safety

下游只能在 `identified` 且 roster consent 有效時顯示真實姓名。`needs_review` 或 `unknown` 使用匿名 session label；不得由 LLM 根據內容猜人物。

## 7. Stage 4：Vision 與 OCR

### 7.1 Hierarchical adaptive sampling

低成本 pass 建立 shot boundaries、layout stability、motion/quality signals；遇到以下 anchor 提高 sampling：

- shot/layout change
- audio activity transition、speech/singing onset
- Log reaction/gift spike
- detector candidate neighborhoods
- face/person track discontinuity

取樣策略與實際 sampled timestamps 必須寫入 provenance，方便重現與判斷沒看到的區段。

### 7.2 TextTrack

OCR canonical cue 至少包含：

- text ID、source range、frame observations
- original text、language、confidence
- normalized Traditional Chinese translation variant
- type：`stream_ui`, `username`, `caption`, `sign`, `product`, `other`
- normalized bounding box and track stability
- privacy classification/masking requirement

靜態直播 UI 需時空去重；不能因每幀重複 OCR 製造大量 evidence。

### 7.3 FaceTrack / PersonTrack

保存 normalized boxes、keyframes、visibility/occlusion、quality、identity candidate references 與 active-speaker evidence。Track 本身不等於人物身份。

### 7.4 Layout 與 crop guidance

`LayoutSegment` 描述 split screen、single host、gameplay/slide、chat panel、karaoke 等可辨識 layout。Crop guidance 提供：

- important regions and priority
- safe crop center/range
- face/text avoidance constraints
- recommended 9:16 focus keyframes
- confidence and reasons

這是建議，不直接修改 ProjectGraph；Director/Project compiler 仍需 deterministic validation。

### 7.5 QualityIssue

偵測 black/frozen frame、severe blur、occlusion、letterbox、resolution drop、overexposure 等，保存 range、severity、confidence 與 evidence frames。

## 8. TemporalReconciler 與 SourceAnalysis

Reconciler 不把所有 modalities 強迫切成同樣 segment。它建立 cross-reference：

- transcript words/segments ↔ speaker turns
- singing phrases ↔ singer assignments ↔ music events
- active speaker ↔ face/person tracks
- OCR/layout/quality ↔ source time
- Log events ↔ source time

`SourceAnalysis` 是 manifest，引用各 artifact revision、compatibility key、availability、warnings 與 coverage，而不是把全片大資料複製成單一 JSON。

## 9. Provider abstraction 與 fallback

每個 provider adapter 宣告 capabilities：語言、word timing、diarization、multi-channel、lyrics、streaming、maximum input、region、cost metadata。Application 根據 quality policy 選 provider，不把 provider payload 洩漏給 Director。

Fallback 規則：

- Transport/quota/transient failure：依 foundation policy 有界重試，再換相容 provider。
- 低 confidence：只對受影響 range 啟動 second opinion，不必重跑全片。
- Providers disagreement：保留雙方 raw，canonical 以校準規則決定；無法裁決則標 `needs_review`。
- 單一 modality 永久失敗：標 unavailable 並讓其他 detectors 繼續；若 request 的必要能力缺失才 block downstream。

Fallback 決策、額外成本與最後採用版本都進 provenance。

## 10. Cache 與局部重跑

Artifact cache key 包含 input content hash、selected range/tracks、provider/model、config/prompt、pipeline schema 與 roster version。任何影響語意的變更都必須改 key。

允許：

- 只重跑翻譯或 refinement。
- 只重跑某時間範圍的 OCR/ASR second opinion。
- roster 更新後重跑 identity fusion，而不重跑 ASR。
- detector 更新後重建 downstream SourceAnalysis，而不重新上傳影片。

不允許跨不相容 config 偷用舊 artifact。

## 11. Error handling

- Probe corruption 或主 source 不可解碼：AnalysisRun failed。
- Optional Log parse failure：video analysis 繼續，Log unavailable + warning。
- Audio/vision branch failure互不拖垮；SourceAnalysis 顯示 availability。
- Timestamp 超界、倒序或非法 overlap：canonicalization failed，不把壞資料送下游。
- Roster consent/revocation conflict：不得自動命名，保留 anonymous assignment。
- Raw provider artifact 永遠先落 object storage，再提交 job success，避免只剩 DB pointer 無實體。

## 12. 品質與評估

Offline dataset 應涵蓋：單/多音軌、多人重疊、直播 UI、唱歌/對唱、背景音樂、多語與 code-switch。指標：

- Speech ASR：WER/CER、empty transcript、word timing error。
- Diarization：DER/JER、speaker count error、overlap recall。
- Identity：precision/recall，auto-name precision gate 至少 99%。
- Singing：segment F1、onset/offset error、singer attribution precision。
- Lyrics：CER/WER、word timing error、unknown coverage。
- OCR：text accuracy、track dedup、bbox IoU、privacy recall。
- Vision：shot/layout accuracy、face/person track continuity、crop coverage。
- System：provider failure、retry success、cost per source hour、processing time/source duration。

## 13. 測試策略

- Provider adapters 使用錄製/合成 fixtures 做 contract tests，不在 unit tests 呼叫付費服務。
- Canonical normalizer property tests 檢查 bounds、排序、半開區間與 IDs。
- Overlap/duet/code-switch fixtures 驗證不被壓成單 speaker/單 language。
- Roster conflict、revocation、低信心與 99% threshold 行為測試。
- Partial modality failure 驗證 missing 不變成 score 0。
- 同 input/config 重跑命中 cache；任一 version 改變會 miss。
- End-to-end fixture 產出可被 Editorial Director schema 驗證的 SourceAnalysis。

## 14. 驗收條件

- 同一來源只建立一個相容 AnalysisRun，九個 variants 共用。
- Speech、singing、music、overlap 有不同 artifact 語意。
- 原文、繁中翻譯、raw/canonical/refined 都可追溯且不互相覆寫。
- Speaker/Singer 不確定時保持 unknown/review，不猜名字。
- OCR、人物、layout、crop 與 quality issue 都是 source-time evidence。
- 任一 optional modality 失敗時，SourceAnalysis 仍明確可用並攜帶 warning。
