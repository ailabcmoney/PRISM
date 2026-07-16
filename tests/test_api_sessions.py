def test_create_session_returns_id_and_persists(api, create_session):
    client, repo, _ = api
    resp = create_session(client)
    assert resp.status_code == 201
    sid = resp.json()["sessionId"]
    session = repo.get_session(sid)
    assert session is not None
    assert session.title == "測試直播"
    assert session.duration_sec > 0
    assert session.video_path == f"sessions/{sid}/source.mp4"  # 存的是 storage key
    assert client.app.state.storage.exists(session.video_path)  # 檔案真的進 storage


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


def test_get_single_session(api, create_session):
    client, repo, worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    r = client.get(f"/api/sessions/{sid}")
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == sid
    assert "streamerId" in body and "durationSec" in body
    assert "videoPath" not in body  # 內部路徑不外洩


def test_get_unknown_session_is_404(api):
    client, *_ = api
    assert client.get("/api/sessions/nope").status_code == 404


def test_transcript_endpoint_returns_sentences(api, create_session):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    # 直接種一份 session-scoped 逐字稿 blob（模擬 process 已跑過）
    from backend.asr.cache import save_session_transcript
    from backend.asr.models import AnnotatedTranscript, TranscriptSegment

    save_session_transcript(
        client.app.state.storage,
        sid,
        AnnotatedTranscript(
            segments=[TranscriptSegment(start=5.0, end=8.0, speaker="主播", text="大家晚安")]
        ),
    )
    r = client.get(f"/api/sessions/{sid}/transcript")
    assert r.status_code == 200
    assert r.json() == [{"start": 5.0, "end": 8.0, "text": "大家晚安"}]  # 丟棄 speaker


def test_transcript_endpoint_empty_before_process(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    assert client.get(f"/api/sessions/{sid}/transcript").json() == []


def test_transcript_endpoint_unknown_session_is_404(api):
    client, *_ = api
    assert client.get("/api/sessions/nope/transcript").status_code == 404


def test_comments_endpoint_returns_chat_events(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=True).json()["sessionId"]
    r = client.get(f"/api/sessions/{sid}/comments")
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 3                              # tiny_log.csv 3 則
    assert all(c["type"] == "chat" for c in body)      # Lang Live CSV 只有 chat
    assert all({"t", "type", "user", "text"} <= set(c) for c in body)


def test_comments_endpoint_empty_without_log(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    assert client.get(f"/api/sessions/{sid}/comments").json() == []


def test_comments_endpoint_unknown_session_is_404(api):
    client, *_ = api
    assert client.get("/api/sessions/nope/comments").status_code == 404


def test_source_redirects_to_cdn_path_on_s3(api, create_session, monkeypatch):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    # 模擬 S3 模式：presigned_url 有值 → 307 到同網域 CDN 路徑，不再轉 presigned URL
    monkeypatch.setattr(
        client.app.state.storage, "presigned_url", lambda key, expires=3600: f"https://s3/{key}"
    )
    r = client.get(f"/api/sessions/{sid}/source", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == f"/sessions/{sid}/source.mp4"


def test_source_streams_video_on_local_storage(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    r = client.get(f"/api/sessions/{sid}/source")
    assert r.status_code == 200
    assert r.headers["content-type"] == "video/mp4"


def test_transcript_cache_control_follows_readiness(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    # 未就緒的空回應絕不能被 CDN 快取住，否則處理完成後還會一直看到空的
    assert client.get(f"/api/sessions/{sid}/transcript").headers["cache-control"] == "no-store"

    from backend.asr.cache import save_session_transcript
    from backend.asr.models import AnnotatedTranscript, TranscriptSegment

    save_session_transcript(
        client.app.state.storage,
        sid,
        AnnotatedTranscript(
            segments=[TranscriptSegment(start=5.0, end=8.0, speaker="主播", text="大家晚安")]
        ),
    )
    r = client.get(f"/api/sessions/{sid}/transcript")
    assert r.headers["cache-control"] == "public, max-age=3600"


def test_comments_cache_control_public_for_immutable_log(api, create_session):
    client, *_ = api
    with_log = create_session(client, with_log=True).json()["sessionId"]
    no_log = create_session(client, with_log=False).json()["sessionId"]
    # log 上傳後不可變（含「沒有 log」也是建檔時定案）→ 都可長快取
    assert (
        client.get(f"/api/sessions/{with_log}/comments").headers["cache-control"]
        == "public, max-age=86400"
    )
    assert (
        client.get(f"/api/sessions/{no_log}/comments").headers["cache-control"]
        == "public, max-age=86400"
    )


def test_comments_degraded_parse_is_not_cached(api, create_session, monkeypatch):
    client, *_ = api
    sid = create_session(client, with_log=True).json()["sessionId"]

    import backend.api.routes.sessions as sessions_mod
    from backend.ingest.chat_log import ChatLogFormatError

    class _Boom:
        def read(self, *a, **k):
            raise ChatLogFormatError("壞掉")

    monkeypatch.setattr(sessions_mod, "AutoDetectChatLogReader", _Boom)
    r = client.get(f"/api/sessions/{sid}/comments")
    assert r.json() == []
    assert r.headers["cache-control"] == "no-store"


def test_session_poster_serves_jpeg(api, create_session, tmp_path):
    client, repo, _ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    jpg = tmp_path / "p.jpg"
    jpg.write_bytes(b"\xff\xd8\xff\xd9")
    client.app.state.storage.put(f"posters/{sid}.jpg", jpg)
    r = client.get(f"/api/sessions/{sid}/poster")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/jpeg"
    assert r.content == b"\xff\xd8\xff\xd9"


def test_session_poster_404_before_generated(api, create_session):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    assert client.get(f"/api/sessions/{sid}/poster").status_code == 404


def test_session_poster_404_unknown_session(api):
    client, *_ = api
    assert client.get("/api/sessions/nope/poster").status_code == 404


def test_session_poster_redirects_to_cdn_path_on_s3(api, create_session, tmp_path, monkeypatch):
    client, *_ = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    jpg = tmp_path / "p.jpg"
    jpg.write_bytes(b"\xff\xd8\xff\xd9")
    client.app.state.storage.put(f"posters/{sid}.jpg", jpg)
    monkeypatch.setattr(
        client.app.state.storage, "presigned_url", lambda key, expires=3600: f"https://s3/{key}"
    )
    r = client.get(f"/api/sessions/{sid}/poster", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"] == f"/posters/{sid}.jpg"
