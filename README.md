# PRISM

PRISM 是整合內容理解、精華編排與影音編輯流程的 monorepo。

## 協作前必讀

任何準備修改程式碼、API、文件或開發流程的人，請先完整閱讀
[CONTRIBUTING.md](./CONTRIBUTING.md)。該文件是本 repo 協作方式的唯一正式來源；
若其他文件與它不一致，應先更新並以 `CONTRIBUTING.md` 為準。

## 使用 AI 協作

使用 Codex、Claude、Copilot 或其他 AI 開發工具時，請確保 AI 在開始修改前讀過
`CONTRIBUTING.md`。不要只在對話中臨時交代，應把這項要求記錄在該工具一定會讀取的
持久指令檔，例如：

- `AGENTS.md`
- `CLAUDE.md`
- `.github/copilot-instructions.md`
- 其他工具指定的 repository-level instruction file

這些 AI 指令檔至少應要求 AI 先讀取 `CONTRIBUTING.md`，而不是複製整份共享規範，
以免多份內容逐漸不一致。每位協作者可以在其中加入自己的開發準則；根目錄的
`AGENTS.md` 與 `CLAUDE.md` 已由 Git 忽略，不會成為全團隊共用設定。如果使用的工具
不會讀取這兩種檔案，請改用該工具支援的持久指令檔。

## Pull Request Webhook

合併 `.github/workflows/pr-webhook.yml` 後，所有以 `main` 為目標的 Pull Request 會在
以下時機送出 HTTP `POST`：

- Pull Request 建立
- Pull Request 成功合併；單純關閉不會通知

請在 GitHub repository 的 **Settings → Secrets and variables → Actions** 新增
repository secret `PR_WEBHOOK_URL`，值為接收通知的 HTTPS endpoint。未設定時 workflow
只會留下 warning，不會阻擋合併。Webhook URL 不可直接寫入 workflow 或其他版本控制
檔案。

也可以在 repo 根目錄執行互動式設定腳本：

```bash
./scripts/configure-pr-webhook.sh
```

腳本會自動辨識目前的 GitHub repository，確認後透過 `gh secret set` 提示輸入 webhook
URL。若要設定其他 repository，可傳入 `OWNER/REPO`：

```bash
./scripts/configure-pr-webhook.sh ailabcmoney/PRISM
```

輸入值不會寫入 repo 或出現在命令列參數中；再次執行會取代既有的
`PR_WEBHOOK_URL`。

目前 workflow 使用 Google Chat incoming webhook 的 message schema，送出的 JSON 只包含
Google Chat 接受的 `text` 欄位；訊息文字包含事件、repository、Pull Request、操作者與
連結。若改用其他 webhook provider，必須依該 provider 的 schema 調整 payload。

## 目錄

```text
PRISM/
├── backend/   # 後端服務
└── web/       # 前端應用
```

## 後端開發：連上共用資料庫

正式環境的 metadata 存在私網的 Lightsail Managed Postgres、大檔（來源影片、逐字稿、
render 產物）存在 S3。開發機透過 `prism-backend` instance 當跳板，用 SSH tunnel 連上
**同一台正式資料庫**：

```bash
# 視窗 A：開 tunnel（localhost:5432 → 私網 Postgres），保持不關
./scripts/dev/db-tunnel.sh

# 視窗 B：把後端指向 tunnel 後啟動
export PRISM_DATABASE_URL="$(./scripts/dev/db-tunnel.sh --print-url)"
uv run uvicorn backend.api.app:app --reload
```

⚠️ 這連的是**正式 `prism` 資料庫**，開發測試的寫入會直接動到 prod 資料，請小心。

Blob 儲存：設 `PRISM_BLOB_BUCKET` 走 S3，留空則落在本機 `PRISM_DATA_DIR`（離線開發用）。
完整環境變數見 [`.env.example`](./.env.example)。

## 前端開發

```bash
cd web
npm install
npm run dev     # http://localhost:5173
```

`web/` 目前為純前端切版，資料全部來自 `src/mock/`（每支檔案標註了未來要接的 API endpoint）。

剪輯台以「成品時間軸」為主軸，video 段落之外的疊加物分為文字／貼圖／特效／濾鏡四類，各自一或多條
可增減的軌道：

- **文字**：可自由定位（x/y，不再固定貼底或置中）、可縮放，支援粗體／斜體／刪除線／底色，並支援
  逐字套樣式（在「樣式」分頁的文字框選取字元範圍，套用任何字元級樣式，存為 span 的樣式覆寫）；
  花字模板改為文字的一種樣式（`style.templateId`），不是獨立的軌道種類。
- **貼圖／特效**：拖曳素材到對應軌道成為時間軸上的塊，可調整位置、縮放或強度。
- **濾鏡**：獨立為時間軸上「有起訖時間的塊」，可跨越多個影片段落、可拖動與拉伸，不再綁在單一段落上。

版面（左欄／中央預覽／右欄面板／底部時間軸）可拖曳分隔線調整尺寸。左欄為備選片段清單與 AI 動作
（生成更多片段、選 AI 模版後重新編輯，皆為 UI 佔位待後端）。右欄為五個分頁（逐字稿／樣式／貼圖／
濾鏡／特效），選取時間軸上的塊會自動切到對應分頁；「逐字稿」只用來改錯字，「樣式」再細分為快速／
自訂／花字／位置四個子分頁。編輯操作支援多選、undo/redo（⌘Z／⌘⇧Z）與常用快捷鍵（空白鍵播放/
暫停、Delete 刪除選取）。頂欄「完成·輸出」進入輸出頁（`/export/...`）：9:16 成品預覽、發布平台選擇
與 AI 文案，皆為佔位待後端。

編輯操作集中在 `src/pages/Editor/state/editorReducer.ts`，部分與 dcut 的 EDL 操作對應，部分（畫面
特效目錄、濾鏡的起訖時間塊、文字的自由定位與重點字等）尚未有對應的後端契約，詳見
`docs/plans/backend-requests.md`（該檔在 `.gitignore` 的 `docs/` 規則下不進版控，僅為給後端看的
說明稿）。
