# 剪輯台 v2 — 後端需求清單

> 本檔在 `.gitignore` 的 `docs/` 規則下，不會進版控，只作為給後端的說明稿。
> 前端範圍：`web/src/pages/Editor/`。目前資料全部來自 `web/src/mock/`，尚未接任何 API。
> 對應設計文件：`docs/plans/2026-07-14-editor-v2-design.md`、`docs/plans/2026-07-14-editor-multitrack-design.md`。

以下五項是前端這一版做完後、接 API 前必須先跟後端談定的契約。每項說明前端現在怎麼做、
需要後端提供什麼、以及對應到 dcut（`AWS-hackthon/dcut`）現有的哪個函式（若有）。

## 1. AI 重新剪輯：`POST /api/clips/{id}/recut { prompt }`

**前端現況**：左欄「AI 重新剪輯」區塊（`web/src/pages/Editor/left/LeftPanel.tsx`）已經是完整
UI（textarea 輸入 prompt、按鈕、等待中狀態），但按下按鈕只會等 3 秒後顯示「後端尚未提供
重新剪輯的 API」，沒有任何實際請求。

**需要後端提供**：
- Endpoint：`POST /api/clips/{id}/recut`
- Request body：`{ prompt: string }`
- Response：新的候選剪輯（`Clip` 形狀，或至少能轉成前端 `Clip` 型別的資料），或是一個可輪詢
  的 job id（若重新剪輯是非同步的長任務）。
- 需要談清楚：是回傳全新一支 clip（加進左欄「備選影片」清單），還是直接覆寫目前這支？失敗
  時（prompt 無法理解、無素材可用等）要回什麼錯誤格式？

**對應 dcut**：無對應函式。dcut 的 EDL 操作（`edl.py`）都是對既有 EDL 的局部修改，沒有「依自然語言
prompt 重新產生剪輯」這一層，這是全新契約。

## 2. 素材目錄縮圖 URL

**前端現況**：貼圖（`STICKER_ASSETS`）、花字模板（`TEXT_TEMPLATES`）、畫面特效
（`VFX_ASSETS`）三個目錄（`web/src/mock/assets.ts`）目前只有 `id` / `name` / `category`（或
`family`）等文字欄位，UI 上一律用灰階 CSS 方塊（`AssetThumb` component）＋ 名稱文字佔位，
没有任何縮圖圖片。

**需要後端提供**：三個目錄的 API 回傳都要多一個縮圖 URL 欄位（例如 `thumbnailUrl`），前端才能
把 `AssetThumb` 換成真正的圖片/動圖預覽。

**對應 dcut**：
- 花字模板對應 dcut `webedit/server.py` 的 `GET /catalog` 回傳的 `effects`（特效字，10 家族）—— 
  目前這個 catalog 沒有縮圖欄位，`AWS-hackthon/dcut/fx_catalog.json` 也沒有。
- 貼圖：dcut 沒有貼圖目錄；`ailab-hackathon` 的 `/api/assets?kind=sticker` 有，但也需要確認是否
  含縮圖 URL。
- 畫面特效：dcut／ailab 都沒有這個目錄，見下一項。

## 3. 畫面特效目錄（震屏／閃光／粒子…）

**前端現況**：`VFX_ASSETS`（`web/src/mock/assets.ts`）是本專案自行 mock 出來的 12 支特效
（震屏、推鏡衝擊、速度線、閃光、漏光、光暈、故障雜訊、掃描線、馬賽克、粒子、彩帶、閃亮碎片），
分四個 category（節奏／光效／數位／粒子）。右欄「特效」分頁（`VfxTab.tsx`）可搜尋、拖進時間軸
的特效軌，塊上可調整 `intensity`（40–150）。

**需要後端提供**：一個畫面特效目錄 API（形狀可比照 dcut `GET /catalog` 的 `effects`：
`{id, family/category, name, ...}`，加上第 2 項要求的縮圖），以及套用特效時實際輸出影片要怎麼
處理（濾鏡字串、素材檔、還是後製腳本）。

**對應 dcut**：**沒有對應**。dcut 只有「特效字」（本專案已改稱花字模板，歸類為文字樣式的一種，
見第 5 項）跟濾鏡（`GET /catalog` 的 `filters`），沒有畫面特效（震屏、閃光、粒子這類疊加在畫面
上、與文字內容無關的效果）這個概念。ailab 也沒有。這是全新目錄，需要後端從頭建立。

## 4. 濾鏡改為「有起訖時間的塊」

**前端現況**：濾鏡在本版是獨立的一條軌（`FilterItem`，`kind: "filter"`），跟文字／貼圖／特效
一樣是有 `start` / `end` 的時間軸塊，可以跨越多個影片段落、可以拖動與拉伸調整起訖時間、可以
和其他軌的塊重疊共存。右欄「濾鏡」分頁（`FilterTab.tsx`）選中一個濾鏡塊時可以更換套用的濾鏡
（`setFilterAsset`）。

**需要後端調整的契約**：dcut 現有的 EDL 是把濾鏡掛在**段落**上（`edl.py` 的 `swap_effect`，
語意是「換這個段落上掛的素材」），也就是濾鏡的生命週期跟著段落走，沒有獨立的起訖時間、不能跨
段落。這跟前端「濾鏡是一條可自由拖動的時間軸塊」的模型對不上，需要後端談：
- 是否能把濾鏡從「段落屬性」改成「有 `start`/`end` 的獨立實體」（類似其他疊加物軌）？
- 若濾鏡跨越多個段落，輸出時怎麼處理段落邊界（濾鏡本身不受轉場影響，但底下的畫面段落仍會切換）？
- 兩個濾鏡塊時間重疊時如何疊加或誰蓋過誰，需要定義清楚的優先權規則。

**對應 dcut**：`edl.py` 的 `swap_effect`，語意需要擴充或另立新函式。

## 5. 文字模型：自由定位（x/y）＋ 重點字（字元範圍換色）

**前端現況**：文字項目（`TextItem`，`web/src/types/index.ts`）現在包含：
- `x` / `y`：0–100，預覽畫面的百分比座標（中心點），可在預覽區直接拖曳、也可在右欄「樣式」
  分頁用 x/y 滑桿調整（`setTextPosition`）；不再是「字幕固定貼底部、特效字固定置中」這種預設位置。
- `style.scale`：40–150，文字整體縮放（`setTextStyle`）。
- `spans: TextSpan[]`：`{ start, length, color }`，對文字內容按字元範圍指定顏色（重點字），可在
  右欄「文字」分頁選取字元範圍後套用（`addSpan` / `clearSpans`）；一個文字項目可以有多段不重疊
  的重點字。

**需要後端提供的新欄位**：
- 輸出時要能依 `x` / `y`（＋ `style.scale`）在畫面上準確定位文字，不能只是「字幕軌」/「特效字」
  這種固定版位的二分法。
- 需要能表達「同一段文字裡，某幾個字元用不同顏色」的重點字資料，且要能對應到 dcut 用什麼方式
  烘進最終影片（例如是否要拆成多個 run 各自帶顏色/位置去渲染）。

**對應 dcut**：
- `set_subtitle_text` 只改文字內容，沒有位置與分色欄位，涵蓋不到 `x`/`y` 與 `spans`。
- `set_fx_transform` 有位置/大小的概念，但目前的擴充版語意仍是「特效字」專屬（配合 dcut 的
  10 家族特效字模板），沒有「文字內容裡部分字元換色」這個維度，且前端現在文字定位不分「字幕」
  跟「特效字」，兩者都是同一個 `TextItem`，只差 `style.templateId` 是否為 null。

需要跟後端談：是否擴充 `set_fx_transform`（新增字元範圍/顏色陣列欄位），或是文字這塊乾脆定義
新的欄位/函式取代這兩個舊函式。

---

# 剪輯台 v3 — 追加需求

> 對應設計文件：`docs/plans/2026-07-15-editor-v3-design.md`。以下為 v3 這輪新增或修訂的契約。

## 6. 生成更多片段：`POST /api/clips/{id}/generate-more`

**前端現況**：左欄（`LeftPanel.tsx`）「生成更多片段」按鈕，按下等 3 秒後顯示「後端尚未提供」，
無實際請求。

**需要後端提供**：依當前 session／clip 再產出數支候選剪輯，加進左欄「備選片段」清單。回傳可為
`Clip[]` 或可輪詢的 job id。與第 1 項的 recut 差異：generate-more 是「多產幾支」，不覆寫現有片。

## 7. AI 模版重新編輯：`POST /api/clips/{id}/recut { templateId }`

**前端現況**：左欄「AI 模版」縮圖庫（`web/src/mock/aiTemplates.ts`，6 種編輯風格：快節奏／抒情慢剪／
迷因梗／開箱介紹／熱血高能／簡約乾淨）＋「AI 重新編輯」按鈕（選模版後才可按）。目前為佔位。
注意：v2 的第 1 項原本設計成 `{ prompt }`（自然語言），v3 改為 `{ templateId }`（選預設風格），
textarea 已移除。兩者擇一或並存，需與後端確認。

**需要後端提供**：AI 模版目錄 API（`{id, name, desc}`，可比照第 2 項加縮圖），以及依 templateId
重新剪輯的 endpoint。

## 8. 輸出頁：渲染管線與發布

**前端現況**：輸出頁（`web/src/pages/Export/ExportPage.tsx`，route `/export/:sessionId/:clipId`）：
9:16 成品預覽疊「渲染中…」佔位、發布平台多選（IG/FB/Threads/YouTube）、AI 文案（標題＋內文，
假文可編輯）、發布鈕 disabled。全部佔位。

**需要後端提供**：
- 渲染管線：把當前 EDL 輸出成 9:16 成品影片（回傳影片 URL 或 job id 供輪詢進度）。
- AI 文案生成：依 clip 內容產標題／內文／hashtags。
- 各平台發布 API。

## 9. 文字 span 由「只有顏色」改為「完整樣式覆寫」（修訂第 5 項）

**前端現況**：v3 把 `TextSpan` 從 `{ start, length, color }` 改為
`{ start, length, style: Partial<TextStyle> }` —— 選取的字元範圍可套任何字元級樣式
（顏色、粗體、斜體、刪除線、描邊、底色），不再只有顏色。`TextStyle` 也新增了
`bold` / `italic` / `strikethrough` / `background`。第 5 項的「重點字」需求據此擴充：後端不只要
表達「某幾個字換色」，而是「某幾個字換一組樣式」。

## 10. 移除 `gift_count`（死欄位）

**前端現況**：前端已移除鑽石 stat 與 `Session.giftCount`（web-redesign-03 Task 1）。
`gift_count` 在 `backend/store/models.py` 已註明「恆 0：無禮物資料」，為永久 0 的死欄位。

**需要後端處理**：移除 `gift_count` —— `backend/store/models.py` 的 `Session`、
`backend/store/db.py` `sessions` 表欄位、`backend/store/repo.py` 讀寫、
`contracts/openapi/prism-backend-v1.json` 的 `Session` schema，並提供對應 DB migration。

## 11. `GET /api/sessions/{id}/clips` 補 `tags`、`reason`

**前端現況**：前端 `Clip` 型別有 `tags?: string[]`、`reason?: string`，ClipList 有顯示。
openapi 的 `Clip` schema 已補上這兩個 optional 欄位（web-redesign-03 Task 3），但後端目前不回傳。

**需要後端處理**：`GET /api/sessions/{id}/clips` 回傳的 clip 物件補上 AI 產生的 `tags`
（字串陣列）與 `reason`（選片理由字串）。

> 附記（既有已知缺口，非本次範圍）：前端已呼叫但後端未實作的 endpoint ——
> `/api/ai`、`/api/streamers/{id}/packages`、`/api/sessions/{id}/comments`、
> `/api/sessions/{id}/transcript`。

## 12. 貼圖素材(前端保留空狀態)

**前端現況**:catalogs 的 stickers 為空(`vendor_assets.py` 刻意捨棄 12 個 emoji),前端貼圖分頁正確顯示空狀態,本次不改。

**需要後端/決策**:未來要提供貼圖,須為**可商用授權**來源(舊 12 個 OpenMoji 為 CC BY-SA 4.0 可選),由後端經 `scripts/vendor_assets.py` 補 `kind=="sticker"` 條目 + 上游 PNG。此為待決策項。

## 13. 特效縮圖 / 花字 catalog / 字型清單 待確認

**前端現況**:web-redesign-04 已修好前端接法(vfx thumbnailUrl 傳參、花字 family 樣式、jf-openhuninn 載入)。

**需要後端確認**:
- vfx 縮圖 JPG(`assets/thumbs/vfx/{id}.jpg`)是否已由 `scripts/build_thumbnails.py` 生成並經 `/api/assets` serve,否則前端接了仍 404 fallback。
- `assets/fx_catalog.json` 的花字 `effects[].id` 是否穩定、`/api/catalogs` 不因缺檔 500。
- 成品字幕字型權威清單(template_catalog / clip.py 預設 `jf-openhuninn`)是否即前端載入的 `jf-openhuninn`,確保預覽與 render 一致。
