"""In-memory ports for use-case tests. No network."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from planner.application.ports import HourlyForecast, Place, PointForecast, RoutedPath
from planner.domain.models import LatLng
from planner.infrastructure.cache import MemoryCache


class FakeGeocoder:
    def __init__(self, places: list[Place] | None = None) -> None:
        self.places = places or []
        self.queries: list[str] = []

    def search(self, query: str, *, limit: int = 5) -> list[Place]:
        self.queries.append(query)
        return self.places[:limit]


class FakeRouting:
    def __init__(self, paths: list[RoutedPath]) -> None:
        self.paths = paths
        self.calls: list[LatLng | None] = []

    def route(
        self,
        origin: LatLng,
        destination: LatLng,
        *,
        via: LatLng | None = None,
        alternatives: int = 3,
    ) -> list[RoutedPath]:
        self.calls.append(via)
        if via is None:
            return list(self.paths)
        shifted = (self.paths[0].geometry[0], via, self.paths[0].geometry[-1])
        return [
            RoutedPath(
                distance_miles=self.paths[0].distance_miles * 1.1,
                duration_seconds=self.paths[0].duration_seconds * 1.1,
                geometry=shifted,
                label="via",
            )
        ]


class FakeWeather:
    def __init__(self, gust_for) -> None:
        self.gust_for = gust_for
        self.calls = 0
        self.last_hours = 0

    def hourly(self, points: list[LatLng], *, hours: int) -> list[PointForecast]:
        self.calls += 1
        self.last_hours = hours
        start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        times = tuple(start + timedelta(hours=i) for i in range(hours))
        forecasts: list[PointForecast] = []
        for point in points:
            gust = float(self.gust_for(point.lat, point.lon))
            forecasts.append(
                PointForecast(
                    lat=point.lat,
                    lon=point.lon,
                    hourly=HourlyForecast(
                        times=times,
                        wind_mph=tuple(gust * 0.6 for _ in times),
                        gust_mph=tuple(gust for _ in times),
                        rain_in_hr=tuple(0.0 for _ in times),
                        snow_in_hr=tuple(0.0 for _ in times),
                        gust_missing=tuple(False for _ in times),
                    ),
                )
            )
        return forecasts


def memory_cache() -> MemoryCache:
    return MemoryCache()


def line(
    lat: float,
    lon0: float,
    lon1: float,
    miles: float,
    hours: float,
    label: str,
) -> RoutedPath:
    points = tuple(LatLng(lat=lat, lon=lon0 + (lon1 - lon0) * index / 19) for index in range(20))
    return RoutedPath(
        distance_miles=miles,
        duration_seconds=hours * 3600,
        geometry=points,
        label=label,
    )
