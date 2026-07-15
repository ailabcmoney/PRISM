"""端到端：假的 LLM + 真的逐字稿 → 真的多軌 Clip。

不打網路、不跑 ASR —— 驗的是「串起來會不會斷」，以及產出的 Clip 是否合法。
真的打 gateway 的驗證在 scripts/analyse.py 手動做。

FakeLLM 的回應順序必須跟 pipeline 的呼叫順序一致：
    Analyst → SongScout → Director（每個候選視窗一次）→ Reviewer（每個 plan 一次）

而且 JSON key 必須跟 agent 的 prompt 一致（Analyst 是 "segments"、SongScout 是
"singing"、Reviewer 是 passed/issues/notes）——猜錯的話 agent 會拿到空結果，
測試看起來會過但什麼都沒驗到。

注意：log=None 時反應型訊號是空的，所以候選視窗只能由 Analyst 提供。Analyst 必須
回一個真的區間，Director 才有東西可導。
"""

import json
from pathlib import Path

import pytest

from backend.asr.models import AnnotatedTranscript
from backend.domain.clip import Clip
from backend.llm.client import FakeLLM
from backend.pipeline import analyse

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


@pytest.fixture
def transcript() -> AnnotatedTranscript:
    return AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


def _analyst_window(transcript: AnnotatedTranscript) -> dict:
    """回一個落在真實語句邊界上、長度合法（15–120s）的內容型候選。"""
    lo, hi = transcript.segments[20], transcript.segments[30]
    return {
        "segments": [
            {
                "start": lo.start,
                "end": hi.end,
                "topic": "測試主題",
                "score": 8,
                "reason": "測試用完整段落",
            }
        ]
    }


def test_pipeline_produces_a_valid_multitrack_clip(transcript):
    lo = transcript.segments[20]

    llm = FakeLLM(
        [
            _analyst_window(transcript),  # Analyst：一個內容型候選
            {"singing": []},  # SongScout：沒在唱歌
            {  # Director
                "usable": True,
                "segments": [
                    {"start": lo.start, "end": transcript.segments[30].end}
                ],
                "clip_type": "retention",
                "style": "funny",
                "title": "測試標題",
                "hashtags": ["#test"],
                "reason": "測試",
                "highlight_words": [lo.text[:2]],
                "overlay_cues": [
                    {"t": 1.0, "kind": "effect", "asset": "vfx-shake", "duration": 2.0}
                ],
            },
            {"passed": True, "issues": [], "notes": "ok"},  # Reviewer
        ]
    )

    clips = analyse(
        video=Path("unused.mp4"),
        log=None,
        duration_sec=transcript.segments[-1].end,
        session_id="sess1",
        llm=llm,
        transcript=transcript,
    )

    assert len(clips) == 1
    clip = clips[0]

    # 產出的 Clip 必須能通過 domain 的驗證（round-trip）
    Clip.model_validate(json.loads(clip.model_dump_json(by_alias=True)))

    assert clip.program_duration() > 0
    assert [t.kind for t in clip.tracks] == ["text", "text", "text", "sticker", "vfx", "filter"]
    by_id = {t.id: t for t in clip.tracks}
    assert by_id["tr-headline"].items[0].text == "測試標題"  # 標題自成一軌
    assert len(by_id["tr-caption"].items) >= 1  # 字幕自成一軌
    assert by_id["tr-vfx"].items[0].effect_id == "vfx-shake"  # 特效 overlay cue


def test_rejected_plan_produces_no_clip(transcript):
    """Reviewer 退件 → 不產出 clip。"""
    lo = transcript.segments[20]

    llm = FakeLLM(
        [
            _analyst_window(transcript),
            {"singing": []},
            {
                "usable": True,
                "segments": [{"start": lo.start, "end": transcript.segments[30].end}],
                "clip_type": "retention",
                "style": "funny",
                "title": "會被退件",
                "hashtags": [],
                "reason": "",
                "highlight_words": [],
                "overlay_cues": [],
            },
            {"passed": False, "issues": ["有個資風險"], "notes": ""},
        ]
    )

    clips = analyse(
        video=Path("x.mp4"),
        log=None,
        duration_sec=transcript.segments[-1].end,
        session_id="s",
        llm=llm,
        transcript=transcript,
    )
    assert clips == []
