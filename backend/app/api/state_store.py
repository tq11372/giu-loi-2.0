"""Shared Key-Value & Counter Store with Redis Support + Bounded In-Memory Fallback.

When `REDIS_URL` is configured and reachable, caches (LLM, Vision, Verify), rate limits,
and daily per-tenant LLM quota counters are shared across all backend worker replicas.
When `REDIS_URL` is unset or Redis is offline in local dev/CI, transparently falls back
to a thread-safe bounded in-memory `OrderedDict` with TTL eviction.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import OrderedDict
from typing import Any


class SharedKeyValueStore:
    """Thread-safe key-value + atomic counter store backed by Redis or bounded memory."""

    def __init__(
        self,
        redis_url: str | None = None,
        memory_capacity: int = 2_048,
    ) -> None:
        self._memory_capacity = max(64, memory_capacity)
        self._lock = threading.Lock()
        self._mem_kv: OrderedDict[str, tuple[float, str]] = OrderedDict()
        self._mem_counters: OrderedDict[str, tuple[float, int]] = OrderedDict()
        self._redis: Any = None
        self._backend_name = "memory"

        resolved_url = (
            redis_url if redis_url is not None else os.environ.get("REDIS_URL", "")
        ).strip()
        if resolved_url:
            try:
                import redis

                client = redis.Redis.from_url(
                    resolved_url,
                    decode_responses=True,
                    socket_connect_timeout=1.5,
                    socket_timeout=1.5,
                )
                client.ping()
                self._redis = client
                self._backend_name = "redis"
            except Exception:
                # Graceful fallback to in-memory store when Redis is unavailable locally
                self._redis = None
                self._backend_name = "memory"

    @property
    def backend_name(self) -> str:
        """Return `'redis'` when connected to Redis, else `'memory'`."""
        return self._backend_name

    @property
    def is_redis(self) -> bool:
        return self._redis is not None

    def get_str(self, key: str) -> str | None:
        if self._redis is not None:
            try:
                val = self._redis.get(key)
                return str(val) if val is not None else None
            except Exception:
                pass
        now = time.monotonic()
        with self._lock:
            entry = self._mem_kv.get(key)
            if entry is None:
                return None
            expires_at, raw = entry
            if expires_at > 0 and now >= expires_at:
                del self._mem_kv[key]
                return None
            self._mem_kv.move_to_end(key)
            return raw

    def set_str(self, key: str, value: str, ttl_seconds: int = 3_600) -> None:
        if self._redis is not None:
            try:
                self._redis.set(key, value, ex=max(1, ttl_seconds))
                return
            except Exception:
                pass
        expires_at = time.monotonic() + ttl_seconds if ttl_seconds > 0 else 0.0
        with self._lock:
            self._mem_kv[key] = (expires_at, value)
            self._mem_kv.move_to_end(key)
            while len(self._mem_kv) > self._memory_capacity:
                self._mem_kv.popitem(last=False)

    def get_json(self, key: str) -> dict[str, Any] | None:
        raw = self.get_str(key)
        if raw is None:
            return None
        try:
            loaded = json.loads(raw)
            return loaded if isinstance(loaded, dict) else None
        except json.JSONDecodeError:
            return None

    def set_json(self, key: str, payload: dict[str, Any], ttl_seconds: int = 3_600) -> None:
        self.set_str(key, json.dumps(payload, ensure_ascii=False), ttl_seconds=ttl_seconds)

    def increment_with_ttl(self, key: str, ttl_seconds: int) -> int:
        """Atomically increment an integer counter and ensure TTL is set on creation."""
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                pipe.incr(key)
                pipe.expire(key, max(1, ttl_seconds), nx=True)
                res = pipe.execute()
                return int(res[0])
            except Exception:
                pass
        now = time.monotonic()
        with self._lock:
            entry = self._mem_counters.get(key)
            if entry is None or (entry[0] > 0 and now >= entry[0]):
                new_val = 1
                exp = now + max(1, ttl_seconds)
            else:
                exp, prev = entry
                new_val = prev + 1
            self._mem_counters[key] = (exp, new_val)
            self._mem_counters.move_to_end(key)
            while len(self._mem_counters) > self._memory_capacity:
                self._mem_counters.popitem(last=False)
            return new_val
