"""Sliding-Window Per-IP Rate Limiter with Optional Redis Shared Backend (`P3.3`).

Uses atomic Redis counters (`INCR` + `EXPIRE`) when a Redis-backed `SharedKeyValueStore`
is supplied (synchronizing limits across all backend replicas), and falls back to a
bounded thread-safe in-memory sliding window (`max_tracked_ips=10_000`) locally.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from app.api.state_store import SharedKeyValueStore


class SlidingWindowRateLimiter:
    """Thread-safe per-IP rate limiter backed by Redis (when configured) or bounded memory."""

    def __init__(
        self,
        max_requests: int = 180,
        window_seconds: float = 60.0,
        max_tracked_ips: int = 10_000,
        store: SharedKeyValueStore | None = None,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.max_tracked_ips = max_tracked_ips
        self._store = store
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune_stale_clients(self, cutoff: float) -> None:
        """Evict idle IP buckets so memory remains strictly O(max_tracked_ips)."""
        stale_keys = [k for k, q in self._hits.items() if not q or q[-1] <= cutoff]
        for k in stale_keys:
            del self._hits[k]
        if len(self._hits) >= self.max_tracked_ips:
            oldest_key = min(
                self._hits.items(),
                key=lambda item: item[1][-1] if item[1] else 0.0,
            )[0]
            del self._hits[oldest_key]

    def check_and_record(self, client_key: str) -> tuple[bool, int]:
        """Return `(allowed, retry_after_seconds)` for `client_key`."""
        if self._store is not None and self._store.is_redis:
            win = max(1, int(self.window_seconds))
            bucket = int(time.time()) // win
            redis_key = f"giuloi:rl:{client_key}:{bucket}"
            count = self._store.increment_with_ttl(redis_key, ttl_seconds=win + 5)
            if count > self.max_requests:
                retry_after = max(1, win - (int(time.time()) % win))
                return False, retry_after
            return True, 0

        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            if client_key not in self._hits and len(self._hits) >= self.max_tracked_ips:
                self._prune_stale_clients(cutoff)
            q = self._hits[client_key]
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= self.max_requests:
                retry_after = max(1, int(self.window_seconds - (now - q[0])) + 1)
                return False, retry_after
            q.append(now)
            return True, 0
