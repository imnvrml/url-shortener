"""HTTP middleware: request ids, access logs, body-size limit, timeouts, rate limiting."""

from __future__ import annotations

import asyncio
import logging
import re
import time
import uuid

from fastapi import FastAPI, Request
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from .errors import error_response
from .ratelimit import RateLimiter

access_logger = logging.getLogger("url_shortener.access")
logger = logging.getLogger("url_shortener")

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MAX_BODY_BYTES = 16 * 1024
# Paths that bypass rate limiting so that probes never get throttled.
UNLIMITED_PATHS = frozenset({"/v1/health"})


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def install_middleware(app: FastAPI, limiter: RateLimiter, timeout_seconds: float) -> None:
    # Starlette runs the middleware added last first, so the order below is
    # innermost -> outermost: rate limit, timeout, request context.

    @app.middleware("http")
    async def rate_limit(request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.url.path in UNLIMITED_PATHS:
            return await call_next(request)
        decision = limiter.check(_client_ip(request))
        headers = {
            "X-RateLimit-Limit": str(decision.limit),
            "X-RateLimit-Remaining": str(decision.remaining),
        }
        if not decision.allowed:
            headers["Retry-After"] = str(decision.retry_after_seconds)
            return error_response(
                request, 429, "rate_limited", "Too many requests, slow down", headers=headers
            )
        response = await call_next(request)
        response.headers.update(headers)
        return response

    @app.middleware("http")
    async def request_timeout(request: Request, call_next: RequestResponseEndpoint) -> Response:
        try:
            return await asyncio.wait_for(call_next(request), timeout=timeout_seconds)
        except TimeoutError:
            logger.warning(
                "request_timeout",
                extra={"path": request.url.path, "timeout_seconds": timeout_seconds},
            )
            return error_response(request, 504, "timeout", "The request took too long")

    @app.middleware("http")
    async def request_context(request: Request, call_next: RequestResponseEndpoint) -> Response:
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        request_id = incoming if _VALID_REQUEST_ID.fullmatch(incoming) else uuid.uuid4().hex
        request.state.request_id = request_id
        start = time.perf_counter()

        content_length = request.headers.get("content-length")
        if content_length is not None and (
            not content_length.isdigit() or int(content_length) > MAX_BODY_BYTES
        ):
            response: Response = error_response(
                request, 413, "payload_too_large", f"Request body exceeds {MAX_BODY_BYTES} bytes"
            )
        else:
            try:
                response = await call_next(request)
            except Exception:
                # Never crash: log with the request id and answer with a JSON 500.
                logger.exception("unhandled_exception", extra={"request_id": request_id})
                response = error_response(
                    request, 500, "internal_error", "An unexpected error occurred"
                )

        response.headers[REQUEST_ID_HEADER] = request_id
        principal = getattr(request.state, "principal", None)
        access_logger.info(
            "request",
            extra={
                "request_id": request_id,
                "method": request.method,
                # Path only: query strings may carry user data.
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                "client_ip": _client_ip(request),
                "api_key_prefix": principal.key_prefix if principal else None,
            },
        )
        return response
