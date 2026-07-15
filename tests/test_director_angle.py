"""plan_angle：跨全場選段、style 由切角鎖定、synth_window 不觸發唱歌夾界。"""
from pathlib import Path

import pytest

from backend.asr.models import AnnotatedTranscript
from backend.llm.agents.director import Director
from backend.llm.client import FakeLLM
from backend.planning.angles import Angle
from backend.planning.models import ClipPlan
from backend.planning.to_clip import _signal_label
from backend.signals.models import CandidateWindow, SignalEvidence

FIXTURE = Path(__file__).parent / "fixtures" / "transcript_sample.json"

ANGLE = Angle(id="angle-abc123", name="南北粽戰爭", brief="挑立場衝突段落",
              style="hype", template_id="highlight-burn")


@pytest.fixture
def transcript() -> AnnotatedTranscript:
    return AnnotatedTranscript.model_validate_json(FIXTURE.read_text(encoding="utf-8"))


def _director_reply(transcript, style="funny"):
    lo, hi = transcript.segments[20], transcript.segments[30]
    return {"usable": True, "segments": [{"start": lo.start, "end": hi.end}],
            "clip_type": "retention", "style": style, "title": "測試標題",
            "hashtags": ["#t"], "reason": "r", "highlight_words": [], "overlay_cues": []}


def test_plan_angle_locks_style(transcript):
    duration = transcript.segments[-1].end
    llm = FakeLLM([_director_reply(transcript, style="funny")])  # LLM 不聽話回 funny
    plan = Director(llm).plan_angle(transcript, duration, set(), ANGLE, ["[10-20s] 聊天爆量"])
    assert plan is not None
    assert plan.style == "hype"  # 收斂到切角的 style
    assert plan.clip_id == "angle-abc123"
    _system, user = llm.calls[0]
    assert "南北粽戰爭" in user and "挑立場衝突段落" in user


def test_plan_angle_unusable_returns_none(transcript):
    duration = transcript.segments[-1].end
    plan = Director(FakeLLM([{"usable": False}])).plan_angle(transcript, duration, set(), ANGLE, None)
    assert plan is None


def test_signal_label_shows_angle_name():
    window = CandidateWindow(start=0, end=100, score=0,
                             evidence=[SignalEvidence(signal="angle", detail="南北粽戰爭大亂鬥")])
    plan = ClipPlan(clip_id="x", segments=[], clip_type="retention", style="hype",
                    title="t", hashtags=[], reason="", source_window=window)
    assert _signal_label(plan) == "南北粽戰爭大"  # 截 6 字
