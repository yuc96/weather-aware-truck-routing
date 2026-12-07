"""Composition root. Use cases are constructed here and nowhere else."""

from __future__ import annotations

import threading
from dataclasses import dataclass

from planner.application.corridor import GetCorridorForecast
from planner.application.geocode import GeocodePlaces
from planner.application.plan_routes import PlanRoutes


@dataclass
class Container:
    plan_routes: PlanRoutes
    corridor: GetCorridorForecast
    geocode: GeocodePlaces


_container: Container | None = None
_lock = threading.Lock()


def get_container() -> Container:
    global _container
    if _container is None:
        with _lock:
            if _container is None:
                _container = build_container()
    return _container


def set_container(container: Container | None) -> None:
    """Tests inject fakes through this. Production calls it with None only at shutdown."""

    global _container
    _container = container


def build_container() -> Container:
    from django.conf import settings

    from planner.infrastructure.cache import DjangoCacheAdapter
    from planner.infrastructure.geocoding import FallbackGeocoder, NominatimGeocoder, PhotonGeocoder
    from planner.infrastructure.http import HttpClient
    from planner.infrastructure.open_meteo import OpenMeteoForecast
    from planner.infrastructure.ors import OrsRouter
    from planner.infrastructure.osrm import OsrmRouter

    http = HttpClient(
        timeout=settings.HTTP_TIMEOUT_SECONDS,
        retries=1,
        user_agent=settings.OUTBOUND_USER_AGENT,
    )
    cache = DjangoCacheAdapter()
    geocoder = FallbackGeocoder(
        PhotonGeocoder(http, settings.PHOTON_BASE_URL),
        NominatimGeocoder(http, settings.NOMINATIM_BASE_URL),
    )
    if settings.ROUTING_PROVIDER == "ors" and settings.ORS_API_KEY:
        routing = OrsRouter(http, settings.ORS_BASE_URL, settings.ORS_API_KEY)
    else:
        routing = OsrmRouter(http, settings.OSRM_BASE_URL)
    weather = OpenMeteoForecast(http, settings.OPEN_METEO_BASE_URL)
    return Container(
        plan_routes=PlanRoutes(
            geocoder,
            routing,
            weather,
            cache,
            route_ttl=settings.CACHE_TTL_ROUTE_SECONDS,
            weather_ttl=settings.CACHE_TTL_WEATHER_SECONDS,
            geocode_ttl=settings.CACHE_TTL_GEOCODE_SECONDS,
        ),
        corridor=GetCorridorForecast(
            weather,
            cache,
            weather_ttl=settings.CACHE_TTL_WEATHER_SECONDS,
        ),
        geocode=GeocodePlaces(geocoder, cache, ttl=settings.CACHE_TTL_GEOCODE_SECONDS),
    )
