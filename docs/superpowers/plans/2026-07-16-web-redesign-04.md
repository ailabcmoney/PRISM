# web-redesign-04 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修編輯器 6 項問題(花字套不上、特效無縮圖、預覽物件放大+字型、播放器 16:9+雙聲音、播放指針不跟跑;#2 貼圖只記錄),專業版與簡易編輯共用元件一併涵蓋。

**Architecture:** 全前端。播放器/預覽修復集中在共用 `Editor/Preview`、`PreviewStage`、`PreviewModal`(SimpleEditor 直接 import `Preview`),改一次兩編輯器同時好;#6 另需在兩個 Preview 呼叫點補 `setPlayhead` prop。花字改前端 family→樣式對照。字型引入 `jf-openhuninn`。

**Tech Stack:** React 18 + TS + Vite + CSS Modules。新增一個字體資產(`jf-openhuninn`, OFL 可商用)。

**Spec:** `docs/superpowers/specs/2026-07-16-web-redesign-04-design.md`

## Global Constraints

- 回覆繁中,技術名詞保留英文;**程式碼註解一律英文**。
- 不新增第三方 npm 套件。字型 `jf-openhuninn` 為使用者已同意引入的資產。
- 不改 `backend/` 實作;需後端配合寫進 `docs/plans/backend-requests.md`。
- 無 lint/build/test。每個 task 驗證 = `cd web && npx tsc --noEmit` 通過 + 瀏覽器實看(dev server `http://localhost:5173`,`/api` proxy 到已部署 backend 或 tunnel)。宣稱完成前必須實看畫面。
- 前端 camelCase 欄位須與後端 `to_camel` alias 一致。
- Conventional Commits,英文描述。分支 `feat/web-redesign-04`(已建立)。
- **驗證注意**:#4 字型 / #5 / #6 需有「已渲染成品 clip」才驗得完整;執行驗證階段需確認後端有可播 clip(接已部署 backend 或重開 tunnel),無可播 clip 時以邏輯 + 局部驗證替代並註明。

## File Structure

- `web/src/pages/Editor/inspector/VfxTab.tsx` / `StickerTab.tsx` — 補 thumbnailUrl(#3)
- `web/src/pages/Editor/PreviewStage.tsx` — family→樣式(#1)、畫布基準 1080×1920 + 貼圖基準(#4)、fontFamily fallback(#4)
- `web/src/pages/Editor/state/editorReducer.ts` — DEFAULT_TEXT_STYLE fontSize/fontFamily(#4)
- `web/public/fonts/jf-openhuninn.woff2`(新增)+ `web/src/styles/tokens.css`(@font-face)+ `web/src/pages/Editor/inspector/TextStyleFields.tsx`(FONT_OPTIONS)(#4 字型)
- `web/src/pages/Editor/Preview.module.css` / `Preview.tsx` — 9:16 + 互斥 + onTimeUpdate(#5/#6)
- `web/src/pages/Editor/EditorPage.tsx` / `web/src/pages/SimpleEditor/SimpleEditorPage.tsx` — Preview 補 onSetPlayhead(#6)
- `docs/plans/backend-requests.md` — append 記錄(#2 + 後端待確認)

---

### Task 1: #3 特效素材補縮圖

**Files:**
- Modify: `web/src/pages/Editor/inspector/VfxTab.tsx`
- Modify: `web/src/pages/Editor/inspector/StickerTab.tsx`

- [ ] **Step 1: VfxTab 補 thumbnailUrl**

`web/src/pages/Editor/inspector/VfxTab.tsx`,把:
```tsx
              <AssetThumb label={a.name} selected={vfx?.effectId === a.id} />
```
改為:
```tsx
              <AssetThumb label={a.name} thumbnailUrl={a.thumbnailUrl} selected={vfx?.effectId === a.id} />
```

- [ ] **Step 2: StickerTab 補 thumbnailUrl(一致性)**

`web/src/pages/Editor/inspector/StickerTab.tsx`,把:
```tsx
              <AssetThumb label={a.name} selected={sticker?.assetId === a.id} />
```
改為:
```tsx
              <AssetThumb label={a.name} thumbnailUrl={a.thumbnailUrl} selected={sticker?.assetId === a.id} />
```

- [ ] **Step 3: tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。

- [ ] **Step 4: 瀏覽器實看**

開編輯器 → 特效分頁:每格特效應顯示真實縮圖(而非灰底 glyph)。若仍是 glyph,表示後端縮圖 JPG 未生成(記入 Task 7 後端待確認),前端本步已正確接上。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor/inspector/VfxTab.tsx web/src/pages/Editor/inspector/StickerTab.tsx
git commit -m "fix(web): pass thumbnailUrl to vfx/sticker asset thumbs"
```

---

### Task 2: #1 花字模板 family→樣式對照

**Files:**
- Modify: `web/src/pages/Editor/PreviewStage.tsx`

**Interfaces:**
- Consumes: `findTemplate(templateId)` 回傳的 `TextTemplate.family`(值域見下表 10 個 family)。

- [ ] **Step 1: 加入 FAMILY_STYLE 對照表**

`web/src/pages/Editor/PreviewStage.tsx`,在 `DESIGN_H` 常數之後(約 line 35 下方)加入。配色依後端 `backend/catalog/templates.py` 的 `FAMILY_COLOR_TAG` 註解(各 family 的 fontcolor):
```tsx
/** Fancy-word template look per family, mirrored from the backend's family visual identity
 * (backend/catalog/templates.py FAMILY_COLOR_TAG comments: each family's fontcolor/border).
 * Applied to templated text so different templates render visibly differently. */
const FAMILY_STYLE: Record<string, Partial<TextStyle>> = {
  baofxiao: { color: "#ffe14d", strokeColor: "#000000", strokeWidth: 3 }, // 亮黃
  baochong: { color: "#ffd76a", strokeColor: "#000000", strokeWidth: 3 }, // 金黃
  biaoti: { color: "#ffffff", strokeColor: "#000000", strokeWidth: 3 }, // 白字黑邊
  chaofeng: { color: "#7be8ff", strokeColor: "#00303f", strokeWidth: 3 }, // 青
  ganga: { color: "#c3c9d6", strokeColor: "#000000", strokeWidth: 2 }, // 灰
  jingxia: { color: "#ff5252", strokeColor: "#000000", strokeWidth: 3 }, // 紅
  jinju: { color: "#f4e2b8", strokeColor: "#3a2f14", strokeWidth: 2 }, // 米白
  ktv: { color: "#ffffff", strokeColor: "#ff2bd0", strokeWidth: 3 }, // 白+桃紅邊
  retie: { color: "#ff7a2f", strokeColor: "#000000", strokeWidth: 3 }, // 橙
  xuannian: { color: "#eaf2ff", strokeColor: "#1a2740", strokeWidth: 2 }, // 冷白
};
```

- [ ] **Step 2: 依 family 套用樣式(取代固定 +1.5 描邊)**

同檔約 line 278-283,把:
```tsx
              const template = item.style.templateId ? findTemplate(item.style.templateId) : undefined;
              // Templated text gets a slightly bolder stroke on top of whatever the user picked,
              // as a lightweight visual marker that a fancy-word template is applied. Folded into
              // the base style handed to renderSpans, since stroke is now a run-level (runCss) field.
              const strokeWidth = item.style.strokeWidth + (item.style.templateId ? 1.5 : 0);
              const baseStyle: TextStyle = { ...item.style, strokeWidth };
```
改為:
```tsx
              const template = item.style.templateId ? findTemplate(item.style.templateId) : undefined;
              // Apply the template family's look (color/stroke) on top of the item style so each
              // fancy-word template renders visibly differently; falls back to no change if the
              // family has no mapping.
              const famStyle = template ? FAMILY_STYLE[template.family] : undefined;
              const baseStyle: TextStyle = { ...item.style, ...(famStyle ?? {}) };
```

- [ ] **Step 3: tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。

- [ ] **Step 4: 瀏覽器實看**

編輯器選一個文字物件 → 樣式 → 花字,套不同 family 的模板(如 baofxiao 黃、jingxia 紅、ktv 白+桃紅邊),預覽中的文字顏色/描邊應**隨模板不同而不同**(不再全部一樣)。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor/PreviewStage.tsx
git commit -m "fix(web): render fancy-text templates with per-family styling"
```

---

### Task 3: #4 預覽畫布基準對齊成品(1080×1920)

**Files:**
- Modify: `web/src/pages/Editor/PreviewStage.tsx`
- Modify: `web/src/pages/Editor/state/editorReducer.ts`

- [ ] **Step 1: 畫布基準改 1080×1920**

`web/src/pages/Editor/PreviewStage.tsx` line 34-35,把:
```tsx
const DESIGN_W = 405;
const DESIGN_H = 720;
```
改為(對齊後端 `filtergraph.py` CANVAS_W/H,使後端 1080 基準的 fontSize 落在正確比例):
```tsx
// Match the backend production canvas (backend/render/filtergraph.py CANVAS_W/H = 1080x1920)
// so subtitle/title fontSize values (authored in 1080 space) render at the correct relative size.
const DESIGN_W = 1080;
const DESIGN_H = 1920;
```

- [ ] **Step 2: 貼圖基準等比放大**

同檔 line 325,把:
```tsx
              const size = 64 * (item.scale / 100);
```
改為(64 是舊 405 空間的貼圖基準,對齊 1080 空間 ×2.67):
```tsx
              const size = 170 * (item.scale / 100);
```

- [ ] **Step 3: 新建文字預設字級改 1080 基準**

`web/src/pages/Editor/state/editorReducer.ts` 的 `DEFAULT_TEXT_STYLE`(約 line 68),把:
```tsx
  fontSize: 24,
```
改為(24 是舊 405 基準,對齊後端 clip.py 預設 64):
```tsx
  fontSize: 64,
```

- [ ] **Step 4: 更新過時註解**

`web/src/pages/Editor/PreviewStage.module.css` line 18 註解「Fixed design canvas (405 x 720, 9:16)」改為「Fixed design canvas (1080 x 1920, 9:16)」。

- [ ] **Step 5: tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。

- [ ] **Step 6: 瀏覽器實看**

開一支有字幕的真實 clip 進編輯器:字幕/花字大小應正常、不再巨大溢出裁切;新增一個文字物件,預設大小合理(非過小)。貼圖大小與先前視覺相當。

- [ ] **Step 7: Commit**

```bash
git add web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/PreviewStage.module.css web/src/pages/Editor/state/editorReducer.ts
git commit -m "fix(web): align preview design canvas to 1080x1920 production basis"
```

---

### Task 4: #4 引入 jf-openhuninn 字型

**Files:**
- Create: `web/public/fonts/jf-openhuninn.woff2`
- Modify: `web/src/styles/tokens.css`
- Modify: `web/src/pages/Editor/PreviewStage.tsx`
- Modify: `web/src/pages/Editor/state/editorReducer.ts`
- Modify: `web/src/pages/Editor/inspector/TextStyleFields.tsx`

- [ ] **Step 1: 取得字型檔(OFL 可商用)**

取得 `jf-openhuninn`(justfont 開源粉圓體,SIL OFL)的 woff2,放到 `web/public/fonts/jf-openhuninn.woff2`。來源:`justfont/open-huninn-font`(GitHub, OFL)。優先取官方 release 的 woff2;若 release 僅提供 ttf,用 fonttools 轉檔:
```bash
mkdir -p web/public/fonts
# 取得 OFL 字型檔(以官方 release 為準,確認實際檔名/版本後填入 URL)
curl -L -o web/public/fonts/jf-openhuninn.woff2 "<confirmed jf-openhuninn woff2 release URL>"
# 若僅有 ttf:
#   curl -L -o /tmp/jf.ttf "<ttf url>" && uv run --with fonttools python -c "from fontTools.ttLib import TTFont;f=TTFont('/tmp/jf.ttf');f.flavor='woff2';f.save('web/public/fonts/jf-openhuninn.woff2')"
```
驗證檔案存在且 > 0:`ls -l web/public/fonts/jf-openhuninn.woff2`。

> 若取檔遇阻(來源不確定),停下來回報使用者敲定來源(自架 vs 授權 CDN),不要亂抓不明來源字型。

- [ ] **Step 2: @font-face 宣告**

`web/src/styles/tokens.css`,在檔頭加入 @font-face(放在 `:root` 之前):
```css
@font-face {
  font-family: "jf-openhuninn";
  src: url("/fonts/jf-openhuninn.woff2") format("woff2");
  font-weight: 400 700;
  font-display: swap;
}
```

- [ ] **Step 3: PreviewStage fontFamily 補 generic fallback**

`web/src/pages/Editor/PreviewStage.tsx` line 299,把:
```tsx
                    fontFamily: item.style.fontFamily,
```
改為(找不到指定字型時退到已載入的 Noto Sans TC,再退 sans-serif,避免落到 UA serif):
```tsx
                    fontFamily: `${item.style.fontFamily}, "Noto Sans TC", sans-serif`,
```

- [ ] **Step 4: 新建文字預設字型對齊後端**

`web/src/pages/Editor/state/editorReducer.ts` 的 `DEFAULT_TEXT_STYLE`(約 line 67),把:
```tsx
  fontFamily: "Noto Sans TC",
```
改為(對齊後端 clip.py 預設 `jf-openhuninn`):
```tsx
  fontFamily: "jf-openhuninn",
```

- [ ] **Step 5: FONT_OPTIONS 納入 jf-openhuninn**

`web/src/pages/Editor/inspector/TextStyleFields.tsx` 的 `FONT_OPTIONS`,在陣列最前面加入:
```tsx
  { value: "jf-openhuninn", label: "粉圓體" },
```

- [ ] **Step 6: tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。

- [ ] **Step 7: 瀏覽器實看**

開一支真實 clip(其字幕 fontFamily 為 jf-openhuninn):中文字型應正確顯示為粉圓體(圓潤),不再是系統 fallback。字型下拉可選「粉圓體」。

- [ ] **Step 8: Commit**

```bash
git add web/public/fonts/jf-openhuninn.woff2 web/src/styles/tokens.css web/src/pages/Editor/PreviewStage.tsx web/src/pages/Editor/state/editorReducer.ts web/src/pages/Editor/inspector/TextStyleFields.tsx
git commit -m "feat(web): load jf-openhuninn font to match backend subtitle default"
```

---

### Task 5: #5 播放器鎖 9:16 + 單一聲源

**Files:**
- Modify: `web/src/pages/Editor/Preview.module.css`
- Modify: `web/src/pages/Editor/Preview.tsx`

- [ ] **Step 1: inline 成品 video 鎖 9:16**

`web/src/pages/Editor/Preview.module.css` line 20,把:
```css
.renderedVideo { width: 100%; height: 100%; max-height: 62vh; object-fit: contain; background: #000; border-radius: 12px; }
```
改為(直式盒子,不再撐成橫向 letterbox):
```css
.renderedVideo { height: 100%; max-height: 62vh; aspect-ratio: 9 / 16; width: auto; object-fit: contain; background: #000; border-radius: 12px; }
```

- [ ] **Step 2: 放大時卸載 inline 成品 video(避免雙聲源)**

`web/src/pages/Editor/Preview.tsx` line 73,把三元條件由:
```tsx
      {renderedUrl ? (
```
改為(開放大 modal 時不掛 inline 那顆,只留 modal 一個播放來源):
```tsx
      {renderedUrl && !expanded ? (
```

- [ ] **Step 3: tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。

- [ ] **Step 4: 瀏覽器實看(需可渲染成品的 clip)**

點 ▶ → 等待渲染 → 播放:應為**直式 9:16**(非橫向黑框 16:9)。再點放大:modal 全螢幕播放,同時**只有一個聲音**(背後 inline video 已卸載)。關閉 modal,inline 直式預覽回來。

- [ ] **Step 5: Commit**

```bash
git add web/src/pages/Editor/Preview.module.css web/src/pages/Editor/Preview.tsx
git commit -m "fix(web): lock rendered preview to 9:16 and drop inline video while expanded"
```

---

### Task 6: #6 播放時讀條/軌道指針跟跑

**Files:**
- Modify: `web/src/pages/Editor/Preview.tsx`
- Modify: `web/src/pages/Editor/EditorPage.tsx`
- Modify: `web/src/pages/SimpleEditor/SimpleEditorPage.tsx`

**Interfaces:**
- Produces: `Preview` 新增 prop `onSetPlayhead: (sec: number) => void`;兩個呼叫點傳入 `e.setPlayhead`。
- Consumes: `useEditorState` 的 `e.setPlayhead`(EditorPage 已傳給 Timeline、SimpleEditorPage 已傳給 SimpleTimeline,故存在)。

- [ ] **Step 1: Preview props 增加 onSetPlayhead**

`web/src/pages/Editor/Preview.tsx` 的 `Props` type,在 `dispatch` 後加入:
```tsx
  onSetPlayhead: (sec: number) => void;
```
並在函式參數解構(約 line 30-39)加入 `onSetPlayhead`:
```tsx
export function Preview({
  clip,
  total,
  playhead,
  selection,
  onSelect,
  dispatch,
  onSetPlayhead,
  saveClip,
  addAssetItem,
}: Props) {
```

- [ ] **Step 2: 成品 video 回寫 playhead**

同檔 line 74-82 的 inline `<video>`,加上 `onTimeUpdate`:
```tsx
        <video
          className={styles.renderedVideo}
          src={renderedUrl}
          controls
          autoPlay
          onTimeUpdate={(e) => onSetPlayhead(e.currentTarget.currentTime)}
          ref={(v) => {
            if (v && v.currentTime === 0 && playhead > 0) v.currentTime = playhead;
          }}
        />
```

- [ ] **Step 3: EditorPage 呼叫點補 prop**

`web/src/pages/Editor/EditorPage.tsx` 的 `<Preview>`(約 line 154-163),在 `dispatch={e.dispatch}` 後加入:
```tsx
            onSetPlayhead={e.setPlayhead}
```

- [ ] **Step 4: SimpleEditorPage 呼叫點補 prop**

`web/src/pages/SimpleEditor/SimpleEditorPage.tsx` 的 `<Preview>`(約 line 62-71),在 `dispatch={e.dispatch}` 後加入:
```tsx
            onSetPlayhead={e.setPlayhead}
```

- [ ] **Step 5: tsc**

Run: `cd web && npx tsc --noEmit`
Expected: exit 0。

- [ ] **Step 6: 瀏覽器實看(需可渲染成品的 clip)**

點 ▶ 播放成品時,下方讀條(scrubFill)與軌道 playhead 應**跟著影片前進**;專業版(Timeline)與簡易編輯(SimpleTimeline)兩邊都要驗。

- [ ] **Step 7: Commit**

```bash
git add web/src/pages/Editor/Preview.tsx web/src/pages/Editor/EditorPage.tsx web/src/pages/SimpleEditor/SimpleEditorPage.tsx
git commit -m "fix(web): drive playhead from rendered video timeupdate in both editors"
```

---

### Task 7: 後端需求單 / 記錄

**Files:**
- Modify: `docs/plans/backend-requests.md`(append)

- [ ] **Step 1: append 記錄**

在 `docs/plans/backend-requests.md` 檔尾加入:
```markdown

## 12. 貼圖素材(前端保留空狀態)

**前端現況**:catalogs 的 stickers 為空(`vendor_assets.py` 刻意捨棄 12 個 emoji),前端貼圖分頁正確顯示空狀態,本次不改。

**需要後端/決策**:未來要提供貼圖,須為**可商用授權**來源(舊 12 個 OpenMoji 為 CC BY-SA 4.0 可選),由後端經 `scripts/vendor_assets.py` 補 `kind=="sticker"` 條目 + 上游 PNG。此為待決策項。

## 13. 特效縮圖 / 花字 catalog / 字型清單 待確認

**前端現況**:web-redesign-04 已修好前端接法(vfx thumbnailUrl 傳參、花字 family 樣式、jf-openhuninn 載入)。

**需要後端確認**:
- vfx 縮圖 JPG(`assets/thumbs/vfx/{id}.jpg`)是否已由 `scripts/build_thumbnails.py` 生成並經 `/api/assets` serve,否則前端接了仍 404 fallback。
- `assets/fx_catalog.json` 的花字 `effects[].id` 是否穩定、`/api/catalogs` 不因缺檔 500。
- 成品字幕字型權威清單(template_catalog / clip.py 預設 `jf-openhuninn`)是否即前端載入的 `jf-openhuninn`,確保預覽與 render 一致。
```

- [ ] **Step 2: Commit**

```bash
git add docs/plans/backend-requests.md
git commit -m "docs: log backend requests for stickers, vfx thumbnails, font list"
```

---

## Self-Review

**1. Spec coverage:**
- #1 花字 → Task 2 ✅
- #2 貼圖(只記錄)→ Task 7 §12 ✅
- #3 特效縮圖 → Task 1(+ 後端確認 Task 7 §13)✅
- #4 放大 → Task 3;#4 字型 → Task 4 ✅
- #5 16:9 + 雙聲音 → Task 5 ✅
- #6 指針跟跑(專業版 + 簡易編輯)→ Task 6(兩呼叫點補 prop)✅
- 後端待確認 → Task 7 §13 ✅

**2. Placeholder scan:** 除 Task 4 Step 1 的字型檔 URL 需執行時確認實際 release(已明確標為「確認來源、遇阻回報」的外部資產取得步驟,非邏輯佔位),其餘皆具體程式碼。

**3. Type consistency:** `onSetPlayhead: (sec:number)=>void` 於 Task 6 定義並於兩呼叫點傳 `e.setPlayhead`;`FAMILY_STYLE: Record<string, Partial<TextStyle>>` 於 Task 2 定義並就地使用;`DESIGN_W/H`、`DEFAULT_TEXT_STYLE` 改值一致。

**風險備註**:Task 4 的字型檔取得是唯一外部相依步驟;#5/#6 的完整驗證需後端有可渲染成品 clip。
