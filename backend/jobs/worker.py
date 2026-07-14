"""行程內的持久 job worker。

一次跑一支（ASR 吃滿 CPU，並行沒有意義）。狀態全在 SQLite：
- run_next() 同步跑一支，方便單測與 e2e（不必跟 thread 的時序賽跑）。
- start()/stop() 是 thread 版，正式服務用；loop 就是不斷呼叫 run_next()。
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
    def __init__(self, repo: Repo, handlers: dict[str, JobHandler]) -> None:
        self.repo = repo
        self.handlers = handlers
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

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
        self._thread = threading.Thread(target=self._loop, name="prism-job-worker", daemon=True)
        self._thread.start()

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
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None
