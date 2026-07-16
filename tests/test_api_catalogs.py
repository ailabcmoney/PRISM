def test_catalogs_endpoint_returns_all_four(client):
    resp = client.get("/api/catalogs")
    assert resp.status_code == 200
    assert set(resp.json()) == {"textTemplates", "filters", "stickers", "vfx"}


def test_catalogs_counts(client):
    body = client.get("/api/catalogs").json()
    assert len(body["textTemplates"]) == 100
    assert len(body["filters"]) == 58
    assert len(body["stickers"]) == 24  # 24 Twemoji stickers wired in end-to-end
    assert len(body["vfx"]) == 7


def test_catalog_json_is_camel_case(client):
    """前端型別是契約基準，欄位名不對就接不上。"""
    body = client.get("/api/catalogs").json()
    assert {"id", "name", "family", "colorTag", "thumbnailUrl"} <= set(body["textTemplates"][0])
    assert {"id", "family", "name", "vf", "cssFilter", "tint",
            "thumbnailUrl", "needsOverlay"} <= set(body["filters"][0])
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


def test_stickers_catalog_is_loaded(client):
    """The 24 Twemoji stickers are wired in: correct ids and categories."""
    stickers = client.get("/api/catalogs").json()["stickers"]
    assert len(stickers) == 24
    by_id = {s["id"]: s for s in stickers}
    assert {"heart", "rocket", "gift", "point_right"} <= set(by_id)
    assert by_id["heart"]["category"] == "情緒"
    assert by_id["rocket"]["category"] == "打賞"
    assert by_id["point_right"]["category"] == "指引"


def test_static_assets_are_served(client):
    """縮圖必須真的載得到，否則前端還是灰方塊。"""
    resp = client.get("/api/assets/thumbs/filters/color-01-vivid.jpg")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "image/jpeg"


def test_every_single_thumbnail_resolves(client):
    """catalog 宣稱的每一個 thumbnailUrl 都必須真的抓得到檔案。

    「宣稱有圖但 404」是最糟的失敗方式 —— API 看起來是好的，前端卻整片破圖。
    189 個縮圖（100 花字 + 58 濾鏡 + 24 貼圖 + 7 特效）一個都不能少。
    """
    body = client.get("/api/catalogs").json()
    broken = []
    for kind in ("textTemplates", "filters", "stickers", "vfx"):
        for asset in body[kind]:
            url = asset["thumbnailUrl"]
            if client.get(url).status_code != 200:
                broken.append(f"{kind}/{asset['id']} → {url}")
    assert not broken, f"{len(broken)} 個縮圖 404：\n" + "\n".join(broken[:10])
