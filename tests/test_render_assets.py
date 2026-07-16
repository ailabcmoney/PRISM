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


def test_wired_sticker_resolves_to_its_png():
    # Twemoji stickers are wired in → resolve to the real PNG under assets/stickers/
    path = resolve_sticker_path("heart")
    assert path is not None
    assert path.name == "heart.png"
    assert path.parent.name == "stickers"
    assert path.exists()


def test_unknown_sticker_returns_none():
    assert resolve_sticker_path("st-nope") is None
