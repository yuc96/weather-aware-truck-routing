"""48-hour corridor grid. Fetched once and classified for the driver's load."""

from __future__ import annotations

from datetime import UTC, datetime

from planner.application.cache_keys import cache_key
from planner.application.dto import CorridorCommand, CorridorForecast
from planner.application.errors import UpstreamError
from planner.application.ports import CachePort, PointForecast, WeatherForecastPort
from planner.domain.geometry import grid_points
from planner.domain.models import Bounds, LatLng, LoadWeight, RiskLevel, WeatherSample
from planner.domain.risk import assess_checkpoint

# 0 through 48 inclusive.
CORRIDOR_HOURS = 49


class GetCorridorForecast:
    def __init__(
        self,
        weather: WeatherForecastPort,
        cache: CachePort,
        *,
        weather_ttl: int = 1800,
    ) -> None:
        self._weather = weather
        self._cache = cache
        self._weather_ttl = weather_ttl

    def execute(self, command: CorridorCommand) -> CorridorForecast:
        load = LoadWeight(command.load_weight_lb)
        bounds = Bounds(
            south=command.south,
            west=command.west,
            north=command.north,
            east=command.east,
        )
        points = grid_points(bounds)
        if len(points) < 4:
            raise UpstreamError(
                "Could not build a forecast grid for that area.",
                provider="open-meteo",
            )
        forecasts = self._forecasts(points)
        hours = _shared_hours(forecasts)
        risk_rows: list[tuple[RiskLevel, ...]] = []
        wind_rows: list[tuple[float, ...]] = []
        rain_rows: list[tuple[float, ...]] = []
        snow_rows: list[tuple[float, ...]] = []
        for hour_index in range(len(hours)):
            levels: list[RiskLevel] = []
            winds: list[float] = []
            rains: list[float] = []
            snows: list[float] = []
            for forecast in forecasts:
                sample = _sample_hour(forecast, hour_index, hours[hour_index])
                assessment = assess_checkpoint(sample, load)
                levels.append(assessment.level)
                winds.append(assessment.wind_mph)
                rains.append(assessment.rain_in_hr)
                snows.append(assessment.snow_in_hr)
            risk_rows.append(tuple(levels))
            wind_rows.append(tuple(winds))
            rain_rows.append(tuple(rains))
            snow_rows.append(tuple(snows))
        return CorridorForecast(
            hours=tuple(hours),
            points=tuple(points),
            risk=tuple(risk_rows),
            wind_mph=tuple(wind_rows),
            rain_in_hr=tuple(rain_rows),
            snow_in_hr=tuple(snow_rows),
            load_weight_lb=load.pounds,
        )

    def _forecasts(self, points: list[LatLng]) -> list[PointForecast]:
        snapped = [(round(point.lat, 2), round(point.lon, 2)) for point in points]
        hour_bucket = datetime.now(UTC).strftime("%Y%m%d%H")
        key = cache_key("corridor", {"b": hour_bucket, "p": snapped, "h": CORRIDOR_HOURS})
        cached = self._cache.get(key)
        if isinstance(cached, list) and len(cached) == len(points):
            return cached
        request = [LatLng(lat=lat, lon=lon) for lat, lon in snapped]
        forecasts = self._weather.hourly(request, hours=CORRIDOR_HOURS)
        if len(forecasts) != len(points):
            raise UpstreamError(
                "Weather service returned an unexpected number of locations.",
                provider="open-meteo",
            )
        self._cache.set(key, forecasts, self._weather_ttl)
        return forecasts


def _shared_hours(forecasts: list[PointForecast]) -> list[datetime]:
    length = min(len(item.hourly.times) for item in forecasts)
    if length <= 0:
        raise UpstreamError("Weather forecast was empty.", provider="open-meteo")
    length = min(length, CORRIDOR_HOURS)
    hours: list[datetime] = []
    for stamp in forecasts[0].hourly.times[:length]:
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        hours.append(stamp.astimezone(UTC))
    return hours


def _sample_hour(forecast: PointForecast, index: int, observed_at: datetime) -> WeatherSample:
    hourly = forecast.hourly
    gust_missing = hourly.gust_missing[index] if index < len(hourly.gust_missing) else True
    gust = hourly.gust_mph[index] if index < len(hourly.gust_mph) else 0.0
    sustained = hourly.wind_mph[index] if index < len(hourly.wind_mph) else 0.0
    rain = hourly.rain_in_hr[index] if index < len(hourly.rain_in_hr) else 0.0
    snow = hourly.snow_in_hr[index] if index < len(hourly.snow_in_hr) else 0.0
    if not gust_missing:
        return WeatherSample(
            wind_mph=gust,
            rain_in_hr=rain,
            snow_in_hr=snow,
            sustained_mph=sustained,
            gust_mph=gust,
            source="gust",
            observed_at=observed_at,
        )
    if sustained:
        return WeatherSample(
            wind_mph=sustained,
            rain_in_hr=rain,
            snow_in_hr=snow,
            sustained_mph=sustained,
            gust_mph=None,
            source="sustained",
            observed_at=observed_at,
        )
    return WeatherSample(
        wind_mph=0.0,
        rain_in_hr=rain,
        snow_in_hr=snow,
        sustained_mph=0.0,
        gust_mph=None,
        source="missing",
        observed_at=observed_at,
        missing_wind=True,
    )
