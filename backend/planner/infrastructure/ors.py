"""OpenRouteService adapter. Used only when ORS_API_KEY is set.

The HGV profile is a better truck default than OSRM's car profile. ORS
``alternative_routes.target_count`` is the number of extra routes besides the
recommended one, so asking for 2 extras yields up to 3 roads. Fewer than that
is normal; the application via-point fallback fills the gap.
"""

from __future__ import annotations

from planner.application.errors import UpstreamError
from planner.application.ports import RoutedPath
from planner.domain.models import LatLng
from planner.infrastructure.http import HttpClient

_METERS_PER_MILE = 1609.344


class OrsRouter:
    def __init__(self, http: HttpClient, base_url: str, api_key: str) -> None:
        self._http = http
        self._base = base_url.rstrip("/")
        self._api_key = api_key

    def route(
        self,
        origin: LatLng,
        destination: LatLng,
        *,
        via: LatLng | None = None,
        alternatives: int = 3,
    ) -> list[RoutedPath]:
        coordinates = [[origin.lon, origin.lat]]
        if via is not None:
            coordinates.append([via.lon, via.lat])
        coordinates.append([destination.lon, destination.lat])
        body: dict[str, object] = {"coordinates": coordinates}
        if via is None:
            extras = max(1, alternatives - 1)
            body["alternative_routes"] = {
                "target_count": extras,
                "share_factor": 0.6,
                "weight_factor": 1.4,
            }
        url = f"{self._base}/v2/directions/driving-hgv/geojson"
        result = self._http.post_json(
            url,
            body=body,
            headers={"Authorization": self._api_key},
            provider="ors",
        )
        if result.status in {400, 404}:
            return []
        if result.status >= 400 or not isinstance(result.data, dict):
            raise UpstreamError("The routing service returned an error.", provider="ors")
        return parse_ors(result.data, via=via is not None)


def parse_ors(payload: dict[str, object], *, via: bool) -> list[RoutedPath]:
    features = payload.get("features")
    if not isinstance(features, list):
        return []
    paths: list[RoutedPath] = []
    for index, feature in enumerate(features):
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry")
        points = _coordinates(geometry)
        if len(points) < 2:
            continue
        properties = feature.get("properties")
        summary = properties.get("summary") if isinstance(properties, dict) else None
        if not isinstance(summary, dict):
            continue
        try:
            distance_m = float(summary.get("distance", 0))  # type: ignore[arg-type]
            duration_s = float(summary.get("duration", 0))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        if distance_m <= 0:
            continue
        paths.append(
            RoutedPath(
                distance_miles=distance_m / _METERS_PER_MILE,
                duration_seconds=duration_s,
                geometry=tuple(points),
                label=_label(index, via=via),
            )
        )
    return paths


def _coordinates(geometry: object) -> list[LatLng]:
    if not isinstance(geometry, dict):
        return []
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list):
        return []
    points: list[LatLng] = []
    for pair in coordinates:
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            continue
        try:
            points.append(LatLng(lat=float(pair[1]), lon=float(pair[0])))
        except (TypeError, ValueError):
            continue
    return points


def _label(index: int, *, via: bool) -> str:
    if via:
        return "ORS via"
    if index == 0:
        return "ORS HGV primary"
    return f"ORS HGV alt {index}"
