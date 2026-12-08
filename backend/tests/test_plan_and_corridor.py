"""Use cases with fake ports: ranking, ETAs, caching, and the corridor grid."""

from datetime import UTC, datetime, timedelta

import pytest

from planner.application.corridor import GetCorridorForecast
from planner.application.dto import CorridorCommand, PlaceInput, PlanRoutesCommand
from planner.application.plan_routes import PlanRoutes
from planner.domain.errors import ValidationError
from planner.domain.models import RiskLevel
from tests.fakes import FakeGeocoder, FakeRouting, FakeWeather, line, memory_cache


def _gust(lat: float, lon: float) -> float:
    if lat >= 36:
        return 50
    if lat >= 34.5:
        return 36
    return 10


def _planner() -> tuple[PlanRoutes, FakeRouting, FakeWeather]:
    paths = [
        line(37.2, -104, -97, 100, 10, "north"),
        line(33.2, -104, -97, 130, 14, "south"),
        line(35.2, -104, -97, 110, 12, "middle"),
    ]
    routing = FakeRouting(paths)
    weather = FakeWeather(_gust)
    planner = PlanRoutes(FakeGeocoder(), routing, weather, memory_cache())
    return planner, routing, weather


def _command(**overrides: object) -> PlanRoutesCommand:
    departure = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=2)
    values: dict[str, object] = {
        "origin": PlaceInput(lat=32.78, lon=-96.8, label="Dallas, TX"),
        "destination": PlaceInput(lat=39.74, lon=-104.99, label="Denver, CO"),
        "departure": departure,
        "load_weight_lb": 35_000,
        "sample_interval_miles": 25,
    }
    values.update(overrides)
    return PlanRoutesCommand(**values)  # type: ignore[arg-type]


def test_plan_ranks_the_calm_route_and_stamps_etas() -> None:
    planner, routing, weather = _planner()
    plan = planner.execute(_command())

    assert [route.name for route in plan.routes] == ["Route B", "Route C", "Route A"]
    assert plan.recommended_route_id == "route-b"
    recommended = plan.routes[0]
    assert recommended.recommended is True
    assert recommended.drivable is True
    assert recommended.rank == 1
    assert recommended.severe_miles == 0
    assert recommended.high_miles == 0
    assert recommended.no_travel_miles == 0

    blocked = next(route for route in plan.routes if route.id == "route-a")
    assert blocked.drivable is False
    assert blocked.no_travel_miles == pytest.approx(100, abs=0.05)
    assert blocked.rank == 3

    middle = next(route for route in plan.routes if route.id == "route-c")
    assert middle.high_miles == pytest.approx(110, abs=0.05)
    assert middle.drivable is True

    for route in plan.routes:
        assert route.checkpoints[0].segment_miles == 0
        assert route.checkpoints[0].eta == plan.departure
        arrival = plan.departure + timedelta(seconds=route.duration_seconds)
        assert route.checkpoints[-1].eta == arrival
        segment_sum = sum(checkpoint.segment_miles for checkpoint in route.checkpoints)
        assert segment_sum == pytest.approx(route.distance_miles, abs=0.02)
        assert route.checkpoints[-1].risk in {
            RiskLevel.LOW,
            RiskLevel.HIGH,
            RiskLevel.NO_TRAVEL,
        }
        assert len(route.segments) == len(route.checkpoints) - 1

    assert routing.calls == [None]
    assert weather.calls == 1

    planner.execute(_command(departure=plan.departure))
    assert routing.calls == [None]
    assert weather.calls == 1


def test_plan_rejects_bad_load_interval_and_identical_places() -> None:
    planner, _, _ = _planner()
    with pytest.raises(ValidationError):
        planner.execute(_command(load_weight_lb=0))
    with pytest.raises(ValidationError):
        planner.execute(_command(sample_interval_miles=15))
    with pytest.raises(ValidationError):
        planner.execute(_command(destination=PlaceInput(lat=32.78, lon=-96.8, label="Dallas, TX")))


def test_corridor_uses_load_rules_and_caches_the_grid() -> None:
    weather = FakeWeather(lambda lat, lon: 36)
    cache = memory_cache()
    corridor = GetCorridorForecast(weather, cache)
    heavy = corridor.execute(
        CorridorCommand(south=32.5, west=-97.2, north=33.2, east=-96.4, load_weight_lb=45_000)
    )
    light = corridor.execute(
        CorridorCommand(south=32.5, west=-97.2, north=33.2, east=-96.4, load_weight_lb=35_000)
    )
    assert weather.calls == 1
    assert len(heavy.hours) == 49
    assert len(heavy.points) >= 4
    assert len(heavy.risk) == len(heavy.hours)
    assert len(heavy.risk[0]) == len(heavy.points)
    assert set(heavy.risk[0]) == {RiskLevel.SEVERE}
    assert set(light.risk[0]) == {RiskLevel.HIGH}
    assert heavy.wind_mph[0][0] == pytest.approx(36)
