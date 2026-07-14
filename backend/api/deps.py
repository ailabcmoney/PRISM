"""依賴注入：Repo 與 JobWorker 掛在 app.state，路由從這裡取。"""

from __future__ import annotations

from fastapi import Request

from backend.jobs.worker import JobWorker
from backend.store.repo import Repo


def get_repo(request: Request) -> Repo:
    return request.app.state.repo


def get_worker(request: Request) -> JobWorker:
    return request.app.state.worker
