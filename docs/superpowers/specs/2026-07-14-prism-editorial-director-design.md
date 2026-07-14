# PRISM Evidence-first Editorial Director Design

日期：2026-07-14

父規格：[Backend Architecture Overview](./2026-07-14-prism-backend-architecture-overview-design.md)

依賴：[Multimodal Analysis](./2026-07-14-prism-multimodal-analysis-design.md)

## 1. 目的

從 `SourceAnalysis` 產生可核對的候選池、三個 angle story bundles 與九個平台版本。系統採 Evidence-first hybrid：detectors 決定可用的 source anchors，LLM 只做語意完整性與敘事選擇，deterministic compiler/validator 掌握真正 timestamp 與 domain invariants。

## 2. Editorial profiles

固定九個 profile IDs：

```text
hot.tiktok             hot.youtube_shorts             hot.facebook_reels
fun.tiktok             fun.youtube_shorts             fun.facebook_reels
warm.tiktok            warm.youtube_shorts            warm.facebook_reels
```

### 2.1 AnglePolicy

| Angle | 優先 evidence | 敘事傾向 | 不代表 |
|---|---|---|---|
| `hot` | reaction spike、gift、surprise、強烈視覺/聲音轉折 | 高張力與名場面 | 只看 Log 最大值 |
| `fun` | laugh、banter、misunderstanding、meme interaction | setup → punchline → reaction | 任意加搞笑特效就算 fun |
| `warm` | sincere dialogue、quote、singing、fan connection | 情緒鋪陳與完整收尾 | 只要慢節奏就算 warm |

### 2.2 PlatformPolicy

| Platform | Hook/order | Pace/context | Treatment constraints |
|---|---|---|---|
| TikTok | 最強可理解 anchor 優先，早期揭示張力 | 高密度，移除非必要空拍 | 9:16、安全區、聲音與早期可讀字幕優先 |
| YouTube Shorts | 快速 hook，但保留完整事件弧 | 可多一點必要上下文與收尾 | 獨立可理解、清楚標題/語意，不靠外部直播脈絡 |
| Facebook Reels | 清楚情境與分享理由 | 可讀性與人物關係優先 | 大字可讀、避免重要內容碰 UI 安全區 |

平台 policy 不保存片長。Generation request 提供 batch default `120_000ms` 與 optional per-profile override。

## 3. SignalEvent

各 detector 獨立產生 immutable `SignalEvent`：

- `signalEventId`, detector/version
- source range
- signal type and subtype
- calibrated score/confidence
- evidence artifact/entity IDs
- availability/coverage
- human-readable reason for inspection

Detectors：

- `ReactionDetector`：chat/gift/laugh/velocity 与音視覺反應。
- `DialogueDetector`：金句、資訊增量、衝突、setup/payoff、完整對話。
- `SingingDetector`：唱歌段、catchy phrase、duet、觀眾反應與 musical boundary。
- `VisualDetector`：動作、場景/版面轉換、quality/crop opportunity。
- `InteractionDetector`：主播念留言、禮物回應、人物互動、call-and-response。

舊 `EDITORIAL_RULES_SSOT.md` 的 deterministic Log baseline 仍是一個版本化 Reaction detector；新 detector 上線時必須更新 SSOT、version 與回歸測試，不可在程式中暗改權重。

## 4. CandidateWindowBuilder

Builder 合併重疊或相鄰的 SignalEvents，並依 evidence 類型擴張上下文。輸出 `CandidateWindow`：

- source range and anchor ranges
- merged evidence IDs
- detector score breakdown
- transcript/lyrics/log/visual coverage
- quality/privacy/rights risks
- boundary hints（sentence、shot、music phrase）

CandidateWindow 是 Director 的素材，不直接當 clip。Builder 不因缺少某 modality 將分數設為 0，而是從可用 signals 正規化。

素材足夠時，候選 source coverage 至少為「所選 profiles 中最大單支目標片長」的 3 倍；九個 variants 會重用同一池，因此不把九支片長相加。素材不足時保留所有有效候選並發 `insufficient_candidate_coverage` warning。

## 5. Scoring

分數維度分開保存，不壓成不可解釋單值：

- `signalScore`
- `angleFit`
- `platformFit`
- `coherence`
- `qualityRisk`
- `rightsRisk`

Detector/calibration 可產生排序用 composite，但每個維度、權重、版本與原始 evidence 必須保留。`qualityRisk` 和 `rightsRisk` 不得被高 reaction score 抵銷成無風險。

## 6. LLM Evidence Contract

LLM input 只提供可引用 IDs 與受限摘要。Output 使用 schema：

- selected candidate IDs
- anchor event ID
- supporting event IDs
- intended hook candidate ID
- narrative rationale
- requested boundary hint IDs
- optional treatment intent tags

LLM 禁止：

- 自創 source timestamp 或超出 candidate range。
- 自創人物、歌名、台詞、OCR、留言或事件。
- 將 `unknown` speaker 改成真實姓名。
- 以沒有 evidence 的情緒/權利聲明作為選段理由。
- 直接輸出最終 ProjectGraph 或 render command。

Schema violation、未知 ID 或 unsupported claim 會被 deterministic validator 拒絕；不是「盡量修正」後默默採用。

## 7. Story planning

### 7.1 AngleStoryPlanner

同一 CandidatePool 產生三個 `StoryBundle`。每個 bundle：

- 一個 strongest anchor event。
- 零至三個 supporting events。
- source chronological/causal constraints。
- standalone context needs。
- angle-specific rationale and risks。

若只有一個完整強事件，可只用 anchor；不得為湊多段加入弱或不相關 filler。

### 7.2 跨 angle 重複

Planner 使用 overlap penalty 鼓勵 hot/fun/warm 有區別，但不是硬禁止。真正同時符合多角度的強片段可重用；每次重用保留多標籤 evidence 與原因。

## 8. PlatformDirector

每個 StoryBundle 分成三個 platform variants。平台可：

- 選不同 hook。
- 改 supporting events 的順序，只要不破壞事件內因果/對話順序。
- 取不同 sentence/shot/music phrase boundary。
- 改 pace、字幕密度與 treatment intent。

平台不可：

- 反轉同一事件的因果或台詞順序。
- 刪掉必要 setup 後仍宣稱 punchline 可理解。
- 用 treatment 製造不存在的內容。

## 9. BoundaryResolver 與 DurationAllocator

`BoundaryResolver` 依優先順序吸附：

1. 完整 sentence/lyric phrase。
2. shot/layout boundary。
3. musical phrase/onset/decay。
4. source bounds and minimum clip constraints。

吸附不能引入 blocker quality range 或大量無關內容。每個決定保存 before/after range 與 rule version。

`DurationAllocator` 以 request target 為軟目標：

- 完整度與品質高於精準秒數。
- 不為達 120 秒放 filler、重複或斷裂片段。
- 若有效內容較短，回傳實際片長與 warning。
- 若內容較長，先刪低價值 supports，再縮 boundary；不能切斷關鍵句、笑點或樂句。

## 10. Review loop

Deterministic Reviewer 檢查：

- candidate/evidence references 完整。
- 對話/因果/音樂連續性。
- unsupported claims or identities。
- blocker quality/privacy/rights range。
- angle/platform fit。
- target duration policy。
- 九 variants 的不必要重複。

最多允許兩次 constrained replan；每次只把具體 failed rules 與允許變動的 IDs 回給 LLM。仍失敗時：

- 若可產生較短有效版本，輸出 shorter variant + warning。
- 否則 `needs_review`/blocked，不發布無效專案。

## 11. Output artifacts

### 11.1 CandidatePool

包含所有 candidates、score breakdown、evidence references、coverage、detector versions 與 warnings。

### 11.2 StoryBundle

每個 angle 一份，含 anchor/support IDs、constraints、rationale、review results 與 lineage。

### 11.3 DirectorPlan

每個 profile 一份 ID-based immutable plan；尚未是 ProjectGraph。

### 11.4 ProjectVariant seed

Deterministic compiler 根據 DirectorPlan 和 source artifacts 產生可編輯 seed，交給下一規格建立正式 revision。九 variants 共用 analysis/candidate/story lineage，但有獨立 variant ID、target duration、warning 與 review state。

## 12. Job topology 與重跑

- Candidate generation 是共享 AnalysisRun 的 downstream stage。
- 三個 StoryBundles 可平行規劃，但只讀同一 CandidatePool。
- 九個 VariantJobs 可平行執行與獨立 retry。
- 改平台 pace/treatment policy 只重跑受影響 variants。
- 改 angle policy 重建該 angle StoryBundle 與三個 variants。
- 改 detector 或 source analysis 使 compatibility key 改變時，重建 CandidatePool 與所有 downstream。

## 13. Error handling

- CandidatePool 空：variant blocked；不得用來源開頭冒充 AI highlight。現有 `manual_seed` 只可標示人工 seed。
- LLM timeout/invalid schema：有界 retry/second provider；deterministic baseline 可在明確能力範圍內 fallback 並標示 generator。
- Single profile failure：其他 profiles 繼續。
- Missing modality：以 availability-aware score 處理並警告，不把 unknown 當負面 evidence。
- Target duration 不足：成功但 warning，不視為 execution failure。

## 14. 品質指標

- Candidate recall/precision（對人工標註精華 range）。
- Candidate coverage 與有效內容/目標片長比例。
- Anchor/support 人工接受率。
- 每 profile variant 的刪除率、換段率、邊界調整量。
- 事件完整性與 standalone clarity 人工評分。
- 九 variants 的必要/不必要 overlap。
- LLM invalid ID、unsupported claim、review reject、fallback 比例。
- 實際片長與 warning 分布；不把「更接近 120 秒」單獨視為更好。

## 15. 測試策略

- Detector fixtures 驗證 evidence 與 SSOT 規則版本。
- Availability-aware scoring 測試缺 Log、缺 audio、缺 vision。
- LLM contract fuzz：未知 IDs、超界 range、捏造人物/歌名、因果反轉全部拒絕。
- Boundary fixtures：sentence、shot、music phrase、duet 與 overlap。
- Duration property tests：不超 source bounds、不加入 filler、不切關鍵 phrase。
- 九 profile snapshot tests 驗證固定 IDs、angle/platform policy 與 lineage。
- Partial failure/retry 只影響對應 VariantJob。

## 16. 官方平台參考

平台策略以官方產品/創意指引為參考，實際規格由版本化 PlatformPolicy 管理：

- TikTok Creative Best Practices: https://ads.tiktok.com/business/en-US/blog/creative-best-practices-top-performing-ads
- TikTok In-Feed Ads specifications: https://ads.tiktok.com/help/article/tiktok-auction-in-feed-ads
- YouTube Shorts length: https://support.google.com/youtube/answer/15424877
- YouTube Shorts discovery: https://support.google.com/youtube/answer/11914225
- YouTube Shorts hook discussion: https://blog.youtube/creator-and-artist-stories/youtube-shorts-deep-dive/
- Meta Reels ads guidance: https://www.facebook.com/business/ads/facebook-instagram-reels-ads

## 17. 驗收條件

- 同一 CandidatePool 可追溯產出三個 StoryBundles 與九個 variants。
- LLM 無法建立不存在的時間、人物或 evidence。
- Hot/Fun/Warm 有清楚 policy；TikTok/Shorts/Reels 是獨立 recut，不只是改 metadata。
- 所有 variants 預設目標 120 秒、可 request 調整，素材不足時短片成功且有 warning。
- 一支 variant 失敗可單獨 retry，已成功 variants 不回滾。
