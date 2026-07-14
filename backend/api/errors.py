"""Stable error envelopes and trace-aware FastAPI exception handlers."""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.api.schemas import ErrorResponse
from backend.domain.jobs import InvalidJobTransition


LOGGER = logging.getLogger("prism.api.errors")


def _trace_id(request: Request) -> str:
    return str(getattr(request.state, "trace_id", "trace-unavailable"))


def _response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
) -> JSONResponse:
    payload = ErrorResponse(
        code=code,
        message=message,
        details=details or {},
        trace_id=_trace_id(request),
    )
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(by_alias=True, mode="json"),
        headers={"X-Trace-Id": _trace_id(request)},
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def validation_error(
        request: Request, error: RequestValidationError
    ) -> JSONResponse:
        details = {
            "errors": [
                {
                    "location": list(item["loc"]),
                    "type": item["type"],
                    "message": item["msg"],
                }
                for item in error.errors()
            ]
        }
        return _response(
            request,
            status_code=422,
            code="request_validation_error",
            message="request validation failed",
            details=details,
        )

    @app.exception_handler(LookupError)
    async def not_found(request: Request, error: LookupError) -> JSONResponse:
        message = str(error.args[0]) if error.args else "resource not found"
        return _response(
            request,
            status_code=404,
            code="not_found",
            message=message,
        )

    @app.exception_handler(InvalidJobTransition)
    async def invalid_transition(
        request: Request, error: InvalidJobTransition
    ) -> JSONResponse:
        return _response(
            request,
            status_code=409,
            code="invalid_job_transition",
            message=str(error),
        )

    @app.exception_handler(ValueError)
    async def invalid_value(request: Request, error: ValueError) -> JSONResponse:
        if str(error) == "idempotency_conflict":
            return _response(
                request,
                status_code=409,
                code="idempotency_conflict",
                message="idempotency key was already used for another request",
            )
        return _response(
            request,
            status_code=422,
            code="invalid_input",
            message=str(error),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(
        request: Request, error: StarletteHTTPException
    ) -> JSONResponse:
        return _response(
            request,
            status_code=error.status_code,
            code="not_found" if error.status_code == 404 else "http_error",
            message=str(error.detail),
        )

    @app.exception_handler(Exception)
    async def internal_error(request: Request, error: Exception) -> JSONResponse:
        LOGGER.exception("unhandled API error trace_id=%s", _trace_id(request))
        return _response(
            request,
            status_code=500,
            code="internal_error",
            message="internal server error",
        )
