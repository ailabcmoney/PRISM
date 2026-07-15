"""clip 文案端點：GET 讀存檔、POST 生成落庫（agent 假掉）、PUT 手改、空字串清空、404。"""
import json

import pytest

import backend.api.routes.clips as clips_routes


@pytest.fixture
def seeded_clip(api, create_session):
    """session + 已落 DB 的 clip c1，回 (client, repo)。"""
    client, repo, _worker = api
    sid = create_session(client, with_log=False).json()["sessionId"]
    clip = {
        "id": "c1", "sessionId": sid, "title": "原標題", "coverAt": None,
        "tags": ["直播精華"], "reason": "抖內爆量",
        "segments": [{"id": "seg0", "srcStart": 0.0, "srcEnd": 10.0,
                      "transitionOut": None, "score": 0.0, "signalLabel": "",
                      "trigUser": "", "trigText": "666"}],
        "tracks": [],
    }
    repo.save_clip("c1", sid, json.dumps(clip, ensure_ascii=False))
    return client, repo


class _FakeCopywriter:
    def __init__(self, *a, **k): ...

    def write(self, title, tags, reason, excerpt, trig_texts, platforms):
        return f"鉤子{''.join(platforms)}\n描述\n#tag"


class _NoneCopywriter:
    def __init__(self, *a, **k): ...

    def write(self, *a, **k):
        return None


def test_copy_null_before_generated(seeded_clip):
    client, _ = seeded_clip
    assert client.get("/api/clips/c1/copy").json() == {"copy": None}


def test_generate_stores_and_returns(seeded_clip, monkeypatch):
    client, _ = seeded_clip
    monkeypatch.setattr(clips_routes, "Copywriter", _FakeCopywriter)
    r = client.post("/api/clips/c1/copy", json={"platforms": ["instagram"]})
    assert r.status_code == 200
    assert r.json()["copy"] == "鉤子instagram\n描述\n#tag"
    assert client.get("/api/clips/c1/copy").json()["copy"] == "鉤子instagram\n描述\n#tag"


def test_generate_falls_back_when_llm_fails(seeded_clip, monkeypatch):
    client, _ = seeded_clip
    monkeypatch.setattr(clips_routes, "Copywriter", _NoneCopywriter)
    r = client.post("/api/clips/c1/copy", json={"platforms": []})
    assert r.status_code == 200
    copy = r.json()["copy"]
    assert copy.startswith("原標題\n")               # 保底文案帶標題
    assert "抖內爆量" in copy and "#直播精華" in copy  # reason + tags 補 #


def test_put_roundtrip_and_empty_clears(seeded_clip):
    client, _ = seeded_clip
    assert client.put("/api/clips/c1/copy", json={"copy": "手改文案"}).status_code == 200
    assert client.get("/api/clips/c1/copy").json()["copy"] == "手改文案"
    client.put("/api/clips/c1/copy", json={"copy": "  "})
    assert client.get("/api/clips/c1/copy").json() == {"copy": None}  # 清空＝下次自動重生


def test_put_too_long_is_422(seeded_clip):
    client, _ = seeded_clip
    assert client.put("/api/clips/c1/copy", json={"copy": "x" * 2001}).status_code == 422


def test_unknown_clip_is_404(api):
    client, *_ = api
    assert client.get("/api/clips/nope/copy").status_code == 404
    assert client.post("/api/clips/nope/copy", json={"platforms": []}).status_code == 404
    assert client.put("/api/clips/nope/copy", json={"copy": "x"}).status_code == 404
