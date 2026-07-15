"""Stylist：依模板文案語氣重寫標題；任何失敗回 None、不擋包裝。"""
from backend.catalog.ai_templates import AiTemplate, CaptionSpec
from backend.llm.agents.stylist import Stylist
from backend.llm.client import FakeLLM

TPL = AiTemplate(id="x", name="x", tagline="", angles=[],
                 look_filter="color-01-vivid", look_rhythm=None,
                 caption=CaptionSpec(fx_family="jinju", fx_id="jinju-01-fade",
                                     fill="#fff", stroke=None, position="lower-center", size="M"),
                 copy_tone="溫柔、留白", pacing="慢")


class _Boom:
    def complete_json(self, system, user):
        raise RuntimeError("gateway down")


def test_returns_new_title():
    llm = FakeLLM([{"title": "深夜的一句真心話"}])
    assert Stylist(llm).restyle_title(TPL, "原標題", "逐字稿…") == "深夜的一句真心話"
    system, user = llm.calls[0]
    assert "溫柔、留白" in user and "原標題" in user


def test_same_or_empty_title_returns_none():
    assert Stylist(FakeLLM([{"title": "原標題"}])).restyle_title(TPL, "原標題", "") is None
    assert Stylist(FakeLLM([{"title": "  "}])).restyle_title(TPL, "原標題", "") is None


def test_llm_error_returns_none():
    assert Stylist(_Boom()).restyle_title(TPL, "原標題", "") is None
