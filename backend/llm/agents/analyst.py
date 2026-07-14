"""內容型訊號 agent：LLM 通讀逐字稿找「本質上有趣」的段落。

搬自 Anri 的 backend/agents/analyst.py。prompt 是資產，照抄；只改 import 來源。
"""

from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.base import Agent
from backend.signals.models import CandidateWindow, SignalEvidence

CHUNK_CHARS = 8000
MIN_SCORE = 6  # 閒聊型直播候選過稀，放寬讓 Director 有料可挑（最終品質仍由閘門把關）


class Analyst(Agent):
    system = """你是直播精華選材專家。你會讀到一段帶時間戳的直播逐字稿，格式為每行「[起秒-迄秒] 說話人: 內容」。
找出「本質上有趣、可獨立成短影音」的段落。打分（1–10）的品味標準：
- 完整事件優先：有起因→過程→結果的完整事件弧，遠勝於零碎的單一反應或情緒點。標 start/end 時把整個事件涵蓋進來，不要只標爆點那幾秒。
- 話題度與資訊增量：觀眾看完能學到東西、能拿去討論或轉述的段落（例如算機率、給觀點、爆料、實用知識）給高分；純閒聊氛圍給低分。
- 自成一體：不依賴前文、光看這段就知道在講什麼的段落給高分。
只選真的有料的段落，寧缺勿濫。回傳 JSON：
{"segments": [{"start": 起秒, "end": 迄秒, "topic": "段落主題", "score": 1到10的整數, "reason": "為什麼值得剪"}]}
沒有值得剪的段落就回傳 {"segments": []}。start/end 必須落在逐字稿實際時間範圍內。"""

    def analyze(self, transcript: AnnotatedTranscript) -> list[CandidateWindow]:
        if not transcript.segments:
            return []
        full = transcript.excerpt(0, transcript.segments[-1].end)
        lines = full.split("\n")
        chunks: list[str] = []
        buf = ""
        for line in lines:
            if buf and len(buf) + 1 + len(line) > CHUNK_CHARS:
                chunks.append(buf)
                buf = line
            else:
                buf = f"{buf}\n{line}" if buf else line
        if buf:
            chunks.append(buf)
        windows = []
        for chunk in chunks:
            result = self.ask(chunk)
            for seg in result.get("segments", []):
                try:
                    score = int(seg["score"])
                    if score < MIN_SCORE:
                        continue
                    windows.append(
                        CandidateWindow(
                            start=float(seg["start"]),
                            end=float(seg["end"]),
                            score=float(score),
                            evidence=[
                                SignalEvidence(
                                    signal="content_llm",
                                    detail=f"{seg.get('topic', '')}：{seg.get('reason', '')}",
                                )
                            ],
                        )
                    )
                except (KeyError, ValueError, TypeError):
                    continue  # LLM 偶發格式錯誤，跳過該筆
        return windows
