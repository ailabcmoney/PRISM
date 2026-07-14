# PRISM Editorial Signals & Selection Rules — SSOT

本文件是 PRISM「從來源影片與聊天室 Log 產生可編輯精華專案」的剪輯訊號與選段規則
唯一正式來源（Single Source of Truth）。程式、測試與其他文件若與本文件衝突，以本文件
為準並在同一個 Pull Request 修正。

## 來源版本

本版的剪輯訊號只採用 Clark／Anri repository 已實際存在的方法；AIMeeting 只補充音訊
處理架構。不把對話中的臨時想法當規則。

| Repository／文件 | 版本 | 檢視狀態 |
|---|---|---|
| Clark Hackathon | `dc744884eb3eaaf07d613dc6d2e8171530fc54be` | `main`（clean） |
| Anri Hackathon | `122e5febdc70be663df95a303ab703ef6c73fff8` | `main`（clean） |
| AIMeeting `README.md` | file commit `640975086b87531cabb3e3365e102c945afdfdfe` | 高層產品流程參考 |
| AIMeeting `docs/audio-processing-product-reference.md` | v1（2026-07-14），SHA-256 `3651f77c0a66fbc8f6a9a72edbd74b84f92f3bb825c2cee0b96e0b7fe5ab62db` | working tree 未追蹤文件；以 hash 鎖定內容 |

規則變更必須同時更新本文件、`angle` snapshot／planner version 與相應測試。單純修改常數但
沒有更新 SSOT，不視為完成。

AIMeeting 只作音訊處理產品架構參考，不是 highlight selection rule 的來源；選段訊號與
剪輯判準仍只來自 Clark／Anri。

## 名詞與分層

- **Signal（訊號）**：由 Log、逐字稿或影片分析得到的可核對證據。
- **Candidate Window（候選窗）**：可能包含精華的來源時間範圍，不等於最終成片邊界。
- **Clip（採用片段）**：真正放進 `EditableHighlightProject.video_clips` 的來源片段。
- **Evidence**：產生候選或採用 Clip 的原因；必須保留 signal、範圍、分數與事件引用。
- **Treatment（包裝）**：字幕、特效、濾鏡、留言、BGM；不能反過來改寫選段證據。

## PRISM v1 規範（目前採用）

目前尚未接 ASR／LLM，因此 v1 採用 Clark 已運作的純 Log 路徑。這一節是 normative；
後面的「上游規則目錄」是來源盤點，不代表全部同時啟用。

### 1. 可用事件

- 選段只使用 `chat` 與 `gift`。
- `sticker`、`system`、`viewers` 可以正規化與保存，但不參與 v1 分數。
- 所有事件必須先換成影片 source time，且只接受 `0 <= at < videoDuration`。
- Gift 強度使用 `gift_units or 1`，對應 Clark `commentlog.report._gift_weight`。

來源：

- Clark `commentlog/models.py`
- Clark `commentlog/report.py`
- Clark `crowdcut/ingest.py`

### 2. 訊號

v1 只使用三種 Clark `commentlog` 訊號：

| Signal ID | 定義 |
|---|---|
| `chat_density` | 視窗內 `chat` 事件數 |
| `gift_volume` | 視窗內 `gift_units or 1` 的總和 |
| `laugh_density` | 視窗內符合笑聲 regex 的 chat 數 |

笑聲 regex 沿用 Clark：

```text
(?i)(哈哈|笑死|ㄏㄏ|😂|🤣|xd+)
```

目前不額外建立 `hype` 分數；`666`、`太強` 等規則屬於 Clark `dcut` 的另一套
semantic-boost variant，不能和 `commentlog` z-score 公式任意相加。

來源：Clark `commentlog/config.py`、`commentlog/report.py`。

### 3. 滑動視窗與分數

沿用 Clark `commentlog`：

```text
window = 15 秒
step = 5 秒

z(x) = (x - sessionMean) / sessionPopulationStdDev

score = 1.0 × z(chat_density)
      + 1.5 × z(gift_volume)
      + 1.2 × z(laugh_density)
```

- 每個 signal 在同一場直播的所有視窗上各自標準化；標準差為 0 時該 signal 的 z-score
  全部為 0。
- 沒有 chat/gift 的視窗仍納入 session z-score baseline，但不進入可採用候選；這對應
  Clark `commentlog` 的完整滑窗 baseline 與 `dcut` 只為含事件視窗建立候選的行為。
- 視窗使用半開區間 `[start, end)`。
- 最後一個視窗不得超出影片 duration；這是 PRISM `TimeRange` invariant。
- 同分時先選較早的來源時間，確保結果可重現。

來源：Clark `commentlog/config.py`、`commentlog/report.highlight_windows`。

### 4. Clip 選擇

沿用 Clark `dcut.select_highlights` 的選擇方法：

1. 候選依分數由高到低排序。
2. Greedy 選擇與已選 Clip 不重疊的候選。
3. 最多選 3 段。
4. 最後依 source start 排回時間順序。

每段目前就是 15 秒 detector window；等 ASR 接入後才啟用句界吸附。`maxTotalDuration`
仍是輸出限制，不是 highlight signal。

來源：Clark `dcut/select.py`。

### 5. 分數、標籤與留言證據

- `rawScore` 保存上面的 composite z-score，不重新解釋成機率。
- `normalizedScore` 只供 UI heat 顯示：以本次候選最高正分為 1，負分顯示為 0。
  這對應 Clark `crowdcut.overlay` 以最高分正規化 heat 的做法。
- 主導訊號取三個 weighted z-score contribution 的最大者。
- 標籤：`gift_volume -> 暴衝`、`laugh_density -> 爆笑`、`chat_density -> 一般`，沿用
  Clark `dcut` 語彙。
- 每段最多保留 5 則 trigger events；Gift 優先，再依 gift units，沿用 Clark `dcut`。

來源：Clark `dcut/select.py`、`crowdcut/overlay.py`。

### 6. Treatment

- v1 不依 signal 自創 effect／filter mapping。
- Clark 的 effect family、filter style、comment mode 只在明確選擇 `hot`、`fun`、`warm`
  angle 後使用；目前的 `audience-reaction` baseline 不冒充其中任何一個 angle。
- 精選聊天室事件可以形成 `AudienceCue`；effect、filter、subtitle、audio track 可以為空。

來源：Clark `dcut/angles.py`、`dcut/comments_view.py`。

### 7. 無 Log／無有效候選

Clark 與 Anri 的 selector 在沒有訊號時都回傳空候選；它們沒有宣稱能在無分析的情況下
找到 video-only highlight。為維持 PRISM「Log 選配」的輸出契約，系統可以建立一個
`manual_seed` Clip，但必須符合：

- 分數為 0，Evidence 明確標示 `manual_seed`。
- UI 不得把它顯示為 AI 精華。
- 初始長度採 Clark `crowdcut` 的預設 `seg_len = 12 秒`。
- 不自動配置 effect、filter 或 audience cue。

這是 operational fallback，不是新的剪輯訊號。

## 上游規則目錄（尚未全部啟用）

### Clark：純 Log variants

| 模組 | 訊號／方法 | 狀態 |
|---|---|---|
| `commentlog/report.py` | 15s window、5s step、chat/gift/laugh 各自 z-score、權重 `1/1.5/1.2` | **v1 採用** |
| `crowdcut/select.py` | 每秒中心、4s window、12s clip、`chat + 0.5×gift`、門檻 `max(2, peak×0.2)`、greedy non-overlap、總長 120s | 參考；只採用 12s manual seed |
| `dcut/select.py` | 10s window、5s step、`chat=1`、`gift=5`、laugh/hype multiplicative boost、top 3 non-overlap | 只採用 greedy/top-3/order，不混用其分數公式 |

### Clark：內容、互動與切角

| Signal／方法 | 上游規則 | 狀態 |
|---|---|---|
| 主播念留言 `interaction` | 留言後 20s 內找逐字稿；最長公共子字串至少 3 字且覆蓋留言 60% | 等 ASR |
| 句界吸附 | start/end 不切斷 Whisper sentence；Clark `max_pad=4s` | 等 ASR |
| LLM 剪接腦 | 逐字稿 + 每 10s 留言／gift 摘要；每段約 12–18s，需鋪陳到爆點／收尾 | 等模型 |
| `hot` 名場面 | `chat=1,gift=10,laugh=1,emotion=1`；暴衝／驚嚇、高對比、chatpanel | 等 angle story |
| `fun` 玩梗 | `chat=1,gift=1,laugh=10,emotion=1`；爆笑／嘲諷、鮮豔漫畫、danmaku | 等 angle story |
| `warm` 圈粉 | `chat=1,gift=1,laugh=1,emotion=10`；金句／KTV、暖調、chatpanel、endcard | 等 ASR／模型與 angle story |
| source→program remap | Clip 依 source start 排序後串接；留言依 clip offset 映射到成品時間 | **Domain 已採用** |

來源：Clark `dcut/interact.py`、`dcut/sentences.py`、`dcut/llm_plan.py`、
`dcut/angles.py`、`crowdcut/overlay.py`。

### Anri：反應型訊號

Anri 的 detector 產出的是給 Director 精剪的 Candidate Window，不是最終 Clip：

| 規則 | 值 |
|---|---|
| Bucket | 10 秒 |
| Session baseline | 全部 buckets（含 0）的 median，下限 1.0 |
| Peak | signal >= baseline × 3，且原始事件數至少 5 |
| Reaction lag | 往前 25 秒、往後 10 秒，形成最多約 45 秒候選上下文 |
| Signals | `chat_velocity`、`gift_burst`、`keyword_density` |
| Laugh keywords | `哈哈`、`笑死`、`www`、`草`、`XD`、`太扯`、`誇張`、`666` |
| Merge | 重疊窗取聯集；score 取最高再因多路共振 `+1`；Evidence 全部保留 |

這套規則等 Director／等價的精剪階段存在後再整套啟用；不得只拿 45 秒候選窗直接當成片。

來源：Anri `backend/core/signals.py`。

### Anri：內容型與唱歌訊號

| Signal／方法 | 上游規則 | 狀態 |
|---|---|---|
| `content_llm` | 逐字稿判斷完整事件弧、資訊增量、自成一體；1–10 分，至少 6 分 | 等 ASR／模型 |
| `singing` | 逐字稿辨識唱歌；confidence >= 0.6、至少 15s；歌名 confidence < 0.5 時不猜 | 等 ASR／模型 |
| Singing catchy | 有 Log 時 `0.6×LLM catchy + 0.4×chat reaction` | 等 ASR／模型 |
| Singing candidate score | `5 + catchy×5` | 等 ASR／模型 |

來源：Anri `backend/agents/analyst.py`、`backend/agents/song_scout.py`、
`backend/core/pipeline.py`、`backend/core/signals.py`。

### Anri：Director、句界與品質閘門

| 方法 | 上游規則 | 狀態 |
|---|---|---|
| Director context | 候選前後各 60s 逐字稿 + Signal Evidence |
| 成片結構 | 1–4 段、每段至少 8s、總長 15–120s；每段推進同一事件的起因→過程→結果 |
| 邊界 | 外擴到 sentence boundary，結尾加 0.6s；相鄰不到 1s 合併 |
| 類型 | `retention`（可依賴粉絲脈絡）／`acquisition`（陌生人零前提可懂） |
| Style | `funny/touching/music/theme/hype` |
| Treatment | 3–8 highlight words、0–6 overlay cues、BGM 僅在原音沒有音樂時使用 |
| Reviewer | 只因出包風險、嚴重斷裂、acquisition 完全不可理解而退件；平庸不是退件理由 |

來源：Anri `backend/agents/director.py`、`backend/core/clip_planning.py`、
`backend/agents/reviewer.py`。

## AIMeeting 音訊處理參考（架構規範，不是選段分數）

模型階段接入前，PRISM 採用 AIMeeting 文件中下列跨產品原則：

1. **媒體先驗證再分析**：先 probe 格式、大小、duration、完整性，再建立後續工作。
2. **音訊前處理獨立**：抽取／標準化、降噪、VAD、音量正規化與 STT 不視為同一工作。
3. **Provider abstraction**：Domain 與 Highlight Planner 只依賴統一逐字稿，不依賴
   Whisper、AssemblyAI、Google Speech 或特定供應商 payload。
4. **非同步 Job**：長影片分析不得綁在單一 HTTP request；probe、audio normalization、
   STT、diarization、transcript post-process、highlight planning、render 各自有狀態與錯誤。
5. **逐字稿三層保存**：保留 provider raw、canonical normalized、human／AI refined 三個
   artifact，不能覆寫後只留下最後文字。
6. **可追溯逐字稿**：canonical segment 至少包含 speaker label、text、source time range、
   text confidence、speaker confidence、language、overlap flag、provider trace ID。
7. **能力邊界**：STT（說了什麼）、diarization（同一場內誰在說）、speaker identification
   （跨場辨認真實身分）是三個不同能力；PRISM MVP 不導入聲紋辨識。
8. **可獨立重跑**：STT、後處理、highlight planning 與 render 必須能以 artifact version
   單獨重跑，不因後段失敗重做前段昂貴工作。

### PRISM 對應流程

```text
SourceVideo
  -> MediaProbe
  -> AudioNormalizationJob
  -> TranscriptionJob (provider port)
  -> raw transcript artifact
  -> TranscriptNormalizationJob
  -> canonical transcript artifact
  -> optional TranscriptRefinementJob
  -> refined transcript artifact
  -> SourceAnalysis
  -> HighlightPlanner
  -> EditableHighlightProject
```

### 不直接照抄的 AIMeeting 決策

- 不預設混成單聲道；若來源聲道帶有講者資訊必須保留。
- 不先鎖死 codec、sample rate、bitrate；由 Provider 限制與品質測試決定。
- 大型影片／音訊不整包載入記憶體，優先物件儲存與 streaming。
- 不把所有分析階段壓成單一成功／失敗狀態。
- 不把匿名 `Speaker 1` 當成跨影片的同一個真實人物。

### 未來品質指標

- STT：WER、空逐字稿率、人工文字修正率。
- Diarization：DER、講者數錯誤率、人工 speaker 重指派／合併／拆分率。
- 系統：處理時間／媒體長度、每小時成本、階段失敗率、重試成功率。
- Editorial：候選接受率、人工邊界調整量、刪除率；這些由 PRISM 另行定義，不用 WER／DER
  取代剪輯品質指標。

來源：AIMeeting `README.md`、`docs/audio-processing-product-reference.md`。

## 明確不算 SSOT 的內容

- 尚未寫進本文件與測試的臨時權重、關鍵字或 asset mapping。
- PRISM S3 素材只有兩場直播的觀察結果；可用於驗證 parser／alignment，但不足以自行發明
  新的 editorial rule。
- Frontend mock 的 score、片長、中文 effect／filter 名稱。
- 模型自由產生但沒有經 validator 夾界與 allowlist 驗證的欄位。
