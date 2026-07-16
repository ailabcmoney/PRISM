def test_health_returns_ok(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["workers"] >= 1  # worker pool 大小（PRISM_WORKERS，維運用）


def test_health_reports_queue_state(api):
    """lifespan 起來後，health 要能直接看到背壓與忙碌度（不開 CloudWatch 的快速通道）。"""
    client, repo, worker = api
    resp = client.get("/api/health")
    body = resp.json()
    assert body["busyWorkers"] == 0
    assert body["queued"] == {} and body["running"] == {}
    assert body["oldestQueuedSec"] == 0.0

    sid = repo.get_session("nonexistent")  # noqa: F841 — 只確認 repo 可用
    # 排一支 job 進 queue，health 立刻反映
    from backend.store.repo import SessionRow

    repo.upsert_streamer("st-h", "健康檢查")
    repo.create_session(SessionRow(
        id="s-health", streamer_id="st-h", title="t", duration_sec=1.0,
        comment_count=0, gift_count=0, highlight_count=0,
        video_path="/x", log_path=None, created_at="2026-01-01T00:00:00Z",
    ))
    repo.create_job("j-health", "s-health", "process")
    body = client.get("/api/health").json()
    assert body["queued"] == {"process": 1}
    assert body["oldestQueuedSec"] >= 0.0  # 剛入队幾毫秒，round 後可為 0.0
