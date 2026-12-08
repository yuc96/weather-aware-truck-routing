"""Checkpoint spacing, constant-speed ETAs, and corridor grid size."""

from datetime import UTC, datetime, timedelta

import pytest

from planner.domain.geometry import (
    checkpoint_distances,
    cumulative_miles,
    destination_point,
    grid_points,
    haversine_miles,
    initial_bearing_deg,
    interpolate_eta,
    point_at_distance,
    propose_vias,
)
from planner.domain.models import Bounds, LatLng


def test_one_degree_of_latitude_is_about_69_miles() -> None:
    miles = haversine_miles(LatLng(32.0, -96.8), LatLng(33.0, -96.8))
    assert miles == pytest.approx(69.09, abs=0.1)


def test_eta_is_linear_in_distance_and_clamped() -> None:
    departure = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
    duration = 10 * 3600
    assert interpolate_eta(departure, duration, 0, 100) == departure
    assert interpolate_eta(departure, duration, 100, 100) == departure + timedelta(hours=10)
    assert interpolate_eta(departure, duration, 25, 100) == departure + timedelta(hours=2.5)
    assert interpolate_eta(departure, duration, -10, 100) == departure
    assert interpolate_eta(departure, duration, 250, 100) == departure + timedelta(hours=10)
    assert interpolate_eta(departure, duration, 10, 0) == departure


@pytest.mark.parametrize(
    ("total", "interval", "expected"),
    [
        (100, 25, [0, 25, 50, 75, 100]),
        (100, 30, [0, 30, 60, 90, 100]),
        (10, 50, [0, 10]),
        (50.2, 50, [0, 50.2]),
        (0, 25, [0]),
    ],
)
def test_checkpoint_distances(total: float, interval: float, expected: list[float]) -> None:
    assert checkpoint_distances(total, interval) == pytest.approx(expected)


def test_point_at_distance_interpolates_along_the_segment() -> None:
    points = [LatLng(0, 0), LatLng(0, 1), LatLng(0, 2)]
    cumulative = cumulative_miles(points)
    mid = point_at_distance(points, cumulative, cumulative[-1] / 2)
    assert mid.lat == pytest.approx(0, abs=1e-6)
    assert mid.lon == pytest.approx(1, abs=1e-3)
    assert point_at_distance(points, cumulative, 0) == points[0]
    assert point_at_distance(points, cumulative, cumulative[-1] + 5) == points[-1]


def test_via_offsets_fall_on_opposite_sides_of_a_northbound_line() -> None:
    points = [LatLng(30 + index * 0.1, -100) for index in range(21)]
    vias = propose_vias(points)
    assert len(vias) == 4
    bearing = initial_bearing_deg(points[0], points[-1])
    assert bearing == pytest.approx(0, abs=2)
    left, right = vias[0], vias[1]
    assert left.lon < -100
    assert right.lon > -100
    # Far offsets are farther from the line than near offsets.
    near = haversine_miles(LatLng(31, -100), left)
    far = haversine_miles(LatLng(31, -100), vias[2])
    assert far > near
    assert destination_point(LatLng(0, 0), 0, 0) == LatLng(0, 0)


def test_grid_stays_within_the_point_budget() -> None:
    bounds = Bounds(south=32.0, west=-105.5, north=40.0, east=-96.5)
    points = grid_points(bounds, max_points=120)
    assert 4 <= len(points) <= 120
    assert all(31.5 <= point.lat <= 40.5 for point in points)
    assert all(-106 <= point.lon <= -96 for point in points)
