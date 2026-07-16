"""EMF metrics 旁路：格式正確、絕不 raise、queue_stats 統計正確。"""

from __future__ import annotations

import json

from backend.obs import metrics
from backend.store.repo import Repo, SessionRow


def _last_emf_line(capsys) -> dict:
    lines = [ln for ln in capsys.readouterr().out.strip().splitlines() if ln.startswith("{")]
    return json.loads(lines[-1])


def test_emit_produces_valid_emf(capsys):
    metrics.emit({"QueuedJobs": 3}, {"kind": "process"})
    body = _last_emf_line(capsys)
    cw = body["_aws"]["CloudWatchMetrics"][0]
    assert cw["Namespace"] == "PRISM"
    assert cw["Dimensions"] == [["kind"]]
    assert cw["Metrics"] == [{"Name": "QueuedJobs", "Unit": "Count"}]
    assert body["kind"] == "process" and body["QueuedJobs"] == 3


def test_emit_without_dimensions_uses_empty_set(capsys):
    metrics.emit({"BusyWorkers": 2, "WorkerCount": 6})
    body = _last_emf_line(capsys)
    assert body["_aws"]["CloudWatchMetrics"][0]["Dimensions"] == [[]]
    assert body["BusyWorkers"] == 2


def test_emit_never_raises_on_bad_input(capsys):
    metrics.emit({"X": float("nan")})  # json 可序列化 NaN（非嚴格模式），重點是不噴例外


def test_age_sec_handles_z_suffix_and_garbage():
    assert metrics.age_sec("2020-01-01T00:00:00Z") > 0
    assert metrics.age_sec(None) == 0.0
    assert metrics.age_sec("not-a-date") == 0.0


def test_queue_stats_counts_by_kind_and_status(pool):
    repo = Repo(pool)
    repo.upsert_streamer("st1", "測試")
    repo.create_session(SessionRow(
        id="s1", streamer_id="st1", title="t", duration_sec=1.0,
        comment_count=0, gift_count=0, highlight_count=0,
        video_path="/x", log_path=None, created_at="2026-01-01T00:00:00Z",
    ))
    repo.create_job("j1", "s1", "process")
    repo.create_job("j2", "s1", "render")
    repo.create_job("j3", "s1", "render")
    repo.claim_next_job()  # j1 → running

    stats = repo.queue_stats()
    assert stats["running"] == {"process": 1}
    assert stats["queued"] == {"render": 2}
    assert stats["oldest_queued_at"] is not None
