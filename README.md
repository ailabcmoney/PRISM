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

## 目錄

```text
PRISM/
├── backend/   # 後端服務
└── web/       # 前端應用
```
