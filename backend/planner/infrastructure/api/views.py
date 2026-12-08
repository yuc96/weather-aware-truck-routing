"""HTTP in, use cases out. This module is the only place views are constructed."""

from __future__ import annotations

import logging
from datetime import datetime

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from planner.application.dto import CorridorCommand, PlaceInput, PlanRoutesCommand
from planner.application.errors import NotFoundError, UpstreamError
from planner.container import get_container
from planner.domain.errors import ValidationError
from planner.infrastructure.api.presenters import corridor_to_dict, places_to_dict, plan_to_dict

logger = logging.getLogger(__name__)

_UPSTREAM_NAMES = {
    "osrm": "routing",
    "ors": "routing",
    "open-meteo": "weather",
    "photon": "geocoding",
    "nominatim": "geocoding",
    "geocoder": "geocoding",
}


class HealthView(APIView):
    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


class GeocodeView(APIView):
    def get(self, request: Request) -> Response:
        query = str(request.query_params.get("q") or "")
        try:
            limit = int(request.query_params.get("limit") or 5)
        except (TypeError, ValueError):
            limit = 5
        try:
            places = get_container().geocode.execute(query, limit=limit)
        except UpstreamError as exc:
            logger.warning("geocode upstream failed: %s", exc)
            return Response({"error": _public_upstream(exc)}, status=502)
        except Exception:
            logger.exception("geocode failed")
            return Response({"error": "The planner hit an unexpected error."}, status=500)
        return Response(places_to_dict(places))


class PlanView(APIView):
    def post(self, request: Request) -> Response:
        try:
            command = _plan_command(request.data)
            plan = get_container().plan_routes.execute(command)
        except ValidationError as exc:
            return Response({"error": exc.message}, status=400)
        except NotFoundError as exc:
            return Response({"error": exc.message}, status=404)
        except UpstreamError as exc:
            logger.warning("plan upstream failed: %s", exc)
            return Response({"error": _public_upstream(exc)}, status=502)
        except Exception:
            logger.exception("plan failed")
            return Response({"error": "The planner hit an unexpected error."}, status=500)
        return Response(plan_to_dict(plan))


class CorridorView(APIView):
    def post(self, request: Request) -> Response:
        try:
            command = _corridor_command(request.data)
            forecast = get_container().corridor.execute(command)
        except ValidationError as exc:
            return Response({"error": exc.message}, status=400)
        except UpstreamError as exc:
            logger.warning("corridor upstream failed: %s", exc)
            return Response({"error": _public_upstream(exc)}, status=502)
        except Exception:
            logger.exception("corridor failed")
            return Response({"error": "The planner hit an unexpected error."}, status=500)
        return Response(corridor_to_dict(forecast))


def _public_upstream(exc: UpstreamError) -> str:
    service = _UPSTREAM_NAMES.get(exc.provider, "upstream")
    return f"The {service} service is unavailable right now. Please try again in a moment."


def _plan_command(data: object) -> PlanRoutesCommand:
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return PlanRoutesCommand(
        origin=_place(data.get("origin"), "origin"),
        destination=_place(data.get("destination"), "destination"),
        departure=_parse_departure(data.get("departure")),
        load_weight_lb=_float(
            data.get("load_weight_lb"),
            "Load weight must be a number of pounds.",
        ),
        sample_interval_miles=_int(
            data.get("sample_interval_miles"),
            "Sample interval must be 10, 25, or 50 miles.",
        ),
    )


def _corridor_command(data: object) -> CorridorCommand:
    if not isinstance(data, dict):
        raise ValidationError("Request body must be a JSON object.")
    return CorridorCommand(
        south=_float(data.get("south"), "Corridor bounds must be numbers."),
        west=_float(data.get("west"), "Corridor bounds must be numbers."),
        north=_float(data.get("north"), "Corridor bounds must be numbers."),
        east=_float(data.get("east"), "Corridor bounds must be numbers."),
        load_weight_lb=_float(
            data.get("load_weight_lb"),
            "Load weight must be a number of pounds.",
        ),
    )


def _place(value: object, field: str) -> PlaceInput:
    if isinstance(value, str):
        return PlaceInput(query=value)
    if isinstance(value, dict):
        label = value.get("label")
        query = value.get("query") or label
        lat = value.get("lat")
        lon = value.get("lon")
        label_text = label if isinstance(label, str) else None
        query_text = query if isinstance(query, str) else None
        if lat is None and lon is None:
            return PlaceInput(query=query_text, label=label_text)
        return PlaceInput(
            query=query_text,
            lat=_float(lat, f"The {field} coordinates are invalid."),
            lon=_float(lon, f"The {field} coordinates are invalid."),
            label=label_text,
        )
    raise ValidationError(f"Enter an {field}.")


def _parse_departure(value: object) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("Departure date and time are required.")
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError("Departure must be an ISO 8601 date and time.") from exc
    if parsed.tzinfo is None:
        raise ValidationError("Departure must include a timezone offset.")
    return parsed


def _float(value: object, message: str) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(message) from exc


def _int(value: object, message: str) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValidationError(message) from exc
