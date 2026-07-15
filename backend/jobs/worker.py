"""行程內的持久 job worker。

可開多條 worker thread（claim_next_job 的 FOR UPDATE SKIP LOCKED 保證不搶同一支）。
angle/render job 大半時間在等 LLM 回應（I/O bound），並行才吃得滿 16 vCPU；
ASR 吃滿 CPU 的 process job 與 render 同跑會慢一點但不會壞。
- run_next() 同步跑一支，方便單測與 e2e（不必跟 thread 的時序賽跑）。
- start()/stop() 是 thread 版，正式服務用；每條 loop 就是不斷呼叫 run_next()。
- recover() 在啟動時把上次被砍在 running 的 job 重設回 queued（設計 §9 持久 job）。
"""

from __future__ import annotations

from collections.abc import Callable
import threading
import traceback

from backend.store.models import Job
from backend.store.repo import Repo

JobHandler = Callable[[Job], list[str]]

_IDLE_SLEEP = 1.0


class JobWorker:
    def __init__(self, repo: Repo, handlers: dict[str, JobHandler], workers: int = 1) -> None:
        self.repo = repo
        self.handlers = handlers
        self.workers = max(1, workers)
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def run_next(self) -> bool:
        job = self.repo.claim_next_job()
        if job is None:
            return False
        handler = self.handlers.get(job.kind)
        if handler is None:
            self.repo.fail_job(job.id, f"沒有註冊 job kind 的 handler：{job.kind}")
            return True
        try:
            warnings = handler(job)
            self.repo.finish_job(job.id, warnings=warnings or [])
        except Exception as exc:  # noqa: BLE001 — job 失敗要記錄、不能讓 worker thread 死掉
            traceback.print_exc()
            self.repo.fail_job(job.id, f"{type(exc).__name__}: {exc}")
        return True

    def recover(self) -> int:
        return self.repo.reset_running_jobs()

    def start(self) -> None:
        self.recover()
        self._stop.clear()
        self._threads = [
            threading.Thread(target=self._loop, name=f"prism-job-worker-{i}", daemon=True)
            for i in range(self.workers)
        ]
        for t in self._threads:
            t.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if not self.run_next():
                    self._stop.wait(_IDLE_SLEEP)
            except Exception:  # noqa: BLE001 — loop 永遠不能因單支 job 死掉
                traceback.print_exc()
                self._stop.wait(_IDLE_SLEEP)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=timeout)
        self._threads = []
