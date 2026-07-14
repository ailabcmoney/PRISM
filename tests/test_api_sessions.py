from pathlib import Path


def test_create_session_returns_id_and_persists(api, create_session):
    client, repo, _ = api
    resp = create_session(client)
    assert resp.status_code == 201
    sid = resp.json()["sessionId"]
    session = repo.get_session(sid)
    assert session is not None
    assert session.title == "測試直播"
    assert session.duration_sec > 0
    assert Path(session.video_path).exists()


def test_create_session_derives_comment_count_from_log(api, create_session):
    client, repo, _ = api
    resp = create_session(client)
    sid = resp.json()["sessionId"]
    assert repo.get_session(sid).comment_count == 3  # tiny_log.csv 有 3 則留言


def test_create_session_registers_streamer(api, create_session):
    client, repo, _ = api
    create_session(client, with_log=False)
    streamers = repo.list_streamers()
    assert [s.id for s in streamers] == ["3654414"]


def test_create_session_without_log_is_ok(api, create_session):
    client, repo, _ = api
    resp = create_session(client, with_log=False)
    assert resp.status_code == 201
    assert repo.get_session(resp.json()["sessionId"]).comment_count == 0
