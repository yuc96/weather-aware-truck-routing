"""Place search for the autocomplete field. Results are cached by normalized query."""

from __future__ import annotations

from planner.application.cache_keys import cache_key
from planner.application.ports import CachePort, GeocodingPort, Place


class GeocodePlaces:
    def __init__(self, geocoding: GeocodingPort, cache: CachePort, *, ttl: int = 86_400) -> None:
        self._geocoding = geocoding
        self._cache = cache
        self._ttl = ttl

    def execute(self, query: str, *, limit: int = 5) -> list[Place]:
        text = query.strip()
        if len(text) < 2:
            return []
        bounded = min(max(limit, 1), 8)
        key = cache_key("suggest", {"q": text.casefold(), "n": bounded})
        cached = self._cache.get(key)
        if isinstance(cached, list):
            return cached
        places = self._geocoding.search(text, limit=bounded)
        self._cache.set(key, places, self._ttl)
        return places
