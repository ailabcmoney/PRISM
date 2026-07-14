"""Minimal structured request logging and process-local counters."""

from collections import Counter
import json
import logging
from threading import Lock
from typing import Any


REQUEST_LOGGER = logging.getLogger("prism.http")


class Metrics:
    """Thread-safe counters that can later be exported by a production adapter."""

    def __init__(self) -> None:
        self._values: Counter[str] = Counter()
        self._lock = Lock()

    def increment(self, name: str, value: int = 1) -> None:
        with self._lock:
            self._values[name] += value

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._values)


METRICS = Metrics()


def log_http_request(**fields: Any) -> None:
    """Log metadata only; callers never pass bodies, locators, or credentials."""

    REQUEST_LOGGER.info(
        json.dumps(fields, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    )
