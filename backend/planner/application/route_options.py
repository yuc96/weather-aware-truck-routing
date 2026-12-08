"""Ask a routing port for three distinct roads, filling gaps with via points."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from planner.application.errors import UpstreamError
from planner.application.ports import RoutedPath, RoutingPort
from planner.domain.geometry import propose_vias
from planner.domain.models import LatLng

# A via that wanders much farther than the primary road is not a useful third option.
_MAX_DETOUR_RATIO = 1.85
_TARGET_ROUTES = 3


def collect_route_options(
    routing: RoutingPort,
    origin: LatLng,
    destination: LatLng,
    *,
    target: int = _TARGET_ROUTES,
) -> list[RoutedPath]:
    """Best-effort list of up to ``target`` distinct driving routes.

    Public OSRM often returns two alternatives. When that happens, the primary
    line is offset left and right and those points are sent back as vias. The
    use case does not care which adapter produced the lines.
    """

    found = _dedupe(list(routing.route(origin, destination, alternatives=target)))
    if len(found) >= target or not found:
        return found[:target]

    primary = found[0]
    vias = propose_vias(primary.geometry)
    if not vias:
        return found

    def one(via: LatLng) -> list[RoutedPath]:
        try:
            return list(routing.route(origin, destination, via=via, alternatives=1))
        except UpstreamError:
            return []

    # map() keeps via order so the result does not depend on which request finished first.
    workers = min(4, len(vias))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        batches = list(pool.map(one, vias))

    for batch in batches:
        for candidate in batch:
            if candidate.distance_miles <= 0:
                continue
            too_long = candidate.distance_miles > primary.distance_miles * _MAX_DETOUR_RATIO
            if primary.distance_miles > 0 and too_long:
                continue
            if _duplicate(candidate, found):
                continue
            found.append(candidate)
            if len(found) >= target:
                return found[:target]
    return found[:target]


def _dedupe(paths: list[RoutedPath]) -> list[RoutedPath]:
    unique: list[RoutedPath] = []
    for path in paths:
        if path.distance_miles <= 0 or len(path.geometry) < 2:
            continue
        if _duplicate(path, unique):
            continue
        unique.append(path)
    return unique


def _duplicate(candidate: RoutedPath, existing: list[RoutedPath]) -> bool:
    signature = _signature(candidate)
    for other in existing:
        if signature == _signature(other):
            return True
    return False


def _signature(path: RoutedPath) -> tuple[tuple[float, float], ...]:
    points = path.geometry
    count = len(points)
    if count == 0:
        return ()
    picks = [min(count - 1, round(i * (count - 1) / 6)) for i in range(7)]
    return tuple((round(points[i].lat, 2), round(points[i].lon, 2)) for i in picks)
