"""Open-Meteo hourly forecast. No API key. Imperial units.

Wind risk elsewhere uses gusts (``wind_gusts_10m``). Sustained wind
(``wind_speed_10m``) is parsed so the UI can show it and so a missing gust can
fall back. ``rain`` is liquid only, and ``snowfall`` is the hourly snow amount.
With ``precipitation_unit=inch`` both are inches for that hour, which matches
the in/hr thresholds. A null from the provider becomes 0 and is flagged on the
gust series.
"""

from __future__ import annotations

from datetime import UTC, datetime

from planner.application.errors import UpstreamError
from planner.application.ports import HourlyForecast, PointForecast
from planner.domain.models import LatLng
from planner.infrastructure.http import HttpClient

_CHUNK = 50


class OpenMeteoForecast:
    def __init__(self, http: HttpClient, base_url: str) -> None:
        self._http = http
        self._base = base_url.rstrip("/")

    def hourly(self, points: list[LatLng], *, hours: int) -> list[PointForecast]:
        if not points:
            return []
        forecasts: list[PointForecast] = []
        for start in range(0, len(points), _CHUNK):
            batch = points[start : start + _CHUNK]
            params = {
                "latitude": ",".join(f"{point.lat:.4f}" for point in batch),
                "longitude": ",".join(f"{point.lon:.4f}" for point in batch),
                "hourly": "wind_speed_10m,wind_gusts_10m,rain,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "forecast_hours": str(hours),
                "timezone": "UTC",
            }
            result = self._http.get_json(
                f"{self._base}/v1/forecast",
                params=params,
                provider="open-meteo",
            )
            if result.status >= 400 or result.data is None:
                raise UpstreamError("The weather service returned an error.", provider="open-meteo")
            parsed = parse_open_meteo(result.data)
            if len(parsed) != len(batch):
                raise UpstreamError(
                    "Weather service returned an unexpected number of locations.",
                    provider="open-meteo",
                )
            forecasts.extend(parsed)
        return forecasts


def parse_open_meteo(payload: object) -> list[PointForecast]:
    items = payload if isinstance(payload, list) else [payload]
    forecasts: list[PointForecast] = []
    for item in items:
        if not isinstance(item, dict) or "hourly" not in item:
            raise UpstreamError(
                "Weather service returned an unexpected payload.",
                provider="open-meteo",
            )
        hourly = item["hourly"]
        if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
            raise UpstreamError(
                "Weather service returned an unexpected payload.",
                provider="open-meteo",
            )
        times = tuple(_parse_time(value) for value in hourly["time"])
        count = len(times)
        wind, _wind_missing = _series(hourly.get("wind_speed_10m"), count)
        gust, gust_missing = _series(hourly.get("wind_gusts_10m"), count)
        rain, _rain_missing = _series(hourly.get("rain"), count)
        snow, _snow_missing = _series(hourly.get("snowfall"), count)
        try:
            lat = float(item.get("latitude", 0.0))
            lon = float(item.get("longitude", 0.0))
        except (TypeError, ValueError):
            lat, lon = 0.0, 0.0
        forecasts.append(
            PointForecast(
                lat=lat,
                lon=lon,
                hourly=HourlyForecast(
                    times=times,
                    wind_mph=wind,
                    gust_mph=gust,
                    rain_in_hr=rain,
                    snow_in_hr=snow,
                    gust_missing=gust_missing,
                ),
            )
        )
    return forecasts


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str):
        raise UpstreamError("Weather service returned an unexpected time.", provider="open-meteo")
    text = value.replace("Z", "+00:00")
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError as exc:
        raise UpstreamError(
            "Weather service returned an unexpected time.",
            provider="open-meteo",
        ) from exc
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC)


def _series(raw: object, count: int) -> tuple[tuple[float, ...], tuple[bool, ...]]:
    values = list(raw) if isinstance(raw, list) else []
    numbers: list[float] = []
    missing: list[bool] = []
    for index in range(count):
        if index >= len(values) or values[index] is None:
            numbers.append(0.0)
            missing.append(True)
            continue
        try:
            numbers.append(float(values[index]))
            missing.append(False)
        except (TypeError, ValueError):
            numbers.append(0.0)
            missing.append(True)
    return tuple(numbers), tuple(missing)
