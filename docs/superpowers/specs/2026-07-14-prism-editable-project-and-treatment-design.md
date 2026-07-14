# PRISM Editable Project and Treatment Design

日期：2026-07-14

父規格：[Backend Architecture Overview](./2026-07-14-prism-backend-architecture-overview-design.md)

依賴：[Editorial Director](./2026-07-14-prism-editorial-director-design.md)

## 1. 目的

將每個 `DirectorPlan` 編譯成可由前端編輯、後端驗證、正式 renderer 重現的 `ProjectVariant`。本規格同時定義 Treatment、AssetCatalog、edit commands、optimistic revision、undo/redo 與 AI 局部 reroll 的後端契約。

前端 timeline、拖曳互動、瀏覽器合成與 UI state 不在本規格；Partner 只依 OpenAPI/JSON schemas 實作。

## 2. Canonical project model

`ProjectGraph` 是唯一可編輯真相。現有 `prism.editable-highlight-project/1` vertical slice 保留為已驗證的內部格式；新能力若不向後相容，發布新 schema version，不在原 schema 靜默改欄位語意。

### 2.1 ProjectVariant

至少包含：

- `variantId`, `batchId`, `profileId`
- `currentRevision`
- source/analysis/candidate/story/director lineage
- `targetDurationMs`, actual compiled duration and warnings
- immutable `ProjectRevision` references
- lifecycle state

### 2.2 ProjectRevision

每個 revision 是 immutable snapshot：

- `revisionNumber`, `parentRevision`
- `schemaVersion`
- `projectGraphArtifactId`
- creator kind：`director`, `edit_command`, `ai_patch`, `undo`, `redo`, `migration`
- command/patch ID and timestamp
- validation result
- content hash

修改永遠新增 revision，不原地覆寫。最新 revision 是 Variant pointer，不代表舊 revision 被刪除。

## 3. 時間與 anchor 語意

- Source ranges：原影片上的 integer-ms 半開區間。
- Clip-local ranges：相對於 clip start；字幕、歌詞、效果、留言與額外音訊綁定此座標。
- Program time：依 clip sequence、trim 與 transition 由 `TimelineCompiler` 衍生。
- Client 可以修改 source/clip-local properties，但不得提交 program-time mapping 當真相。
- Clip 移動時 clip-local cues 跟著移動；trim 時 validator 依 cue policy truncate、remove 或 reject，不能留下超界 anchor。

## 4. ProjectGraph 結構

```text
ProjectGraph
├── source references and lineage
├── OutputSpec (9:16, frame/audio intent, platform preset ID)
├── VideoTrack
│   └── ordered SourceClips
│       ├── sourceRange
│       ├── transform/crop keyframes
│       ├── transition references
│       └── evidence IDs
├── SubtitleTrack(s)
├── LyricsTrack(s)
├── SpeakerLabelTrack
├── AudienceTrack
├── GraphicTreatmentTrack
├── FilterTrack
├── AudioTrack(s) + automation
└── provenance / warnings
```

每個 entity 使用 stable ID；split/merge/replace 規則明確產生新 IDs 或保留 lineage，不能只靠 array index。

### 4.1 SourceClip

保存 source asset/track selection、source range、label、candidate/evidence references、transform 與 crop/focus keyframes。每個 keyframe 使用 clip-local time，並驗證在 clip duration 內。

### 4.2 Text tracks

每個 cue 可有多個 `TextVariant`：original、refined original、Traditional Chinese translation。顯示策略：

- 中文 speech：預設顯示 refined Traditional Chinese。
- 外語 speech：預設原文主行＋較小繁中翻譯。
- Singing：word-timed original lyrics＋可選繁中翻譯。
- 使用者可逐 cue 切換 variant；選擇不刪除其他版本。

Cue 保存 transcript/lyrics segment IDs，人工改字形成 human text revision，不覆寫分析 artifact。

### 4.3 Audio tracks

至少區分 original program audio、optional BGM、SFX 與 automation/ducking。音量 envelope 使用 clip/program-relative contract 由 compiler 驗證。唱歌段預設不疊 BGM；若明確 override，QualityReport 顯示 warning。

## 5. AssetCatalog

正式 treatment 只能引用 catalog 中已知版本：

- `assetId`, immutable `version`
- type：font/style、graphic、sticker、transition、filter、SFX、BGM、template
- tags and supported EditorialProfiles
- parameter JSON schema
- preview reference and render adapter ID
- content hash
- rights metadata and validity
- status：`draft`, `approved`, `retired`, `blocked`
- fallback behavior

`approved` 表示內容資產已通過內部核准，不代表應用使用者角色。沒有登入/RBAC。

生成式資產只能以 `draft` 進 catalog；需完成來源、權利、hash/version 與人工核准後才可進正式 TreatmentPlan。Retired asset 不能用於新 revision，但舊 revision 仍以 pin version 重現，除非 asset 被 `blocked`；blocked 時 render 必須停止或依明確 fallback policy 降級並留下警告。

## 6. TreatmentPlan

`TreatmentPlanner` 根據 Director intent、真實 events 與 PlatformPolicy 產生受限 plan，再由 deterministic `LayoutResolver` 放置。

### 6.1 花字

- 文字只能引用 transcript、lyrics、OCR、Log 或驗證事件。
- 允許截短、標點與 style transform，但不能改變語意或捏造名言。
- 每個 cue 保存 source text ID、selected text variant、asset version 與參數。

### 6.2 貼圖、效果、SFX、濾鏡

- 必須連結 event/evidence 或明確的 global style intent。
- Angle/PlatformPolicy 控制密度與 allowlist。
- 不得遮擋人臉、歌詞、重要 OCR 或平台安全區。
- 無合適 asset 時使用 no-effect fallback，不隨機挑不相干素材。

### 6.3 留言卡

只能引用真實 Log event；保存 source event ID。Display author/text 先套 privacy masking。被刪除、system-only、超出 clip 或 privacy blocker 的留言不得出現在正式 plan。

### 6.4 LayoutResolver

輸入：frame layout、face/person/OCR tracks、safe-zone profile、cue boxes、crop guidance。輸出 deterministic keyframes/boxes，並檢查：

- bounding boxes 在畫布內。
- 重要人臉/文字不被遮擋。
- cues 不互撞或超出安全區。
- 字幕/歌詞最小可讀尺寸與每行限制。
- crop focus transition 平滑且不跳出 source bounds。

## 7. Edit command API

所有 command 使用：

```json
{
  "operationId": "opaque-client-generated-id",
  "baseRevision": 12,
  "commandType": "trim_clip",
  "payload": {}
}
```

Endpoint：

```text
GET  /v1/variants/{variantId}
GET  /v1/variants/{variantId}/revisions/{revision}
POST /v1/variants/{variantId}/commands
POST /v1/variants/{variantId}/ai-patches
POST /v1/variants/{variantId}/ai-patches/{patchId}/apply
```

### 7.1 支援命令

- clip：trim、split、merge、reorder、delete、replace candidate。
- crop：transform、focus/crop keyframes。
- text：選 variant、改字、speaker label、translation、timing/style。
- treatment：add/move/resize/update/delete flower word、sticker、comment card、effect、filter。
- audio：track volume、mute、BGM/SFX、ducking/envelope。
- project：title、target/output preset metadata。
- history：undo、redo。

命令 payload 引用 entity IDs，不能以 UI array index 定位。

### 7.2 Atomicity 與 revision conflict

Command 在單一 transaction 中：

1. 檢查 `operationId` idempotency。
2. 比對 `baseRevision == currentRevision`。
3. 套用純 domain transform。
4. 驗證完整 ProjectGraph。
5. 寫新 snapshot/revision 與 event。
6. 更新 Variant pointer。

任一步失敗不產生半套 revision。Mismatch 回 `409 revision_conflict` 與最新 revision；不做 server-side 隱性 merge。

### 7.3 Undo/redo

Undo/redo 也新增 revision，不倒轉或刪除 history。Undo command 指定要反轉的 ancestor operation，domain 產生 inverse/restore snapshot 並驗證。新的普通 edit 會清除 UI 上可 redo chain 的語意，但歷史 revisions 仍保留。

## 8. AI reroll 與 ProposedPatch

AI 不能直接寫 current revision。Request 指定 scope：整個 treatment、單一 clip、單一 cue、replace candidate 或 selected range。Worker 讀固定 baseRevision，產生：

- `patchId`, `baseRevision`
- typed operations with existing entity/candidate IDs
- before/after summary
- evidence/rationale
- warnings and validation preview

Apply 時再次比對 baseRevision；若人工已修改則回 conflict，要求重新產生或由前端重新選 scope。Patch 失敗不改 ProjectVariant。

## 9. Validation

ProjectValidator 至少檢查：

- 所有 source/clip-local ranges 合法且在 bounds。
- 每個 reference ID 存在且 type 相容。
- clip sequence 可編譯，transition 不超 clip。
- cues/keyframes 在 owner clip 內且不形成非法 duration。
- text/treatment 有真實來源或核准 catalog asset。
- asset version/rights/status 可用。
- output aspect/preset 合法。
- no orphan tracks/entities。
- ProjectGraph hash 可重現。

Program timeline 只能由 `TimelineCompiler` 產生；serialized client program positions 只可當 cache，驗證時重算。

## 10. Error handling

| Situation | Result |
|---|---|
| stale `baseRevision` | `409 revision_conflict`, no write |
| duplicate `operationId`, same command | return original revision |
| duplicate `operationId`, different command | idempotency conflict |
| missing entity/asset | typed validation error, no write |
| asset became blocked | render blocked or explicit catalog fallback; project history retained |
| AI patch invalid/stale | patch rejected; current revision unchanged |
| target duration no longer met after edit | valid revision + warning, never add filler automatically |

## 11. Serialization 與 Partner contract

- OpenAPI DTO 可是 ProjectGraph 的投影，但每個 stable ID、time semantic、revision 與 asset version 不可遺失。
- 提供 JSON schema、九 profile fixtures、duet/lyrics/bilingual/overlap fixtures、command examples、revision conflict examples。
- Project JSON export 可重新匯入同 schema version並通過 validation。
- 第一版不提供外部 NLE import/export；未來以 adapter 讀 ProjectGraph，不能反過來讓外部格式成為真相。

## 12. 測試策略

### Domain/property tests

- 任意合法 clip reorder 後 cues 跟隨 clip，program time 重算。
- trim/split/merge 不製造超界 cue/keyframe。
- serialize/deserialize/compile round-trip。
- stable IDs、half-open ranges、revision monotonicity。

### Command tests

- 所有命令成功與 validation failure 均 atomic。
- 同 operation id 冪等。
- concurrent baseRevision 中只有第一個成功。
- undo/redo 形成新 revision且可重現內容。
- stale AI patch 不套用。

### Treatment tests

- 未核准/blocked/retired asset 行為。
- 花字不存在來源文字時拒絕。
- comment privacy masking。
- LayoutResolver 不遮臉、OCR、字幕與安全區。
- Singing 段預設不疊 BGM。

### Contract tests

- Partner fixtures 對 schema/OpenAPI 驗證。
- 現有 v1 project migration/compatibility 行為明確，不靜默破壞。

## 13. 驗收條件

- 九個 VariantJobs 各有可獨立編輯與版本化的 ProjectVariant。
- Partner 能只用 API 做已確認的 highlight-focused 編輯能力。
- 單一編輯者的 optimistic revision conflict 可預期且不丟資料。
- AI reroll 永不直接覆蓋人工修改。
- 每個 cue、asset 與 clip 都可追溯至 evidence/版本。
- 專案可匯出 Project JSON 並重新載入，且正式 renderer 能以同 revision 重現。
