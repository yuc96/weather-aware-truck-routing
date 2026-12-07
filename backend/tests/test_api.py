"""A few HTTP tests. Ports are fakes, so this never leaves the process."""

from datetime import UTC, datetime, timedelta

import pytest
from rest_framework.test import APIClient

from planner.application.corridor import GetCorridorForecast
from planner.application.geocode import GeocodePlaces
from planner.application.plan_routes import PlanRoutes
from planner.application.ports import Place
from planner.container import Container, set_container
from tests.fakes import FakeGeocoder, FakeRouting, FakeWeather, line, memory_cache


@pytest.fixture
def api() -> APIClient:
    cache = memory_cache()
    routing = FakeRouting([line(33.2, -104.9, -96.8, 100, 8, "direct")])
    weather = FakeWeather(lambda lat, lon: 12)
    geocoder = FakeGeocoder([Place(label="Dallas, Texas, United States", lat=32.78, lon=-96.8)])
    set_container(
        Container(
            plan_routes=PlanRoutes(geocoder, routing, weather, cache),
            corridor=GetCorridorForecast(weather, cache),
            geocode=GeocodePlaces(geocoder, cache),
        )
    )
    yield APIClient()
    set_container(None)


def test_health(api: APIClient) -> None:
    response = api.get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_plan_returns_a_ranked_route(api: APIClient) -> None:
    departure = (datetime.now(UTC) + timedelta(hours=3)).replace(microsecond=0)
    response = api.post(
        "/api/plan/",
        {
            "origin": {"label": "Dallas, TX", "lat": 32.78, "lon": -96.8},
            "destination": {"label": "Denver, CO", "lat": 39.74, "lon": -104.99},
            "departure": departure.isoformat().replace("+00:00", "Z"),
            "load_weight_lb": 35000,
            "sample_interval_miles": 50,
        },
        format="json",
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["recommended_route_id"] == "route-a"
    assert body["routes"][0]["drivable"] is True
    assert body["routes"][0]["checkpoints"][0]["risk"] == "low"
    assert body["wind_metric"] == "gust"
    assert body["origin"]["label"] == "Dallas, TX"
    assert body["destination"]["label"] == "Denver, CO"


def test_plan_rejects_a_bad_interval(api: APIClient) -> None:
    departure = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    response = api.post(
        "/api/plan/",
        {
            "origin": "Dallas, TX",
            "destination": "Denver, CO",
            "departure": departure,
            "load_weight_lb": 35000,
            "sample_interval_miles": 15,
        },
        format="json",
    )
    assert response.status_code == 400
    assert "10, 25, or 50" in response.json()["error"]


def test_geocode_and_corridor(api: APIClient) -> None:
    found = api.get("/api/geocode/", {"q": "dal"})
    assert found.status_code == 200
    assert found.json()["results"][0]["label"].startswith("Dallas")

    corridor = api.post(
        "/api/corridor/",
        {
            "south": 32.4,
            "west": -97.2,
            "north": 33.1,
            "east": -96.4,
            "load_weight_lb": 35000,
        },
        format="json",
    )
    assert corridor.status_code == 200, corridor.content
    payload = corridor.json()
    assert len(payload["hours"]) == 49
    assert payload["risk"][0][0] == "low"
    assert len(payload["points"]) == len(payload["risk"][0])
