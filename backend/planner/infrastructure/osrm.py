"""OSRM public routing adapter. No API key. Overview geometry is GeoJSON."""

from __future__ import annotations

from planner.application.errors import UpstreamError
from planner.application.ports import RoutedPath
from planner.domain.models import LatLng
from planner.infrastructure.http import HttpClient

_METERS_PER_MILE = 1609.344


class OsrmRouter:
    def __init__(self, http: HttpClient, base_url: str) -> None:
        self._http = http
        self._base = base_url.rstrip("/")

    def route(
        self,
        origin: LatLng,
        destination: LatLng,
        *,
        via: LatLng | None = None,
        alternatives: int = 3,
    ) -> list[RoutedPath]:
        points = [origin]
        if via is not None:
            points.append(via)
        points.append(destination)
        coord_path = ";".join(f"{point.lon:.6f},{point.lat:.6f}" for point in points)
        params = {
            "overview": "full",
            "geometries": "geojson",
            "alternatives": "false" if via is not None else str(max(1, alternatives)),
            "steps": "false",
        }
        url = f"{self._base}/route/v1/driving/{coord_path}"
        result = self._http.get_json(url, params=params, provider="osrm")
        if result.status == 400:
            return []
        if result.status >= 400 or not isinstance(result.data, dict):
            raise UpstreamError("The routing service returned an error.", provider="osrm")
        return parse_osrm(result.data, via=via is not None)


def parse_osrm(payload: dict[str, object], *, via: bool) -> list[RoutedPath]:
    if payload.get("code") != "Ok":
        return []
    raw_routes = payload.get("routes")
    if not isinstance(raw_routes, list):
        return []
    paths: list[RoutedPath] = []
    for index, raw in enumerate(raw_routes):
        if not isinstance(raw, dict):
            continue
        geometry = _geometry(raw.get("geometry"))
        if len(geometry) < 2:
            continue
        try:
            distance_m = float(raw.get("distance", 0))  # type: ignore[arg-type]
            duration_s = float(raw.get("duration", 0))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if distance_m <= 0:
            continue
        paths.append(
            RoutedPath(
                distance_miles=distance_m / _METERS_PER_MILE,
                duration_seconds=duration_s,
                geometry=tuple(geometry),
                label=_label(index, via=via),
            )
        )
    return paths


def _geometry(value: object) -> list[LatLng]:
    if not isinstance(value, dict):
        return []
    coordinates = value.get("coordinates")
    if not isinstance(coordinates, list):
        return []
    points: list[LatLng] = []
    for pair in coordinates:
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            continue
        try:
            lon = float(pair[0])
            lat = float(pair[1])
        except (TypeError, ValueError):
            continue
        points.append(LatLng(lat=lat, lon=lon))
    return points


def _label(index: int, *, via: bool) -> str:
    if via:
        return "OSRM via"
    if index == 0:
        return "OSRM primary"
    return f"OSRM alt {index}"
