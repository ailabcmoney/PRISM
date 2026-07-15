"""restyle：吃前端當前 clip、重包裝後原樣回傳，不落 DB。"""
import pytest

import backend.api.routes.clips as clips_routes


@pytest.fixture
def styled_session(api, create_session):
    """一個 session + 一份未存 DB 的 clip JSON，回 (client, repo, clip_json)。"""
    client, repo, _worker = api
    r = create_session(client, with_log=False)
    sid = r.json()["sessionId"]
    clip = {
        "id": "c1", "sessionId": sid, "title": "原標題", "coverAt": None, "tags": [],
        "reason": "", "segments": [{"id": "seg0", "srcStart": 0.0, "srcEnd": 10.0,
                                    "transitionOut": None, "score": 0.0, "signalLabel": "",
                                    "trigUser": "", "trigText": ""}],
        "tracks": [],
    }
    return client, repo, clip


class _FakeStylist:
    def __init__(self, *a, **k): ...

    def restyle_title(self, template, current_title, excerpt):
        return "重寫後標題"


def test_restyle_returns_styled_clip(styled_session, monkeypatch):
    client, repo, clip = styled_session
    monkeypatch.setattr(clips_routes, "Stylist", _FakeStylist)
    resp = client.post("/api/clips/c1/restyle", json={"templateId": "reel-clean-lux", "clip": clip})
    assert resp.status_code == 200
    body = resp.json()
    assert body["clip"]["title"] == "重寫後標題"
    tracks = {t["id"]: t for t in body["clip"]["tracks"]}
    assert tracks["tr-filter"]["items"][0]["filterId"] == "color-34-mist-fade"
    assert repo.get_clip("c1") is None  # 不落 DB


def test_restyle_unknown_template_404(styled_session):
    client, _repo, clip = styled_session
    resp = client.post("/api/clips/c1/restyle", json={"templateId": "nope", "clip": clip})
    assert resp.status_code == 404


def test_restyle_id_mismatch_422(styled_session):
    client, _repo, clip = styled_session
    resp = client.post("/api/clips/other/restyle", json={"templateId": "meme-boom", "clip": clip})
    assert resp.status_code == 422
