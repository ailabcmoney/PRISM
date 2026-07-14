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
