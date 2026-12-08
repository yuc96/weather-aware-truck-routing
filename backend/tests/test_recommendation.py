"""Lexicographic recommendation, including the No Travel rule."""

from datetime import UTC, datetime

from planner.domain.models import (
    Checkpoint,
    LatLng,
    LoadWeight,
    RiskAssessment,
    RiskLevel,
    Route,
    WeatherSample,
)
from planner.domain.recommendation import RouteRiskSummary, recommend, summarize
from planner.domain.risk import assess_checkpoint


def _summary(route_id: str, **overrides: float) -> RouteRiskSummary:
    values: dict[str, float | str] = {
        "route_id": route_id,
        "no_travel_miles": 0,
        "severe_miles": 0,
        "high_miles": 0,
        "moderate_miles": 0,
        "low_miles": 100,
        "average_risk": 0,
        "duration_seconds": 10 * 3600,
        "distance_miles": 100,
    }
    values.update(overrides)
    return RouteRiskSummary(**values)  # type: ignore[arg-type]


def test_no_travel_miles_outrank_any_amount_of_severe() -> None:
    undrivable = _summary("bad", no_travel_miles=1, severe_miles=0, high_miles=0, average_risk=4)
    severe = _summary(
        "rough",
        no_travel_miles=0,
        severe_miles=400,
        high_miles=0,
        average_risk=3,
        duration_seconds=99_999,
    )
    ordered = recommend([undrivable, severe])
    assert [item.route_id for item in ordered] == ["rough", "bad"]
    assert ordered[0].drivable is True
    assert ordered[1].drivable is False


def test_fewer_severe_miles_wins_before_high_miles_or_time() -> None:
    fewer_severe = _summary("a", severe_miles=10, high_miles=500, duration_seconds=20 * 3600)
    more_severe = _summary(
        "b",
        severe_miles=11,
        high_miles=0,
        average_risk=0,
        duration_seconds=3600,
    )
    assert [item.route_id for item in recommend([more_severe, fewer_severe])] == ["a", "b"]


def test_fewer_high_miles_wins_when_severe_matches() -> None:
    calmer = _summary("a", high_miles=10, average_risk=2, duration_seconds=20 * 3600)
    windier = _summary("b", high_miles=11, average_risk=0, duration_seconds=3600)
    assert [item.route_id for item in recommend([windier, calmer])] == ["a", "b"]


def test_lower_average_risk_wins_when_severe_and_high_match() -> None:
    higher = _summary("a", average_risk=1.5, duration_seconds=3600)
    lower = _summary("b", average_risk=1.2, duration_seconds=20 * 3600)
    assert [item.route_id for item in recommend([higher, lower])] == ["b", "a"]


def test_shorter_time_wins_when_risk_matches() -> None:
    slow = _summary("a", duration_seconds=10 * 3600)
    fast = _summary("b", duration_seconds=9 * 3600)
    assert [item.route_id for item in recommend([slow, fast])] == ["b", "a"]


def test_complete_tie_keeps_input_order() -> None:
    first = _summary("a")
    second = _summary("b")
    assert [item.route_id for item in recommend([first, second])] == ["a", "b"]


def test_summarize_weights_miles_and_ignores_the_origin_point() -> None:
    when = datetime(2026, 12, 8, 15, tzinfo=UTC)
    light = LoadWeight(10_000)

    def checkpoint(index: int, miles: float, wind: float) -> Checkpoint:
        sample = WeatherSample(
            wind_mph=wind,
            rain_in_hr=0,
            snow_in_hr=0,
            sustained_mph=wind,
            gust_mph=wind,
            source="gust",
            observed_at=when,
        )
        return Checkpoint(
            index=index,
            location=LatLng(32.0, -96.0),
            distance_from_origin_miles=miles,
            segment_miles=0 if index == 0 else 50,
            eta=when,
            weather=sample,
            risk=assess_checkpoint(sample, light),
        )

    route = Route(
        id="route-a",
        name="Route A",
        distance_miles=100,
        duration_seconds=3600,
        checkpoints=(
            checkpoint(0, 0, 10),  # low, zero miles, must not dilute the average
            checkpoint(1, 50, 10),  # low, 50 miles, score 0
            checkpoint(2, 100, 40),  # high, 50 miles, score 2
        ),
    )
    summary = summarize(route)
    assert summary.low_miles == 50
    assert summary.high_miles == 50
    assert summary.severe_miles == 0
    assert summary.no_travel_miles == 0
    assert summary.average_risk == 1
    assert summary.drivable is True


def _level(level: RiskLevel) -> RiskAssessment:
    return RiskAssessment(
        level=level,
        wind_level=level,
        rain_level=RiskLevel.LOW,
        snow_level=RiskLevel.LOW,
        wind_mph=0,
        rain_in_hr=0,
        snow_in_hr=0,
        reasons=(),
    )
