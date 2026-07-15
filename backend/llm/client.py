"""LLM adapter：公司內部 LiteLLM gateway（OpenAI 相容協議）。

設定在 .env：
    OPENAI_BASE_URL=https://xlab-test.cmoney.tw/litellm/v1
    OPENAI_API_KEY=<virtual key>
    OPENAI_MODEL=gpt-5.4

不需要 kubectl port-forward —— gateway 有對外 HTTPS endpoint。
（Anri 的 README 用 port-forward + IPv6 是因為他沒發現有對外 URL。）

要換模型（例如拿 gemini-2.5-flash 比較選段品質）只需改 OPENAI_MODEL，
gateway 後面有 16 個模型可選。
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Protocol

_REPO_ROOT = Path(__file__).resolve().parents[2]


class LLMProvider(Protocol):
    def complete_json(self, system: str, user: str) -> dict: ...


class GatewayLLM:
    def __init__(self, model: str | None = None) -> None:
        from dotenv import load_dotenv
        from openai import OpenAI

        # 從 repo 根的 .env 讀 gateway 設定（.env 已 gitignore、chmod 600）。
        # 不覆蓋既有環境變數，方便 CI 或臨時用別把 key 蓋過去。
        load_dotenv(_REPO_ROOT / ".env", override=False)
        self.client = OpenAI()  # 讀 OPENAI_API_KEY / OPENAI_BASE_URL
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-5.4")

    def complete_json(self, system: str, user: str) -> dict:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            response_format={"type": "json_object"},
        )
        return json.loads(resp.choices[0].message.content or "{}")

    def complete_json_vision(self, system: str, user: str, image: bytes) -> dict:
        b64 = base64.b64encode(image).decode()
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": [
                    {"type": "text", "text": user},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                ]},
            ],
            response_format={"type": "json_object"},
        )
        return json.loads(resp.choices[0].message.content or "{}")


class FakeLLM:
    """測試用：依序吐出預先排好的回應，並記錄收到的 prompt。"""

    def __init__(self, responses: list[dict]) -> None:
        self._responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str) -> dict:
        self.calls.append((system, user))
        assert self._responses, "FakeLLM 的回應用完了"
        return self._responses.pop(0)
