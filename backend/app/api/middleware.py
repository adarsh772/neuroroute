"""ASGI middleware for request IDs, body limits, and rate limiting."""

from __future__ import annotations

import uuid
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from app.api.errors import error_payload
from app.api.rate_limit import InMemoryRateLimiter


class RequestIDMiddleware:
    """Attach a stable request ID to request state and response headers."""

    def __init__(self, app: Any, header_name: str = "X-Request-ID") -> None:
        self.app = app
        self.header_name = header_name

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        raw = headers.get(self.header_name)
        try:
            request_id = str(uuid.UUID(raw)) if raw else str(uuid.uuid4())
        except (TypeError, ValueError):
            request_id = str(uuid.uuid4())

        scope.setdefault("state", {})
        scope["state"]["request_id"] = request_id

        async def send_with_header(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                mutable = MutableHeaders(scope=message)
                mutable[self.header_name] = request_id
            await send(message)

        await self.app(scope, receive, send_with_header)


class BodySizeLimitMiddleware:
    """Reject oversized request bodies with a structured 413 response."""

    def __init__(self, app: Any, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max(1, int(max_bytes))

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length:
            try:
                length = int(content_length)
            except (TypeError, ValueError):
                length = 0
            if length > self.max_bytes:
                await self._reject(scope, receive, send)
                return

        # Unknown/chunked bodies must be buffered so the limit can be enforced.
        if content_length is None:
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                body.extend(message.get("body", b""))
                if len(body) > self.max_bytes:
                    await self._reject(scope, receive, send)
                    return
                if not message.get("more_body", False):
                    break

            replayed = False

            async def replay() -> dict[str, Any]:
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {
                        "type": "http.request",
                        "body": bytes(body),
                        "more_body": False,
                    }
                return {"type": "http.disconnect"}

            await self.app(scope, replay, send)
            return

        await self.app(scope, receive, send)

    async def _reject(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        request_id = scope.get("state", {}).get("request_id")
        response = JSONResponse(
            status_code=413,
            content=error_payload(
                code="payload_too_large",
                message=(
                    f"Request body exceeds the {self.max_bytes} byte limit"
                ),
                request_id=request_id,
            ),
        )
        await response(scope, receive, send)


class RateLimitMiddleware:
    """Apply the configured per-client rate limit."""

    def __init__(self, app: Any, limiter: InMemoryRateLimiter) -> None:
        self.app = app
        self.limiter = limiter

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        client = scope.get("client")
        key = client[0] if client else "unknown"
        allowed, retry_after = self.limiter.check(key, path)
        if not allowed:
            request_id = scope.get("state", {}).get("request_id")
            response = JSONResponse(
                status_code=429,
                headers={"Retry-After": str(int(retry_after) + 1)},
                content=error_payload(
                    code="rate_limit_exceeded",
                    message="Too many requests; retry later",
                    details={"retry_after_s": round(retry_after, 3)},
                    request_id=request_id,
                ),
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)


__all__ = [
    "BodySizeLimitMiddleware",
    "RateLimitMiddleware",
    "RequestIDMiddleware",
]
