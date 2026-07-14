from backend.catalog.vf_to_css import vf_to_css


def test_eq_maps_to_saturate_contrast_brightness():
    css = vf_to_css("eq=saturation=1.28:contrast=1.06:brightness=0.01")
    assert "saturate(1.280)" in css
    assert "contrast(1.060)" in css
    assert "brightness(1.010)" in css  # ffmpeg 的 brightness 是加法，CSS 是乘法


def test_curves_vintage_maps_to_sepia():
    css = vf_to_css("curves=preset=vintage,eq=saturation=0.9,vignette=PI/5")
    assert "sepia(" in css
    assert "saturate(" in css


def test_negate_maps_to_invert():
    assert "invert(1)" in vf_to_css("negate")


def test_hue_rotation_in_degrees():
    assert "hue-rotate(18.0deg)" in vf_to_css("eq=saturation=1.7,hue=h=18")


def test_geometric_and_temporal_filters_are_ignored():
    """crop/scale/setpts 是幾何與時間變換，CSS filter 表達不了，直接略過。"""
    assert vf_to_css("crop=iw-60:ih-60:30:30,scale=1080:1920") == "none"


def test_empty_vf_is_none():
    assert vf_to_css("") == "none"


# 「catalog 裡每一支濾鏡都算得出 CSS」這條檢查放在 tests/test_catalog_filters.py，
# 因為它驗的是 catalog 的完整性，不是這支轉換函式本身。
