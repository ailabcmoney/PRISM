"""GET /api/ai-templates：前端模板清單（取代 web mock）。"""


def test_lists_30_templates(client):
    resp = client.get("/api/ai-templates")
    assert resp.status_code == 200
    items = resp.json()
    assert len(items) == 30
    first = items[0]
    assert set(first) == {"id", "name", "tagline", "angles", "thumb"}
    # 縮圖借用該模板 look_filter 的濾鏡樣張（58 支全有、prod 已存在）
    assert first["thumb"].startswith("/api/assets/thumbs/filters/") and first["thumb"].endswith(".jpg")
