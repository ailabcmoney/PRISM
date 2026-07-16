"""CloudWatch EMF metrics——印到 stdout，順著既有 awslogs 管道自動變成 metrics。

Lightsail 沒有 instance profile，也不想在容器裡多養 agent 或多發 IAM 權限；
EMF（Embedded Metric Format）只需要 logs:PutLogEvents——docker awslogs driver
本來就在用的權限。CloudWatch 收到帶 _aws 信封的 JSON log 行會自動抽成 metrics。
本機開發沒接 CloudWatch 時，這些行只是多幾行結構化 log，無害。
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import sys
import time

NAMESPACE = "PRISM"

# EMF 的 Unit 宣告：讓 CloudWatch 圖表軸有單位，不在表上的用 None。
_UNITS = {
    "QueuedJobs": "Count",
    "RunningJobs": "Count",
    "OldestQueuedAgeSec": "Seconds",
    "BusyWorkers": "Count",
    "WorkerCount": "Count",
    "JobWaitSec": "Seconds",
    "JobDurationSec": "Seconds",
    "JobDone": "Count",
    "JobError": "Count",
    "JobEmpty": "Count",
    "JobsRecovered": "Count",
    "WorkerThreadsAlive": "Count",
    "StalledRunningJobs": "Count",
}


def emit(metrics: dict[str, float], dimensions: dict[str, str] | None = None) -> None:
    """發一筆 EMF。絕不 raise——metrics 是旁路，不能弄掛 worker/請求路徑。"""
    try:
        dims = dimensions or {}
        body: dict = {
            "_aws": {
                "Timestamp": int(time.time() * 1000),
                "CloudWatchMetrics": [
                    {
                        "Namespace": NAMESPACE,
                        "Dimensions": [list(dims.keys())],
                        "Metrics": [
                            {"Name": name, "Unit": _UNITS.get(name, "None")}
                            for name in metrics
                        ],
                    }
                ],
            },
            **dims,
            **metrics,
        }
        print(json.dumps(body, ensure_ascii=False), file=sys.stdout, flush=True)
    except Exception:  # noqa: BLE001 — 旁路失敗靜默丟棄
        pass


def age_sec(created_at_iso: str | None) -> float:
    """ISO 時間戳到現在的秒數（負值夾 0；解析失敗回 0——observability 不丟例外）。"""
    if not created_at_iso:
        return 0.0
    try:
        created = datetime.fromisoformat(created_at_iso.replace("Z", "+00:00"))
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - created).total_seconds())
    except ValueError:
        return 0.0
