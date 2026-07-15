# web-redesign-04 設計方案

> 分支:`feat/web-redesign-04`。範圍限 `web/`(前端修復)。不改 `backend/` 實作,需後端配合者寫成需求單/待確認,交使用者評估。

**Goal:** 修復編輯器 6 項問題(花字套不上、貼圖空、特效無縮圖、預覽物件放大+字型缺陷、播放器 16:9+雙聲音、播放指針不跟跑),專業版與簡易編輯共用元件一併涵蓋。

**Architecture:** 全部落在前端。播放器/預覽相關修復集中在共用的 `Editor/Preview`、`PreviewStage`、`PreviewModal`,因此**專業版與簡易編輯(SimpleEditor 直接 import `Preview`)同時修好**;僅需在兩個 `Preview` 呼叫點補 `setPlayhead` prop。花字改為前端 family→樣式對照。字型引入 `jf-openhuninn`(使用者已同意)。

**Tech Stack:** React 18 + TS + Vite + CSS Modules。新增一個字體資產(`jf-openhuninn`,OFL 可商用)。

**排查依據:** 4 份平行根因調查(2026-07-16),錨點於 main 上覆核有效。

## 共用元件關係(重要)

- `SimpleEditor/SimpleEditorPage.tsx` `import { Preview } from "../Editor/Preview"` → B 段播放器修復自動涵蓋兩邊。
- `SimpleTimeline.tsx:136,241` 的 playhead 綁 `playhead` prop(共用 state),#6 修好後自動跟跑。
- `SimpleInspector.tsx:67` 已傳 `thumbnailUrl`;#3 只需補專業版 `VfxTab`。

---

## A. 預覽渲染(PreviewStage,兩編輯器共用)

### #1 花字模板套不上去
**根因:** `PreviewStage.tsx:278-282` 沒有 `templateId → 外觀` 對應,唯一效果是「有 templateId 就固定 +1.5px 描邊」,所有模板長一樣;`findTemplate()` 只餵給 tooltip。`TextTemplate` 型別亦不帶樣式欄位。
**修法(前端):** 在 `PreviewStage.tsx` 內建一份 `family → 樣式`(字色 fill / 描邊色寬 / 字體 / 陰影等)對照表,依 `findTemplate(templateId)?.family` 套進文字渲染樣式,讓不同 family 呈現不同外觀。對照後端 `backend/catalog/templates.py` 的 family 知識(前端複製一份,屬刻意取捨)。

### #4 物件全放大
**根因:** 預覽設計畫布 `DESIGN_W/H = 405/720`(`PreviewStage.tsx:34-35`),但後端 `fontSize` 以成品 `1080×1920` 為基準(`backend/render/filtergraph.py:19` 等),前端直接當 405 空間 px 用、缺等比換算 → 約 2.67× 過大,`nowrap` 置中導致左右溢出。
**修法(前端):** 把設計畫布基準改為 **`1080/1920`**(對齊後端 CANVAS),`fontSize` 自動落在正確比例;`x/y` 是百分比不受影響。貼圖基準 `64px`(`PreviewStage.tsx:325`)需一併等比放大(→約 `170`)。將成品解析度抽為共用常數,預覽與後續共用同基準。

### #4 字型缺陷
**根因:** 後端預設 `fontFamily = "jf-openhuninn"`(`backend/domain/clip.py:51`),前端只載入 Noto Sans TC / JetBrains Mono(`web/index.html`、`tokens.css`),`jf-openhuninn` 從未載入 → fallback 到系統字型;且 `PreviewStage.tsx:299` 的 `fontFamily` 無 generic fallback。
**修法(前端,使用者已同意引入字型):**
- 引入 `jf-openhuninn`(粉圓體,OFL 可商用)`@font-face`。**傾向自架 woff2**(放進 `web/` 資產,避免外部 CDN 相依);若改走 CDN,依 CLAUDE.md 需另行確認。實作時先確認可用來源再定，並回報使用者敲定。
- `PreviewStage.tsx:299` 的 `fontFamily` 補 generic fallback(如 `, "Noto Sans TC", sans-serif`)。
- `FONT_OPTIONS`(`TextStyleFields.tsx:5-11`)是否納入 `jf-openhuninn` 一併調整。

## B. 播放器修復(共用 Preview / PreviewStage / PreviewModal → 兩編輯器同時修)

### #3 特效素材無縮圖
**根因:** `VfxTab.tsx:76` 的 `<AssetThumb>` 沒把 `thumbnailUrl` 傳進去(後端其實已提供 `/api/assets/thumbs/vfx/{id}.jpg`)。`StickerTab.tsx` 同樣漏傳。
**修法(前端):** `VfxTab.tsx:76`(順帶 `StickerTab.tsx`)補 `thumbnailUrl={a.thumbnailUrl}`,與 `FilterTab`/`TemplatePicker`/`SimpleInspector` 一致。
**後端待確認:** vfx 縮圖 JPG 是否已由 `scripts/build_thumbnails.py` 生成並可經 `/api/assets` serve;若無,前端接了仍會 404 fallback。

### #5 播放叫出 16:9
**根因:** 後端 render 實為 9:16(`filtergraph.py:19` 1080×1920);問題在 inline 成品 `<video className=renderedVideo>` 的 CSS(`Preview.module.css:20` width/height 撐成橫向 + `object-fit:contain` 補黑邊 → 視覺像 16:9)。
**修法(前端):** `.renderedVideo` 鎖 `aspect-ratio: 9/16`(直式盒子),不再 width/height 撐橫。

### #5 兩個聲音
**根因:** 放大時 inline 成品 `<video autoPlay>`(`Preview.tsx:74`)與 modal 成品 `<video autoPlay>`(`PreviewModal.tsx:36`)兩顆同時掛載、都 autoPlay 未靜音、無互斥。
**修法(前端):** 開放大 modal 時,暫停/卸載 inline 那顆成品 video(只保留一個播放來源)。

### #6 讀條/軌道指針不跟跑
**根因:** ▶ 鈕走 render→`<video autoPlay>` 用自己時鐘(`Preview.tsx:55-82`),**沒 `onTimeUpdate` 回寫 `playhead` state**;而推進 playhead 的 interval 只由 Space 觸發(`useEditorState.ts:60-69`),與 ▶ 路徑無關 → playhead 凍結。
**修法(前端):** 成品 `<video>` 加 `onTimeUpdate` 回寫 `onSetPlayhead(v.currentTime)`。需在 **兩個 Preview 呼叫點**補傳 `setPlayhead`:`EditorPage.tsx` 與 `SimpleEditorPage.tsx`(目前 SimpleEditorPage lines 62-71 未傳)。scrubber 與 timeline/SimpleTimeline 本來就綁該 state,接上即跟跑。

## C. 只記錄 / 待後端評估(本次不動 code)

- **#2 貼圖素材(空)** — 後端 `vendor_assets.py:54` 刻意捨棄 12 個 emoji,catalog 零貼圖條目;前端空狀態正確。決策為「暫不動、只記錄」。寫進需求單:未來要貼圖須**可商用授權來源**(舊 12 個 OpenMoji 為 CC BY-SA 可選),由使用者/後端決定;屆時走 `vendor_assets.py` 補 sticker。
- **後端待確認清單:** (1) vfx 縮圖 JPG 已生成;(2) `assets/fx_catalog.json` 的花字 id 與前端一致、`/api/catalogs` 不 500;(3) 字型清單權威來源(template_catalog 支援哪些字型)。

## 驗證

無 lint/build/test 指令,依品質門檻以 tsc + 瀏覽器:
- `cd web && npx tsc --noEmit` 通過。
- 開 dev server 實看:#1 不同花字外觀不同;#4 字幕大小正常不溢出、中文字型正確;#3 特效有縮圖;#5 播放為直式 9:16、單一聲音;#6 播放時讀條與(專業版 timeline + 簡易版 SimpleTimeline)指針跟著跑。
- **注意:** #5/#6 需有「已渲染成品 clip」才驗得到,需後端 render 出片。實作驗證階段先接已部署 backend / 重開 tunnel,確認有可播 clip 再驗;無可播 clip 時以程式邏輯 + 局部驗證替代並註明。

## 不做(YAGNI)

- 不改 `backend/` 實作(全寫需求單/待確認)。
- #2 貼圖不恢復(僅記錄)。
- 花字不走後端契約擴充(本次採前端對照表)。
