# Pipeline v2：切角為中心的統一產精華架構（設計文件）

> 2026-07-16 定案。背景盤點見 pipeline 全地圖 artifact；選段方法論來源見
> `docs/selection-logic-pack/`（兩場真實直播、60+ 支輸出、7 輪人工回饋萃取）。

## 1. 問題

現行 pipeline 有兩條互不相通的產線：

- **process job**（訊號驅動）：三路訊號 → 候選視窗 → `Director.plan` 逐窗局部剪
  → Reviewer（退件即丟、無 revise）→ 寫死的 STYLE_TO_* 樣式 → clear_clips 全清後落 DB。
- **angle job**（主題驅動）：AngleScout 切角 → `Director.plan_angle` 跨全場選段
  → Reviewer + revise 一次 → dcut 模板 + Stylist 標題重寫 → append 落 DB。

問題：process 吃不到切角思維與模板包裝；angle 吃不到訊號（process 的候選視窗沒有持久化，
angle 只拿到 hotspot 文字行）；LLM 直接吐時間碼靠 snap 事後救；留言訊號沒過濾 spam；
綜藝內容產出 60–120s 主題切角——邏輯包實測這種成品「看不下去」。

## 2. 定案決策（使用者拍板）

1. **預告線做**：閒聊綜藝型的預設成品是 45–60s 預告式重組（P3），新 clip_type。
2. **轉場先吃音訊**：接點 acrossfade／音量凹陷，不動時間軸；影像 xfade 之後再議。
3. **`Director.plan` 退役**：候選視窗雙軌砍掉，訊號降級為切角生成的輸入證據。
4. **運鏡最小欄位**：`VideoSegment` 加 `move/tz/fx/fy` 四個 optional 欄位。
5. **包裝順位**：字幕清稿+全覆蓋 → 花字避臉 y 帶 → （backlog）MV 濾鏡 → SFX → 片尾卡。

部署策略：**完全獨立的第二套 stack**（instance/Postgres/S3/CloudFront 全分開），
main 與正式環境零接觸；試車滿意才 merge，退版＝什麼都不做。

## 3. 統一架構

```
階段 0 素材層（每 session 一次，全部持久化）
  ASR（快取 key 含參數指紋；raw words 一併落地）
  P5 訊號清洗 → sessions/{id}/signals.json
    （spam 過濾後的乾淨聊天、30s 尖峰、hype、join_surges、
     主持人讀留言時刻、專名候選表）
  內容類型判定（表演型/綜藝型/混合；Phase B 由唱歌區間計算）

階段 1 切角層（可重入；process 自動模式 = user 模式的自動版）
  統一切角生成（AngleScout ⊕ P1）：
    輸入 = 全稿 + signals.json + 七型角度類型庫 + 既有片標題 exclude
    輸出 = N 個切角（type/title/hook/文字錨點範圍/evidence_comments/asr_fixes/confidence）
  process 模式：自動取 top-K 往下走｜user 模式：提案給使用者選
  SongScout → music 型切角 provider（唱歌保底 = 型別配額）

階段 2 組裝層（每切角）
  依內容類型決策樹選組裝型：crossscene / jumpcut / montage / trailer(P3)
  LLM 輸出文字錨點 → 機械層解時間（命中失敗退回重出）→ validate → Reviewer
  （全路徑統一有 revise-once）

階段 3 包裝 + render
  模板 + Stylist + 版位（y 帶避臉）→ 音訊接點凹陷 → 運鏡 zoompan → compile
```

**核心資料契約：**

- `sessions/{id}/signals.json`（Phase A 起）：見 `backend/signals/clean.py` 的
  `CleanSignals` model。log 上傳後不可變 ⇒ 內容可永久快取。
- **文字錨點**（Phase B 起）：LLM 只輸出 `start_text/end_text`（逐字複製自逐字稿，
  ≥6 字）＋ `*_t_approx` 消歧；機械層 `contains` 命中、取距 approx 最近者，
  失敗附錯誤退回 LLM 重出。禁止 LLM 直接吐時間碼。
- **切角**（Phase B 起）：現有 `Angle` model 擴充 `angle_type`（七型庫）、
  `anchor_range`、`evidence_comments`。

## 4. Phase 劃分

| Phase | 範圍 | 完成即可部署試車？ |
|-------|------|------------------|
| **A 素材層** | ASR 指紋快取＋raw words；P5 清洗＋signals.json；/process 冪等＋選擇性 clear；infra 雙 stack 參數化 | 行為幾乎不變，可部署但無感 |
| **B 切角統一** | AngleScout⊕P1（類型庫/錨點/證據/asr_fixes）；錨點解析進 validate；process 改自動切角 top-K 走統一產線（revise＋模板＋Stylist 全上）；SongScout 變 music 切角 provider；內容類型判定；`Director.plan` 移除 | ✅ 第一次試車點 |
| **C 組裝＋預告線** | P2 三種組裝型；P3 trailer 成品線（綜藝預設，新 clip_type）；音訊接點凹陷 | ✅ 第二次試車點 |
| **D 包裝** | 運鏡四欄位＋render 端 zoompan；字幕清稿；花字避臉 y 帶取代九宮格臉帶格 | ✅ 完整試車 |
| backlog | 留言呈現、MV 濾鏡、SFX、片尾卡、影像 xfade | — |

各 Phase 一份獨立實作計畫（`docs/superpowers/plans/2026-07-16-pipeline-v2-phase-*.md`），
TDD、全綠才進下一個。

## 5. 雙 stack 部署與退版

- `infra/app` 以 `var.stack`（預設 `prism`）參數化所有資源名；預設值下
  `terraform plan` 對正式 stack 必須是 **No changes**（安全閘）。
- v2 部署：分支上的 `deploy-v2.yml`（僅 workflow_dispatch），
  `terraform init -backend-config="key=v2/terraform.tfstate"` ＋ `-var stack=prism-v2`。
- 資料 seed：`scripts/deploy/seed_v2_from_prod.sh` 把兩場測試 session 的
  source/log 從正式 S3 搬到 v2、重新 POST 建檔，並連 `transcripts/` 快取一起搬
  （省 30–60 分鐘 ASR）。
- 退版：不需要任何動作（正式環境從未被碰）。
- 收斂：試車過 → merge main（auto-deploy 正式 stack）→ `terraform destroy` v2 stack。
  merge 後如需 revert，屆時再評估補 Clip 前向相容 patch（風險窗口小）。

## 6. 風險與對策

- **AngleScout 全稿 clamp 8000 字**（中段盲區）：Phase B 用「分塊摘要＋signals 索引」
  取代頭尾各半。
- **錨點命中率**：validate 端 retry-with-error 一次；仍失敗整筆丟棄記 warning
  （沿用「LLM 不能直接控制 ffmpeg」哲學）。
- **infra 參數化改壞正式**：以 `terraform plan` No changes 為硬性驗收；
  workflow 檔 main 上完全不動。
- **測試相容**：`Director.plan` 退役會動 `tests/test_director_*`、`test_pipeline_e2e`；
  Phase B 計畫內含測試遷移清單，不留死測試。
