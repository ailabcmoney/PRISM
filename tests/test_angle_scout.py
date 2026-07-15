"""AngleScout：讀全稿+熱點提案 3 切角；LLM 掛 → 預設三角。"""
from pathlib import Path

import pytest

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.angle_scout import AngleScout
from backend.llm.client import FakeLLM

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"


@pytest.fixture
def transcript() -> AnnotatedTranscript:
    return AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


class _Boom:
    def complete_json(self, system, user):
        raise RuntimeError("down")


def test_suggests_three_angles(transcript):
    llm = FakeLLM([{"angles": [
        {"name": "南北大戰", "brief": "挑衝突", "style": "funny", "template_id": "meme-boom"},
        {"name": "深夜電台", "brief": "挑真心話", "style": "touching", "template_id": "night-radio"},
        {"name": "神操作", "brief": "挑高能", "style": "hype", "template_id": "highlight-burn"},
    ]}])
    duration = transcript.segments[-1].end
    out = AngleScout(llm).suggest(transcript, duration, ["舊主題"], ["[10-20s] 聊天爆量"], set())
    assert [a.name for a in out] == ["南北大戰", "深夜電台", "神操作"]
    _system, user = llm.calls[0]
    assert "舊主題" in user and "[10-20s] 聊天爆量" in user
    assert "meme-boom" in user  # 模板選單有進 prompt


def test_llm_failure_returns_presets(transcript):
    duration = transcript.segments[-1].end
    out = AngleScout(_Boom()).suggest(transcript, duration, [], [], {"玩梗"})
    assert len(out) == 2  # 預設三角剔掉 exclude 的「玩梗」
    assert {a.name for a in out} == {"名場面", "圈粉"}
