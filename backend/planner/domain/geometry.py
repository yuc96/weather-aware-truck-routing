"""Polyline math used to place checkpoints and corridor samples.

Distances are statute miles. ETA assumes constant speed: the fraction of road
distance traveled is the fraction of the routed duration. That is an assumption,
not a traffic model. Checkpoint positions are the same fraction along the drawn
polyline, which is how a road-distance sample is placed when the engine only
gives a total duration and a line.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timedelta

from planner.domain.models import Bounds, LatLng

EARTH_RADIUS_MILES = 3958.7613

# A dangling tail shorter than this is snapped onto the destination checkpoint
# instead of becoming its own sample. Half a mile is well under the 10-mile
# minimum interval, so it only removes float noise at the end of the line.
_TAIL_SNAP_MILES = 0.5


def haversine_miles(a: LatLng, b: LatLng) -> float:
    lat1 = math.radians(a.lat)
    lat2 = math.radians(b.lat)
    dlat = lat2 - lat1
    dlon = math.radians(b.lon - a.lon)
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(points: Sequence[LatLng]) -> list[float]:
    if not points:
        return []
    totals = [0.0]
    for previous, current in zip(points, points[1:], strict=False):
        totals.append(totals[-1] + haversine_miles(previous, current))
    return totals


def interpolate_eta(
    departure: datetime,
    duration_seconds: float,
    distance_miles: float,
    total_miles: float,
) -> datetime:
    """Linear ETA. Distance outside ``[0, total]`` is clamped to the endpoints."""

    duration = max(0.0, duration_seconds)
    if total_miles <= 0:
        return departure
    fraction = min(1.0, max(0.0, distance_miles / total_miles))
    return departure + timedelta(seconds=duration * fraction)


def checkpoint_distances(total_miles: float, interval_miles: float) -> list[float]:
    """Road distances of the origin, each interval, and the destination.

    The origin is always included (segment length 0). The destination is always
    included. A final interval that would land within half a mile of the
    destination is not added as a separate checkpoint.
    """

    if total_miles <= 0:
        return [0.0]
    if interval_miles <= 0:
        raise ValueError("interval must be positive")
    distances = [0.0]
    cursor = interval_miles
    while cursor < total_miles - _TAIL_SNAP_MILES:
        distances.append(cursor)
        cursor += interval_miles
    if distances[-1] < total_miles:
        distances.append(total_miles)
    return distances


def point_at_distance(
    points: Sequence[LatLng],
    cumulative: Sequence[float],
    distance_miles: float,
) -> LatLng:
    if not points:
        raise ValueError("empty polyline")
    if len(points) == 1 or distance_miles <= 0:
        return points[0]
    total = cumulative[-1]
    if distance_miles >= total or total <= 0:
        return points[-1]
    lo = 0
    hi = len(cumulative) - 1
    while lo < hi:
        mid = (lo + hi) // 2
        if cumulative[mid] < distance_miles:
            lo = mid + 1
        else:
            hi = mid
    previous = lo - 1
    span = cumulative[lo] - cumulative[previous]
    if span <= 1e-9:
        return points[lo]
    fraction = (distance_miles - cumulative[previous]) / span
    start = points[previous]
    end = points[lo]
    return LatLng(
        lat=start.lat + fraction * (end.lat - start.lat),
        lon=start.lon + fraction * (end.lon - start.lon),
    )


def slice_polyline(
    points: Sequence[LatLng],
    cumulative: Sequence[float],
    start_miles: float,
    end_miles: float,
) -> list[LatLng]:
    if not points:
        return []
    if end_miles < start_miles:
        start_miles, end_miles = end_miles, start_miles
    start = point_at_distance(points, cumulative, start_miles)
    end = point_at_distance(points, cumulative, end_miles)
    middle = [
        point
        for point, distance in zip(points, cumulative, strict=False)
        if start_miles < distance < end_miles
    ]
    path = [start, *middle, end]
    deduped = [path[0]]
    for point in path[1:]:
        last = deduped[-1]
        if abs(point.lat - last.lat) > 1e-7 or abs(point.lon - last.lon) > 1e-7:
            deduped.append(point)
    return deduped


def decimate(points: Sequence[LatLng], max_points: int) -> list[LatLng]:
    """Keep endpoints and evenly spaced vertices so a map line stays light."""

    if max_points < 2:
        max_points = 2
    if len(points) <= max_points:
        return list(points)
    last = len(points) - 1
    indices: list[int] = []
    seen: set[int] = set()
    for step in range(max_points):
        index = min(last, int(round(step * last / (max_points - 1))))
        if index not in seen:
            seen.add(index)
            indices.append(index)
    if last not in seen:
        indices.append(last)
    return [points[index] for index in indices]


def initial_bearing_deg(a: LatLng, b: LatLng) -> float:
    lat1 = math.radians(a.lat)
    lat2 = math.radians(b.lat)
    dlon = math.radians(b.lon - a.lon)
    x = math.sin(dlon) * math.cos(lat2)
    y = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def destination_point(start: LatLng, bearing_deg: float, distance_miles: float) -> LatLng:
    if distance_miles <= 0:
        return start
    angular = distance_miles / EARTH_RADIUS_MILES
    bearing = math.radians(bearing_deg)
    lat1 = math.radians(start.lat)
    lon1 = math.radians(start.lon)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular) + math.cos(lat1) * math.sin(angular) * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing) * math.sin(angular) * math.cos(lat1),
        math.cos(angular) - math.sin(lat1) * math.sin(lat2),
    )
    longitude = (math.degrees(lon2) + 540.0) % 360.0 - 180.0
    return LatLng(lat=math.degrees(lat2), lon=longitude)


def propose_vias(geometry: Sequence[LatLng]) -> list[LatLng]:
    """Offsets left and right of the midpoint, used when a router returns < 3 roads.

    Two distances (about 12% and 22% of the line, clamped to 20–120 miles) give
    the router a chance at a near detour and a wider one. Order is near-left,
    near-right, far-left, far-right relative to the direction of travel.
    """

    points = list(geometry)
    if len(points) < 2:
        return []
    cumulative = cumulative_miles(points)
    total = cumulative[-1]
    if total < 1:
        return []
    mid = point_at_distance(points, cumulative, total * 0.50)
    before = point_at_distance(points, cumulative, total * 0.45)
    after = point_at_distance(points, cumulative, total * 0.55)
    bearing = initial_bearing_deg(before, after)
    vias: list[LatLng] = []
    for fraction in (0.12, 0.22):
        offset = min(120.0, max(20.0, total * fraction))
        vias.append(destination_point(mid, (bearing - 90.0) % 360.0, offset))
        vias.append(destination_point(mid, (bearing + 90.0) % 360.0, offset))
    return vias


def grid_points(bounds: Bounds, *, max_points: int = 120, pad_deg: float = 0.2) -> list[LatLng]:
    """A lat/lon lattice over the corridor, capped so one forecast request stays fast."""

    south = max(-85.0, bounds.south - pad_deg)
    north = min(85.0, bounds.north + pad_deg)
    west = max(-180.0, bounds.west - pad_deg)
    east = min(180.0, bounds.east + pad_deg)
    lat_span = max(0.3, north - south)
    lon_span = max(0.3, east - west)
    step = max(0.25, math.sqrt((lat_span * lon_span) / max(1, max_points)))

    def cells(cell: float) -> list[LatLng]:
        latitudes = _inclusive_range(south, north, cell)
        longitudes = _inclusive_range(west, east, cell)
        return [LatLng(lat=lat, lon=lon) for lat in latitudes for lon in longitudes]

    points = cells(step)
    while len(points) > max_points and step < max(lat_span, lon_span):
        step *= 1.25
        points = cells(step)
    return points


def _inclusive_range(start: float, end: float, step: float) -> list[float]:
    values: list[float] = []
    cursor = start
    guard = 0
    while cursor <= end + 1e-9 and guard < 500:
        values.append(round(cursor, 5))
        cursor += step
        guard += 1
    if not values or values[-1] < end - step * 0.3:
        values.append(round(end, 5))
    return values
