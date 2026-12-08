"""Photon search with a Nominatim fallback.

Photon (Komoot) needs no key and supports partial queries, which is what the
autocomplete box sends. Nominatim is the fallback and is limited to one request
per second with an identifying User-Agent, per the OSM usage policy. Both sit
behind GeocodingPort.
"""

from __future__ import annotations

import threading
import time

from planner.application.errors import UpstreamError
from planner.application.ports import Place
from planner.infrastructure.http import HttpClient

_PREFERRED = {
    "city": 0,
    "town": 1,
    "village": 2,
    "municipality": 3,
    "hamlet": 4,
    "locality": 5,
    "county": 6,
    "state": 7,
    "aerodrome": 8,
}


class PhotonGeocoder:
    def __init__(self, http: HttpClient, base_url: str) -> None:
        self._http = http
        self._base = base_url.rstrip("/")

    def search(self, query: str, *, limit: int = 5) -> list[Place]:
        result = self._http.get_json(
            f"{self._base}/api/",
            params={"q": query, "limit": str(limit), "lang": "en"},
            provider="photon",
        )
        if result.status >= 400 or not isinstance(result.data, dict):
            raise UpstreamError("The geocoder returned an error.", provider="photon")
        return parse_photon(result.data, limit=limit)


class NominatimGeocoder:
    _lock = threading.Lock()
    _next_allowed = 0.0

    def __init__(self, http: HttpClient, base_url: str) -> None:
        self._http = http
        self._base = base_url.rstrip("/")

    def search(self, query: str, *, limit: int = 5) -> list[Place]:
        self._pace()
        result = self._http.get_json(
            f"{self._base}/search",
            params={"q": query, "format": "jsonv2", "limit": str(limit), "addressdetails": "0"},
            provider="nominatim",
        )
        if result.status >= 400 or not isinstance(result.data, list):
            raise UpstreamError("The geocoder returned an error.", provider="nominatim")
        return parse_nominatim(result.data, limit=limit)

    def _pace(self) -> None:
        with self._lock:
            wait = self._next_allowed - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._next_allowed = time.monotonic() + 1.0


class FallbackGeocoder:
    """Try Photon, then Nominatim. An empty result is not an outage."""

    def __init__(self, primary: PhotonGeocoder, secondary: NominatimGeocoder) -> None:
        self._primary = primary
        self._secondary = secondary

    def search(self, query: str, *, limit: int = 5) -> list[Place]:
        primary_error: UpstreamError | None = None
        try:
            found = self._primary.search(query, limit=limit)
        except UpstreamError as exc:
            primary_error = exc
            found = []
        if found:
            return found
        try:
            secondary = self._secondary.search(query, limit=limit)
        except UpstreamError:
            if primary_error is not None:
                raise primary_error from None
            raise
        return secondary


def parse_photon(payload: dict[str, object], *, limit: int) -> list[Place]:
    features = payload.get("features")
    if not isinstance(features, list):
        return []
    ranked: list[tuple[int, Place]] = []
    for feature in features:
        if not isinstance(feature, dict):
            continue
        geometry = feature.get("geometry")
        properties = feature.get("properties")
        if not isinstance(geometry, dict) or not isinstance(properties, dict):
            continue
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, (list, tuple)) or len(coordinates) < 2:
            continue
        try:
            lon = float(coordinates[0])
            lat = float(coordinates[1])
        except (TypeError, ValueError):
            continue
        label = _photon_label(properties)
        if not label:
            continue
        kind = str(properties.get("osm_value") or "")
        ranked.append((_PREFERRED.get(kind, 50), Place(label=label, lat=lat, lon=lon)))
    ranked.sort(key=lambda item: item[0])
    return [place for _, place in ranked[:limit]]


def parse_nominatim(payload: list[object], *, limit: int) -> list[Place]:
    places: list[Place] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        try:
            lat = float(item.get("lat"))  # type: ignore[arg-type]
            lon = float(item.get("lon"))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        label = str(item.get("display_name") or "").strip()
        if not label:
            continue
        places.append(Place(label=label, lat=lat, lon=lon))
        if len(places) >= limit:
            break
    return places


def _photon_label(properties: dict[str, object]) -> str:
    name = str(properties.get("name") or "").strip()
    state = str(properties.get("state") or "").strip()
    country = str(properties.get("country") or "").strip()
    parts: list[str] = []
    if name:
        parts.append(name)
    if state and state.casefold() != name.casefold():
        parts.append(state)
    if country and country.casefold() not in {part.casefold() for part in parts}:
        parts.append(country)
    return ", ".join(parts)
