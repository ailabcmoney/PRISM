import subprocess
from pathlib import Path

import pytest

from backend.domain.clip import (
    Clip, FilterItem, StickerItem, TextItem, TextStyle, TextSpan, TextSpanStyle, Track, VfxItem, VideoSegment,
)
from backend.catalog.templates import load_templates
from backend.render.compiler import _recolor_from_template, _text_items, compile_clip
from backend.render.probe import probe_dimensions, probe_duration

TINY = Path(__file__).parent / "fixtures" / "tiny.mp4"


def test_text_items_gathers_all_text_tracks():
    """多軌結構把字幕/標題/花字拆成三條 text 軌，_text_items 必須全收——
    只回第一條的話標題(tr-headline)與花字(tr-fancy)永遠不 render。
    回歸：PR#19 拆三軌後 _text_items 沒跟著改，標題與花字整批不出現。"""
    clip = Clip(
        id="c", session_id="s", title="t",
        segments=[VideoSegment(id="v", src_start=0.0, src_end=1.0)],
        tracks=[
            Track(id="tr-caption", kind="text", items=[
                TextItem(id="sub", kind="text", start=0.0, end=0.5, text="字幕",
                         x=50.0, y=85.0, style=TextStyle(template_id=None), spans=[])]),
            Track(id="tr-headline", kind="text", items=[
                TextItem(id="title", kind="text", start=0.0, end=0.5, text="標題", x=50.0,
                         y=15.0, style=TextStyle(template_id="biaoti-01-namecard"), spans=[])]),
            Track(id="tr-fancy", kind="text", items=[
                TextItem(id="fan0", kind="text", start=0.2, end=0.6, text="花字", x=50.0,
                         y=50.0, style=TextStyle(template_id="baofxiao-01-slam"), spans=[])]),
            Track(id="tr-filter", kind="filter", items=[]),
        ],
    )
    assert [it.id for it in _text_items(clip)] == ["sub", "title", "fan0"]


def _rich_clip():
    # tiny.mp4 是 1s；用兩小段（各 0.4s）湊出成品，掛上四軌各一個 item
    segs = [VideoSegment(id="s0", src_start=0.1, src_end=0.5, transition_out="淡入淡出"),
            VideoSegment(id="s1", src_start=0.5, src_end=0.9)]
    return Clip(id="c1", session_id="sess1", title="測試",
                segments=segs,
                tracks=[
                    Track(id="text", kind="text", items=[
                        TextItem(id="sub", kind="text", start=0.0, end=0.7, text="哈囉超扯",
                                 x=50.0, y=85.0, style=TextStyle(template_id=None),
                                 spans=[TextSpan(start=2, length=2, style=TextSpanStyle(color="#ffd93d"))])]),
                    Track(id="stk", kind="sticker", items=[
                        StickerItem(id="s", kind="sticker", start=0.1, end=0.6,
                                    asset_id="laugh_tears", x=50.0, y=40.0, scale=100.0)]),
                    Track(id="vfx", kind="vfx", items=[
                        VfxItem(id="v", kind="vfx", start=0.2, end=0.5,
                                effect_id="vfx-flash", intensity=100.0)]),
                    Track(id="flt", kind="filter", items=[
                        FilterItem(id="f", kind="filter", start=0.0, end=0.8,
                                   filter_id="color-01-vivid")]),
                ])


def test_compile_produces_a_portrait_mp4(tmp_path):
    out = tmp_path / "out.mp4"
    result = compile_clip(_rich_clip(), TINY, out, tmp_path / "work")
    assert result.output_path.exists()
    assert probe_dimensions(out) == (1080, 1920)
    # 成品時長 ≈ programDuration（0.4 + 0.4 = 0.8）
    assert probe_duration(out) == pytest.approx(0.8, abs=0.2)


def test_unknown_asset_ids_degrade_but_still_render(tmp_path):
    clip = _rich_clip()
    clip.tracks[3].items[0] = FilterItem(id="f", kind="filter", start=0.0, end=0.8,
                                         filter_id="color-does-not-exist")
    out = tmp_path / "out.mp4"
    result = compile_clip(clip, TINY, out, tmp_path / "work")
    assert out.exists()  # 仍出片
    assert any("color-does-not-exist" in w for w in result.warnings)


def _stub_mov(path):
    """產一支極小的透明 qtrle MOV 當假花字（<0.2s，不開 Chrome）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                    "-i", "color=c=red@0.5:s=64x36:d=0.3,format=rgba",
                    "-c:v", "qtrle", str(path)], check=True)
    return path


def _title_clip(spans=None):
    segs = [VideoSegment(id="s0", src_start=0.1, src_end=0.9)]
    return Clip(id="ct", session_id="s", title="測試",
                segments=segs,
                tracks=[Track(id="text", kind="text", items=[
                    TextItem(id="ti", kind="text", start=0.0, end=0.7, text="大標題",
                             x=50.0, y=15.0,
                             style=TextStyle(template_id="biaoti-01-namecard"),
                             spans=spans or [])])])


def test_fancy_title_renders_as_overlay_not_ass(tmp_path):
    stub = _stub_mov(tmp_path / "fx.mov")
    render = lambda tid, text: stub          # 假 renderer：永遠成功
    clip = _title_clip(spans=[TextSpan(start=0, length=2, style=TextSpanStyle(color="#ffd93d"))])
    out = tmp_path / "out.mp4"
    result = compile_clip(clip, TINY, out, tmp_path / "work", fancy_renderer=render)
    assert out.exists()
    # 有 spans + 花字 → spans 失效 warning（設計 §8.2）
    assert any("spans" in w or "重點字" in w for w in result.warnings)
    # ASS 檔要嘛不存在、要嘛不含標題（標題走花字）
    ass = tmp_path / "work" / "subs.ass"
    assert not ass.exists() or "大標題" not in ass.read_text(encoding="utf-8")


def test_recolor_from_template_applies_catalog_colors():
    """花字退回 ASS Title 時套模板配色：白字 → 模板真實色（fx render 這台跑不了，一律降級）。"""
    tpl = next(t for t in load_templates() if t.id == "jingxia-01-zoompunch")
    item = TextItem(id="t", kind="text", start=0.0, end=1.0, text="紅花字", x=50.0, y=50.0,
                    style=TextStyle(template_id="jingxia-01-zoompunch"), spans=[])
    assert item.style.color == "#ffffff"  # 套模板只設 template_id，color 仍是預設白
    out = _recolor_from_template(item, {tpl.id: tpl})
    assert out.style.color == tpl.font_color and tpl.font_color == "#ff2318"  # → 模板紅
    assert out.style.stroke_color == tpl.stroke_color
    assert out.style.stroke_width == tpl.stroke_width
    assert _recolor_from_template(item, {}).style.color == "#ffffff"  # 找不到模板 → 原樣


def test_fancy_render_failure_degrades_to_ass_title(tmp_path):
    render = lambda tid, text: None          # 假 renderer：永遠失敗
    out = tmp_path / "out.mp4"
    result = compile_clip(_title_clip(), TINY, out, tmp_path / "work", fancy_renderer=render)
    assert out.exists()                       # 仍出片
    assert any("render 失敗" in w or "純文字標題" in w for w in result.warnings)
    ass = tmp_path / "work" / "subs.ass"
    assert ass.exists() and "大標題" in ass.read_text(encoding="utf-8")  # 退回 ASS（無 spans → 連續）
