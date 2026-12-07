"""Every published threshold, including the shared endpoints and the load cutovers."""

from datetime import UTC, datetime

import pytest

from planner.domain.models import LoadWeight, RiskLevel, WeatherSample
from planner.domain.risk import assess_checkpoint, classify_rain, classify_snow, classify_wind

UTC = UTC


def _sample(
    wind: float = 0,
    rain: float = 0,
    snow: float = 0,
    *,
    missing: bool = False,
) -> WeatherSample:
    return WeatherSample(
        wind_mph=wind,
        rain_in_hr=rain,
        snow_in_hr=snow,
        sustained_mph=wind,
        gust_mph=None if missing else wind,
        source="missing" if missing else "gust",
        observed_at=datetime(2026, 12, 8, 15, tzinfo=UTC),
        missing_wind=missing,
    )


@pytest.mark.parametrize(
    ("mph", "level"),
    [
        (0, RiskLevel.LOW),
        (24.999, RiskLevel.LOW),
        (25, RiskLevel.MODERATE),
        (34.9, RiskLevel.MODERATE),
        (35, RiskLevel.HIGH),
        (44.9, RiskLevel.HIGH),
        (45, RiskLevel.SEVERE),
        (54.9, RiskLevel.SEVERE),
        (55, RiskLevel.NO_TRAVEL),
        (80, RiskLevel.NO_TRAVEL),
    ],
)
def test_wind_bands_without_load_pressure(mph: float, level: RiskLevel) -> None:
    assert classify_wind(mph) is level
    assessed = assess_checkpoint(_sample(wind=mph), LoadWeight(10_000))
    assert assessed.wind_level is level
    assert assessed.level is level


@pytest.mark.parametrize(
    ("mph", "pounds", "level"),
    [
        (45, 30_000, RiskLevel.SEVERE),
        (54.9, 30_000, RiskLevel.SEVERE),
        (45, 30_000.01, RiskLevel.NO_TRAVEL),
        (50, 35_000, RiskLevel.NO_TRAVEL),
        (54.9, 80_000, RiskLevel.NO_TRAVEL),
        (55, 1, RiskLevel.NO_TRAVEL),
        (55, 80_000, RiskLevel.NO_TRAVEL),
        (35, 40_000, RiskLevel.HIGH),
        (44.9, 40_000, RiskLevel.HIGH),
        (35, 40_000.01, RiskLevel.SEVERE),
        (40, 45_000, RiskLevel.SEVERE),
        (44.9, 80_000, RiskLevel.SEVERE),
        (34.9, 80_000, RiskLevel.MODERATE),
        (25, 80_000, RiskLevel.MODERATE),
        (24.9, 80_000, RiskLevel.LOW),
    ],
)
def test_load_rules_are_strict_and_band_specific(
    mph: float,
    pounds: float,
    level: RiskLevel,
) -> None:
    assessed = assess_checkpoint(_sample(wind=mph), LoadWeight(pounds))
    assert assessed.level is level
    assert assessed.wind_level is level


def test_heavy_load_on_severe_wind_explains_the_upgrade() -> None:
    assessed = assess_checkpoint(_sample(wind=48), LoadWeight(35_000))
    assert assessed.level is RiskLevel.NO_TRAVEL
    text = " ".join(assessed.reasons)
    assert "35,000 lb" in text
    assert "30,000 lb" in text
    assert "No Travel instead of Severe" in text


def test_heavy_load_on_high_wind_explains_the_upgrade() -> None:
    assessed = assess_checkpoint(_sample(wind=36), LoadWeight(45_000))
    assert assessed.wind_level is RiskLevel.SEVERE
    assert "Severe instead of High" in " ".join(assessed.reasons)


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, RiskLevel.LOW),
        (0.0999, RiskLevel.LOW),
        (0.10, RiskLevel.MODERATE),
        (0.2499, RiskLevel.MODERATE),
        (0.25, RiskLevel.HIGH),
        (0.4999, RiskLevel.HIGH),
        (0.50, RiskLevel.SEVERE),
        (1.00, RiskLevel.SEVERE),
        (1.0001, RiskLevel.NO_TRAVEL),
        (2, RiskLevel.NO_TRAVEL),
    ],
)
def test_rain_thresholds(inches: float, level: RiskLevel) -> None:
    assert classify_rain(inches) is level
    assessed = assess_checkpoint(_sample(rain=inches), LoadWeight(10_000))
    assert assessed.rain_level is level
    assert assessed.level is level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, RiskLevel.LOW),
        (0.4999, RiskLevel.LOW),
        (0.5, RiskLevel.MODERATE),
        (0.999, RiskLevel.MODERATE),
        (1.0, RiskLevel.HIGH),
        (1.999, RiskLevel.HIGH),
        (2.0, RiskLevel.SEVERE),
        (3.0, RiskLevel.SEVERE),
        (3.0001, RiskLevel.NO_TRAVEL),
    ],
)
def test_snow_thresholds(inches: float, level: RiskLevel) -> None:
    assert classify_snow(inches) is level
    assessed = assess_checkpoint(_sample(snow=inches), LoadWeight(10_000))
    assert assessed.snow_level is level
    assert assessed.level is level


def test_checkpoint_level_is_the_worst_condition() -> None:
    assessed = assess_checkpoint(_sample(wind=10, rain=0.6, snow=0.1), LoadWeight(10_000))
    assert assessed.wind_level is RiskLevel.LOW
    assert assessed.rain_level is RiskLevel.SEVERE
    assert assessed.snow_level is RiskLevel.LOW
    assert assessed.level is RiskLevel.SEVERE


def test_no_travel_wind_beats_calm_precipitation() -> None:
    assessed = assess_checkpoint(_sample(wind=55, rain=0, snow=0), LoadWeight(1))
    assert assessed.level is RiskLevel.NO_TRAVEL
    assert "any load" in " ".join(assessed.reasons)


def test_missing_wind_is_treated_as_calm_and_explained() -> None:
    assessed = assess_checkpoint(_sample(wind=60, missing=True), LoadWeight(10_000))
    assert assessed.level is RiskLevel.LOW
    assert assessed.wind_mph == 0
    assert any("missing" in reason.lower() for reason in assessed.reasons)


def test_negative_readings_are_clamped_to_zero() -> None:
    assessed = assess_checkpoint(_sample(wind=-5, rain=-1, snow=-1), LoadWeight(10_000))
    assert assessed.level is RiskLevel.LOW
    assert assessed.rain_in_hr == 0
    assert assessed.snow_in_hr == 0
