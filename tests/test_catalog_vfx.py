import subprocess

import pytest

from backend.catalog.vfx import load_vfx, vfx_vf


def test_catalog_offers_7_effects():
    assert len(load_vfx()) == 7


def test_the_five_unbuildable_effects_are_absent():
    """速度線、漏光、粒子、彩帶、閃亮碎片需要素材疊加，Clark 和 Anri 都沒有。"""
    ids = {v.id for v in load_vfx()}
    for missing in ("vfx-speedline", "vfx-lightleak", "vfx-particle",
                    "vfx-confetti", "vfx-sparkle"):
        assert missing not in ids


def test_intensity_scales_the_shake_amplitude():
    weak = vfx_vf("vfx-shake", 40.0)
    strong = vfx_vf("vfx-shake", 150.0)
    assert weak != strong
    assert "crop=" in weak and "sin(" in weak


def test_vertical_canvas_not_clark_horizontal():
    """Clark 的 rhythm vf 寫死 scale=1920:1080（橫式側錄）。我們的來源是直式。"""
    for eid in ("vfx-shake", "vfx-zoompunch", "vfx-glitch"):
        vf = vfx_vf(eid, 100.0)
        assert "1920:1080" not in vf
        assert "1080:1920" in vf


def test_intensity_is_clamped_to_the_frontend_range():
    """前端的 intensity 是 40..150。超出範圍要夾住，不能算出瘋狂的參數。"""
    assert vfx_vf("vfx-shake", 0.0) == vfx_vf("vfx-shake", 40.0)
    assert vfx_vf("vfx-shake", 999.0) == vfx_vf("vfx-shake", 150.0)


def test_unknown_effect_raises():
    with pytest.raises(KeyError):
        vfx_vf("vfx-does-not-exist", 100.0)


def test_overlay_flag_marks_the_ones_needing_split():
    """含 crop/scale 的 vf 不支援 timeline enable=，render 時要走 split+overlay。"""
    by_id = {v.id: v for v in load_vfx()}
    assert by_id["vfx-shake"].needs_overlay is True  # crop
    assert by_id["vfx-zoompunch"].needs_overlay is True  # scale
    assert by_id["vfx-flash"].needs_overlay is False  # 純 eq
    assert by_id["vfx-pixelate"].needs_overlay is False  # pixelize 支援 timeline


def test_every_effect_has_a_thumbnail():
    for v in load_vfx():
        assert v.thumbnail_url.startswith("/api/assets/thumbs/vfx/")


@pytest.mark.parametrize("effect", [v.id for v in load_vfx()])
@pytest.mark.parametrize("intensity", [40.0, 100.0, 150.0])
def test_ffmpeg_actually_accepts_the_vf(effect, intensity):
    """字串組得漂亮不代表 ffmpeg 收。用 2 秒的測試訊號真的跑一遍。

    這是這個 catalog 唯一有意義的驗證 —— 其餘都只是在檢查我自己寫的常數。
    """
    vf = vfx_vf(effect, intensity)
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=1080x1920:rate=30:duration=2",
         "-vf", vf, "-frames:v", "15", "-f", "null", "-"],
        capture_output=True,
    )
    assert r.returncode == 0, f"{effect}@{intensity} 被 ffmpeg 拒絕\nvf: {vf}\n{r.stderr.decode()[:300]}"
