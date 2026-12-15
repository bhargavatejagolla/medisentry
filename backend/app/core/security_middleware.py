from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from uuid import uuid4

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from .config import get_settings

_logger = logging.getLogger("medisentry.http")


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by (bucket, client_ip)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._events: dict[tuple[str, str], deque[float]] = {}

    def allow(self, bucket: str, client_ip: str, *, max_requests: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        key = (bucket, client_ip)
        with self._lock:
            dq = self._events.setdefault(key, deque())
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - dq[0])))
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


rate_limiter = SlidingWindowRateLimiter()


def _rate_bucket_for_request(request: Request) -> tuple[str, int] | None:
    settings = get_settings()
    path = request.url.path
    method = request.method.upper()
    if method == "POST" and path.endswith("/ai-explanation"):
        return ("ai", settings.rate_limit_ai_max)
    if method == "POST" and (path.endswith("/documents") or path.endswith("/prescription-jobs")):
        return ("upload", settings.rate_limit_upload_max)
    if method == "POST" and path.endswith("/resolve"):
        return ("resolution", settings.rate_limit_upload_max)
    if path.startswith("/api/v1/auth"):
        return ("auth", settings.rate_limit_auth_max)
    return None


class SecurityAndObservabilityMiddleware(BaseHTTPMiddleware):
    """Adds correlation IDs, security headers, rate limiting, and privacy-safe structured logs."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid4())
        request.state.request_id = request_id
        settings = get_settings()

        if settings.rate_limit_enabled:
            bucket_info = _rate_bucket_for_request(request)
            if bucket_info is not None:
                bucket, max_req = bucket_info
                client_ip = request.client.host if request.client else "unknown"
                allowed, retry_after = rate_limiter.allow(
                    bucket,
                    client_ip,
                    max_requests=max_req,
                    window_seconds=settings.rate_limit_window_seconds,
                )
                if not allowed:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Rate limit exceeded; please retry shortly.", "request_id": request_id},
                        headers={"Retry-After": str(retry_after), "X-Request-ID": request_id},
                    )

        t0 = time.perf_counter()
        response = await call_next(request)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        _logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "latency_ms": latency_ms,
                }
            )
        )
        return response
