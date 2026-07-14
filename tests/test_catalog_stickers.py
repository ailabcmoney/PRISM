from backend.catalog.stickers import STICKER_CATEGORY, load_stickers


def test_catalog_offers_12_stickers():
    assert len(load_stickers()) == 12


def test_stickers_carry_their_licence():
    """OpenMoji 是 CC BY-SA 4.0，來源必須保留。"""
    for s in load_stickers():
        assert "OpenMoji" in s.source


def test_sticker_png_is_its_own_thumbnail():
    """618x618 的 PNG 夠小，不需要另外產縮圖。"""
    for s in load_stickers():
        assert s.image_url == s.thumbnail_url
        assert s.image_url.startswith("/assets/stickers/")
        assert s.image_url.endswith(".png")


def test_every_sticker_is_categorised():
    """沒標到的會落入預設分類，那是 bug —— 12 支都該明確歸類。"""
    assert {s.id for s in load_stickers()} == set(STICKER_CATEGORY)


def test_categories_match_the_frontend_sticker_tabs():
    cats = {s.category for s in load_stickers()}
    assert cats <= {"情緒", "打賞", "氣氛", "指引"}


def test_known_sticker_is_present():
    by_id = {s.id: s for s in load_stickers()}
    assert by_id["laugh_tears"].name == "笑哭"
    assert by_id["laugh_tears"].image_url == "/assets/stickers/1F602.png"


def test_frontend_mock_sticker_ids_are_all_fabricated():
    """前端 mock 的 st-heart / st-gift 等 12 個 id 沒有任何一個有對應素材檔。
    接 API 後一律作廢，改用實際的 OpenMoji id。"""
    ids = {s.id for s in load_stickers()}
    for mocked in ("st-heart", "st-cry", "st-laugh", "st-shock", "st-gift",
                   "st-rocket", "st-coin", "st-crown", "st-arrow",
                   "st-follow", "st-fire", "st-sparkle"):
        assert mocked not in ids
