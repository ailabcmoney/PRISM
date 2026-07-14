def test_catalogs_endpoint_returns_all_four(client):
    resp = client.get("/api/catalogs")
    assert resp.status_code == 200
    assert set(resp.json()) == {"textTemplates", "filters", "stickers", "vfx"}


def test_catalogs_counts(client):
    body = client.get("/api/catalogs").json()
    assert len(body["textTemplates"]) == 100
    assert len(body["filters"]) == 58
    assert len(body["stickers"]) == 12
    assert len(body["vfx"]) == 7


def test_catalog_json_is_camel_case(client):
    """前端型別是契約基準，欄位名不對就接不上。"""
    body = client.get("/api/catalogs").json()
    assert {"id", "name", "family", "colorTag", "thumbnailUrl"} <= set(body["textTemplates"][0])
    assert {"id", "family", "name", "vf", "cssFilter", "tint",
            "thumbnailUrl", "needsOverlay"} <= set(body["filters"][0])
    assert {"id", "name", "category", "imageUrl",
            "thumbnailUrl", "source"} <= set(body["stickers"][0])
    assert {"id", "name", "category", "thumbnailUrl", "needsOverlay"} <= set(body["vfx"][0])


def test_filter_carries_both_ffmpeg_and_css(client):
    body = client.get("/api/catalogs").json()
    f = next(x for x in body["filters"] if x["id"] == "color-01-vivid")
    assert f["vf"].startswith("eq=")  # 後端 render 用
    assert "saturate(" in f["cssFilter"]  # 前端即時預覽用


def test_no_landscape_canvas_leaks_to_the_frontend(client):
    """Clark 的橫式畫布必須在後端就轉正，不能讓前端拿到會壓扁畫面的 vf。"""
    body = client.get("/api/catalogs").json()
    for f in body["filters"]:
        assert "1920:1080" not in f["vf"]


def test_static_assets_are_served(client):
    """縮圖與貼圖必須真的載得到，否則前端還是灰方塊。"""
    resp = client.get("/assets/stickers/1F602.png")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/png"


def test_thumbnail_urls_actually_resolve(client):
    """catalog 宣稱的 thumbnailUrl 必須真的抓得到檔案 —— 宣稱有圖但 404 是最糟的。"""
    body = client.get("/api/catalogs").json()
    for kind in ("filters", "vfx", "stickers"):
        url = body[kind][0]["thumbnailUrl"]
        assert client.get(url).status_code == 200, f"{kind} 的縮圖 404：{url}"
