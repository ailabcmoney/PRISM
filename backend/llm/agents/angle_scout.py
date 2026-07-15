"""切角建議 agent：讀全稿＋聊天熱點，提案 3 個互斥切角，各綁一支 dcut 模板。

驗證與降級在 planning/angles.parse_angles（LLM 只給建議、規則層把關）。
"""
from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.catalog.ai_templates import load_ai_templates
from backend.llm.agents.base import Agent
from backend.planning.angles import Angle, clamp_transcript, parse_angles, preset_angles

SYSTEM = """你是短影音選題企劃。你會收到一場直播的逐字稿（帶時間戳）、聊天室熱點區間、已生成過的精華片主題、排除清單、以及可用的風格模板清單。
提案 3 個「切角」——這場最值得剪成短影音的三種不同看法。規則：
1. 三個切角必須互斥：各自回答「這場哪裡最值得看」的不同答案，主題不可重疊。
2. 避開「已生成主題」與「排除清單」，提出新的看法。
3. name：切角名，2~10 字，像企劃標題（例：南北粽戰爭、深夜真心話）。
4. brief：一句「這個切角要挑什麼段落」的選段準則（不是劇情總結），40 字以內。
5. style 五選一：funny（好笑）/touching（溫馨感人）/music（唱歌音樂）/theme（主題閒聊、知識、觀點）/hype（高能、誇張、不可思議）。
6. template_id：從模板清單挑一支最貼這個切角氛圍的。
回傳 JSON：{"angles":[{"name":"...","brief":"...","style":"...","template_id":"..."},{...},{...}]}"""


def _template_menu() -> str:
    return "\n".join(
        f"- {t.id}｜{t.name}｜切角：{'/'.join(t.angles)}｜{t.tagline}" for t in load_ai_templates()
    )


class AngleScout(Agent):
    system = SYSTEM

    def suggest(
        self,
        transcript: AnnotatedTranscript,
        duration_sec: float,
        existing_titles: list[str],
        hotspots: list[str],
        exclude: set[str],
    ) -> list[Angle]:
        full = clamp_transcript(transcript.excerpt(0.0, duration_sec))
        user = (
            f"已生成主題：{'、'.join(t for t in existing_titles if t) or '（無）'}\n"
            f"排除清單：{'、'.join(sorted(exclude)) or '（無）'}\n"
            f"聊天室熱點：\n{chr(10).join(hotspots) or '（無）'}\n\n"
            f"可用模板：\n{_template_menu()}\n\n"
            f"逐字稿：\n{full}"
        )
        try:
            result = self.ask(user)
        except Exception:  # noqa: BLE001 — 提案失敗降級預設三角，流程照走
            return [a for a in preset_angles() if a.name not in exclude][:3]
        return parse_angles(result, exclude)
