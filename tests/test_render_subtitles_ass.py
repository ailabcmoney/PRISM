from backend.domain.clip import TextItem, TextSpan, TextSpanStyle, TextStyle
from backend.render.subtitles_ass import build_ass_text, hex_to_ass_color


def _sub(id, start, end, text, x=50.0, y=85.0, template=None, spans=None, style=None):
    return TextItem(id=id, kind="text", start=start, end=end, text=text, x=x, y=y,
                    style=style or TextStyle(template_id=template),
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
    item = _sub("a", 0.0, 2.0, "這句超扯的", spans=[TextSpan(start=2, length=2, style=TextSpanStyle(color="#ffd93d"))])
    path, _ = build_ass_text([item], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "\\c&H3dd9ff" in body     # 「超扯」被上色
    assert "\\c&Hffffff" in body     # 其餘字回到 base（預設白）而非靠 {\r}


def test_base_color_applies_to_whole_line(tmp_path):
    # 整句用 item.style.color 設紅（前端「顏色」控制項）→ 成品每段都帶紅色 \c，不再渲成白字
    item = _sub("a", 0.0, 2.0, "整句紅字", style=TextStyle(color="#ff0000"))
    body = build_ass_text([item], tmp_path / "s.ass")[0].read_text(encoding="utf-8")
    assert "\\c&H0000ff" in body     # #ff0000 → ASS BGR &H0000ff
    assert "\\c&Hffffff" not in body  # 沒有殘留白字段


def test_stroke_overrides_outline_only_when_set(tmp_path):
    styled = _sub("a", 0.0, 2.0, "描邊", style=TextStyle(color="#ffffff", stroke_width=4, stroke_color="#ff0000"))
    body = build_ass_text([styled], tmp_path / "s.ass")[0].read_text(encoding="utf-8")
    assert "\\3c&H0000ff" in body and "\\bord4" in body
    # 沒設 stroke（預設 stroke_width=0）→ 不覆蓋描邊，沿用 Style 既有 Outline
    plain = _sub("b", 0.0, 2.0, "無描邊")
    assert "\\bord" not in build_ass_text([plain], tmp_path / "p.ass")[0].read_text(encoding="utf-8")


def test_font_size_and_scale_fold_into_fs(tmp_path):
    # 前端對整塊做 transform: scale → 折進 \fs：fontSize 100 * scale 150% = 150
    item = _sub("a", 0.0, 2.0, "大字", style=TextStyle(font_size=100, scale=150.0))
    body = build_ass_text([item], tmp_path / "s.ass")[0].read_text(encoding="utf-8")
    assert "\\fs150" in body


def test_weight_style_toggles_are_emitted(tmp_path):
    on = _sub("a", 0.0, 2.0, "強調", style=TextStyle(bold=True, italic=True, strikethrough=True))
    body_on = build_ass_text([on], tmp_path / "on.ass")[0].read_text(encoding="utf-8")
    assert "\\b1" in body_on and "\\i1" in body_on and "\\s1" in body_on
    # 預設（bold/italic/strikethrough 皆 False）→ 明確關掉，不吃 Style 的永遠粗體
    off = _sub("b", 0.0, 2.0, "一般")
    body_off = build_ass_text([off], tmp_path / "off.ass")[0].read_text(encoding="utf-8")
    assert "\\b0" in body_off and "\\i0" in body_off and "\\s0" in body_off


def test_shadow_toggle_off_disables_shadow(tmp_path):
    off = _sub("a", 0.0, 2.0, "無影", style=TextStyle(shadow=False))
    assert "\\shad0" in build_ass_text([off], tmp_path / "off.ass")[0].read_text(encoding="utf-8")
    on = _sub("b", 0.0, 2.0, "有影", style=TextStyle(shadow=True))
    assert "\\shad0" not in build_ass_text([on], tmp_path / "on.ass")[0].read_text(encoding="utf-8")


def test_background_draws_opaque_box(tmp_path):
    item = _sub("a", 0.0, 2.0, "底色字", style=TextStyle(color="#ffffff", background="#000000"))
    path = build_ass_text([item], tmp_path / "s.ass")[0]
    body = path.read_text(encoding="utf-8")
    assert "Style: Box," in body                     # BorderStyle=3 opaque-box style defined
    assert ",Box,,0,0,0,," in body                   # the event uses it
    assert "\\3c&H000000" in body and "\\bord" in body  # box colour + padding
    assert "\\c&Hffffff" in body                      # text fill still on top


def test_no_background_uses_plain_style(tmp_path):
    body = build_ass_text([_sub("a", 0.0, 2.0, "無底色")], tmp_path / "s.ass")[0].read_text(encoding="utf-8")
    assert ",Sub,," in body and ",Box,," not in body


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


def test_long_subtitle_wraps_within_width(tmp_path):
    # 30 個全形字、Sub 字級 60 → 每行約 15 字 → 斷成兩行
    path, _ = build_ass_text([_sub("a", 0.0, 2.0, "扯" * 30)], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "\\N" in body
    assert "扯" * 16 not in body  # 沒有任何一行超過 ~15 個全形字


def test_spans_survive_wrapping(tmp_path):
    text = "超" * 20 + "扯" * 10  # 30 字
    item = _sub("a", 0.0, 2.0, text, spans=[TextSpan(start=0, length=2, style=TextSpanStyle(color="#ffd93d"))])
    path, _ = build_ass_text([item], tmp_path / "s.ass")
    body = path.read_text(encoding="utf-8")
    assert "\\N" in body
    assert "\\c&H3dd9ff" in body  # 上色沒被斷行破壞


def test_short_subtitle_does_not_wrap(tmp_path):
    path, _ = build_ass_text([_sub("a", 0.0, 2.0, "哈囉超扯")], tmp_path / "s.ass")
    assert "\\N" not in path.read_text(encoding="utf-8")
