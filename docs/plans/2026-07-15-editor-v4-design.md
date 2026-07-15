# 剪輯台 v4：磁性時間軸、播放頭跟隨、樣式與版面修正 — 設計文件

日期：2026-07-15
範圍：`web/src/pages/Editor/` ＋ `web/src/pages/Export/`（純前端，不接 API）
前置：`docs/plans/2026-07-15-editor-v3-design.md`（v3，已實作）

## 這輪改什麼

使用者實測 v3 後的 12 項回饋。分兩組：時間軸行為（磁性、跨軌、軌道排序、播放頭跟隨、
新增軌道不爆版）與樣式/版面（左欄分頁、字幕預設、底色框、放大鈕、樣式子分頁、等比縮放、
輸出頁置中、新增文字入口）。

## 決策紀錄

| 決策 | 結果 |
|---|---|
| 塊排列 | 影片軌磁性（段落首尾相接）；其他軌不重疊但可留空隙 |
| 拖拉能力 | 塊可跨軌上下拖、可左右拖改時間；軌道可上下拖重新排序 |
| 播放頭跟隨 | 選取、新增、修改物件都讓播放頭跳到該物件起點 |

## 時間軸行為（items 6/7/10/12）

### 同軌不重疊（item 7）

- **影片軌（video）**：維持現狀（段落 `segLayout` 首尾相接，本來就磁性）。
- **文字/貼圖/特效/濾鏡軌**：塊可留空隙，但**同軌任兩塊不得在時間上重疊**。
  - 拖動（move）時：若目標位置會與同軌其他塊重疊，吸附到最近的「不重疊」位置
    （相鄰塊的邊緣）；若整塊被拖到另一條同類軌的範圍，就移到那條軌（`moveItemToTrack`）。
  - 拉伸（resize）時：邊界不得越過相鄰塊，最多貼齊相鄰塊邊緣。
  - reducer 的 `addItem`（已有「找空檔」邏輯）維持。
- 這一併解掉 image 34/35「兩個文字塊在同軌重疊 → 預覽/時間軸文字變亂碼」。

### 跨軌與軌道排序（item 7）

- **塊跨軌上下拖**：把塊往上/下拖到另一條**同類**軌 → `moveItemToTrack`（已存在，沿用；
  改良落點偵測用 `elementFromPoint` 找 `data-track-id`）。拖到非同類軌則忽略。
- **塊左右拖改時間**：沿用現有 move，加上上面的防重疊。
- **軌道重新排序**（新）：拖軌道名欄（`TrackHead`）上下 → 調整 `clip.tracks` 順序。
  新增 reducer action `reorderTrack`。`video` 軌固定在最上，不參與排序。
  軌道順序影響預覽疊放：`clip.tracks` 後面的軌畫在上層（z-index 較高）。

### 播放頭跟隨（items 10/12）

任一下列操作都把播放頭設到相關物件的 `start`，並確保時間軸把該時間捲到可見、預覽顯示那一幀：
- 點時間軸上的塊（選取）。
- 點右欄「逐字稿」的列。
- 新增物件（`addItem` / `addTextItem`）。
- 修改物件的時間（move / resize）。

實作：`useEditorState` 的 `select` 增加可選的「跳播放頭」行為；或在各呼叫端 select 後
`setPlayhead(item.start)`。時間軸偵測播放頭超出視窗時自動 `scrollBy` 使其可見。

### 新增軌道不爆版（item 6）

- 軌道名欄（`.names`）與軌道區（`.lanes`）每列高度一致（吃同一個 `trackH`）。
- 軌道數超過時間軸高度時，時間軸內部**垂直捲動**（`.body` `overflow-y: auto`），
  名欄與 lanes 同步捲動。
- lanes 水平方向維持既有的縮放/捲動。
- 確認新增空軌後不會把 `.names` 的控制鈕（👁🔒＋✕）擠到換行或溢出。

## 樣式與版面（items 1/2/3/4/5/8/9/11）

### 1. 左欄分頁（`left/LeftPanel.tsx`）

頂部加兩個分頁 `[備選片段] [AI 模版]`（樣式比照右欄 `InspectorPanel` 的分頁 nav）：
- **備選片段** 分頁：現有的備選片清單。
- **AI 模版** 分頁：現有的「生成更多片段」＋模版縮圖庫＋「AI 重新編輯」。

### 2. 字幕預設修正（`SUBTITLE_PRESETS`）

- 黑邊白字＝`strokeColor:#000000, strokeWidth:3, color:#ffffff, background:null`。
- 白邊黑字＝`strokeColor:#ffffff, strokeWidth:3, color:#000000, background:null`。
- 渲染時加 `paintOrder: "stroke"`（描邊畫在填充之後），中文字才不會被描邊侵蝕。

### 3. 底色框改整塊連續（`PreviewStage.tsx`，item 3）

`background` 改成**文字塊層級的一條連續底色框**（在整塊文字後方），不再每個 run／每個字各自
一個帶 padding 與圓角的小方塊。做法：`background` 從 `runCss`（per-run）移到文字塊容器的
`style`；span 的 `style` patch 不再處理 `background`（若 span 帶 background 則忽略）。

### 4. 放大鈕移到播放列（items 4，images 32/33）

- 移除 `PreviewStage` 右上角的放大鈕。
- 在 `Preview.tsx` 的 transport 列**右側**加放大鈕（純 SVG 展開 icon ＋ `title="放大預覽"`），
  點擊開 `PreviewModal`。放大狀態的 modal 維持現狀。

### 5. 樣式子分頁一致化（item 5）

- 把「快速」子分頁頂端的**樣式預覽框 ＋ 文字框**抽成共用 header component，
  讓「自訂」「花字」子分頁也顯示同一組（預覽 ＋ 可編輯文字框）。
- 移除「已選取第 X 字／未選取：套用到整句」提示文字（保留選字→套 span 的行為，只是不顯示提示）。

### 8. 等比縮放（`PreviewStage.tsx`，items 8，images 36/37）

預覽內容改成「固定設計尺寸畫布 ＋ 整體 scale」：
- 內層以固定設計尺寸渲染（9:16 用 `DESIGN_W = 405`、`DESIGN_H = 720`）。
- 外層量測實際寬度，對內層套 `transform: scale(actualW / DESIGN_W)`（`transform-origin: top left`）。
- 這樣文字 px、貼圖 px、位置（%）在任何預覽尺寸下都**等比**，inline 與 fullscreen 一致。

### 9. 輸出頁置中（`ExportPage.module.css`，item 9，image 38）

`.body` 內的整塊內容（預覽欄 ＋ 發布欄）水平與垂直置中（`justify-content: center; align-items: center`），
內容過高時可捲動。

### 11. 新增文字入口（`StyleTab.tsx`，item 11，image 40）

未選取文字時的「新增文字」區改成：
- 文字 input 用 **placeholder「新文字」**（value 預設空字串，非預填）。
- **插入按鈕直接放在 input 下方**（「新增到目前播放頭」），不必先挑樣式。
- 花字模板與樣式控件仍在下方（可選，先挑好也行），但不是新增的前置條件。
- 新增時：text 用 input 值（空則用「新文字」），套目前已挑的樣式，並選中新塊、播放頭跟過去。

## reducer / 資料變更

- 新增 action `reorderTrack: { trackId: string; toIndex: number }`。
- `moveItems` / `resizeItem`：加同軌防重疊夾取（UI 端算好目標時間，reducer 保底再夾一次）。
- `SUBTITLE_PRESETS` 值修正（見上）。
- 型別不變（`TextStyle` / `TextSpan` 已在 v3 到位）。

## 不做（YAGNI）

- 影片軌段落之間插入空白（黑幀）。
- 塊的複製/貼上、群組。
- 軌道的鎖定影響排序（鎖定軌仍可被排序拖動 —— 只影響塊互動）。
- 預覽縮放的手勢（雙指），只做等比自適應容器寬度。

## 品質門檻

宣稱完成前在瀏覽器實測：左欄兩分頁、字幕預設描邊正確、底色一條連續、放大鈕在播放列、
自訂/花字有預覽框、無提示字、預覽放大縮小等比不跑位、輸出頁置中、新增文字 placeholder＋
即時插入、點塊/點逐字稿/新增/修改播放頭跟隨、同軌不重疊（拖成重疊會吸附或換軌）、
軌道可上下拖排序、新增軌道不爆版；1280/1440/1680 三寬度不爆版。
