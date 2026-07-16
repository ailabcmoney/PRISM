import pytest

from backend.jobs.worker import JobWorker
from backend.store.repo import Repo, SessionRow


@pytest.fixture
def repo(pool) -> Repo:
    r = Repo(pool)
    r.upsert_streamer("3654414", "村莊妮")
    r.create_session(
        SessionRow(
            id="sess1",
            streamer_id="3654414",
            title="t",
            duration_sec=1.0,
            comment_count=0,
            gift_count=0,
            highlight_count=0,
            video_path="/x",
            log_path=None,
            created_at="2026-01-01T00:00:00Z",
        )
    )
    return r


def test_run_next_executes_handler_and_marks_done(repo):
    seen = []
    worker = JobWorker(repo, {"process": lambda job: seen.append(job.id) or ["a warning"]})
    repo.create_job("j1", "sess1", "process")

    assert worker.run_next() is True
    assert seen == ["j1"]
    job = repo.get_job("j1")
    assert job.status == "done"
    assert job.warnings == ["a warning"]


def test_run_next_returns_false_when_queue_empty(repo):
    worker = JobWorker(repo, {"process": lambda job: []})
    assert worker.run_next() is False


def test_handler_exception_marks_job_error(repo):
    def boom(job):
        raise RuntimeError("ASR 掛了")

    worker = JobWorker(repo, {"process": boom})
    repo.create_job("j1", "sess1", "process")

    assert worker.run_next() is True  # 有處理到（雖然失敗）
    job = repo.get_job("j1")
    assert job.status == "error"
    assert "ASR 掛了" in job.error


def test_unknown_kind_fails_the_job(repo):
    worker = JobWorker(repo, {})  # 沒註冊任何 handler
    repo.create_job("j1", "sess1", "process")
    worker.run_next()
    assert repo.get_job("j1").status == "error"


def test_recover_requeues_stuck_running_jobs(repo):
    repo.create_job("j1", "sess1", "process")
    repo.claim_next_job()  # → running（模擬上次跑到一半被砍）
    worker = JobWorker(repo, {"process": lambda job: []})

    assert worker.recover() == 1
    assert repo.get_job("j1").status == "queued"
    assert worker.run_next() is True  # 復原後跑得起來
    assert repo.get_job("j1").status == "done"


def test_multiple_workers_drain_queue_concurrently(repo):
    """兩條 worker 必須「同時」各跑一支 job 才過得了 barrier——單 worker 會超時失敗。"""
    import threading
    import time

    seen: list[str] = []
    barrier = threading.Barrier(2, timeout=5)

    def handler(job):
        barrier.wait()
        seen.append(job.id)
        return []

    repo.create_job("j1", "sess1", "process")
    repo.create_job("j2", "sess1", "process")
    worker = JobWorker(repo, {"process": handler}, workers=2)
    worker.start()
    try:
        deadline = time.time() + 10
        while time.time() < deadline and len(seen) < 2:
            time.sleep(0.05)
    finally:
        worker.stop()
    assert sorted(seen) == ["j1", "j2"]
    assert repo.get_job("j1").status == "done" and repo.get_job("j2").status == "done"


def test_run_next_emits_job_done_metric(repo, capsys):
    worker = JobWorker(repo, {"process": lambda job: []})
    repo.create_job("j-emf", "sess1", "process")
    worker.run_next()
    import json
    emf = [json.loads(ln) for ln in capsys.readouterr().out.splitlines()
           if ln.startswith("{") and "_aws" in ln]
    assert emf and emf[-1]["JobDone"] == 1 and emf[-1]["kind"] == "process"
    assert emf[-1]["JobWaitSec"] >= 0 and emf[-1]["JobDurationSec"] >= 0


def test_busy_count_zero_when_idle_and_restored_after_error(repo):
    def boom(job):
        raise RuntimeError("炸")

    worker = JobWorker(repo, {"process": boom})
    assert worker.busy_count == 0
    repo.create_job("j-busy", "sess1", "process")
    worker.run_next()
    assert worker.busy_count == 0  # finally 要歸還，不然 BusyWorkers 會永遠虛高


def test_emit_queue_sample_reports_backpressure(repo, capsys):
    worker = JobWorker(repo, {}, workers=6)
    repo.create_job("j-q1", "sess1", "process")
    repo.create_job("j-q2", "sess1", "render")
    worker.emit_queue_sample()
    import json
    emf = [json.loads(ln) for ln in capsys.readouterr().out.splitlines()
           if ln.startswith("{") and "_aws" in ln]
    overall = emf[-1]
    assert overall["QueuedJobs"] == 2 and overall["WorkerCount"] == 6
    assert overall["OldestQueuedAgeSec"] >= 0 and overall["BusyWorkers"] == 0


def test_empty_handed_job_emits_job_empty(repo, capsys):
    worker = JobWorker(repo, {"angle": lambda job: ["切角「XX」撐不出一支好片"]})
    repo.create_angle_job("j-empty", "sess1", {"id": "a1"})
    worker.run_next()
    import json
    emf = [json.loads(ln) for ln in capsys.readouterr().out.splitlines()
           if ln.startswith("{") and "_aws" in ln]
    assert emf[-1]["JobEmpty"] == 1 and emf[-1]["JobDone"] == 1


def test_recover_emits_jobs_recovered(repo, capsys):
    repo.create_job("j-r1", "sess1", "process")
    repo.claim_next_job()  # → running，模擬被砍斷
    worker = JobWorker(repo, {})
    n = worker.recover()
    assert n == 1
    import json
    emf = [json.loads(ln) for ln in capsys.readouterr().out.splitlines()
           if ln.startswith("{") and "_aws" in ln]
    assert emf[-1]["JobsRecovered"] == 1


def test_stalled_running_count(repo, pool):
    repo.create_job("j-stall", "sess1", "process")
    repo.claim_next_job()
    assert repo.stalled_running_count(900.0) == 0  # 剛 claim，還新鮮
    with pool.connection() as conn:  # 把 updated_at 倒退 20 分鐘，模擬卡死
        conn.execute("UPDATE jobs SET updated_at='2020-01-01T00:00:00+00:00' WHERE id='j-stall'")
    assert repo.stalled_running_count(900.0) == 1


def test_alive_worker_threads_counts_only_started(repo):
    worker = JobWorker(repo, {}, workers=2, sample_interval=None)
    assert worker.alive_worker_threads() == 0
    worker.start()
    try:
        assert worker.alive_worker_threads() == 2
    finally:
        worker.stop()
    assert worker.alive_worker_threads() == 0


def test_worker_logs_job_lifecycle_with_ids(repo, capsys):
    worker = JobWorker(repo, {"process": lambda job: []})
    repo.create_job("j-log", "sess1", "process")
    worker.run_next()
    out = capsys.readouterr().out
    assert "[worker]" in out and "claim job=j-log kind=process session=sess1" in out
    assert "done job=j-log" in out and "empty=False" in out


def test_heartbeat_log_line(repo, capsys):
    worker = JobWorker(repo, {}, workers=6)
    worker.emit_queue_sample()
    out = capsys.readouterr().out
    assert "[worker] heartbeat alive=0/6 busy=0" in out
