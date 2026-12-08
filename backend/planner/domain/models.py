"""Entities and value objects for a weather-aware trip.

Pure data. Risk math lives in ``risk.py`` and ordering in ``recommendation.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from planner.domain.errors import ValidationError


class RiskLevel(StrEnum):
    """Ordered from safest to most restrictive. Values are the API spellings."""

    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    SEVERE = "severe"
    NO_TRAVEL = "no_travel"


# Higher score is more dangerous. Average risk is the mile-weighted mean of these.
RISK_SCORE: dict[RiskLevel, int] = {
    RiskLevel.LOW: 0,
    RiskLevel.MODERATE: 1,
    RiskLevel.HIGH: 2,
    RiskLevel.SEVERE: 3,
    RiskLevel.NO_TRAVEL: 4,
}

RISK_LABEL: dict[RiskLevel, str] = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


def risk_score(level: RiskLevel) -> int:
    return RISK_SCORE[level]


@dataclass(frozen=True)
class LatLng:
    lat: float
    lon: float

    def __post_init__(self) -> None:
        if not -90.0 <= self.lat <= 90.0:
            raise ValidationError("Latitude must be between -90 and 90.")
        if not -180.0 <= self.lon <= 180.0:
            raise ValidationError("Longitude must be between -180 and 180.")


@dataclass(frozen=True)
class Bounds:
    south: float
    west: float
    north: float
    east: float

    def __post_init__(self) -> None:
        if not -90.0 <= self.south <= 90.0 or not -90.0 <= self.north <= 90.0:
            raise ValidationError("Latitude must be between -90 and 90.")
        if not -180.0 <= self.west <= 180.0 or not -180.0 <= self.east <= 180.0:
            raise ValidationError("Longitude must be between -180 and 180.")
        if self.north <= self.south:
            raise ValidationError("North must be greater than south.")
        if self.east <= self.west:
            raise ValidationError(
                "East must be greater than west. Antimeridian crossings are not supported."
            )
        if self.north - self.south > 25 or self.east - self.west > 40:
            raise ValidationError(
                "That corridor is too large to forecast at once. Plan a regional trip."
            )


@dataclass(frozen=True)
class LoadWeight:
    """Cargo weight in pounds. Boundaries in the load rules are strict greater-than."""

    pounds: float

    MIN_POUNDS = 1.0
    MAX_POUNDS = 200_000.0

    def __post_init__(self) -> None:
        if self.pounds != self.pounds:  # NaN
            raise ValidationError("Load weight must be a number of pounds.")
        if not self.MIN_POUNDS <= self.pounds <= self.MAX_POUNDS:
            low = f"{self.MIN_POUNDS:,.0f}"
            high = f"{self.MAX_POUNDS:,.0f}"
            raise ValidationError(f"Load weight must be between {low} and {high} pounds.")


@dataclass(frozen=True)
class SampleInterval:
    """Miles between weather checkpoints. Only the spec's three choices are valid."""

    miles: int

    ALLOWED = (10, 25, 50)

    def __post_init__(self) -> None:
        if self.miles not in self.ALLOWED:
            raise ValidationError("Sample interval must be 10, 25, or 50 miles.")


@dataclass(frozen=True)
class WeatherSample:
    """Hourly conditions used to score one checkpoint.

    ``wind_mph`` is the value the rules see (gust, or sustained wind when the
    gust is missing). The raw gust and sustained readings are kept for display.
    """

    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    sustained_mph: float
    gust_mph: float | None
    source: str
    observed_at: datetime
    missing_wind: bool = False


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Checkpoint:
    index: int
    location: LatLng
    distance_from_origin_miles: float
    segment_miles: float
    eta: datetime
    weather: WeatherSample
    risk: RiskAssessment
    extrapolated: bool = False


@dataclass(frozen=True)
class Route:
    id: str
    name: str
    distance_miles: float
    duration_seconds: float
    checkpoints: tuple[Checkpoint, ...]
