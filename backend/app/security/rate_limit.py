"""Configurable rate-limiting interface and local single-process implementation.

IMPORTANT:
`InMemoryRateLimiter` protects a single backend process only and is NOT shared
across multiple replicas/workers. Multi-instance production deployments MUST
plug in a distributed backend (e.g., Redis sliding-window limiter).
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from typing import Protocol

from app.core.exceptions import RateLimitError


class RateLimiter(Protocol):
    backend_name: str
    distributed: bool

    def check(self, key: str, *, max_requests: int, window_seconds: int) -> None: ...

    def reset(self) -> None: ...


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter for single-process environments."""

    backend_name = "memory"
    distributed = False

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, *, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - bucket[0])) + 1)
                raise RateLimitError(
                    "Rate limit exceeded for this endpoint.",
                    retry_after_seconds=retry_after,
                )
            bucket.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_default_limiter = InMemoryRateLimiter()


def get_rate_limiter() -> RateLimiter:
    """Return the active process-wide rate limiter."""
    return _default_limiter
