"""Ports. Use cases depend on these protocols; adapters implement them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from planner.domain.models import LatLng


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lon: float


@dataclass(frozen=True)
class RoutedPath:
    """One road option from a routing engine, before weather is attached."""

    distance_miles: float
    duration_seconds: float
    geometry: tuple[LatLng, ...]
    label: str


@dataclass(frozen=True)
class HourlyForecast:
    times: tuple[datetime, ...]
    wind_mph: tuple[float, ...]
    gust_mph: tuple[float, ...]
    rain_in_hr: tuple[float, ...]
    snow_in_hr: tuple[float, ...]
    gust_missing: tuple[bool, ...]


@dataclass(frozen=True)
class PointForecast:
    lat: float
    lon: float
    hourly: HourlyForecast


class GeocodingPort(Protocol):
    def search(self, query: str, *, limit: int = 5) -> list[Place]:
        """Return matching places, best first. Empty when nothing matches."""


class RoutingPort(Protocol):
    def route(
        self,
        origin: LatLng,
        destination: LatLng,
        *,
        via: LatLng | None = None,
        alternatives: int = 3,
    ) -> list[RoutedPath]:
        """Up to ``alternatives`` roads. ``via`` asks for one road through that point."""


class WeatherForecastPort(Protocol):
    def hourly(self, points: list[LatLng], *, hours: int) -> list[PointForecast]:
        """Hourly forecast aligned with ``points`` (same length, same order)."""


class CachePort(Protocol):
    def get(self, key: str) -> object | None:
        """Return a cached value, or None when missing or expired."""

    def set(self, key: str, value: object, ttl_seconds: int) -> None:
        """Store ``value`` for ``ttl_seconds``."""
