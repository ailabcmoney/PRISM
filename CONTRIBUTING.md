# PRISM 貢獻指南

本文件是 PRISM 的協作規範與唯一正式來源。人類與 AI 協作者在開始修改前都必須先閱讀。

## 基本流程

1. 從最新的 `main` 建立目的明確的分支，例如 `feat/clip-contract`、`fix/render-timeout`。
2. 一個分支與 Pull Request 聚焦一項改動，避免夾帶無關重構或格式化。
3. 修改完成後執行與影響範圍相符的 lint、測試與建置檢查。
4. 透過 Pull Request 合併，不直接在 `main` 上開發。
5. Review 意見解決後再合併；不確定的設計決策應留在 PR 中供團隊確認。

## 前後端與 API 契約

PRISM 採用 contract-first 協作方式。API 契約是前後端共同的介面，不由任一端的實作
單方面決定。

- 新增或修改 API 時，先修改 OpenAPI 或 JSON Schema 契約，再修改實作。
- 契約、後端實作、前端 consumer 與相關測試應盡量放在同一個 Pull Request。
- 前端型別與 API client 應由契約產生；產生檔不可手動修改。
- 後端 response 與前端使用的 mock 必須通過同一份契約驗證。
- Breaking change 必須在 PR 明確標示，並附上遷移方式；能向後相容時優先採用相容設計。
- 契約測試負責防止介面走樣，不能取代必要的整合測試與端到端測試。

Foundation 的正式契約與 Partner mock 固定放在：

- `contracts/openapi/prism-backend-v1.json`
- `contracts/fixtures/*.json`

修改 API schema 或 route 後，執行：

```bash
uv run python scripts/export-openapi.py contracts/openapi/prism-backend-v1.json
uv run python -m unittest tests.test_contract_export -v
uv run python scripts/export-openapi.py /tmp/prism-openapi.json
cmp /tmp/prism-openapi.json contracts/openapi/prism-backend-v1.json
```

OpenAPI 由 PostgreSQL-free 的 contract runtime 產生，輸出必須 deterministic。Fixture 必須
通過同一組 Pydantic response/event schema，且不可包含 signed URL、憑證或開發者本機絕對
路徑。

## Commit 與 Pull Request

Commit message 採用 Conventional Commits 的基本格式：

```text
<type>(<scope>): <summary>
```

常用的 `type` 包含 `feat`、`fix`、`refactor`、`test`、`docs`、`chore`。

Pull Request 至少應說明：

- 為什麼需要這項改動
- 行為或介面改變了什麼
- 是否影響 API 契約或相容性
- 執行過哪些驗證

## 完成條件

改動符合以下條件才視為完成：

- 實作、契約及文件彼此一致
- 相關檢查與測試通過
- 沒有提交憑證、token、個人資料或產生出的暫存檔
- 沒有意外修改不屬於本次工作的檔案
- PR 提供足以讓 reviewer 重現與驗證的資訊

## AI 協作者

AI 工具的 repository-level 指令檔必須要求 AI 先讀取本文件。AI 指令檔只放工具專屬
入口與必要限制，不重複維護這份協作規範。若 AI 無法確認需求、契約或破壞性變更的
影響，應停止推測並在實作前提出問題。
