"""RFC 9457 Problem responses and correlation IDs (S1-07 AC02, AC03).

Every error response is application/problem+json with type, title, status, detail and the
request's correlation_id. Validation errors list the failing fields but never echo input values.
Unexpected errors return a generic 500 without exception text.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response

from core.errors import (
    AuthenticationFailed,
    Conflict,
    InvalidEvent,
    MissingTenantContext,
    NotFound,
    NotImplementedYet,
    PermissionDenied,
)

logger = logging.getLogger("trustdesk.api")

CORRELATION_HEADER = "X-Correlation-Id"
CLIENT_TRACE_HEADER = "X-Client-Trace-Id"
PROBLEM_MEDIA_TYPE = "application/problem+json"
_PROBLEM_BASE = "urn:trustdesk:problem:"
# Callers may pass their own correlation ID for tracing; anything else is replaced.
_CORRELATION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{7,63}$")
_TITLES = {
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    409: "Conflict",
    413: "Content Too Large",
    415: "Unsupported Media Type",
    422: "Unprocessable Content",
    500: "Internal Server Error",
    501: "Not Implemented",
}


def correlation_id(request: Request) -> str:
    """The correlation ID assigned to this request by the middleware."""
    value = getattr(request.state, "correlation_id", None)
    return value if isinstance(value, str) else "unknown"


def problem(
    request: Request,
    status: int,
    slug: str,
    detail: str,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build a Problem response carrying the correlation ID."""
    cid = correlation_id(request)
    body = {
        "type": f"{_PROBLEM_BASE}{slug}",
        "title": _TITLES.get(status, "Error"),
        "status": status,
        "detail": detail,
        "correlation_id": cid,
    }
    return JSONResponse(
        body,
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers={CORRELATION_HEADER: cid, **(headers or {})},
    )


def install(app: FastAPI) -> None:
    """Register the correlation middleware and every exception handler."""

    @app.middleware("http")
    async def assign_correlation_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # The audited correlation ID is always server-generated, so a caller cannot add events to
        # another request's sequence. A well-formed client value is kept only as an untrusted
        # trace field, echoed back and never written to audit.
        supplied = request.headers.get(CORRELATION_HEADER, "")
        request.state.client_trace_id = supplied if _CORRELATION.fullmatch(supplied) else None
        request.state.correlation_id = f"corr-{uuid.uuid4()}"
        response = await call_next(request)
        response.headers[CORRELATION_HEADER] = request.state.correlation_id
        if request.state.client_trace_id is not None:
            response.headers[CLIENT_TRACE_HEADER] = request.state.client_trace_id
        return response

    @app.exception_handler(AuthenticationFailed)
    async def _unauthorized(request: Request, exc: AuthenticationFailed) -> JSONResponse:
        return problem(
            request, 401, "unauthorized", "invalid credentials", {"WWW-Authenticate": "Bearer"}
        )

    @app.exception_handler(MissingTenantContext)
    async def _no_tenant(request: Request, exc: MissingTenantContext) -> JSONResponse:
        return problem(request, 401, "unauthorized", "invalid credentials")

    @app.exception_handler(PermissionDenied)
    async def _forbidden(request: Request, exc: PermissionDenied) -> JSONResponse:
        return problem(request, 403, "forbidden", "this role may not perform this action")

    @app.exception_handler(NotFound)
    async def _not_found(request: Request, exc: NotFound) -> JSONResponse:
        # One message for unknown and other-tenant records alike (SEC-M2).
        return problem(request, 404, "not-found", "resource not found")

    @app.exception_handler(Conflict)
    async def _conflict(request: Request, exc: Conflict) -> JSONResponse:
        return problem(request, 409, "conflict", str(exc))

    @app.exception_handler(InvalidEvent)
    async def _invalid_event(request: Request, exc: InvalidEvent) -> JSONResponse:
        return problem(request, 422, "invalid-event", str(exc))

    @app.exception_handler(NotImplementedYet)
    async def _not_implemented(request: Request, exc: NotImplementedYet) -> JSONResponse:
        return problem(request, 501, "not-implemented", str(exc))

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(p) for p in err.get("loc", ())) for err in exc.errors()})
        return problem(request, 422, "validation", "invalid request: " + ", ".join(fields))

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        status = exc.status_code
        return problem(request, status, f"http-{status}", _TITLES.get(status, "error").lower())

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled error type=%s correlation_id=%s",
            type(exc).__name__,
            correlation_id(request),
        )
        return problem(request, 500, "internal", "internal error")
