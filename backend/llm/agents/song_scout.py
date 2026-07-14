"""唱歌偵測 agent：LLM 讀逐字稿找出主播在唱歌的區間，並猜歌名/段落。

搬自 Anri 的 backend/agents/song_scout.py。prompt 是資產（「ASR 對唱歌辨識差正是線索」
這個洞見是核心），照抄；只改 import 來源。

為什麼不做音訊分析：純自相關音高估計器分不出「人在唱歌」與「背景音樂在播」——
週期性無法區分人聲與伴奏（實測分離度最高 4.3%）。逐字稿是目前唯一可靠的
「這裡有人在發聲、且發的是什麼內容」的證據來源。
"""

from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.base import Agent

CHUNK_CHARS = 8000

SYSTEM = """你是直播內容分析專家，專門從語音辨識（ASR）逐字稿中辨認「主播正在唱歌」的段落。

你會讀到一段帶時間戳的直播逐字稿，格式為每行「[起秒-迄秒] 說話人: 內容」。

## 如何辨認唱歌（ASR 對唱歌的辨識很差，這正是線索）
- 歌詞被拉長的母音打散、子音被吃掉 → 出現大量同音錯字、意義不通的破碎短句
- 同一組句子在短時間內重複出現（副歌）
- 句子有明顯的韻腳、對仗、或不像口語的書面化措辭
- 語句之間的節奏規律（每行時長相近），不像聊天的長短不一
- 內容脫離前後對話脈絡（突然冒出跟聊天無關的抒情句子）

## 絕對不要誤判的情況（非常重要）
- 純聊天、講故事、回應留言、玩遊戲 → **不是唱歌**
- 主播只是提到歌名、聊到某首歌、說「我等下唱歌」 → **不是唱歌**
- ASR 有錯字不代表在唱歌——聊天的逐字稿也會有錯字
- **寧可漏掉，也不要誤判。** 這個直播沒有人在唱歌是完全正常的情況，
  沒有唱歌段落就回傳空陣列。多數直播都是聊天，不要為了交差硬找。

## 欄位規則
- start/end：唱歌區間的起訖秒數，必須落在逐字稿實際出現的時間範圍內。至少 15 秒。
- confidence：你對「這段真的在唱歌」的信心（0.0–1.0）。低於 0.6 就不要回傳這一段。
- song / artist：猜測的歌名與歌手。**猜不出來就填 null，不要硬猜**——猜錯的歌名比沒有歌名更糟。
- song_confidence：你對「是這首歌」的信心（0.0–1.0）。低於 0.5 時 song 與 artist 一律填 null。
- section："主歌" / "副歌" / "bridge" 三選一；判斷不出來填 null。副歌通常歌詞重複、情緒最強。
- catchy：這段是否抓耳、適合剪成短影音（0.0–1.0）。副歌、情緒強烈、歌詞好記的給高分。
- lyric_evidence：你據以判斷的逐字稿原文片段（直接引用，讓人能核對）。
- reason：繁體中文說明你的判斷依據。

回傳 JSON：
{"singing": [{"start": 秒, "end": 秒, "confidence": 0.0到1.0,
              "song": "歌名"或null, "artist": "歌手"或null, "song_confidence": 0.0到1.0,
              "section": "副歌"或null, "catchy": 0.0到1.0,
              "lyric_evidence": "...", "reason": "..."}]}
沒有唱歌段落就回傳 {"singing": []}。"""

MIN_CONFIDENCE = 0.6
MIN_SONG_CONFIDENCE = 0.5
MIN_LEN = 15.0


class SongScout(Agent):
    system = SYSTEM

    def scout(self, transcript: AnnotatedTranscript) -> list[dict]:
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

        out: list[dict] = []
        for chunk in chunks:
            try:
                result = self.ask(chunk)
            except Exception:
                continue  # 單塊失敗不該讓整條產線掛掉
            for s in result.get("singing", []):
                try:
                    conf = float(s.get("confidence") or 0.0)
                    start, end = float(s["start"]), float(s["end"])
                    if conf < MIN_CONFIDENCE or end - start < MIN_LEN:
                        continue
                    song_conf = float(s.get("song_confidence") or 0.0)
                    song = s.get("song") if song_conf >= MIN_SONG_CONFIDENCE else None
                    artist = s.get("artist") if song_conf >= MIN_SONG_CONFIDENCE else None
                    out.append(
                        {
                            "start": start,
                            "end": end,
                            "confidence": conf,
                            "song": song,
                            "artist": artist,
                            "song_confidence": song_conf,
                            "section": s.get("section"),
                            "catchy": float(s.get("catchy") or 0.0),
                            "lyric_evidence": str(s.get("lyric_evidence", ""))[:200],
                            "reason": str(s.get("reason", ""))[:300],
                        }
                    )
                except (KeyError, ValueError, TypeError):
                    continue  # LLM 偶發格式錯誤，跳過該筆
        return out
