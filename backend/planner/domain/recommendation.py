"""Route recommendation.

Sort key, best first (all ascending):

1. No-travel miles. Any undrivable mile ranks worse than any amount of Severe
   on a route with zero no-travel miles, so a No Travel segment can never make
   a route look better by "not counting" as Severe or High.
2. Severe miles (No Travel miles are not folded into this number).
3. High miles.
4. Mile-weighted average risk. Scores are Low 0, Moderate 1, High 2, Severe 3,
   No Travel 4. Only segments with a positive length count; the origin
   checkpoint has a zero-length segment and does not move the average.
5. Travel time (duration seconds).
6. Original input order, so a complete tie is deterministic.

A route is drivable when its no-travel miles are about zero (a thousandth of a
mile of float dust does not count). The winner is still returned when every
route is undrivable; callers must say that it is the least bad option, not a
clearance to drive.
"""

from __future__ import annotations

from dataclasses import dataclass

from planner.domain.models import RISK_SCORE, RiskLevel, Route


@dataclass(frozen=True)
class RouteRiskSummary:
    route_id: str
    no_travel_miles: float
    severe_miles: float
    high_miles: float
    moderate_miles: float
    low_miles: float
    average_risk: float
    duration_seconds: float
    distance_miles: float

    @property
    def drivable(self) -> bool:
        return self.no_travel_miles <= 0.001


def summarize(route: Route) -> RouteRiskSummary:
    buckets = {level: 0.0 for level in RiskLevel}
    weighted = 0.0
    total = 0.0
    for checkpoint in route.checkpoints:
        miles = checkpoint.segment_miles
        if miles <= 0:
            continue
        buckets[checkpoint.risk.level] += miles
        weighted += miles * RISK_SCORE[checkpoint.risk.level]
        total += miles
    average = weighted / total if total else 0.0
    return RouteRiskSummary(
        route_id=route.id,
        no_travel_miles=buckets[RiskLevel.NO_TRAVEL],
        severe_miles=buckets[RiskLevel.SEVERE],
        high_miles=buckets[RiskLevel.HIGH],
        moderate_miles=buckets[RiskLevel.MODERATE],
        low_miles=buckets[RiskLevel.LOW],
        average_risk=average,
        duration_seconds=route.duration_seconds,
        distance_miles=route.distance_miles,
    )


def recommend(summaries: list[RouteRiskSummary]) -> list[RouteRiskSummary]:
    """Return a new list ordered from the best route to the worst."""

    indexed = list(enumerate(summaries))
    indexed.sort(
        key=lambda item: (
            item[1].no_travel_miles,
            item[1].severe_miles,
            item[1].high_miles,
            item[1].average_risk,
            item[1].duration_seconds,
            item[0],
        )
    )
    return [summary for _, summary in indexed]
