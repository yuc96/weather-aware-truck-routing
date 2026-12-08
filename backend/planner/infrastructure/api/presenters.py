"""JSON shapes returned to the browser. Rounding happens here, not in the domain."""

from __future__ import annotations

from datetime import UTC, datetime

from planner.application.dto import (
    CheckpointView,
    CorridorForecast,
    RoutePlan,
    RouteView,
    SegmentView,
)
from planner.application.ports import Place
from planner.domain.models import LatLng


def plan_to_dict(plan: RoutePlan) -> dict[str, object]:
    return {
        "origin": {
            "label": plan.origin.label,
            "lat": _r5(plan.origin.lat),
            "lon": _r5(plan.origin.lon),
        },
        "destination": {
            "label": plan.destination.label,
            "lat": _r5(plan.destination.lat),
            "lon": _r5(plan.destination.lon),
        },
        "departure": _iso(plan.departure),
        "load_weight_lb": plan.load_weight_lb,
        "sample_interval_miles": plan.sample_interval_miles,
        "wind_metric": plan.wind_metric,
        "recommended_route_id": plan.recommended_route_id,
        "notes": list(plan.notes),
        "routes": [_route_to_dict(route) for route in plan.routes],
    }


def corridor_to_dict(forecast: CorridorForecast) -> dict[str, object]:
    return {
        "load_weight_lb": forecast.load_weight_lb,
        "generated_at": _iso(datetime.now(UTC)),
        "hours": [_iso(hour) for hour in forecast.hours],
        "points": [{"lat": _r5(point.lat), "lon": _r5(point.lon)} for point in forecast.points],
        "risk": [[level.value for level in row] for row in forecast.risk],
        "wind_mph": [[_r2(value) for value in row] for row in forecast.wind_mph],
        "rain_in_hr": [[_r3(value) for value in row] for row in forecast.rain_in_hr],
        "snow_in_hr": [[_r3(value) for value in row] for row in forecast.snow_in_hr],
    }


def places_to_dict(places: list[Place]) -> dict[str, object]:
    return {
        "results": [
            {"label": place.label, "lat": _r5(place.lat), "lon": _r5(place.lon)} for place in places
        ]
    }


def _route_to_dict(route: RouteView) -> dict[str, object]:
    return {
        "id": route.id,
        "name": route.name,
        "provider_label": route.provider_label,
        "distance_miles": _r2(route.distance_miles),
        "duration_seconds": round(route.duration_seconds),
        "drivable": route.drivable,
        "rank": route.rank,
        "recommended": route.recommended,
        "no_travel_miles": _r2(route.no_travel_miles),
        "severe_miles": _r2(route.severe_miles),
        "high_miles": _r2(route.high_miles),
        "moderate_miles": _r2(route.moderate_miles),
        "low_miles": _r2(route.low_miles),
        "average_risk": round(route.average_risk, 3),
        "checkpoints": [_checkpoint_to_dict(item) for item in route.checkpoints],
        "segments": [_segment_to_dict(item) for item in route.segments],
    }


def _checkpoint_to_dict(item: CheckpointView) -> dict[str, object]:
    return {
        "index": item.index,
        "lat": _r5(item.lat),
        "lon": _r5(item.lon),
        "distance_miles": _r2(item.distance_miles),
        "segment_miles": _r2(item.segment_miles),
        "eta": _iso(item.eta),
        "risk": item.risk.value,
        "wind_risk": item.wind_level.value,
        "rain_risk": item.rain_level.value,
        "snow_risk": item.snow_level.value,
        "wind_gust_mph": None if item.wind_gust_mph is None else _r2(item.wind_gust_mph),
        "wind_sustained_mph": _r2(item.wind_sustained_mph),
        "wind_used_mph": _r2(item.wind_used_mph),
        "wind_source": item.wind_source,
        "rain_in_hr": _r3(item.rain_in_hr),
        "snow_in_hr": _r3(item.snow_in_hr),
        "extrapolated": item.extrapolated,
        "reasons": list(item.reasons),
    }


def _segment_to_dict(item: SegmentView) -> dict[str, object]:
    return {
        "risk": item.risk.value,
        "miles": _r2(item.miles),
        "path": [_pair(point) for point in item.path],
    }


def _pair(point: LatLng) -> list[float]:
    return [_r5(point.lat), _r5(point.lon)]


def _iso(value: datetime) -> str:
    return value.isoformat()


def _r2(value: float) -> float:
    return round(float(value), 2)


def _r3(value: float) -> float:
    return round(float(value), 3)


def _r5(value: float) -> float:
    return round(float(value), 5)
