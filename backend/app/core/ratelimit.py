"""A small in-memory fixed-window rate limiter.

Limitation: state is per process. Behind several workers/instances use a shared limiter
(for example at the reverse proxy). This is documented in the README.
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict

from fastapi import Request

from app.core.errors import RateLimited


class RateLimiter:
    def __init__(self, limit: int, window_seconds: int, enabled: bool = True):
        self.limit = limit
        self.window = window_seconds
        self.enabled = enabled
        self._hits: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        if not self.enabled:
            return
        now = time.monotonic()
        cutoff = now - self.window
        with self._lock:
            hits = [t for t in self._hits[key] if t > cutoff]
            if len(hits) >= self.limit:
                retry = max(1, math.ceil(self.window - (now - hits[0])))
                self._hits[key] = hits
                raise RateLimited(
                    "Too many requests. Please try again later.",
                    headers={"Retry-After": str(retry)},
                )
            hits.append(now)
            self._hits[key] = hits
            if len(self._hits) > 10_000:  # opportunistic cleanup
                for k in [k for k, v in self._hits.items() if not v or v[-1] <= cutoff]:
                    del self._hits[k]

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_ip(request: Request) -> str:
    settings = request.app.state.settings
    if settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
