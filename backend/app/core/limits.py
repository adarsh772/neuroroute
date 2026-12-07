"""slowapi limiter for the expensive inference gateway routes.

The custom ASGI limiter in ``app.api.middleware`` remains a broad per-process
guard (60 requests/minute by default).  This second, slowapi-backed limit is
scoped to the routes that can spend provider quota: ``/infer``, ``/route`` and
``/compare``.  The default is 12 requests/minute per client IP.
"""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import api as api_config


def client_ip(request: Request) -> str:
    """Resolve the caller IP, honouring the proxy header set by Railway/Vercel."""

    forwarded = (request.headers.get("x-forwarded-for") or "").strip()
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    real_ip = (request.headers.get("x-real-ip") or "").strip()
    if real_ip:
        return real_ip
    return get_remote_address(request)


inference_limiter = Limiter(
    key_func=client_ip,
    enabled=bool(api_config.rate_limit_enabled)
    and bool(api_config.inference_rate_limit_enabled),
    headers_enabled=True,
    key_style="endpoint",
    retry_after="60",
)

INFERENCE_RATE_LIMIT = api_config.inference_rate_limit


__all__ = ["INFERENCE_RATE_LIMIT", "client_ip", "inference_limiter"]
