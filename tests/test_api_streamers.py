def test_streamers_and_sessions_navigation(api, create_session):
    client, _, _ = api
    create_session(client, with_log=False)

    streamers = client.get("/api/streamers").json()
    assert streamers[0]["id"] == "3654414"
    assert "contract" in streamers[0]  # camelCase 欄位齊全

    sessions = client.get("/api/streamers/3654414/sessions").json()
    assert len(sessions) == 1
    assert sessions[0]["streamerId"] == "3654414"  # camelCase


def test_unknown_streamer_is_404(api, create_session):
    client, _, _ = api
    assert client.get("/api/streamers/0000000/sessions").status_code == 404


def test_put_streamer_upserts_metadata(api):
    client, repo, _ = api
    r = client.put(
        "/api/streamers/3654414",
        json={"name": "村莊妮", "contract": "簽約", "rookie": True, "skills": ["雜談"]},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == "3654414"
    assert body["contract"] == "簽約" and body["rookie"] is True and body["skills"] == ["雜談"]
    assert repo.list_streamers()[0].contract == "簽約"  # 真的落 DB


def test_avatar_upload_and_serve(api):
    client, repo, _ = api
    repo.upsert_streamer("1200115", "黃韋綸")
    img = b"\xff\xd8\xff\xd9"
    r = client.post(
        "/api/streamers/1200115/avatar",
        files={"image": ("a.jpg", img, "image/jpeg")},
    )
    assert r.status_code == 200
    got = client.get("/api/streamers/1200115/avatar")
    assert got.status_code == 200
    assert got.headers["content-type"] == "image/jpeg"
    assert got.content == img


def test_avatar_upload_unknown_streamer_is_404(api):
    client, *_ = api
    r = client.post(
        "/api/streamers/nope/avatar",
        files={"image": ("a.jpg", b"x", "image/jpeg")},
    )
    assert r.status_code == 404


def test_avatar_404_before_upload(api):
    client, repo, _ = api
    repo.upsert_streamer("1200115", "黃韋綸")
    assert client.get("/api/streamers/1200115/avatar").status_code == 404
