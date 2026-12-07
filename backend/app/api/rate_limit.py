"""Small in-process rate limiter for the MVP API."""

from __future__ import annotations

import time
from dataclasses import dataclass


@dataclass
class _Bucket:
    window_started: float
    count: int


class InMemoryRateLimiter:
    """Fixed-window per-client limiter.

    This is intentionally process-local.  A production deployment should
    replace it with Redis or a gateway-level limiter when running multiple
    workers.
    """

    def __init__(
        self,
        *,
        enabled: bool = True,
        limit: int = 60,
        window_s: int = 60,
        exempt_paths: set[str] | None = None,
    ) -> None:
        self.enabled = enabled
        self.limit = max(1, int(limit))
        self.window_s = max(1.0, float(window_s))
        self.exempt_paths = exempt_paths or {"/health", "/api/v1/health"}
        self._buckets: dict[str, _Bucket] = {}

    def reset(self) -> None:
        self._buckets.clear()

    def check(self, key: str, path: str) -> tuple[bool, float]:
        """Return ``(allowed, retry_after_seconds)``."""

        if not self.enabled or path in self.exempt_paths:
            return True, 0.0

        now = time.monotonic()
        bucket = self._buckets.get(key)
        if bucket is None or now - bucket.window_started >= self.window_s:
            self._buckets[key] = _Bucket(window_started=now, count=1)
            return True, 0.0

        if bucket.count >= self.limit:
            retry_after = max(
                0.0, self.window_s - (now - bucket.window_started)
            )
            return False, retry_after

        bucket.count += 1
        return True, 0.0


__all__ = ["InMemoryRateLimiter"]
