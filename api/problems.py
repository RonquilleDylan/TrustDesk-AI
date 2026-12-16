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
from starlette.types import ASGIApp, Message, Receive, Scope, Send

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


# Every request body is capped before it is buffered or parsed, and before authentication runs
# (review FR-03). 64 KiB is the largest body any route accepts (webhooks); JSON routes need far
# less, and their models cap each field.
MAX_REQUEST_BODY_BYTES = 64 * 1024


class _BodyTooLarge(StarletteHTTPException):
    """Raised while the body is read. An HTTPException, so FastAPI's body parser re-raises it
    instead of turning it into a 400 parse error."""

    def __init__(self) -> None:
        super().__init__(413, "request body is too large")


class BodySizeLimitMiddleware:
    """Reject bodies over max_bytes with 413, by Content-Length or by counting the stream."""

    def __init__(self, app: ASGIApp, max_bytes: int = MAX_REQUEST_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        declared = request.headers.get("content-length")
        if declared is not None:
            if not declared.isdigit():
                await problem(request, 400, "bad-request", "invalid Content-Length")(
                    scope, receive, send
                )
                return
            if int(declared) > self.max_bytes:
                await self._too_large(request, scope, receive, send)
                return

        received = 0
        started = False

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    raise _BodyTooLarge()
            return message

        async def tracking_send(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracking_send)
        except _BodyTooLarge:
            if started:
                raise
            await self._too_large(request, scope, receive, send)

    @staticmethod
    async def _too_large(request: Request, scope: Scope, receive: Receive, send: Send) -> None:
        await problem(request, 413, "too-large", "request body is too large")(scope, receive, send)


def install(app: FastAPI) -> None:
    """Register the correlation middleware, the body size limit and every exception handler."""

    # Added first so it runs inside the correlation middleware and its 413 carries the ID.
    app.add_middleware(BodySizeLimitMiddleware)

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
        if isinstance(exc, _BodyTooLarge):
            return problem(request, 413, "too-large", "request body is too large")
        return problem(request, status, f"http-{status}", _TITLES.get(status, "error").lower())

    @app.exception_handler(Exception)
    async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled error type=%s correlation_id=%s",
            type(exc).__name__,
            correlation_id(request),
        )
        return problem(request, 500, "internal", "internal error")
