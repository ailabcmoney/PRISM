# 卡司推斷（Cast Inference）設計

**Goal：** 從逐字稿 + 留言/送禮 log 交叉，用 LLM 推斷「這場直播有幾個人、各叫什麼」，產出一份匿名卡司名單當後續切角生成器的 building block。

**背景：** 多切角要吃「多說話者結構」，但完整語者辨識（音訊 diarization）太重，暫緩。改用最輕的做法：名字其實活在留言/送禮裡（觀眾稱呼、送禮對象），逐字稿提供內容脈絡，兩者交叉讓 LLM 推出卡司。

**Architecture：** 新增一個 `CastScout` agent（沿用現有 Agent + `complete_json` 模式），讀逐字稿摘要 + 留言熱門詞摘要 → LLM → 驗證成 `Cast`。純文字推斷，不碰音訊、不加依賴。

## Global Constraints

- 繁體中文。
- 只推**匿名卡司**（鏡頭前的主播/來賓），不做真人身分核實、不猜身分證級資訊。
- 觀眾（留言者本身）不是卡司；名字要靠「觀眾怎麼稱呼」「送禮對象」「主播自述」判定。
- LLM 只給建議，規則層 `parse_cast` 驗證/夾界/降級；解析不出 → 退回單人不明。
- 不虛構：名字要有佐證（引一句逐字稿或一則留言）。

## 1. 資料模型（`backend/planning/cast.py`）

```python
class Person(BaseModel):
    name: str                                   # 主要名字/暱稱
    aliases: list[str] = []                     # 其他稱呼
    role: Literal["host", "guest", "unknown"]   # 主持/來賓/不明
    evidence: str = ""                          # 佐證（引一句稿或留言）

class Cast(BaseModel):
    count: int                 # 鏡頭前推斷人數（>= len(people)）
    people: list[Person] = []  # 有抓到名字的人

FALLBACK_CAST = Cast(count=1, people=[Person(name="主播", role="host")])
```

## 2. 留言摘要（`chat_digest`，同檔）

`chat_digest(events, top_n=40, max_chars=2500) -> str`：把 CHAT 事件依「訊息完全重複」計次，取最高頻前 top_n 行（重複最多的通常就是稱呼、迷因、送禮句），格式 `×次數 訊息`。空 → `（無留言）`。這捕捉了名字與梗，又不把整場上千則留言塞進 prompt。

## 3. `CastScout`（`backend/llm/agents/cast_scout.py`）

```python
class CastScout(Agent):
    system = CAST_SYSTEM
    def identify(self, transcript, events=()) -> Cast:
        # body = 全稿（截 6000 字）；digest = chat_digest(events)
        # user = 逐字稿 + 留言熱門詞；result = self.ask(user)（Agent 內建重試）
        # 失敗 → FALLBACK_CAST；否則 parse_cast(result)
```

`CAST_SYSTEM`（繁中）要點：讀逐字稿與留言，判斷鏡頭前有幾位主播/來賓、各叫什麼；名字優先從「觀眾稱呼」「送禮對象（送…禮物『X』）」「主播自述/互相稱呼」交叉推斷；**留言者本身不是卡司**；抓不準的名字寧可標 unknown 不硬掰；每位附一句佐證。回傳嚴格 JSON `{"count": N, "people": [{"name","aliases","role","evidence"}]}`。

## 4. 驗證/降級（`parse_cast(result) -> Cast`，同檔 cast.py）

- `people` 非 list 或空 → `FALLBACK_CAST`。
- 逐一驗：`name` 去空白、去重、截 30 字；`role` 不在三選 → `unknown`；`aliases` 去空白截 5；`evidence` 截 120。
- 全部無效 → `FALLBACK_CAST`。
- `count = max(LLM 給的 count（合法時）, len(people))`。

## 5. 接線

本版**先不接進 `analyse()`**（消費者是還沒做的切角生成器 P3，YAGNI）。交付 = agent + 驗證 + 測試 + 一支能對真實 log 跑的驗證腳本。P3 落地時再在 `analyse()` 裡 `CastScout(llm).identify(transcript, events)` 並把卡司餵進切角 prompt。

## 6. 測試

- `parse_cast`（純函式）：正常多人、空/非法 → FALLBACK、去重、role 收斂、count ≥ named。
- `chat_digest`：頻率排序、空 → `（無留言）`、截長。
- `CastScout.identify`：FakeLLM 回合法 → Cast；FakeLLM 拋錯 → FALLBACK。
- 真實資料驗證（手動、非 CI）：解析 `6910008_log.csv` → events → `CastScout` 真 gateway → 應抓到「黃韋綸」「緯謙」。

## 7. 檔案清單

- 新增 `backend/planning/cast.py`：`Person`/`Cast`/`FALLBACK_CAST`/`chat_digest`/`parse_cast`。
- 新增 `backend/llm/agents/cast_scout.py`：`CastScout` + `CAST_SYSTEM`。
- 新增測試 `tests/test_cast.py`、`tests/test_cast_scout.py`。
- 新增 `scripts/infer_cast.py`：對真實 log 跑一次驗證（讀 log → events → CastScout → 印卡司）。
