# web-redesign-05 設計方案

> 分支:`feat/web-redesign-05`。
> **本輪授權**:使用者已授權本輪直接修改 `backend/`(花字 `models.py`/`templates.py`、貼圖 `stickers.py`),不走需求單;端到端由本專案完成。copywriter 依使用者決定走本機 `.env`,不改 code。

**Goal:** 正式修好花字模板(前後端一致渲染)、輸出頁四項改動(icon/文案/內嵌預覽/發布流程)、編輯頁完成鈕改文案、正式接入 Twemoji 貼圖資源。

**Architecture:** 前端 React+TS + 後端 FastAPI 同倉。花字改為後端契約帶出 per-family 可渲染樣式、前端照契約渲染(移除硬編對照)。貼圖以 Twemoji(CC BY 4.0)PNG 進 `assets/stickers/`,經既有 `/api/assets` static mount 提供。輸出頁發布為純前端 mock 流程。

**Tech Stack:** React 18 + TS + Vite + CSS Modules;Python FastAPI + pydantic;assets 已進 git(PR #43)。無新增 npm 套件。

**調查依據:** 三份平行根因調查(2026-07-16),覆核於最新 main(含 assets 進 git)。

---

## A. 花字模板正式修(#1)

**根因:** `assets/fx_catalog.json`(100 支/10 家族)只有 `id/family/name/motion`,**無可渲染色彩**;真實配色 baked 在各 `assets/fx/<id>/index.html` 的 CSS。目前前端 `PreviewStage.tsx` 硬編一份 `FAMILY_STYLE` 當 stopgap。同家族 10 支「僅 motion 不同、配色一致」→ per-family 配色語意正確;動畫預覽本就做不到,僅需正確靜態配色。

**做法(前後端一致):**
1. **契約** `contracts/openapi/prism-backend-v1.json` 的 `TextTemplate` schema 加:`fontColor: string`、`strokeColor: string`、`strokeWidth: number`、`shadowColor: string | null`。
2. **後端** `backend/catalog/models.py` 的 `TextTemplate` 加對應欄位;`backend/catalog/templates.py` 建一份 per-family 樣式 dict(值**校對自各家族代表 `assets/fx/<family>-01/index.html` 的真實 CSS**,計畫階段逐一擷取),`load_templates()` 依 family 填入新欄位。
3. **前端** `web/src/types/api.ts` 的 `TextTemplate` 加欄位;`web/src/pages/Editor/PreviewStage.tsx` **刪除 `FAMILY_STYLE`**,改在文字渲染處讀 `template.fontColor/strokeColor/strokeWidth/shadowColor` 疊到 base style。
- 基礎花字不補資料(100 支已齊;「無花字」= `templateId: null` 已由 TemplatePicker 涵蓋)。

## B. 輸出頁(#2)

### (a) FB / IG 平台 icon
`web/src/pages/Export/ExportPage.tsx` 的 `PLATFORMS` 內 IG(約 16-22 行)、FB(約 27-31 行)inline SVG path 換成正常品牌輪廓(續用 inline SVG、`currentColor`,不引外部圖檔)。純前端。

### (b) copywriter 本機打不到 API
**根因(後端 eager-init):** `GatewayLLM` 建構即 `OpenAI()`(`client.py:38`),無 `OPENAI_API_KEY` 直接 raise、繞過 `copywriter.write()` 的 try/except → `_fallback_copy` 不執行 → POST 500 → 前端顯示「生成失敗」。
**做法(本機設定,使用者):** 在 repo 根建 `.env` 填 `OPENAI_API_KEY` / `OPENAI_BASE_URL`(CMoney LiteLLM)/ `OPENAI_MODEL`(格式見 `.env.example`)。前端串接本來就正確,**不改 code**。

### (c) 左側即時預覽(內嵌播放器)
現況左側是 `PreviewStage playhead={0}` 靜態單格。改為成品內嵌播放:左欄用 `<video src={videoUrl(clip.id)} controls>`(`videoUrl` 已在 `lib/api.ts`),可即時播放已 render 的成品;保留「輸出並下載」。不整搬編輯器 `Preview.tsx`(其 props 綁 timeline state,過重)。純前端。

### (d) 發布流程
現況:disabled 鈕「發布(後端尚未提供)」;全專案無 publish 端點。
**做法(純前端 mock):**
- 刪掉提示詞;發布鈕在 `platforms.length > 0` 時啟用。
- 點擊 → 本地 `publishing` state 跑 3–5 秒動畫(可複用既有 spinner)。
- 動畫結束 → 新元件 `PublishSuccessModal`:顯示**已勾選平台的 icon**(取自 `PLATFORMS.filter(p => platforms.includes(p.id))`)+「查看文章」按鈕(mock,連結佔位)。
- 不打任何 API。

## C. 編輯頁完成鈕(#3)
`web/src/pages/Editor/EditorPage.tsx` 與 `web/src/pages/SimpleEditor/SimpleEditorPage.tsx` 右上鈕文案「完成・輸出 9:16」→「**編輯完成・發布**」+ 箭頭 `>` icon;行為不變(導到輸出頁 `/export/...`)。純前端。

## D. 貼圖正式接入(#4,Twemoji CC BY 4.0)
**現況:** 後端 catalog stickers 為空(`vendor_assets.py` 排除);serve 機制(`app.py` 的 `/api/assets` mount)就緒;前端 `PreviewStage.tsx` 貼圖預覽只畫 glyph、未畫真圖。

**做法(前後端 + 素材,皆本專案):**
1. **素材**:抓一組基本元素 Twemoji **PNG(72×72)**進 `assets/stickers/`(數量約 20–40、不破百),附 `assets/stickers/LICENSE`(CC BY 4.0 attribution:Twemoji © Twitter/X);`assets/index.json` 加 sticker 條目(`kind/id/file/desc/source`)。
2. **後端**:`backend/catalog/stickers.py` 的 `STICKER_CATEGORY` 補新 id→分類(情緒/打賞/氣氛/指引)。
3. **前端**:`web/src/pages/Editor/PreviewStage.tsx`(約 360 行,`stickerHits.map`)貼圖預覽改畫真圖——`findSticker(item.assetId)?.imageUrl` 有值時渲染 `<img>`,否則 fallback 現有 glyph。素材面板(`StickerTab`/`SimpleInspector`)已傳 `thumbnailUrl`,無需改。

## 分工與驗證
- **本專案(我)**:所有前端 + openapi 契約 + 後端 `models.py`/`templates.py`/`stickers.py` + Twemoji 素材 + `index.json`。
- **使用者**:repo 根 `.env`(copywriter LLM key)。
- **驗證(無 lint/test,依 tsc + 瀏覽器):**
  - `cd web && npx tsc --noEmit` 通過。
  - 花字:本機起 backend(catalogs 只讀 assets、免 DB/LLM key)確認 `/api/catalogs` textTemplates 帶新色欄位;前端套不同家族花字呈現正確配色。
  - 貼圖:`/api/catalogs` stickers 有條目、`/api/assets/stickers/*.png` 載得到;素材面板顯示縮圖、預覽舞台顯示真圖。
  - 輸出頁:IG/FB icon 正常、左側成品可播、發布跑動畫→成功 modal 顯示勾選平台 icon + 查看文章、copywriter(有 .env 時)生成文案。
  - 編輯鈕:兩編輯器右上為「編輯完成・發布」。

## 不做(YAGNI)
- 花字動畫(motion)即時預覽(靜態配色即可)。
- 真實發布 API(純 mock)。
- 花字不補「基礎集」資料(已齊)。
- copywriter 不改後端 code(走 .env)。
