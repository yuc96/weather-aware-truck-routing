"""Checkpoint risk classification.

Boundary policy
---------------
Measurements are continuous. Where the spec prints an integer wind band such as
"25–34", the band is the half-open interval starting at that number and ending
before the next threshold: [25, 35). So 25.0 and 34.9 mph are Moderate, and
35.0 mph is High. Wind bands do not overlap.

Rain and snow rows share their printed endpoints (0.25 ends Moderate and starts
High). A shared endpoint is assigned to the more severe side, which is the
conservative reading for a loaded truck. The top of Severe stays inclusive,
because the spec's No Travel column is strict:

* rain of exactly 1.00 in/hr is Severe; only values above 1.00 are No Travel
* snow of exactly 3.0 in/hr is Severe; only values above 3.0 are No Travel

Load rules use the spec's strict inequalities:

* wind >= 55 mph is No Travel at any load
* 45 <= wind < 55 and load > 30,000 lb upgrades Severe wind to No Travel
* exactly 30,000 lb does not upgrade that band
* 35 <= wind < 45 and load > 40,000 lb upgrades High wind to Severe
* exactly 40,000 lb does not upgrade that band

The checkpoint level is the worst of the load-adjusted wind level, the rain
level, and the snow level.
"""

from __future__ import annotations

from planner.domain.models import (
    RISK_LABEL,
    RISK_SCORE,
    LoadWeight,
    RiskAssessment,
    RiskLevel,
    WeatherSample,
)

WIND_MODERATE_MPH = 25.0
WIND_HIGH_MPH = 35.0
WIND_SEVERE_MPH = 45.0
WIND_NO_TRAVEL_MPH = 55.0

RAIN_MODERATE_IN_HR = 0.10
RAIN_HIGH_IN_HR = 0.25
RAIN_SEVERE_IN_HR = 0.50
RAIN_NO_TRAVEL_IN_HR = 1.00

SNOW_MODERATE_IN_HR = 0.5
SNOW_HIGH_IN_HR = 1.0
SNOW_SEVERE_IN_HR = 2.0
SNOW_NO_TRAVEL_IN_HR = 3.0

LOAD_BLOCKS_SEVERE_WIND_LB = 30_000.0
LOAD_ESCALATES_HIGH_WIND_LB = 40_000.0


def classify_wind(mph: float) -> RiskLevel:
    if mph >= WIND_NO_TRAVEL_MPH:
        return RiskLevel.NO_TRAVEL
    if mph >= WIND_SEVERE_MPH:
        return RiskLevel.SEVERE
    if mph >= WIND_HIGH_MPH:
        return RiskLevel.HIGH
    if mph >= WIND_MODERATE_MPH:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_rain(inches_per_hour: float) -> RiskLevel:
    if inches_per_hour > RAIN_NO_TRAVEL_IN_HR:
        return RiskLevel.NO_TRAVEL
    if inches_per_hour >= RAIN_SEVERE_IN_HR:
        return RiskLevel.SEVERE
    if inches_per_hour >= RAIN_HIGH_IN_HR:
        return RiskLevel.HIGH
    if inches_per_hour >= RAIN_MODERATE_IN_HR:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_snow(inches_per_hour: float) -> RiskLevel:
    if inches_per_hour > SNOW_NO_TRAVEL_IN_HR:
        return RiskLevel.NO_TRAVEL
    if inches_per_hour >= SNOW_SEVERE_IN_HR:
        return RiskLevel.SEVERE
    if inches_per_hour >= SNOW_HIGH_IN_HR:
        return RiskLevel.HIGH
    if inches_per_hour >= SNOW_MODERATE_IN_HR:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def apply_load_to_wind(base: RiskLevel, mph: float, load_lb: float) -> tuple[RiskLevel, str | None]:
    """Apply the load rules. Returns the adjusted level and a sentence when it changes."""

    if mph >= WIND_NO_TRAVEL_MPH:
        return RiskLevel.NO_TRAVEL, None
    if mph >= WIND_SEVERE_MPH:
        if load_lb > LOAD_BLOCKS_SEVERE_WIND_LB:
            return (
                RiskLevel.NO_TRAVEL,
                (
                    f"Load {load_lb:,.0f} lb is over {LOAD_BLOCKS_SEVERE_WIND_LB:,.0f} lb, "
                    f"so {mph:.1f} mph wind is No Travel instead of Severe."
                ),
            )
        return base, None
    if mph >= WIND_HIGH_MPH:
        if load_lb > LOAD_ESCALATES_HIGH_WIND_LB:
            return (
                RiskLevel.SEVERE,
                (
                    f"Load {load_lb:,.0f} lb is over {LOAD_ESCALATES_HIGH_WIND_LB:,.0f} lb, "
                    f"so {mph:.1f} mph wind is Severe instead of High."
                ),
            )
        return base, None
    return base, None


def worst_level(*levels: RiskLevel) -> RiskLevel:
    if not levels:
        raise ValueError("worst_level requires at least one level")
    return max(levels, key=lambda level: RISK_SCORE[level])


def assess_checkpoint(sample: WeatherSample, load: LoadWeight) -> RiskAssessment:
    """Score one checkpoint. Negative sensor glitches are treated as zero."""

    wind_mph = 0.0 if sample.missing_wind else _non_negative(sample.wind_mph)
    rain = _non_negative(sample.rain_in_hr)
    snow = _non_negative(sample.snow_in_hr)

    base_wind = classify_wind(wind_mph)
    wind_level, load_note = apply_load_to_wind(base_wind, wind_mph, load.pounds)
    rain_level = classify_rain(rain)
    snow_level = classify_snow(snow)
    level = worst_level(wind_level, rain_level, snow_level)

    reasons: list[str] = []
    if sample.missing_wind:
        reasons.append("Wind reading missing; treated as 0 mph.")
    elif sample.source == "sustained":
        reasons.append("Gust missing; sustained wind was used.")
    reasons.append(f"Wind {wind_mph:.1f} mph is {RISK_LABEL[base_wind]}.")
    if wind_mph >= WIND_NO_TRAVEL_MPH:
        reasons.append("Wind at or above 55 mph is No Travel for any load.")
    if load_note:
        reasons.append(load_note)
    reasons.append(f"Rain {rain:.2f} in/hr is {RISK_LABEL[rain_level]}.")
    reasons.append(f"Snow {snow:.2f} in/hr is {RISK_LABEL[snow_level]}.")
    reasons.append(f"Combined risk is {RISK_LABEL[level]}.")

    return RiskAssessment(
        level=level,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        wind_mph=wind_mph,
        rain_in_hr=rain,
        snow_in_hr=snow,
        reasons=tuple(reasons),
    )


def _non_negative(value: float) -> float:
    if value < 0:
        return 0.0
    return value
