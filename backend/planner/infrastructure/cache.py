"""Cache adapters. LocMem is per process, which is enough for one demo dyno."""

from __future__ import annotations

import time
from typing import Any


class MemoryCache:
    """Process-local TTL cache used in tests and as a fallback."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[Any, float]] = {}

    def get(self, key: str) -> object | None:
        item = self._store.get(key)
        if item is None:
            return None
        value, expires_at = item
        if time.time() > expires_at:
            self._store.pop(key, None)
            return None
        return value

    def set(self, key: str, value: object, ttl_seconds: int) -> None:
        self._store[key] = (value, time.time() + ttl_seconds)


class DjangoCacheAdapter:
    def get(self, key: str) -> object | None:
        from django.core.cache import cache

        return cache.get(key)

    def set(self, key: str, value: object, ttl_seconds: int) -> None:
        from django.core.cache import cache

        cache.set(key, value, timeout=ttl_seconds)
