"""包裝文案 agent：依 dcut 模板的文案語氣重寫標題。失敗一律回 None——不擋包裝。"""
from __future__ import annotations

from backend.catalog.ai_templates import AiTemplate
from backend.llm.agents.base import Agent

SYSTEM = """你是短影音文案編輯。你會收到：一支精華片的目前標題、成品逐字稿摘要、目標風格的「文案語氣」描述。
依該語氣重寫標題：繁體中文、14 字以內、必須與目前標題不同、要貼片子實際內容；語氣描述有要求 emoji 才加 emoji，不要加 hashtag。
回傳 JSON：{"title": "..."}"""

EXCERPT_CHARS = 2000
TITLE_MAX = 20


class Stylist(Agent):
    system = SYSTEM

    def restyle_title(self, template: AiTemplate, current_title: str, excerpt: str) -> str | None:
        user = (
            f"目前標題：{current_title}\n"
            f"目標文案語氣：{template.copy_tone}\n\n"
            f"成品逐字稿摘要：\n{excerpt[:EXCERPT_CHARS]}"
        )
        try:
            result = self.ask(user)
        except Exception:  # noqa: BLE001 — 標題重寫是加分項，LLM 掛不擋包裝
            return None
        title = str(result.get("title", "")).strip()
        if not title or title == current_title:
            return None
        return title[:TITLE_MAX]
