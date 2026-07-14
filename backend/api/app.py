"""FastAPI application factory for the PRISM backend contract."""

from time import perf_counter
import re
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.api.dependencies import ApiContainer
from backend.api.errors import install_exception_handlers
from backend.api.routes import artifacts, batches, events, jobs, sources
from backend.api.schemas import ErrorResponse
from backend.observability import METRICS, log_http_request


_TRACE_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")


def create_app(container: ApiContainer) -> FastAPI:
    error_responses = {
        status_code: {
            "model": ErrorResponse,
            "description": description,
        }
        for status_code, description in (
            (404, "Resource not found"),
            (409, "Request conflicts with current state"),
            (422, "Request validation failed"),
            (500, "Internal server error"),
        )
    }
    app = FastAPI(
        title="PRISM Backend API",
        version="1.0.0",
        responses=error_responses,
    )
    app.state.container = container
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(container.settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "Idempotency-Key",
            "Last-Event-ID",
            "X-Trace-Id",
        ],
    )

    @app.middleware("http")
    async def trace_requests(request: Request, call_next):
        supplied = request.headers.get("X-Trace-Id", "")
        trace_id = supplied if _TRACE_PATTERN.fullmatch(supplied) else uuid4().hex
        request.state.trace_id = trace_id
        started = perf_counter()
        response = await call_next(request)
        response.headers["X-Trace-Id"] = trace_id
        duration_ms = round((perf_counter() - started) * 1_000, 3)
        METRICS.increment("http_requests_total")
        log_http_request(
            traceId=trace_id,
            method=request.method,
            route=request.url.path,
            status=response.status_code,
            durationMs=duration_ms,
        )
        return response

    install_exception_handlers(app)
    app.include_router(sources.router, prefix="/v1")
    app.include_router(batches.router, prefix="/v1")
    app.include_router(jobs.router, prefix="/v1")
    app.include_router(artifacts.router, prefix="/v1")
    app.include_router(events.router, prefix="/v1")
    return app
