"""Agent 抽象：prompt 與 LLM 往返集中在 agents 包。

搬自 Anri 的 backend/agents/base.py。一個 agent = 一組 system prompt + 結構化輸出方法。
LLM 只給建議，最終由 planning/validate.py 的規則層把關。
"""

from __future__ import annotations

from backend.llm.client import GatewayLLM, LLMProvider


class Agent:
    system: str = ""

    def __init__(self, llm: LLMProvider | None = None) -> None:
        self.llm = llm or GatewayLLM()

    def ask(self, user: str, system: str | None = None) -> dict:
        """帶單次重試的 JSON 補全——LLM gateway 偶發斷線/格式錯誤時再試一次。"""
        last_err: Exception | None = None
        for _ in range(2):
            try:
                return self.llm.complete_json(system or self.system, user)
            except Exception as e:  # noqa: BLE001 — 重試涵蓋所有暫時性錯誤
                last_err = e
        assert last_err is not None
        raise last_err
