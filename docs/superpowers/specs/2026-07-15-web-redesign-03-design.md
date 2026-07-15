# web-redesign-03 設計方案

> 分支:`feat/web-redesign-03`。範圍限 `web/`(切版)+ API 契約檔(`contracts/openapi`)。
> 不改 `backend/` 實作,需後端配合處理者寫成需求單。

**Goal:** 三項需求調整——移除死欄位「鑽石(gift)」、後台 header 換成 PRISM 品牌、把要接 API 的型別抽成獨立檔並對契約做正確性/命名 audit。

**Architecture:** 純前端 CSS/TSX 調整,加上型別檔重構(拆檔 + re-export 保持既有 import 不變),以及對 `contracts/openapi/prism-backend-v1.json` 的欄位對齊。需要動 DB/後端實作的部分(移除 `gift_count`、`/clips` 補 `tags`/`reason`)寫成需求單交後端。

**Tech Stack:** React 18 + TypeScript + Vite + CSS Modules。無新增第三方套件。

---

## Req 1 — 移除鑽石(gift)

背景:後端 `backend/store/models.py` 的 `Session.gift_count` 明註「恆 0:無禮物資料」,是永遠為 0 的死欄位,故整條移除。

**前端(本次做)**
- `web/src/pages/Browse/SessionList.tsx`:刪除卡片上的 `💎 {fmtCount(s.giftCount)}` stat span。卡片保留 ⏱ 時長、💬 留言兩項。
- `web/src/types/api.ts`(見 Req3):`Session` 型別移除 `giftCount`。
- `web/src/mock/sessions.ts`:12 筆 session 移除 `giftCount` 欄位。
- FE 先移不影響執行:即使 API 仍回 `giftCount`,前端型別無此欄位即忽略。

**後端需求單(交後端)**
- 移除 `gift_count`:`models.py` `Session`、`db.py` `sessions` 表欄位、`repo.py` 讀寫、`contracts/openapi` `Session` schema,含 DB migration。

**注意(不動)**:`SourceDrawer.tsx` / `useSourceViews.ts` 內 `type: "gift"` 是「留言紀錄的打賞事件」,與卡片鑽石 stat 無關,保留。

## Req 2 — 後台 header 換 PRISM 品牌

- `web/src/pages/Browse/BrowsePage.tsx`:把 `.title`「後台管理」+ `.subtitle`「選擇主播 · 直播場次 · 備選影片」整塊,換成一列 `[菱鏡 icon] PRISM・影音管理`,**移除副標**。
- **菱鏡 icon**:單色線稿 SVG,風格對齊現有 header 的登出 icon(`stroke="currentColor"`, `strokeWidth≈1.8`, `strokeLinecap/Linejoin="round"`)。構圖:三角稜鏡 + 左側一道水平入射光 + 右側往外扇開的 3 道折射光(分光)。實作時在瀏覽器微調線條;若需更強品牌感,可將分光 3 道改為 accent + 兩個色相的彩色版(v2,現場比對決定)。
- `web/src/pages/Browse/BrowsePage.module.css`:`.title` 改為 brand row(`display:flex; align-items:center; gap`),icon 與 wordmark 垂直置中;移除 `.subtitle` 樣式。
- 範圍僅 BrowsePage;`LoginPage.tsx` 的「PRISM 後台管理」本次不動。

## Req 3 — 拆 API 型別檔 + audit

**拆檔**
- 新檔 `web/src/types/api.ts`:放所有 API 契約型別——`Streamer`、`Session`、`Clip`、`VideoSegment`、`Track`、`TrackKind`、`ItemBase`、`TextItem`/`StickerItem`/`VfxItem`/`FilterItem`、`TrackItem` union、`TextStyle`、`TextSpan`、`StickerAsset`/`VfxAsset`/`FilterAsset`/`TextTemplate`,並**補上目前前端缺的 `Catalogs`、`Job`**。(`ItemBase`、`TrackItem` union 是這些契約型別的組合輔助,一併放 api.ts。)
- `web/src/types/index.ts`:只留純前端、非契約的型別——目前即 `Selection`——並 `export * from "./api"`。既有 `import ... from "../../types"` 全部無需更動。

**Audit 結果(對 `contracts/openapi/prism-backend-v1.json`)**

| # | 型別 | 落差 | 處理 |
|---|---|---|---|
| 1 | `Clip.tags` / `reason` | 前端有、契約無(FE 標 TODO(api),ClipList 有顯示) | openapi `Clip` 補 `tags?: string[]` / `reason?: string`;後端需求單列「`/clips` 要回這兩欄」 |
| 2 | `StickerAsset` | 前端缺 `imageUrl`、`source`(契約 required) | api.ts 補 `imageUrl: string`、`source: string` |
| 3 | `VfxAsset` | 前端缺 `needsOverlay`(契約 required) | api.ts 補 `needsOverlay: boolean` |
| 4 | `FilterAsset` | 前端缺 `needsOverlay`(契約 required) | api.ts 補 `needsOverlay: boolean` |
| 5 | 各 Asset `thumbnailUrl` | 契約 required、前端 optional | 維持 optional(`AssetThumb` 有 placeholder fallback、mock 部分未填),加註解說明刻意保留 |
| 6 | `Streamer.contract` | 前端窄化 `"簽約"\|"非簽約"`、契約是 `string` | 改為 `string`,不窄化(對齊契約);`StreamerList` 的 `contract === "簽約"` 樣式判斷仍合法 |

- 命名層面無誤:前端 camelCase 與後端 `to_camel` alias 輸出一致。

**新增資產型別的既有 mock/資料需一併補齊**:`mock/assets.ts`、`data/catalogs.tsx` 若缺 `imageUrl`/`source`/`needsOverlay`,補上合理預設值使 tsc 通過(實作時逐一對照)。

## 後端需求單(`docs/plans/backend-requests.md`,append)

1. 移除 `gift_count`(models/db/repo/openapi + migration)。
2. `GET /api/sessions/{id}/clips` 回傳補 `tags`、`reason`,並更新 openapi `Clip` schema。
3. (順帶記錄,不在本次範圍)前端已呼叫但後端未實作的 endpoint:`/api/ai`、`/api/streamers/{id}/packages`、`/api/sessions/{id}/comments`、`/api/sessions/{id}/transcript`。

## 驗證

專案無 lint/build/test 指令,依品質門檻以 tsc + 瀏覽器確認:
- `cd web && npx tsc --noEmit` 通過。
- 開 `http://localhost:5173`:
  - 直播原檔卡片無 💎,只剩 ⏱、💬。
  - 後台 header 為「[菱鏡 icon] PRISM・影音管理」、無副標。
  - 備選影片頁 `tags`/`reason` 仍正常顯示,主播列表 contract tag 正常。

## 不做(YAGNI)

- 不動 `LoginPage` 品牌。
- 不改 `backend/` 實作(全部寫需求單)。
- 未實作 endpoint 不在本次補齊。
