"""模板重包裝：只換濾鏡/字幕樣式/標題花字，segments/貼圖/花字/spans 不動、冪等。"""
from backend.catalog.ai_templates import AiTemplate, CaptionSpec, get_ai_template
from backend.domain.clip import (
    Clip,
    FilterItem,
    StickerItem,
    TextItem,
    TextSpan,
    TextSpanStyle,
    TextStyle,
    Track,
    VideoSegment,
)
from backend.planning.template_styler import apply_template, retitle


def _clip() -> Clip:
    return Clip(
        id="c1",
        session_id="s1",
        title="原標題",
        segments=[VideoSegment(id="seg0", src_start=0.0, src_end=20.0)],
        tracks=[
            Track(id="tr-caption", kind="text", items=[
                TextItem(id="sub0", kind="text", start=0.0, end=3.0, text="哈囉大家好",
                         x=50.0, y=85.0, style=TextStyle(),
                         spans=[TextSpan(start=0, length=2, style=TextSpanStyle(color="#ff0000"))]),
            ]),
            Track(id="tr-headline", kind="text", items=[
                TextItem(id="title", kind="text", start=0.5, end=3.5, text="原標題",
                         x=50.0, y=15.0, style=TextStyle(template_id="biaoti-01-namecard"), spans=[]),
            ]),
            Track(id="tr-sticker", kind="sticker", items=[
                StickerItem(id="stk0", kind="sticker", start=1.0, end=3.0,
                            asset_id="stk-ok", x=50.0, y=40.0),
            ]),
            Track(id="tr-filter", kind="filter", items=[
                FilterItem(id="flt0", kind="filter", start=0.0, end=20.0, filter_id="color-05-hk-rich"),
            ]),
        ],
    )


def test_applies_template_look():
    tpl = get_ai_template("reel-clean-lux")  # color-34-mist-fade / rhythm-15 / jinju-01-fade / lower-center / M
    styled, warnings = apply_template(_clip(), tpl)
    assert warnings == []
    flt = next(t for t in styled.tracks if t.id == "tr-filter")
    assert flt.items[0].filter_id == "color-34-mist-fade"
    rhy = next(t for t in styled.tracks if t.id == "tr-rhythm")
    assert rhy.items[0].filter_id == "rhythm-15-pulse-zoom"
    head = next(t for t in styled.tracks if t.id == "tr-headline")
    assert head.items[0].style.template_id == "jinju-01-fade"
    sub = next(t for t in styled.tracks if t.id == "tr-caption").items[0]
    assert sub.style.color == tpl.caption.fill
    assert sub.style.font_size == 52 and sub.y == 85.0  # M / lower-center
    assert sub.style.template_id is None  # 不套花字模板
    assert sub.spans and sub.spans[0].style.color == "#ff0000"  # highlight spans 保留
    stk = next(t for t in styled.tracks if t.id == "tr-sticker")
    assert stk.items[0].asset_id == "stk-ok"  # 內容軌不動


def test_idempotent():
    tpl = get_ai_template("meme-boom")
    once, _ = apply_template(_clip(), tpl)
    twice, _ = apply_template(once, tpl)
    assert once.model_dump() == twice.model_dump()


def test_missing_tracks_are_tolerated():
    bare = Clip(id="c2", session_id="s1", title="無軌",
                segments=[VideoSegment(id="seg0", src_start=0.0, src_end=10.0)], tracks=[])
    tpl = get_ai_template("highlight-burn")
    styled, _ = apply_template(bare, tpl)
    flt = next(t for t in styled.tracks if t.id == "tr-filter")  # 沒有濾鏡軌 → 建一條
    assert flt.items[0].filter_id == tpl.look_filter
    assert not any(t.id == "tr-headline" for t in styled.tracks)  # 標題不存在 → 跳過不補建


def test_unknown_filter_warns_and_keeps_original():
    tpl = AiTemplate(id="x", name="x", tagline="", angles=[],
                     look_filter="color-99-nope", look_rhythm=None,
                     caption=CaptionSpec(fx_family="jinju", fx_id="jinju-01-fade",
                                         fill="#ffffff", stroke=None, position="lower-center", size="M"),
                     copy_tone="", pacing="")
    styled, warnings = apply_template(_clip(), tpl)
    assert any("不在目錄" in w for w in warnings)
    flt = next(t for t in styled.tracks if t.id == "tr-filter")
    assert flt.items[0].filter_id == "color-05-hk-rich"  # 保留原濾鏡


def test_retitle_updates_title_and_headline():
    clip = retitle(_clip(), "這是一個非常非常長的新標題超過十四個字")
    assert clip.title.startswith("這是一個")
    head = next(t for t in clip.tracks if t.id == "tr-headline")
    assert head.items[0].text.endswith("…") and len(head.items[0].text) == 14
