"""Plan three routes, sample the forecast at each checkpoint, and rank them."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from planner.application.cache_keys import cache_key
from planner.application.dto import (
    CheckpointView,
    PlaceInput,
    PlanRoutesCommand,
    ResolvedPlace,
    RoutePlan,
    RouteView,
    SegmentView,
)
from planner.application.errors import NotFoundError, UpstreamError
from planner.application.ports import (
    CachePort,
    GeocodingPort,
    HourlyForecast,
    PointForecast,
    RoutedPath,
    RoutingPort,
    WeatherForecastPort,
)
from planner.application.route_options import collect_route_options
from planner.domain.errors import ValidationError
from planner.domain.geometry import (
    checkpoint_distances,
    cumulative_miles,
    decimate,
    haversine_miles,
    interpolate_eta,
    point_at_distance,
    slice_polyline,
)
from planner.domain.models import (
    Checkpoint,
    LatLng,
    LoadWeight,
    Route,
    SampleInterval,
    WeatherSample,
)
from planner.domain.recommendation import recommend, summarize
from planner.domain.risk import assess_checkpoint

_WIND_METRIC = "gust"
_ROUTE_NAMES = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_FORECAST_LIMIT_HOURS = 168
_MIN_FORECAST_HOURS = 49
_PAST_GRACE = timedelta(hours=1)
_FUTURE_LIMIT = timedelta(days=6)
_EXTRAPOLATION_SECONDS = 90 * 60
_SEGMENT_POINTS = 48


@dataclass(frozen=True)
class _Draft:
    index: int
    location: LatLng
    distance_miles: float
    segment_miles: float
    eta: datetime
    path: tuple[LatLng, ...]


class PlanRoutes:
    def __init__(
        self,
        geocoding: GeocodingPort,
        routing: RoutingPort,
        weather: WeatherForecastPort,
        cache: CachePort,
        *,
        route_ttl: int = 600,
        weather_ttl: int = 1800,
        geocode_ttl: int = 86_400,
    ) -> None:
        self._geocoding = geocoding
        self._routing = routing
        self._weather = weather
        self._cache = cache
        self._route_ttl = route_ttl
        self._weather_ttl = weather_ttl
        self._geocode_ttl = geocode_ttl

    def execute(self, command: PlanRoutesCommand) -> RoutePlan:
        load = LoadWeight(command.load_weight_lb)
        interval = SampleInterval(command.sample_interval_miles)
        departure = _require_departure(command.departure)
        origin = self._resolve(command.origin, "origin")
        destination = self._resolve(command.destination, "destination")
        origin_point = LatLng(origin.lat, origin.lon)
        destination_point = LatLng(destination.lat, destination.lon)
        if haversine_miles(origin_point, destination_point) < 1:
            raise ValidationError(
                "Origin and destination are the same place. Choose two different locations."
            )

        paths = self._routes(origin, destination)
        if not paths:
            raise NotFoundError(
                "No driving route was found between those locations. Try a nearby city."
            )

        drafts = [_draft_route(path, departure, interval.miles) for path in paths]
        forecasts = self._forecasts(drafts, departure, paths)
        routes = _assemble(paths, drafts, forecasts, load)
        summaries = [summarize(route) for route in routes]
        ordered = recommend(summaries)
        rank_by_id = {item.route_id: index + 1 for index, item in enumerate(ordered)}
        summary_by_id = {item.route_id: item for item in summaries}
        recommended_id = ordered[0].route_id

        views: list[RouteView] = []
        for route, path, draft in zip(routes, paths, drafts, strict=True):
            summary = summary_by_id[route.id]
            views.append(
                RouteView(
                    id=route.id,
                    name=route.name,
                    provider_label=path.label,
                    distance_miles=route.distance_miles,
                    duration_seconds=route.duration_seconds,
                    drivable=summary.drivable,
                    rank=rank_by_id[route.id],
                    recommended=route.id == recommended_id,
                    no_travel_miles=summary.no_travel_miles,
                    severe_miles=summary.severe_miles,
                    high_miles=summary.high_miles,
                    moderate_miles=summary.moderate_miles,
                    low_miles=summary.low_miles,
                    average_risk=summary.average_risk,
                    checkpoints=tuple(_checkpoint_view(item) for item in route.checkpoints),
                    segments=tuple(_segment_view(item, route) for item in draft if item.index > 0),
                )
            )
        views.sort(key=lambda view: view.rank)

        return RoutePlan(
            origin=origin,
            destination=destination,
            departure=departure,
            load_weight_lb=load.pounds,
            sample_interval_miles=interval.miles,
            wind_metric=_WIND_METRIC,
            recommended_route_id=recommended_id,
            routes=tuple(views),
            notes=tuple(_notes(views)),
        )

    def _resolve(self, place: PlaceInput, field: str) -> ResolvedPlace:
        if place.lat is not None or place.lon is not None:
            if place.lat is None or place.lon is None:
                raise ValidationError(f"The {field} needs both a latitude and a longitude.")
            location = LatLng(place.lat, place.lon)
            fallback = f"{location.lat:.4f}, {location.lon:.4f}"
            label = (place.label or place.query or fallback).strip()
            return ResolvedPlace(label=label, lat=location.lat, lon=location.lon)

        query = (place.query or "").strip()
        if len(query) < 2:
            raise ValidationError(f"Enter an {field} (city and state works well).")
        key = cache_key("geocode", {"q": query.casefold()})
        cached = self._cache.get(key)
        if isinstance(cached, list) and cached:
            hit = cached[0]
            return ResolvedPlace(label=place.label or hit.label, lat=hit.lat, lon=hit.lon)
        found = self._geocoding.search(query, limit=1)
        if not found:
            raise NotFoundError(
                f'No location matched "{query}". Try a city and state, such as "Dallas, TX".'
            )
        self._cache.set(key, found, self._geocode_ttl)
        hit = found[0]
        return ResolvedPlace(label=place.label or hit.label, lat=hit.lat, lon=hit.lon)

    def _routes(self, origin: ResolvedPlace, destination: ResolvedPlace) -> list[RoutedPath]:
        key = cache_key(
            "routes",
            {
                "o": [round(origin.lat, 3), round(origin.lon, 3)],
                "d": [round(destination.lat, 3), round(destination.lon, 3)],
            },
        )
        cached = self._cache.get(key)
        if isinstance(cached, list) and cached:
            return cached
        paths = collect_route_options(
            self._routing,
            LatLng(origin.lat, origin.lon),
            LatLng(destination.lat, destination.lon),
        )
        if paths:
            self._cache.set(key, paths, self._route_ttl)
        return paths

    def _forecasts(
        self,
        drafts: list[list[_Draft]],
        departure: datetime,
        paths: list[RoutedPath],
    ) -> dict[tuple[float, float], PointForecast]:
        unique: list[tuple[float, float]] = []
        seen: set[tuple[float, float]] = set()
        for draft in drafts:
            for point in draft:
                snapped = _snap(point.location)
                if snapped not in seen:
                    seen.add(snapped)
                    unique.append(snapped)
        hours = _hours_needed(departure, paths)
        hour_bucket = datetime.now(UTC).strftime("%Y%m%d%H")
        key = cache_key("wx", {"h": hours, "b": hour_bucket, "p": unique})
        cached = self._cache.get(key)
        if isinstance(cached, list) and len(cached) == len(unique):
            return {unique[index]: item for index, item in enumerate(cached)}
        points = [LatLng(lat=lat, lon=lon) for lat, lon in unique]
        forecasts = self._weather.hourly(points, hours=hours)
        if len(forecasts) != len(points):
            raise UpstreamError(
                "Weather service returned an unexpected number of locations.",
                provider="open-meteo",
            )
        self._cache.set(key, forecasts, self._weather_ttl)
        return {unique[index]: item for index, item in enumerate(forecasts)}


def _require_departure(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValidationError("Departure must include a timezone offset.")
    departure = value.astimezone(UTC)
    now = datetime.now(UTC)
    if departure < now - _PAST_GRACE:
        raise ValidationError("Departure is in the past. Choose a current or future time.")
    if departure > now + _FUTURE_LIMIT:
        raise ValidationError("Departure is outside the 7-day forecast window.")
    return departure


def _hours_needed(departure: datetime, paths: list[RoutedPath]) -> int:
    latest = departure
    for path in paths:
        arrival = departure + timedelta(seconds=max(0.0, path.duration_seconds))
        if arrival > latest:
            latest = arrival
    now = datetime.now(UTC)
    span = max(0.0, (latest - now).total_seconds() / 3600)
    return min(_FORECAST_LIMIT_HOURS, max(_MIN_FORECAST_HOURS, math.ceil(span) + 3))


def _snap(location: LatLng) -> tuple[float, float]:
    """0.01 degree is about 0.7 miles, tight enough for a highway sample."""

    return (round(location.lat, 2), round(location.lon, 2))


def _draft_route(path: RoutedPath, departure: datetime, interval_miles: int) -> list[_Draft]:
    geometry = list(path.geometry)
    if len(geometry) < 2:
        raise ValidationError("Routing returned an empty path.")
    cumulative = cumulative_miles(geometry)
    geo_total = cumulative[-1]
    road_total = path.distance_miles if path.distance_miles > 0 else geo_total
    if road_total <= 0:
        raise ValidationError("Routing returned a zero-length trip.")
    distances = checkpoint_distances(road_total, float(interval_miles))
    drafts: list[_Draft] = []
    for index, road_miles in enumerate(distances):
        previous = distances[index - 1] if index else 0.0
        segment_miles = road_miles - previous if index else 0.0
        geo_end = geo_total * (road_miles / road_total) if road_total else 0.0
        geo_start = geo_total * (previous / road_total) if road_total else 0.0
        if geo_total > 0:
            location = point_at_distance(geometry, cumulative, geo_end)
        else:
            location = geometry[0]
        eta = interpolate_eta(departure, path.duration_seconds, road_miles, road_total)
        if index == 0:
            segment_path: tuple[LatLng, ...] = ()
        else:
            sliced = slice_polyline(geometry, cumulative, geo_start, geo_end)
            segment_path = tuple(decimate(sliced, _SEGMENT_POINTS))
        drafts.append(
            _Draft(
                index=index,
                location=location,
                distance_miles=road_miles,
                segment_miles=segment_miles,
                eta=eta,
                path=segment_path,
            )
        )
    return drafts


def _assemble(
    paths: list[RoutedPath],
    drafts: list[list[_Draft]],
    forecasts: dict[tuple[float, float], PointForecast],
    load: LoadWeight,
) -> list[Route]:
    routes: list[Route] = []
    for index, (path, draft) in enumerate(zip(paths, drafts, strict=True)):
        checkpoints: list[Checkpoint] = []
        for point in draft:
            forecast = forecasts[_snap(point.location)]
            sample, extrapolated = _sample_at(forecast, point.eta)
            checkpoints.append(
                Checkpoint(
                    index=point.index,
                    location=point.location,
                    distance_from_origin_miles=point.distance_miles,
                    segment_miles=point.segment_miles,
                    eta=point.eta,
                    weather=sample,
                    risk=assess_checkpoint(sample, load),
                    extrapolated=extrapolated,
                )
            )
        letter = _ROUTE_NAMES[index] if index < len(_ROUTE_NAMES) else str(index + 1)
        routes.append(
            Route(
                id=f"route-{letter.lower()}",
                name=f"Route {letter}",
                distance_miles=path.distance_miles,
                duration_seconds=path.duration_seconds,
                checkpoints=tuple(checkpoints),
            )
        )
    return routes


def _sample_at(forecast: PointForecast, eta: datetime) -> tuple[WeatherSample, bool]:
    hourly = forecast.hourly
    if not hourly.times:
        raise UpstreamError("Weather forecast was empty.", provider="open-meteo")
    index = _nearest_index(hourly, eta)
    observed = hourly.times[index]
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=UTC)
    extrapolated = abs((observed - eta.astimezone(UTC)).total_seconds()) > _EXTRAPOLATION_SECONDS
    gust_missing = hourly.gust_missing[index] if index < len(hourly.gust_missing) else True
    gust = hourly.gust_mph[index] if index < len(hourly.gust_mph) else 0.0
    sustained = hourly.wind_mph[index] if index < len(hourly.wind_mph) else 0.0
    rain = hourly.rain_in_hr[index] if index < len(hourly.rain_in_hr) else 0.0
    snow = hourly.snow_in_hr[index] if index < len(hourly.snow_in_hr) else 0.0
    if not gust_missing:
        wind = gust
        source = "gust"
        missing = False
        gust_value: float | None = gust
    elif sustained:
        wind = sustained
        source = "sustained"
        missing = False
        gust_value = None
    else:
        wind = 0.0
        source = "missing"
        missing = True
        gust_value = None
    sample = WeatherSample(
        wind_mph=wind,
        rain_in_hr=rain,
        snow_in_hr=snow,
        sustained_mph=sustained,
        gust_mph=gust_value,
        source=source,
        observed_at=observed,
        missing_wind=missing,
    )
    return sample, extrapolated


def _nearest_index(hourly: HourlyForecast, eta: datetime) -> int:
    moment = eta.astimezone(UTC)
    best_index = 0
    best_delta: float | None = None
    for index, stamp in enumerate(hourly.times):
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        delta = abs((stamp - moment).total_seconds())
        if best_delta is None or delta < best_delta:
            best_delta = delta
            best_index = index
    return best_index


def _checkpoint_view(checkpoint: Checkpoint) -> CheckpointView:
    weather = checkpoint.weather
    risk = checkpoint.risk
    return CheckpointView(
        index=checkpoint.index,
        lat=checkpoint.location.lat,
        lon=checkpoint.location.lon,
        distance_miles=checkpoint.distance_from_origin_miles,
        segment_miles=checkpoint.segment_miles,
        eta=checkpoint.eta,
        risk=risk.level,
        wind_level=risk.wind_level,
        rain_level=risk.rain_level,
        snow_level=risk.snow_level,
        wind_gust_mph=weather.gust_mph,
        wind_sustained_mph=weather.sustained_mph,
        wind_used_mph=weather.wind_mph,
        wind_source=weather.source,
        rain_in_hr=weather.rain_in_hr,
        snow_in_hr=weather.snow_in_hr,
        extrapolated=checkpoint.extrapolated,
        reasons=risk.reasons,
    )


def _segment_view(point: _Draft, route: Route) -> SegmentView:
    checkpoint = route.checkpoints[point.index]
    return SegmentView(risk=checkpoint.risk.level, miles=point.segment_miles, path=point.path)


def _notes(routes: list[RouteView]) -> list[str]:
    notes = [
        "Wind risk uses hourly gusts. Sustained wind is used only when the gust is missing.",
        "Checkpoints follow road miles. Arrival time assumes constant speed.",
        "Shared rain and snow thresholds take the more severe side. "
        "Rain of 1.00 in/hr and snow of 3.0 in/hr stay Severe.",
        "No Travel miles outrank Severe miles, so an undrivable stretch cannot win.",
    ]
    if len(routes) < 3:
        notes.append("Fewer than 3 distinct roads came back, including via-point attempts.")
    if routes and not any(route.drivable for route in routes):
        notes.append(
            "Every option has a No Travel stretch. "
            "The highlight is the least dangerous option, not a clearance to drive."
        )
    elif any(not route.drivable for route in routes):
        notes.append("A route with any No Travel miles ranks below every drivable route.")
    extrapolated = any(
        checkpoint.extrapolated for route in routes for checkpoint in route.checkpoints
    )
    if extrapolated:
        notes.append("Some checkpoints use the nearest forecast hour.")
    return notes
