"""Use-case inputs and outputs. The HTTP adapter maps these to JSON."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from planner.domain.models import LatLng, RiskLevel


@dataclass(frozen=True)
class PlaceInput:
    query: str | None = None
    lat: float | None = None
    lon: float | None = None
    label: str | None = None


@dataclass(frozen=True)
class PlanRoutesCommand:
    origin: PlaceInput
    destination: PlaceInput
    departure: datetime
    load_weight_lb: float
    sample_interval_miles: int


@dataclass(frozen=True)
class ResolvedPlace:
    label: str
    lat: float
    lon: float


@dataclass(frozen=True)
class SegmentView:
    risk: RiskLevel
    miles: float
    path: tuple[LatLng, ...]


@dataclass(frozen=True)
class CheckpointView:
    index: int
    lat: float
    lon: float
    distance_miles: float
    segment_miles: float
    eta: datetime
    risk: RiskLevel
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    wind_gust_mph: float | None
    wind_sustained_mph: float
    wind_used_mph: float
    wind_source: str
    rain_in_hr: float
    snow_in_hr: float
    extrapolated: bool
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class RouteView:
    id: str
    name: str
    provider_label: str
    distance_miles: float
    duration_seconds: float
    drivable: bool
    rank: int
    recommended: bool
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    moderate_miles: float
    low_miles: float
    average_risk: float
    checkpoints: tuple[CheckpointView, ...]
    segments: tuple[SegmentView, ...]


@dataclass(frozen=True)
class RoutePlan:
    origin: ResolvedPlace
    destination: ResolvedPlace
    departure: datetime
    load_weight_lb: float
    sample_interval_miles: int
    wind_metric: str
    recommended_route_id: str
    routes: tuple[RouteView, ...]
    notes: tuple[str, ...]


@dataclass(frozen=True)
class CorridorCommand:
    south: float
    west: float
    north: float
    east: float
    load_weight_lb: float


@dataclass(frozen=True)
class CorridorForecast:
    """Hour-major grids. Index 0 is the current forecast hour; the last is +48h."""

    hours: tuple[datetime, ...]
    points: tuple[LatLng, ...]
    risk: tuple[tuple[RiskLevel, ...], ...]
    wind_mph: tuple[tuple[float, ...], ...]
    rain_in_hr: tuple[tuple[float, ...], ...]
    snow_in_hr: tuple[tuple[float, ...], ...]
    load_weight_lb: float
