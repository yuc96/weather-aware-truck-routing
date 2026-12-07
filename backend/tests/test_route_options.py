"""Third-route fallback when the provider returns fewer than three roads."""

from planner.application.errors import UpstreamError
from planner.application.ports import RoutedPath
from planner.application.route_options import collect_route_options
from planner.domain.models import LatLng


def _line() -> RoutedPath:
    geometry = tuple(LatLng(30 + index * 0.1, -97) for index in range(21))
    return RoutedPath(
        distance_miles=200,
        duration_seconds=10_000,
        geometry=geometry,
        label="primary",
    )


class _Router:
    def __init__(self, direct: list[RoutedPath], *, fail_vias: bool = False) -> None:
        self.direct = direct
        self.fail_vias = fail_vias
        self.vias: list[LatLng | None] = []

    def route(
        self,
        origin: LatLng,
        destination: LatLng,
        *,
        via: LatLng | None = None,
        alternatives: int = 3,
    ):
        self.vias.append(via)
        if via is None:
            return list(self.direct)
        if self.fail_vias:
            raise UpstreamError("no", provider="osrm")
        return [
            RoutedPath(
                distance_miles=230,
                duration_seconds=12_000,
                geometry=(self.direct[0].geometry[0], via, self.direct[0].geometry[-1]),
                label="via",
            )
        ]


def test_three_provider_routes_skip_via_points() -> None:
    base = _line()
    others = []
    for shift in (1, 2):
        geometry = tuple(LatLng(point.lat, point.lon + shift) for point in base.geometry)
        others.append(RoutedPath(210 + shift, 11_000, geometry, f"alt {shift}"))
    router = _Router([base, *others])
    found = collect_route_options(router, base.geometry[0], base.geometry[-1])
    assert len(found) == 3
    assert router.vias == [None]


def test_a_single_provider_route_is_filled_out_with_vias() -> None:
    base = _line()
    router = _Router([base])
    found = collect_route_options(router, base.geometry[0], base.geometry[-1])
    assert len(found) == 3
    assert found[0].label == "primary"
    assert all(path.label == "via" for path in found[1:])
    assert router.vias[0] is None
    assert len(router.vias) > 1


def test_via_failures_keep_the_routes_that_did_come_back() -> None:
    base = _line()
    router = _Router([base], fail_vias=True)
    found = collect_route_options(router, base.geometry[0], base.geometry[-1])
    assert [path.label for path in found] == ["primary"]
