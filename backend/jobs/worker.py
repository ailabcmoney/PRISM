"""行程內的持久 job worker。

可開多條 worker thread（claim_next_job 的 FOR UPDATE SKIP LOCKED 保證不搶同一支）。
angle/render job 大半時間在等 LLM 回應（I/O bound），並行才吃得滿 16 vCPU；
ASR 吃滿 CPU 的 process job 與 render 同跑會慢一點但不會壞。
- run_next() 同步跑一支，方便單測與 e2e（不必跟 thread 的時序賽跑）。
- start()/stop() 是 thread 版，正式服務用；每條 loop 就是不斷呼叫 run_next()。
- recover() 在啟動時把上次被砍在 running 的 job 重設回 queued（設計 §9 持久 job）。

可觀測性（CloudWatch EMF，經 stdout → awslogs）：
- 每支 job 完成/失敗時發 JobDone/JobError + JobWaitSec（排隊等待）+ JobDurationSec。
- 背景 sampler 每 _SAMPLE_SEC 發 QueuedJobs/RunningJobs（按 kind）、
  OldestQueuedAgeSec（隊首等多久＝最誠實的背壓指標）、BusyWorkers/WorkerCount。
"""

from __future__ import annotations

from collections.abc import Callable
import threading
import time
import traceback

from backend.obs import metrics
from backend.store.models import Job
from backend.store.repo import Repo

JobHandler = Callable[[Job], list[str]]

_IDLE_SLEEP = 1.0
_SAMPLE_SEC = 60.0
_STALLED_SEC = 15 * 60.0  # running 且 updated_at 超過這麼久沒動＝疑似卡死

# done 但沒有產出的 job（撐不出片/審片退光/沒有候選）——使用者體感是「跑完卻不見了」，
# 必須與真正出片的 JobDone 分開計量，空手率才看得見。字樣對應各 handler 的 warning。
_EMPTY_MARKERS = ("撐不出", "審片未過", "沒有產出", "未產出", "全被審片閘門退件")


class JobWorker:
    def __init__(
        self,
        repo: Repo,
        handlers: dict[str, JobHandler],
        workers: int = 1,
        sample_interval: float | None = _SAMPLE_SEC,
    ) -> None:
        self.repo = repo
        self.handlers = handlers
        self.workers = max(1, workers)
        self.sample_interval = sample_interval
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._busy = 0
        self._busy_lock = threading.Lock()

    @property
    def busy_count(self) -> int:
        """正在執行 handler 的 thread 數（/api/health 與 BusyWorkers metric 用）。"""
        with self._busy_lock:
            return self._busy

    def run_next(self) -> bool:
        job = self.repo.claim_next_job()
        if job is None:
            return False
        thread = threading.current_thread().name
        handler = self.handlers.get(job.kind)
        if handler is None:
            self.repo.fail_job(job.id, f"沒有註冊 job kind 的 handler：{job.kind}")
            metrics.emit({"JobError": 1}, {"kind": job.kind})
            return True
        wait_sec = metrics.age_sec(job.created_at)
        started = time.monotonic()
        # 人讀的生命週期 log（→ CloudWatch Logs 可用 job id 全文檢索）；
        # 量化那份走 EMF metrics，兩者互補。
        print(
            f"[worker] {thread} claim job={job.id} kind={job.kind}"
            f" session={job.session_id} wait={wait_sec:.1f}s",
            flush=True,
        )
        with self._busy_lock:
            self._busy += 1
        try:
            warnings = handler(job)
            self.repo.finish_job(job.id, warnings=warnings or [])
            empty = any(m in w for w in (warnings or []) for m in _EMPTY_MARKERS)
            dur = round(time.monotonic() - started, 1)
            print(
                f"[worker] {thread} done job={job.id} kind={job.kind}"
                f" dur={dur}s empty={empty} warnings={len(warnings or [])}",
                flush=True,
            )
            out: dict[str, float] = {
                "JobDone": 1,
                "JobWaitSec": round(wait_sec, 1),
                "JobDurationSec": dur,
            }
            if empty:
                out["JobEmpty"] = 1
            metrics.emit(out, {"kind": job.kind})
        except Exception as exc:  # noqa: BLE001 — job 失敗要記錄、不能讓 worker thread 死掉
            traceback.print_exc()
            dur = round(time.monotonic() - started, 1)
            print(
                f"[worker] {thread} error job={job.id} kind={job.kind}"
                f" dur={dur}s err={type(exc).__name__}: {exc}",
                flush=True,
            )
            self.repo.fail_job(job.id, f"{type(exc).__name__}: {exc}")
            metrics.emit(
                {"JobError": 1, "JobWaitSec": round(wait_sec, 1), "JobDurationSec": dur},
                {"kind": job.kind},
            )
        finally:
            with self._busy_lock:
                self._busy -= 1
        return True

    def alive_worker_threads(self) -> int:
        """還活著的 worker thread 數。< workers 代表有 thread 死掉（理論上 _loop 吞掉
        一切例外不該發生——所以這個數字一掉就是大事）。"""
        return sum(
            1
            for t in threading.enumerate()
            if t.name.startswith("prism-job-worker") and t.is_alive()
        )

    def emit_queue_sample(self) -> None:
        """發一輪 queue 深度/背壓/忙碌度/存活度 metrics。sampler 每輪呼叫；測試可直呼。"""
        stats = self.repo.queue_stats()
        for kind, n in stats["queued"].items():
            metrics.emit({"QueuedJobs": n}, {"kind": kind})
        for kind, n in stats["running"].items():
            metrics.emit({"RunningJobs": n}, {"kind": kind})
        alive = self.alive_worker_threads()
        stalled = self.repo.stalled_running_count(_STALLED_SEC)
        print(
            f"[worker] heartbeat alive={alive}/{self.workers} busy={self.busy_count}"
            f" queued={sum(stats['queued'].values())} running={sum(stats['running'].values())}"
            f" stalled={stalled}",
            flush=True,
        )
        metrics.emit(
            {
                "QueuedJobs": sum(stats["queued"].values()),
                "RunningJobs": sum(stats["running"].values()),
                "OldestQueuedAgeSec": round(metrics.age_sec(stats["oldest_queued_at"]), 1),
                "BusyWorkers": self.busy_count,
                "WorkerCount": self.workers,
                "WorkerThreadsAlive": alive,
                "StalledRunningJobs": stalled,
            }
        )

    def recover(self) -> int:
        n = self.repo.reset_running_jobs()
        if n:
            # 每一筆都是「被重啟/當機砍斷後撿回來重跑」的 job——job 遺失事件的直接計數。
            metrics.emit({"JobsRecovered": n})
        return n

    def start(self) -> None:
        self.recover()
        self._stop.clear()
        self._threads = [
            threading.Thread(target=self._loop, name=f"prism-job-worker-{i}", daemon=True)
            for i in range(self.workers)
        ]
        if self.sample_interval:
            self._threads.append(
                threading.Thread(target=self._sample_loop, name="prism-job-sampler", daemon=True)
            )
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

    def _sample_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.emit_queue_sample()
            except Exception:  # noqa: BLE001 — metrics 是旁路，不能弄死 sampler
                traceback.print_exc()
            self._stop.wait(self.sample_interval or _SAMPLE_SEC)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=timeout)
        self._threads = []
