# P3 切角生成器（Angle Generator）設計

**Goal：** 把專業編輯頁左側兩顆佔位按鈕做成真的——「生成更多片段」用 LLM 對已完成的場次提案切角（名稱＋選擇原因）、點選後跨全場剪出一支新候選片；「AI 重新編輯」把 dcut 模板包的 30 支風格模板套到當前 clip 上（只重包裝、可 undo）。

**Architecture：** 方案 B「單一包裝引擎、兩個入口」。新建 `TemplateStyler`（dcut 模板 → clip 的濾鏡/字幕樣式/標題花字/標題語氣），AI 重新編輯與切角生成的包裝都走它。切角機材繼承 `feat/multi-angle-cuts` spec 的 `AngleScout` + `Director.plan_angle` + 降級策略，但 Angle 改綁 dcut 模板。首輪 pipeline（`analyse()`）一行不動。

**Tech Stack：** Python（FastAPI + psycopg / 既有 Agent 框架 + GatewayLLM）、React + TypeScript。job 走既有 worker（kind 註冊制）＋前端輪詢。

## Global Constraints

- `style` 限定 5 個：`funny / touching / music / theme / hype`。
- 花字家族限定 10 個 id：`baofxiao / baochong / biaoti / chaofeng / ganga / jingxia / jinju / ktv / retie / xuannian`。
- 繁體中文；標題 ≤14 字（`_fit_title` 截尾）。
- 「LLM 只給建議、規則層把關」不變：切點對齊語句、夾界、素材/模板 id 白名單一律走驗證層。
- 首輪 `analyse()`、`Director.plan`、`parse_style_plan` 常數（15–120s、≤4 段、單段 ≥8s）皆不改。
- 一輪提案固定 3 個切角；切角片目標長 60–90 秒（prompt 要求，規則層仍容許 15–120s）。
- 模板 30 支全上；face 運鏡維度不做；字型 v1 一律維持 `jf-openhuninn`（Noto 字型檔不在 assets）。
- 新增 clip 一律 append，不得觸發 `clear_clips`。

---

## 1. 背景與範圍

現況：`web/src/pages/Editor/left/LeftPanel.tsx` 兩個 tab——「備選片段」列 pipeline 產出的 `Clip[]`＋佔位按鈕「生成更多片段」；「AI 模版」列 `web/src/mock/aiTemplates.ts` 的 6 筆假資料＋佔位按鈕「AI 重新編輯」。兩顆按鈕都只是 3 秒後顯示「後端尚未提供 API」。

`feat/multi-angle-cuts` 分支上有一份多切角設計 spec（2026-07-15，僅文件無實作），其核心機材（AngleScout、plan_angle、synth_window、降級策略）由本設計繼承；「首輪出片改切角驅動」**不在本輪**，等互動路徑驗證過品質再切。

`~/dev/ai-templates` 的 dcut 模板包（30 支）已與 PRISM 目錄交叉驗證：30 支的調色濾鏡與字幕 fx（family/fx_id）全部存在於 PRISM 的 filter/fx catalog；缺 4 支節奏濾鏡（freeze/slow/stutter/speed-ramp，時間軸操作，PRISM 渲染器不支援）與全部 14 支 `face-*` 人臉運鏡（需人臉追蹤）。

## 2. 模板目錄落地

### 2.1 資料與 loader

- `template_catalog.json` 進版控放 `backend/catalog/`（實作時修正：`assets/` 是 untracked、prod 靠主機 `/opt/prism-assets` bind-mount——塞那裡會漏部署；這份 43KB 策展文字設定進 git 隨 Dockerfile 的 `COPY backend` 自動進 image）。
- `backend/config.py` 的 `Settings` 加 `template_catalog_path` 欄位（env `PRISM_TEMPLATE_CATALOG_PATH` 可覆寫）。
- 新增 `backend/catalog/ai_templates.py`：

```python
class AiTemplate(BaseModel):
    id: str
    name: str
    tagline: str
    angles: list[str]          # 切角標籤（圈粉/高光/金句/溫馨/搞笑）
    look_filter: str           # 已解析（含 filter_alt 降級）的濾鏡 id
    look_rhythm: str | None    # 已驗證存在的節奏濾鏡 id；無或缺 → None
    caption: CaptionSpec       # fx_family / fx_id / fill / stroke / position / size
    copy_tone: str             # 從 prompt 抽出的【文案語氣】段落；抽不到（無此標記）→ 退用 tagline
    pacing: str

def load_ai_templates() -> tuple[AiTemplate, ...]: ...   # lru_cache，載入時驗證
```

載入時驗證/降級（against `load_filters()` 與 `load_templates()`）：
- `look.filter` 不在 filter catalog → 取 `filter_alt` 第一個存在的；都缺 → 該模板照上架但 `look_filter` 保留原值並在 styler 端跳過換濾鏡（記 warning）。實際交叉驗證結果為 0 支缺，此路徑純防禦。
- `look.rhythm` 清單取第一個存在於 catalog 的；全缺 → `None`。
- `look.face` 一律忽略。
- `caption.fx_id` 不在 fx catalog → 回退該 `fx_family` 的家族第一支（`_family_template` 同邏輯）。
- `caption.font` / `case` / `bgm_mood` v1 一律忽略（字型檔不在 assets、BGM 本版不做）。

### 2.2 API 與前端替換

- 新增 `GET /api/ai-templates` → `[{id, name, tagline, angles}]`（`backend/api/routes/ai_templates.py`）。
- 前端刪 `web/src/mock/aiTemplates.ts`，`LeftPanel` 改從 API 拉（`api.ts` 加 `getAiTemplates()`）；卡片顯示 `name`、`title` 屬性放 `tagline`。

## 3. TemplateStyler（共用包裝引擎）

`backend/planning/template_styler.py`：

```python
def apply_template(clip: Clip, template: AiTemplate) -> tuple[Clip, list[str]]:
    """純函式：只重包裝，不動 segments / 貼圖 / 特效 / 漂浮花字。回傳新 Clip 與 warnings。"""
```

| 目標 | 動作 |
|---|---|
| `tr-filter` 軌 | 全片 `FilterItem.filter_id` 換成 `template.look_filter`（軌不存在就建、item 蓋全長） |
| 節奏濾鏡 | `template.look_rhythm` 非 None 時加一條 `tr-rhythm` filter 軌（全長一個 item）。**實作第一步先驗證** `compile_clip` 對多條 filter 軌的疊加行為：可疊 → 上；不可疊 → 本欄整個跳過並記 warning「渲染器不支援濾鏡疊加，僅套用色調」 |
| `tr-headline` 軌 | 標題 `TextItem.style.template_id` 換成 `template.caption.fx_id`；軌或標題 item 不存在（使用者刪了）→ 跳過此維，不補建 |
| `tr-caption` 軌 | 每個字幕 item 的 `TextStyle`：**不設 `template_id`**（套花字模板會使 highlight spans 失效），改純樣式欄位（見 3.1） |
| `tr-fancy` / 貼圖 / 特效 | 不動（內容驅動，與包裝無關） |
| `clip.title` 文字 | 由呼叫端配合 `Stylist` agent 重寫（見 3.2），TemplateStyler 本身不碰 |

冪等：同一模板套兩次結果相同。對缺軌（例如使用者刪了濾鏡軌）建新軌，id 沿用 `tr-filter` / `tr-rhythm` 慣例。

### 3.1 caption 樣式映射（值域已從 30 支模板實測列舉）

| dcut 欄位 | 值域 | TextStyle 映射 |
|---|---|---|
| `fill` | hex（如 `#FFFFFF`） | `color` 直接用 |
| `stroke` | hex 或 `rgba(...)` | `stroke_color` = hex（rgba 捨 alpha 轉 hex）；`stroke_width` = 3（有 stroke 才設，無則 0） |
| `position` | `lower-center`、`lower-third-bar`、`center`、`center-safe`、`upper-third-card` 等 9 值（含複合） | 取主 token：含 `lower` → y=85（現行 `SUBTITLE_Y`）；含 `upper` → y=25；否則（center 系）→ y=55；解析不出 → y=85 |
| `size` | `S / M / L / XL` | `font_size` = 44 / 52 / 64 / 76（M=現行 `SUBTITLE_FONT_SIZE`） |
| `font` | Noto 系 | v1 忽略，維持 `jf-openhuninn` |
| `case` | `UPPER / as-is` | 忽略（中文無大小寫） |

### 3.2 Stylist agent（標題語氣重寫）

新增 `backend/llm/agents/stylist.py`：

```python
class Stylist(Agent):
    system = STYLIST_SYSTEM   # 繁中；輸入模板文案語氣+現標題+成品逐字稿摘要；回 {"title": "..."}
    def restyle_title(self, template: AiTemplate, clip_title: str, excerpt: str) -> str | None: ...
```

- prompt 要求：依 `template.copy_tone` 重寫標題、≤14 字、必須與現標題**不同**、貼片子實際內容（給成品區間逐字稿摘要 ≤2000 字）。
- 回傳驗證：空字串/超長截尾/與原標題相同 → 回 `None`（呼叫端保留原標題）。`ask` 拋錯同樣回 `None`——**LLM 掛掉不擋包裝**。

## 4. Angle 模型與 AngleScout

### 4.1 模型（`backend/planning/angles.py`）

```python
class Angle(BaseModel):
    id: str            # "angle-{6碼hex}"（suggest 端生成）
    name: str          # 切角名，前端卡片標題（截 20 字；時間軸短標籤截 6 字）
    brief: str         # 「為什麼值得剪／要挑什麼段落」，前端卡片副文＋注入 Director prompt（截 80 字）
    style: str         # 五選一：Director 選段調性 + Reviewer 分流
    template_id: str   # 綁定的 dcut 模板（包裝用）

PRESET_ANGLES: list[Angle]  # 名場面(hype, highlight-burn)、玩梗(funny, meme-boom)、圈粉(touching, creator-brand)

def parse_angles(result: dict, exclude: set[str]) -> list[Angle]: ...
```

`parse_angles` 驗證（純函式）：
- 恰取前 3 個合法項；合法項不足 3 → 以 `PRESET_ANGLES` 中未被 exclude 的補滿；還不足就有幾個給幾個。
- `style` 不在五選一 → 該角回退 `theme`；`template_id` 不在 30 支白名單 → 依 style 預設映射：`funny→meme-boom / touching→warm-essay / music→music-ktv / theme→knowledge-editorial / hype→highlight-burn`。
- `name`/`brief` 去空白、截長度；`name` 命中 exclude（完全相同）→ 丟棄該角。

### 4.2 AngleScout（`backend/llm/agents/angle_scout.py`）

```python
class AngleScout(Agent):
    system = ANGLE_SYSTEM
    def suggest(self, transcript, existing_titles, hotspots, exclude) -> list[Angle]:
        ...  # self.ask(user) → parse_angles；ask 拋錯 → PRESET_ANGLES（過濾 exclude）
```

輸入組裝：
- 逐字稿時間軸行（`[起-迄s] 內容`）；超過 ~8000 字取「頭+尾+聊天熱點鄰近段」摘要。
- `existing_titles`：該場現有 clips 的標題清單（避開已生成主題）。
- `hotspots`：session 有 log 時 materialize 下來讀 events、跑 `detect_reaction_windows` 得聊天爆量區間（`[t1-t2s] 聊天爆量` 行）；無 log 給空。
- `exclude`：前端累積的「已看過切角名」。
- 模板選單：30 行 `id｜name｜切角標籤｜tagline`，要求每個切角回一個最貼的 `template_id`。

prompt 要求：3 個切角**互斥**（這場最值得的三種不同看法）、`brief` 是「挑段準則」不是劇情總結、避開 `existing_titles` 與 `exclude` 的主題、回嚴格 JSON `{"angles":[{name,brief,style,template_id}, ...]}`。

## 5. Director.plan_angle

`backend/llm/agents/director.py` 新增（`plan` 不動）：

```python
def plan_angle(self, transcript, duration_sec, assets, angle, hotspots) -> ClipPlan | None:
```

- prompt（`ANGLE_DIRECTOR_SYSTEM`，以現行 `SYSTEM` 為底改兩點）：(a) segments 從「圍繞單一候選視窗」改成「跨全場挑最貼【本次切角】的 2~4 段、串成 60~90 秒」；(b) `style` 由切角鎖定不自選。其餘規則（語句邊界、highlight_words、fancy_cues 十家族自選、繁中標題 ≤14 字、JSON 格式）不變。
- user 內容：全稿時間軸行（同 AngleScout 的長度策略）＋聊天熱點行＋`【本次切角】{angle.name}：{angle.brief}`＋素材選單。
- 驗證：`parse_style_plan(result, transcript, duration_sec, angle.id, synth_window, assets)` 原樣沿用；parse 後 `plan.model_copy(update={"style": angle.style})` 強制收斂。
- `synth_window`：涵蓋全片的 `CandidateWindow(start=0, end=duration_sec, score=0, evidence=[SignalEvidence(signal="angle", detail=angle.name)])`。`singing_bounds` 對非 singing evidence 回 `None`，唱歌夾界自動略過。
- `backend/planning/to_clip.py` 的 `_signal_label` 補分支：`"angle" in signals → evidence detail（切角名）截 6 字，空則「切角」`。

## 6. API 契約與 job

### 6.1 `POST /api/clips/{clip_id}/restyle`（同步，秒級）

- body：`{"templateId": str, "clip": Clip}`——吃**前端當前 clip**（可能剛剪過未存），不讀 DB。`clip.id` 必須等於路徑 `clip_id`，否則 422；clip 過 domain `Clip` 驗證（同 PUT）。
- 行為：`load_ai_templates()` 查模板（無 → 404）→ `apply_template` → `Stylist.restyle_title`（成功才換 title；同步順帶把 `tr-headline` 的標題 item 文字換成 `_fit_title(新標題)`）→ 回 `{"clip": Clip, "warnings": [str]}`。
- **不落 DB**：落地交給前端既有 30s 自動存/播放前存檔。

### 6.2 `POST /api/sessions/{session_id}/angles/suggest`（同步，約 10~30 秒）

- body：`{"exclude": [str]}`（選填，預設空）。
- 行為：session 不存在 → 404；`load_session_transcript` 回 None（process 未跑完）→ 409「逐字稿尚未就緒，請先完成處理」；否則組 hotspots（有 log 才 materialize）→ `AngleScout.suggest` → 回 `{"angles": [{id, name, brief, style, templateId, templateName}]}`（`templateName` 供前端卡片顯示推薦模板）。

### 6.3 `POST /api/sessions/{session_id}/angles/generate`（202 + job）

- body：`{"angle": {id, name, brief, style, templateId}}`。驗證：style 五選一、templateId 在白名單、name/brief 非空，否則 422。
- `jobs` 表加欄位：`_SCHEMA_STATEMENTS` 追加 `"ALTER TABLE jobs ADD COLUMN IF NOT EXISTS payload JSONB"`（Postgres idempotent，免遷移工具）。`JobKind` 加 `"angle"`；`repo.create_angle_job(id, session_id, payload_json)` 比照 `create_render_job`。
- 回 `{"jobId": str}`；前端輪詢既有 `GET /api/jobs/{jobId}`。

### 6.4 angle job handler（`backend/jobs/angle.py`，worker 註冊 kind `"angle"`）

```
0.05 讀 payload/transcript/模板 → materialize 影片（session 有 log 一併 materialize，
     讀 events、算聊天熱點——與 suggest 同一套）
     ※ 不跑 detect_silences：全片音訊掃描長片要數分鐘且無法快取（f38aaa0 已從主
       pipeline 移除，切角 job 同步不用；每段保留 Director 選的完整區間）
0.25 Director.plan_angle(…, hotspots) → None ⇒ job done + warning「這個切角撐不出完整片段」，return
0.50 Reviewer.review            → 退件 ⇒ Director.revise 一次再審 ⇒ 仍退 ⇒ 同上 warning，return
0.60 plan_to_clip(clip_id=f"{session_id}-angle-{uuid4().hex[:6]}", events=…, duration_sec=…)
0.65 TemplateStyler.apply_template + Stylist.restyle_title
0.70 place_stickers / place_fancy_texts（有 place_llm 才跑，失敗降級同 process）
0.75 render（compile_clip → 內容雜湊 key + flat key + poster，邏輯同 `_render_previews` 單支版）
0.95 repo.save_clip（append，絕不 clear_clips）＋ set_session_counts(highlight_count=現有 clips 數)
```

「撐不出片」不是 error：job 以 done 結束、warnings 帶訊息，前端讀 warnings 顯示。

## 7. 前端變更

### 7.1 `api.ts`

`getAiTemplates()`、`suggestAngles(sessionId, exclude)`、`generateAngle(sessionId, angle)`、`restyleClip(clipId, templateId, clip)`。

### 7.2 `useEditorState.ts`

- `applyClip(next: Clip)`：dispatch `{type:"replaceClip", clip: next}`——restyle 結果以一步編輯推進 undo 歷史（Cmd+Z 一步復原）；**不更新 `savedRef`**，所以自動存檔會把它 PUT 上去。
- `refreshClips()`：重撈 `GET /sessions/{id}/clips`，以「現 history present 中已存在的 clip 保留現值（不丟使用者未存編輯）、新 id 附加」合併成新 present 推進 history；新 clip 同步 seed 進 `savedRef`。

### 7.3 `editorReducer.ts`

新 action `{type: "replaceClip", clip: Clip}`：`clip.id` 與當前不符 → 原樣返回；否則直接回傳 `action.clip`。

### 7.4 `LeftPanel.tsx`（重寫兩顆佔位按鈕）

- props 增加：`sessionId`、`clip`（當前完整 clip）、`applyClip`、`refreshClips`。
- **備選片段 tab**：「生成更多片段」→ `suggestAngles`（按鈕轉「提案中…」）→ 顯示 3 張切角卡（`name`＋`brief`＋推薦模板名）。點卡 → `generateAngle` → 該卡轉「生成中…」並以 1.5s 輪詢 job（沿用 `usePreviewRender` 的輪詢模式）→ done：讀 warnings，無 warning ⇒ `refreshClips()`、卡片消失、新片進清單；有「撐不出」warning ⇒ 卡片顯示該訊息。再按「生成更多片段」→ 帶累積的 exclude（本頁 state 存已看過的切角名）換一批。
- **AI 模版 tab**：模板從 API 拉；選模板 → 「AI 重新編輯」→ `restyleClip(clip.id, templateId, clip)`（按鈕轉「套用中…」）→ `applyClip(回傳 clip)` → 提示「已套用，Cmd+Z 可復原」。
- 成品預覽自動退回 canvas（任何 dispatch 都換 clip reference，Preview 既有行為），不需額外處理。

## 8. 錯誤處理與降級

| 失敗點 | 行為 |
|---|---|
| AngleScout `ask` 拋錯/格式全爛 | 回 `PRESET_ANGLES`（過濾 exclude），流程照走 |
| 逐字稿尚未就緒 | suggest 回 409，前端 hint「先完成處理」 |
| plan_angle 回 None／審片二退 | job done + warning「這個切角撐不出完整片段」，卡片顯示、不影響其他切角 |
| Stylist 掛/回原標題 | 標題不變，包裝照換（warnings 記錄） |
| 模板濾鏡缺 | loader 端 `filter_alt` 降級；styler 端再缺則跳過換濾鏡 + warning |
| 渲染器不支援濾鏡疊加 | 節奏濾鏡整維跳過 + warning（實作第一步驗證後定案） |
| restyle body 驗證失敗 | 422（id 不符/模板不存在 404） |
| process 重跑 | 照現狀 `clear_clips`，切角生成的片一併清除（重跑即重來） |

## 9. 測試策略

- `load_ai_templates`：30 支全載、id 全過 filter/fx 白名單、face 忽略、缺 rhythm 得 None、fx_id 回退家族第一支（餵壞 json fixture）。
- `apply_template`（純函式）：濾鏡替換、無濾鏡軌時建軌、caption 樣式映射（position/size/stroke 值域表逐項）、fancy/貼圖不動、冪等（套兩次相等）、highlight spans 保留。
- `parse_angles`：正常 3 角、不足補預設、style/template 非法收斂、exclude 過濾、name/brief 截長。
- `AngleScout.suggest`／`Stylist.restyle_title`／`Director.plan_angle`：FakeLLM 正常與拋錯路徑；plan_angle 斷言 `style == angle.style`、`_signal_label` 回切角名。
- API：restyle（成功/id 不符 422/模板 404）、suggest（成功/409/降級預設）、generate（202/payload 落庫/422）。
- angle job e2e（FakeLLM 全鏈）：成功 append 不清舊片、highlight_count 更新、hash key + poster 產生;「撐不出片」路徑 job done + warning。
- 既有測試零回歸；前端 `tsc` 過＋手動驗證（web 無測試設施）。

## 10. 本輪不含

- 首輪 `analyse()` 切換切角驅動（互動路徑驗證品質後另開）。
- BGM、字型補檔（Noto 系）、face 人臉運鏡、模板縮圖預覽圖。
- 切角提案持久化（重整頁面提案消失，重按即可）、跨切角去重/擇優。
- SimpleEditor 頁的切角/模板入口（LeftPanel 只在專業編輯頁）。

## 11. 檔案清單

新增：
- `backend/catalog/template_catalog.json`（版控內，見 §2.1）
- `backend/catalog/ai_templates.py`
- `backend/planning/angles.py`
- `backend/planning/template_styler.py`
- `backend/llm/agents/angle_scout.py`
- `backend/llm/agents/stylist.py`
- `backend/jobs/angle.py`
- `backend/api/routes/ai_templates.py`
- 測試：`tests/test_ai_templates_catalog.py`、`tests/test_template_styler.py`、`tests/test_angles.py`、`tests/test_angle_scout.py`、`tests/test_stylist.py`、`tests/test_director_angle.py`、`tests/test_api_ai_templates.py`、`tests/test_api_angles.py`、`tests/test_angle_job.py`

修改：
- `backend/config.py`（template_catalog_path）
- `backend/store/db.py`（jobs.payload 欄位）、`backend/store/models.py`（JobKind + payload）、`backend/store/repo.py`（create_angle_job）
- `backend/llm/agents/director.py`（plan_angle + ANGLE_DIRECTOR_SYSTEM）
- `backend/planning/to_clip.py`（`_signal_label` angle 分支)
- `backend/api/app.py`（掛 router、註冊 angle handler）
- `backend/api/routes/sessions.py`（suggest/generate）、`backend/api/routes/clips.py`（restyle）
- `web/src/lib/api.ts`、`web/src/pages/Editor/left/LeftPanel.tsx`、`web/src/pages/Editor/EditorPage.tsx`（LeftPanel 接線）、`web/src/pages/Editor/state/useEditorState.ts`、`web/src/pages/Editor/state/editorReducer.ts`
- 刪 `web/src/mock/aiTemplates.ts`（及 `mock/index.ts` 的匯出）
