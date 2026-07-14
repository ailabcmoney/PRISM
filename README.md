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

## 前端開發

```bash
cd web
npm install
npm run dev     # http://localhost:5173
```

`web/` 目前為純前端切版，資料全部來自 `src/mock/`（每支檔案標註了未來要接的 API endpoint）。
剪輯台為四軌時間軸編輯器（video / word / sticker / VFX），支援縮放、拖拉、多選與 undo/redo；
編輯操作集中在 `src/pages/Editor/state/editorReducer.ts`，與 dcut 的 EDL 操作一一對應。
