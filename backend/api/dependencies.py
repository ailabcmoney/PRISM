"""App-scoped dependency container; no request-global database singletons."""

from dataclasses import dataclass

from fastapi import Request

from backend.application.create_batch import CreateGenerationBatch
from backend.application.queries import FoundationQueries
from backend.application.register_source import RegisterSourceMedia
from backend.config import Settings


@dataclass(frozen=True, slots=True)
class ApiContainer:
    settings: Settings
    register_source: RegisterSourceMedia
    create_batch: CreateGenerationBatch
    queries: FoundationQueries


def get_container(request: Request) -> ApiContainer:
    return request.app.state.container
