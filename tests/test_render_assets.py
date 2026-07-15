from backend.render.assets import resolve_filter, resolve_sticker_path, resolve_vfx


def test_known_filter_resolves_to_portrait_vf():
    vf, needs_overlay = resolve_filter("color-01-vivid")
    assert vf.startswith("eq=")
    assert "1920:1080" not in vf  # 已轉正
    assert needs_overlay is False


def test_unknown_filter_returns_none():
    assert resolve_filter("filter-does-not-exist") is None


def test_vfx_resolves_with_intensity():
    vf = resolve_vfx("vfx-shake", 100.0)
    assert "crop=" in vf and "1080:1920" in vf


def test_unknown_vfx_returns_none():
    assert resolve_vfx("vfx-nope", 100.0) is None


def test_dropped_sticker_no_longer_resolves():
    # 12 emoji 貼圖已捨棄 → catalog 查不到、resolve 回 None（render 時降級略過）
    assert resolve_sticker_path("laugh_tears") is None


def test_unknown_sticker_returns_none():
    assert resolve_sticker_path("st-nope") is None
