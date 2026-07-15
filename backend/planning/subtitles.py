"""逐字稿 → 逐句可編輯的字幕 TextItem。

兩個要點：

1. **只保留被剪進去的句子**，並把時間從來源座標換算到成品座標。
   換算用 domain 的 build_spans / source_to_program（唯一真相來源）。

2. **字幕一律是純文字（templateId=None）**，不用花字模板。
   因為有模板時 spans（重點字）會失效（設計 §8.2）—— 而重點字正是字幕的重點。
   花字模板只用在標題（to_clip.plan_to_clip）。
"""

from __future__ import annotations

from backend.asr.models import AnnotatedTranscript
from backend.domain.clip import TextItem, TextSpan, TextSpanStyle, TextStyle, VideoSegment
from backend.domain.timeline import build_spans, source_to_program

SUBTITLE_Y = 85.0  # 畫面下方（0..100，中心點）
SUBTITLE_X = 50.0
SUBTITLE_FONT_SIZE = 52
HIGHLIGHT_COLOR = "#ffd93d"  # 重點字的預設色（暖黃，深色影片上讀得到）


def find_spans(text: str, words: list[str]) -> list[TextSpan]:
    """在字幕文字中找出重點詞的字元範圍。

    長詞優先，且已標記的區段不重複標 —— 否則「笑死」與「笑」會產生巢狀標記。
    """
    spans: list[TextSpan] = []
    taken = [False] * len(text)

    for word in sorted({w for w in words if w}, key=len, reverse=True):
        start = 0
        while (idx := text.find(word, start)) != -1:
            end = idx + len(word)
            if not any(taken[idx:end]):
                spans.append(
                    TextSpan(start=idx, length=len(word), style=TextSpanStyle(color=HIGHLIGHT_COLOR))
                )
                for i in range(idx, end):
                    taken[i] = True
            start = idx + 1

    return sorted(spans, key=lambda s: s.start)


def derive_subtitle_items(
    transcript: AnnotatedTranscript,
    segments: list[VideoSegment],
    highlight_words: list[str],
) -> list[TextItem]:
    """逐字稿 → 字幕 TextItem（成品時間軸）。"""
    spans_map = build_spans(segments)
    items: list[TextItem] = []

    for i, line in enumerate(transcript.segments):
        prog_start = source_to_program(spans_map, line.start)
        if prog_start is None:
            continue  # 這句沒被剪進去

        # 句尾可能落在段落之外（被切斷），夾到該段落的結尾
        prog_end = source_to_program(spans_map, line.end)
        if prog_end is None or prog_end <= prog_start:
            span = next(s for s in spans_map if s.src_start <= line.start < s.src_end)
            prog_end = span.prog_end

        start, end = round(prog_start, 2), round(prog_end, 2)
        if end <= start:
            continue  # 退化成零長度的行（極短的辨識碎片），跳過避免 domain 驗證失敗

        items.append(
            TextItem(
                id=f"sub{i}",
                kind="text",
                start=start,
                end=end,
                text=line.text,
                x=SUBTITLE_X,
                y=SUBTITLE_Y,
                style=TextStyle(template_id=None, font_size=SUBTITLE_FONT_SIZE),
                spans=find_spans(line.text, highlight_words),
            )
        )

    return items
