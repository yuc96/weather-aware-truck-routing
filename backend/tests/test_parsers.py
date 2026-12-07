"""Adapter parsers. These lock the provider payload shape without calling the network."""

from datetime import UTC

from planner.infrastructure.geocoding import parse_nominatim, parse_photon
from planner.infrastructure.open_meteo import parse_open_meteo
from planner.infrastructure.ors import parse_ors
from planner.infrastructure.osrm import parse_osrm


def test_osrm_parses_miles_and_lat_lon_order() -> None:
    payload = {
        "code": "Ok",
        "routes": [
            {
                "distance": 1609.344,
                "duration": 120,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-96.8, 32.7], [-96.7, 32.8]],
                },
            },
            {
                "distance": 3200,
                "duration": 240,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-96.8, 32.7], [-97.2, 33.2]],
                },
            },
        ],
    }
    paths = parse_osrm(payload, via=False)
    assert len(paths) == 2
    assert paths[0].distance_miles == 1
    assert paths[0].duration_seconds == 120
    assert paths[0].geometry[0].lat == 32.7
    assert paths[0].geometry[0].lon == -96.8
    assert paths[0].label == "OSRM primary"
    assert paths[1].label == "OSRM alt 1"
    assert parse_osrm({"code": "NoRoute", "routes": []}, via=False) == []


def test_ors_parses_geojson_features() -> None:
    payload = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[-96.8, 32.7], [-104.9, 39.7]]},
                "properties": {"summary": {"distance": 1609.344, "duration": 90}},
            }
        ],
    }
    paths = parse_ors(payload, via=True)
    assert paths[0].distance_miles == 1
    assert paths[0].geometry[-1].lat == 39.7
    assert paths[0].label == "ORS via"


def test_open_meteo_accepts_one_location_or_many_and_flags_null_gusts() -> None:
    one = {
        "latitude": 32.7,
        "longitude": -96.8,
        "hourly": {
            "time": ["2026-12-08T15:00", "2026-12-08T16:00"],
            "wind_speed_10m": [8, 9],
            "wind_gusts_10m": [12, None],
            "rain": [0.1, 0],
            "snowfall": [0, 0.5],
        },
    }
    parsed = parse_open_meteo(one)
    assert len(parsed) == 1
    assert parsed[0].hourly.gust_mph == (12, 0)
    assert parsed[0].hourly.gust_missing == (False, True)
    assert parsed[0].hourly.times[0].tzinfo is UTC
    assert parsed[0].hourly.rain_in_hr[0] == 0.1

    many = parse_open_meteo([one, one])
    assert len(many) == 2


def test_photon_prefers_a_city_and_builds_a_label() -> None:
    payload = {
        "features": [
            {
                "geometry": {"coordinates": [-96.77, 32.76]},
                "properties": {
                    "name": "Dallas",
                    "state": "Texas",
                    "country": "United States",
                    "osm_value": "county",
                },
            },
            {
                "geometry": {"coordinates": [-96.79, 32.77]},
                "properties": {
                    "name": "Dallas",
                    "state": "Texas",
                    "country": "United States",
                    "osm_value": "city",
                },
            },
        ]
    }
    places = parse_photon(payload, limit=5)
    assert places[0].label == "Dallas, Texas, United States"
    assert places[0].lat == 32.77
    assert places[1].lon == -96.77


def test_nominatim_parser() -> None:
    places = parse_nominatim(
        [{"lat": "39.7392", "lon": "-104.9903", "display_name": "Denver, Colorado"}],
        limit=5,
    )
    assert places[0].label == "Denver, Colorado"
    assert places[0].lat == 39.7392
