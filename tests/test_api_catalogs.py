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


def test_every_single_thumbnail_resolves(client):
    """catalog 宣稱的每一個 thumbnailUrl 都必須真的抓得到檔案。

    「宣稱有圖但 404」是最糟的失敗方式 —— API 看起來是好的，前端卻整片破圖。
    177 個縮圖（100 花字 + 58 濾鏡 + 12 貼圖 + 7 特效）一個都不能少。
    """
    body = client.get("/api/catalogs").json()
    broken = []
    for kind in ("textTemplates", "filters", "stickers", "vfx"):
        for asset in body[kind]:
            url = asset["thumbnailUrl"]
            if client.get(url).status_code != 200:
                broken.append(f"{kind}/{asset['id']} → {url}")
    assert not broken, f"{len(broken)} 個縮圖 404：\n" + "\n".join(broken[:10])


def test_sticker_images_resolve(client):
    """貼圖的 imageUrl 是實際要疊到影片上的素材，不只是縮圖。"""
    body = client.get("/api/catalogs").json()
    for s in body["stickers"]:
        assert client.get(s["imageUrl"]).status_code == 200, f"貼圖 404：{s['imageUrl']}"
