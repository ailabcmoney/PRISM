from scripts.set_avatar import build_multipart


def test_build_multipart_is_accepted_by_endpoint(api):
    """手工組的 multipart 必須被 FastAPI 的 UploadFile 正確解析。"""
    client, repo, _ = api
    repo.upsert_streamer("1200115", "黃韋綸")
    img = b"\xff\xd8\xff\xd9"
    content_type, body = build_multipart("image", "1200115.png", img)
    r = client.post(
        "/api/streamers/1200115/avatar", content=body, headers={"Content-Type": content_type}
    )
    assert r.status_code == 200
    assert client.get("/api/streamers/1200115/avatar").content == img
