import pytest

from backend.asr.models import AnnotatedTranscript, TranscriptSegment
from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.llm.agents.cast_scout import CAST_SYSTEM, CastScout
from backend.llm.client import FakeLLM
from backend.planning.cast import FALLBACK_CAST

TRANSCRIPT = AnnotatedTranscript(
    segments=[
        TranscriptSegment(start=0.0, end=4.0, speaker="主播", text="大家好我是韋綸"),
        TranscriptSegment(start=4.0, end=8.0, speaker="主播", text="旁邊這位是緯謙"),
    ]
)
EVENTS = [
    AudienceEvent(event_id="c1", at_ms=1000, kind=AudienceEventKind.CHAT, text="韋綸唱歌好聽"),
    AudienceEvent(
        event_id="c2", at_ms=2000, kind=AudienceEventKind.CHAT,
        text="送男神專屬禮物『黃韋綸超棒的』",
    ),
]


def test_identify_parses_cast_from_llm():
    llm = FakeLLM(
        [
            {
                "count": 2,
                "people": [
                    {"name": "黃韋綸", "aliases": ["韋綸"], "role": "host", "evidence": "自述我是韋綸"},
                    {"name": "緯謙", "role": "guest", "evidence": "主播介紹旁邊是緯謙"},
                ],
            }
        ]
    )
    cast = CastScout(llm).identify(TRANSCRIPT, EVENTS)
    assert cast.count == 2
    assert [p.name for p in cast.people] == ["黃韋綸", "緯謙"]


def test_identify_falls_back_when_llm_errors():
    class _Boom(FakeLLM):
        def complete_json(self, system, user):
            raise RuntimeError("gateway down")

    cast = CastScout(_Boom([])).identify(TRANSCRIPT, EVENTS)
    assert cast == FALLBACK_CAST


def test_identify_works_without_events():
    llm = FakeLLM([{"count": 1, "people": [{"name": "韋綸", "role": "host"}]}])
    cast = CastScout(llm).identify(TRANSCRIPT)
    assert [p.name for p in cast.people] == ["韋綸"]


def test_prompt_excludes_viewers_from_cast():
    """卡司是鏡頭前的人，不是留言的觀眾——prompt 要講清楚，不然會把留言者當成員。"""
    assert "觀眾" in CAST_SYSTEM
    assert "JSON" in CAST_SYSTEM
