"""faster-whisper ASR + 標點優先的中文斷句。

斷句演算法搬自 Anri 的 backend/providers/whisper_asr.py:28-65 —— 那是他用真實
直播實跑調出來的：句末標點立刻斷、逗頓標點累積滿 10 字才斷、22 字兜底強制斷、
詞間隔 > 0.6s 斷。這些常數不要憑感覺改。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from backend.asr.models import AnnotatedTranscript, TranscriptSegment

SPEAKER = "主播"

SENTENCE_END = "。！？…!?"  # 立刻斷句
CLAUSE_END = "，、；：,;:"  # 累積滿 MIN_CLAUSE_CHARS 才斷
MIN_CLAUSE_CHARS = 10
MAX_CHARS = 22  # 兜底：whisper 常整段不給標點
MAX_PAUSE = 0.6  # 詞間隔超過就換句
TRIM_TRAILING = "。，、；：,;:"  # 行尾修掉（！？… 保留，那是語氣）


@dataclass(frozen=True)
class Word:
    word: str
    start: float
    end: float


class ASRProvider(Protocol):
    def transcribe(
        self, video: Path, on_progress: Callable[[float, float], None] | None = None
    ) -> AnnotatedTranscript: ...


def split_by_punctuation(words: list[Word]) -> list[TranscriptSegment]:
    """word-level timestamp → 斷好行的逐字稿。純函式。"""
    lines: list[TranscriptSegment] = []
    buf: list[Word] = []

    def buffered() -> str:
        return "".join(w.word for w in buf)

    def flush() -> None:
        if not buf:
            return
        text = buffered().strip().rstrip(TRIM_TRAILING)
        if text:
            lines.append(
                TranscriptSegment(
                    start=round(buf[0].start, 2),
                    end=round(buf[-1].end, 2),
                    speaker=SPEAKER,
                    text=text,
                )
            )
        buf.clear()

    for w in words:
        # 兜底先斷，再把詞放進去 —— 這樣行長才真的不會超過 MAX_CHARS
        if buf and (len(buffered()) + len(w.word) > MAX_CHARS or w.start - buf[-1].end > MAX_PAUSE):
            flush()
        buf.append(w)

        # 只看詞的最後一個字。whisper 的「詞」常自帶尾隨標點（「好，」），
        # 但標點出現在詞中間不算句界。
        tail = w.word.strip()[-1:]
        if tail and (
            tail in SENTENCE_END
            or (tail in CLAUSE_END and len(buffered()) >= MIN_CLAUSE_CHARS)
        ):
            flush()

    flush()
    return lines


class FasterWhisperASR:
    """本機 CPU 轉錄。medium / int8 / beam=5 —— 準度優先（demo 品質）。有快取只付一次首轉。"""

    def __init__(self, model_size: str = "medium", beam_size: int = 5) -> None:
        self.model_size = model_size
        self.beam_size = beam_size

    def transcribe(
        self, video: Path, on_progress: Callable[[float, float], None] | None = None
    ) -> AnnotatedTranscript:
        from faster_whisper import WhisperModel

        model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
        segments, info = model.transcribe(
            str(video),
            language="zh",
            beam_size=self.beam_size,
            vad_filter=True,  # 跳過靜音
            word_timestamps=True,
            initial_prompt="以下是台灣直播主的繁體中文直播內容。",  # 誘導繁體
        )

        words: list[Word] = []
        for seg in segments:
            if seg.words:
                words.extend(Word(word=w.word, start=w.start, end=w.end) for w in seg.words)
            elif seg.text.strip():
                # 偶爾 whisper 給不出詞級時間戳。整段當成一個「詞」，
                # 不然這段話會被靜默丟掉。
                words.append(Word(word=seg.text.strip(), start=seg.start, end=seg.end))
            if on_progress:
                on_progress(seg.end, info.duration)

        return AnnotatedTranscript(segments=split_by_punctuation(words))
