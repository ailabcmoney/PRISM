from backend.domain.clip import VideoSegment
from backend.render.concat import plan_transitions, segment_cut_cmd


def _seg(i, s, e, trans=None):
    return VideoSegment(id=f"s{i}", src_start=s, src_end=e, transition_out=trans)


def test_cut_cmd_uses_input_seek_and_duration():
    cmd = segment_cut_cmd("src.mp4", _seg(0, 10.0, 18.0), "out.mp4", fade_in=False, fade_out=False)
    assert cmd[:2] == ["ffmpeg", "-y"]
    assert "-ss" in cmd and "10.0" in cmd
    assert "-t" in cmd and "8.0" in cmd  # srcEnd - srcStart
    assert cmd[-1] == "out.mp4"


def test_cut_cmd_adds_fade_when_requested():
    cmd = segment_cut_cmd("s.mp4", _seg(0, 0.0, 10.0), "o.mp4", fade_in=True, fade_out=True)
    vf = cmd[cmd.index("-vf") + 1]
    assert "fade=t=in" in vf and "fade=t=out" in vf


def test_hard_cut_has_no_fade():
    """transitionOut=None → 硬切，段落之間不 fade。"""
    fades, warns = plan_transitions([_seg(0, 0, 10, None), _seg(1, 20, 30, None)])
    assert fades == [(False, False), (False, False)]
    assert warns == []


def test_fade_transition():
    """淡入淡出：前段尾 fade_out + 後段頭 fade_in。"""
    fades, warns = plan_transitions([_seg(0, 0, 10, "淡入淡出"), _seg(1, 20, 30, None)])
    assert fades[0][1] is True  # 第一段 fade_out
    assert fades[1][0] is True  # 第二段 fade_in
    assert warns == []


def test_push_transition_degrades_to_fade_with_warning():
    """推移／縮放 → 降級為淡入淡出並回 warning（設計 §8.2，xfade 會吃時間破壞不變量）。"""
    fades, warns = plan_transitions([_seg(0, 0, 10, "推移"), _seg(1, 20, 30, None)])
    assert fades[0][1] is True  # 仍 fade（降級）
    assert any("推移" in w or "降級" in w for w in warns)
