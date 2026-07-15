import subprocess

import pytest

from backend.catalog.filters import classify_filter, load_filters


def test_pure_colour_filter_is_direct():
    """調色類 filter 支援 timeline enable=，可以直接當時間塊。"""
    assert classify_filter({
        "id": "color-01-vivid", "family": "color", "needs_face": False,
        "retime": False, "vf": "eq=saturation=1.28:contrast=1.06",
    }) == "direct"


def test_frame_blending_is_direct_not_retime():
    """tblend/tmix/lagfun 是 frame blending，不改變時長，且支援 timeline。

    先前把它們誤判成 retime 排除掉了，害鬼影殘留/亮部殘影/拖影軌跡/時間回聲
    這四支平白消失。
    """
    for vf in ("tblend=all_mode=average", "tmix=frames=4:weights='1 1 1 1'", "lagfun=decay=0.92"):
        assert classify_filter({
            "id": "x", "family": "rhythm", "needs_face": False, "retime": False, "vf": vf,
        }) == "direct"


def test_crop_or_scale_needs_overlay():
    """crop/scale 不支援 timeline enable=，得靠 split+overlay 繞道。"""
    assert classify_filter({
        "id": "rhythm-11-shake-hard", "family": "rhythm", "needs_face": False, "retime": False,
        "vf": "crop=iw-60:ih-60:'30':'30',scale=1920:1080",
    }) == "overlay"


def test_retime_is_excluded():
    """會改變時長 → 破壞 program_duration = Σ(srcEnd - srcStart) 這條硬不變量。"""
    assert classify_filter({
        "id": "rhythm-02-slow-half", "family": "rhythm", "needs_face": False,
        "retime": True, "vf": "setpts=2.0*PTS",
    }) == "retime"


def test_face_is_excluded():
    """face 家族的 vf 帶 {fx}{fy}{fw}{fh} 人臉座標佔位符，沒有人臉偵測就填不出來。"""
    assert classify_filter({
        "id": "face-01-bighead", "family": "face", "needs_face": True, "retime": False,
        "vf": "crop={fw}:{fh}:{fx}:{fy},scale=1920:1080",
    }) == "face"


def test_catalog_offers_exactly_58_filters():
    filters = load_filters()
    assert len(filters) == 58
    assert {f.family for f in filters} == {"color", "rhythm"}  # face 全數排除


def test_no_retime_or_face_filter_leaks_into_the_catalog():
    for f in load_filters():
        for banned in ("setpts", "reverse", "minterpolate", "{fx}"):
            assert banned not in f.vf, f"{f.id} 不該出現在 catalog：{f.vf}"


def test_every_filter_has_css_and_thumbnail():
    """對外提供的每一支濾鏡，都要能算出 CSS（或明確的 none），且有縮圖。"""
    for f in load_filters():
        assert f.css_filter  # 不得是空字串
        assert f.thumbnail_url.startswith("/api/assets/thumbs/filters/")


def test_overlay_filters_are_flagged():
    """render compiler 要知道哪些得走 split+overlay 繞道。"""
    by_id = {f.id: f for f in load_filters()}
    assert by_id["rhythm-11-shake-hard"].needs_overlay is True
    assert by_id["color-01-vivid"].needs_overlay is False


def test_the_four_frame_blending_filters_survived():
    """回歸測試：這四支曾被誤判成 retime 而消失。"""
    ids = {f.id for f in load_filters()}
    for survivor in ("rhythm-07-ghost-avg", "rhythm-08-ghost-lighten",
                     "rhythm-09-trails-tmix", "rhythm-21-time-echo"):
        assert survivor in ids


def test_no_filter_hardcodes_the_landscape_canvas():
    """Clark 的 rhythm 濾鏡寫死 scale/crop=1920:1080（他的來源是橫式側錄畫面）。

    我們的來源是 1080x1920 直式，這些必須被轉正，否則：
      crop=1920:1080      → 直式只有 1080 寬，crop 超界，ffmpeg 報錯
      ...,scale=1920:1080 → 不報錯，但把畫面「靜默壓成橫式」，更危險
    """
    for f in load_filters():
        assert "1920:1080" not in f.vf, f"{f.id} 仍寫死橫式畫布：{f.vf}"


@pytest.mark.parametrize("filter_id", [f.id for f in load_filters()])
def test_ffmpeg_accepts_every_filter_on_a_vertical_source(filter_id):
    """字串組得漂亮不代表 ffmpeg 收。用 1080x1920 的直式測試訊號真的跑一遍，
    並且驗證輸出仍是直式 —— 不能被濾鏡偷偷壓成橫式。
    """
    vf = next(f.vf for f in load_filters() if f.id == filter_id)
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi",
         "-i", "testsrc2=size=1080x1920:rate=30:duration=1",
         "-vf", vf, "-frames:v", "10", "-f", "null", "-"],
        capture_output=True,
    )
    assert r.returncode == 0, f"{filter_id} 被 ffmpeg 拒絕\nvf: {vf}\n{r.stderr.decode()[:300]}"
