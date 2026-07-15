from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.planning.cast import (
    FALLBACK_CAST,
    Cast,
    Person,
    chat_digest,
    parse_cast,
)


def _chat(text, ms=0):
    return AudienceEvent(event_id=f"e{ms}-{text}", at_ms=ms, kind=AudienceEventKind.CHAT, text=text)


# ── chat_digest ────────────────────────────────────────────────
def test_chat_digest_orders_by_frequency():
    events = (
        [_chat("韋綸", i) for i in range(5)]
        + [_chat("好聽", 100 + i) for i in range(2)]
        + [_chat("哈囉", 200)]
    )
    digest = chat_digest(events)
    lines = digest.splitlines()
    assert lines[0] == "×5 韋綸"  # 最高頻在最前
    assert "×2 好聽" in digest
    assert "×1 哈囉" in digest


def test_chat_digest_empty_when_no_chat():
    assert chat_digest([]) == "（無留言）"


def test_chat_digest_ignores_blank_text():
    assert chat_digest([_chat("   "), _chat("")]) == "（無留言）"


# ── parse_cast ─────────────────────────────────────────────────
def test_parse_cast_reads_people():
    cast = parse_cast(
        {
            "count": 2,
            "people": [
                {"name": "黃韋綸", "aliases": ["韋綸"], "role": "host", "evidence": "留言喊韋綸"},
                {"name": "緯謙", "role": "guest", "evidence": "送禮給緯謙"},
            ],
        }
    )
    assert cast.count == 2
    assert [p.name for p in cast.people] == ["黃韋綸", "緯謙"]
    assert cast.people[0].aliases == ["韋綸"]
    assert cast.people[0].role == "host"
    assert cast.people[1].role == "guest"


def test_parse_cast_empty_people_falls_back():
    assert parse_cast({"count": 3, "people": []}) == FALLBACK_CAST
    assert parse_cast({"count": 3}) == FALLBACK_CAST
    assert parse_cast({}) == FALLBACK_CAST


def test_parse_cast_dedupes_names():
    cast = parse_cast(
        {"people": [{"name": "韋綸"}, {"name": "韋綸"}, {"name": "  "}]}
    )
    assert [p.name for p in cast.people] == ["韋綸"]


def test_parse_cast_bad_role_becomes_unknown():
    cast = parse_cast({"people": [{"name": "某人", "role": "超級主播"}]})
    assert cast.people[0].role == "unknown"


def test_parse_cast_count_is_at_least_named_people():
    """LLM 低報 count（說 1 但點名 2）→ count 補到 named 人數。"""
    cast = parse_cast({"count": 1, "people": [{"name": "A"}, {"name": "B"}]})
    assert cast.count == 2


def test_fallback_cast_is_single_unknown_host():
    assert FALLBACK_CAST.count == 1
    assert len(FALLBACK_CAST.people) == 1
    assert FALLBACK_CAST.people[0].role == "host"
