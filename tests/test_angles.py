"""Angle 驗證層：非法收斂、exclude 過濾、不足補預設、超長截斷。"""
from backend.planning.angles import Angle, clamp_transcript, parse_angles, preset_angles


def _raw(name="南北粽戰爭", style="funny", template_id="meme-boom"):
    return {"name": name, "brief": "挑立場衝突的段落", "style": style, "template_id": template_id}


def test_parses_three_angles():
    out = parse_angles({"angles": [_raw("A"), _raw("B"), _raw("C"), _raw("D")]})
    assert [a.name for a in out] == ["A", "B", "C"]
    assert all(a.id.startswith("angle-") for a in out)


def test_illegal_style_and_template_fall_back():
    out = parse_angles({"angles": [_raw(style="dramatic", template_id="nope")]})
    a = out[0]
    assert a.style == "theme"
    assert a.template_id == "knowledge-editorial"  # theme 的預設模板


def test_exclude_and_shortfall_fill_with_presets():
    out = parse_angles({"angles": [_raw("已看過")]}, exclude={"已看過"})
    assert len(out) == 3
    assert {a.name for a in out} <= {p.name for p in preset_angles()}


def test_garbage_returns_presets():
    assert len(parse_angles({})) == 3
    assert len(parse_angles({"angles": "not-a-list"})) == 3


def test_name_brief_truncated():
    out = parse_angles({"angles": [_raw(name="超" * 30)]})
    assert len(out[0].name) == 20


def test_clamp_transcript_keeps_head_and_tail():
    text = "頭" * 5000 + "尾" * 5000
    clamped = clamp_transcript(text)
    assert len(clamped) < 9000
    assert clamped.startswith("頭") and clamped.endswith("尾") and "（中略）" in clamped
