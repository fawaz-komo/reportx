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
    """Address used for rate limiting and audit logs.

    With TRUST_PROXY_HEADERS the address is read from X-Forwarded-For, counting TRUSTED_PROXY_HOPS entries
    from the right. The leftmost entry is whatever the client chose to send, so it is never used while
    trusted proxies have appended their own entries after it.
    """
    settings = request.app.state.settings
    if settings.trust_proxy_headers:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if chain:
            return chain[max(len(chain) - settings.trusted_proxy_hops, 0)]
    return request.client.host if request.client else "unknown"
