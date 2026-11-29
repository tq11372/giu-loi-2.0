"""Sliding-Window Per-IP Rate Limiter (`P3.3` / Radar #7).

Configured generously enough (`default 180 req/min/IP`) so 7 judges sharing MoMo's
corporate NAT IP never hit false throttling, while blocking automated DoS bursts.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by client IP."""

    def __init__(self, max_requests: int = 180, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, client_key: str) -> tuple[bool, int]:
        """Return `(allowed, retry_after_seconds)`."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            q = self._hits[client_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                wait_sec = max(1, int(self.window_seconds - (now - q[0])) + 1)
                return False, wait_sec
            q.append(now)
            return True, 0
