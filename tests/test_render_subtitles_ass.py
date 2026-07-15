from backend.domain.clip import TextItem, TextSpan, TextStyle
from backend.render.subtitles_ass import build_ass_text, hex_to_ass_color


def _sub(id, start, end, text, x=50.0, y=85.0, template=None, spans=None):
    return TextItem(id=id, kind="text", start=start, end=end, text=text, x=x, y=y,
                    style=TextStyle(template_id=template),
                    spans=spans or [])


def test_hex_to_ass_reverses_rgb_to_bgr():
    # #RRGGBB=ffd93d → ASS 是 BGR 序 → &HBBGGRR=3dd9ff
    assert hex_to_ass_color("#ffd93d") == "&H3dd9ff"


def test_build_ass_positions_with_pos(tmp_path):
    path, warns = build_ass_text([_sub("a", 0.0, 2.0, "哈囉", x=50.0, y=85.0)], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "\\pos(540,1632)" in body  # x=50%*1080=540, y=85%*1920=1632
    assert "Dialogue:" in body
    assert "0:00:00.00" in body and "0:00:02.00" in body


def test_spans_become_inline_color(tmp_path):
    item = _sub("a", 0.0, 2.0, "這句超扯的", spans=[TextSpan(start=2, length=2, color="#ffd93d")])
    path, _ = build_ass_text([item], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "&H3dd9ff" in body       # 「超扯」被上色
    assert "{\\r}" in body          # 上色後 reset


def test_control_chars_are_escaped(tmp_path):
    item = _sub("a", 0.0, 2.0, "大{括號}與\\反斜線")
    path, _ = build_ass_text([item], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "{括號}" not in body  # 半形大括號會被 libass 當控制碼 → 必須轉義/全形化


def test_fancy_template_degrades_to_plain_with_warning(tmp_path):
    item = _sub("t", 0.0, 3.0, "大標題", template="baofxiao-01-slam")
    path, warns = build_ass_text([item], tmp_path / "s.ass")
    assert path is not None  # 仍以純文字呈現
    assert any("花字" in w or "模板" in w for w in warns)


def test_no_items_returns_none(tmp_path):
    path, warns = build_ass_text([], tmp_path / "s.ass")
    assert path is None
