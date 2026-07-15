"""卡司推斷 agent：讀逐字稿 + 留言熱門詞，推「這場有幾個人、各叫什麼」。

沿用 Agent（complete_json + 單次重試）。名字優先從留言的稱呼與送禮對象交叉推斷；
逐字稿給脈絡。任何失敗 → 降級成單人不明（FALLBACK_CAST），不擋後續流程。
"""

from __future__ import annotations

from collections.abc import Sequence

from backend.asr.models import AnnotatedTranscript
from backend.ingest.events import AudienceEvent
from backend.llm.agents.base import Agent
from backend.planning.cast import FALLBACK_CAST, Cast, chat_digest, parse_cast

MAX_TRANSCRIPT_CHARS = 6000

CAST_SYSTEM = """你是台灣直播的內容分析員。你會收到一場直播的主播逐字稿與觀眾留言熱門詞，
要判斷「這場鏡頭前有幾個人、各叫什麼」。

判斷原則：
1. 卡司＝鏡頭前的主播／來賓／表演者。**留言的觀眾不是卡司**，不要把留言者的暱稱當成員。
2. 名字優先靠交叉證據：觀眾怎麼稱呼（留言反覆出現的人名）、送禮對象（「送…禮物『某某』」裡的某某）、
   主播自述或彼此稱呼（逐字稿裡「我是…」「旁邊這位是…」）。
3. 抓不準的名字寧可少列或標 role=unknown，不要硬掰或把觀眾湊進來。
4. 每位卡司附一句佐證（引一句逐字稿或一則留言），沒有佐證的人別列。
5. count 是你判斷鏡頭前的人數（可以比列出的名字多——有人露臉但沒被叫到名字）。

回傳嚴格 JSON（繁體中文）：
{"count": 人數,
 "people": [{"name": "主要名字", "aliases": ["其他稱呼"], "role": "host"或"guest"或"unknown", "evidence": "佐證"}]}"""


class CastScout(Agent):
    system = CAST_SYSTEM

    def identify(
        self,
        transcript: AnnotatedTranscript,
        events: Sequence[AudienceEvent] = (),
    ) -> Cast:
        body = transcript.excerpt(0.0, float("inf"))[:MAX_TRANSCRIPT_CHARS] or "（無逐字稿）"
        digest = chat_digest(events)
        user = (
            f"== 主播逐字稿 ==\n{body}\n\n"
            f"== 觀眾留言熱門詞（×次數）==\n{digest}"
        )
        try:
            result = self.ask(user)
        except Exception:  # noqa: BLE001 — LLM/gateway 失敗一律降級，不擋流程
            return FALLBACK_CAST
        return parse_cast(result)
