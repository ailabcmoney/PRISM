"""貼文文案 agent：依 clip 素材與平台語氣寫三行貼文。失敗一律回 None——由呼叫端 fallback。"""
from __future__ import annotations

from backend.llm.agents.base import Agent

SYSTEM = """你是短影音社群小編。你會收到一支直播精華片的標題、亮點原因、逐字稿摘要、觸發聊天訊息與目標平台語氣。
寫一份貼文文案，繁體中文，固定三部分：
- hook：一句抓眼球的鉤子（30 字內，可帶 emoji，不放 hashtag）
- body：一到兩句描述亮點並號召追蹤（60 字內）
- hashtags：3~5 個繁中 hashtag（各以 # 開頭）
要貼片子實際內容，不要編造沒發生的事。
回傳 JSON：{"hook": "...", "body": "...", "hashtags": ["#...", ...]}"""

PLATFORM_HINTS = {
    "instagram": "Instagram Reels：hashtag 可以多、可帶 emoji",
    "facebook": "Facebook：口語親切、句子可稍長",
    "threads": "Threads：對話感、像跟朋友聊天",
    "youtube": "YouTube Shorts：鉤子要強、前三秒抓人",
}
EXCERPT_CHARS = 2000
HOOK_MAX = 30
BODY_MAX = 60
TAGS_MAX = 5


class Copywriter(Agent):
    system = SYSTEM

    def write(
        self,
        title: str,
        tags: list[str],
        reason: str,
        excerpt: str,
        trig_texts: list[str],
        platforms: list[str],
    ) -> str | None:
        hints = "；".join(PLATFORM_HINTS[p] for p in platforms if p in PLATFORM_HINTS)
        trigs = "／".join(t for t in trig_texts if t)
        user = (
            f"標題：{title}\n"
            f"亮點原因：{reason or '（無）'}\n"
            f"既有標籤：{' '.join(tags) or '（無）'}\n"
            f"目標平台語氣：{hints or '通用短影音平台'}\n"
            f"觸發聊天訊息：{trigs or '（無）'}\n\n"
            f"逐字稿摘要：\n{excerpt[:EXCERPT_CHARS]}"
        )
        try:
            result = self.ask(user)
        except Exception:  # noqa: BLE001 — 文案生成失敗由呼叫端 fallback，不擋輸出頁
            return None
        hook = str(result.get("hook", "")).strip()[:HOOK_MAX]
        if not hook:
            return None
        body = str(result.get("body", "")).strip()[:BODY_MAX]
        hashtags = []
        for t in (result.get("hashtags") or [])[:TAGS_MAX]:
            t = str(t).strip()
            if t:
                hashtags.append(t if t.startswith("#") else f"#{t}")
        lines = [hook]
        if body:
            lines.append(body)
        if hashtags:
            lines.append(" ".join(hashtags))
        return "\n".join(lines)
