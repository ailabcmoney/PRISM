"""App-scoped dependency container; no request-global database singletons."""

from dataclasses import dataclass

from fastapi import Request

from backend.application.create_batch import CreateGenerationBatch
from backend.application.job_control import CancelGenerationBatch, CancelJob, RetryJob
from backend.application.queries import FoundationQueries
from backend.application.register_source import RegisterSourceMedia
from backend.application.stream_events import StreamBatchEvents
from backend.config import Settings


@dataclass(frozen=True, slots=True)
class ApiContainer:
    settings: Settings
    register_source: RegisterSourceMedia
    create_batch: CreateGenerationBatch
    retry_job: RetryJob
    cancel_job: CancelJob
    cancel_batch: CancelGenerationBatch
    queries: FoundationQueries
    event_stream: StreamBatchEvents


def get_container(request: Request) -> ApiContainer:
    return request.app.state.container
