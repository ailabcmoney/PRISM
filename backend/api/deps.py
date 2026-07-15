"""依賴注入：Repo / JobWorker / Storage 掛在 app.state，路由從這裡取。"""

from __future__ import annotations

from fastapi import Request

from backend.jobs.worker import JobWorker
from backend.store.blobs import Storage
from backend.store.repo import Repo


def get_repo(request: Request) -> Repo:
    return request.app.state.repo


def get_worker(request: Request) -> JobWorker:
    return request.app.state.worker


def get_storage(request: Request) -> Storage:
    return request.app.state.storage
