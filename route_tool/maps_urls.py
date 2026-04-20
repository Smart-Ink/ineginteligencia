"""Google Maps URL builders for business search and compact routes."""

from __future__ import annotations

from typing import Iterable
from urllib.parse import quote_plus

from denue_tool.models import DenueRecord, RouteStop, SalesCandidate

MAPS_SEARCH_BASE = "https://www.google.com/maps/search/?api=1&query="
MAPS_DIRECTIONS_BASE = "https://www.google.com/maps/dir/?api=1"
MAX_ROUTE_URL_LENGTH = 1800


def build_business_search_url(item: DenueRecord | SalesCandidate) -> str:
    """Build a Google Maps search URL for a business."""

    query = _location_query(item)
    return f"{MAPS_SEARCH_BASE}{quote_plus(query)}"


def build_route_url(
    stops: Iterable[RouteStop | SalesCandidate],
    *,
    origin_label: str | None = None,
    origin_lat: float | None = None,
    origin_lon: float | None = None,
    max_url_length: int = MAX_ROUTE_URL_LENGTH,
) -> tuple[str, list[str]]:
    """Build a Google Maps directions URL for an ordered route."""

    ordered = [_extract_candidate(stop) for stop in stops]
    if not ordered:
        return "", []

    warnings: list[str] = []
    origin_query = _origin_query(
        origin_label=origin_label,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        fallback=ordered[0],
    )
    destination_query = _location_query(ordered[-1])
    waypoint_queries = [_location_query(candidate) for candidate in ordered[1:-1]]
    url = _compose_route_url(origin_query, destination_query, waypoint_queries)

    if len(url) <= max_url_length:
        return url, warnings

    origin_query = _origin_query(
        origin_label=origin_label,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        fallback=ordered[0],
        prefer_coordinates=True,
    )
    destination_query = _location_query(ordered[-1], prefer_coordinates=True)
    waypoint_queries = [_location_query(candidate, prefer_coordinates=True) for candidate in ordered[1:-1]]
    url = _compose_route_url(origin_query, destination_query, waypoint_queries)
    if len(url) <= max_url_length:
        warnings.append("Se usaron coordenadas para mantener el link de Google Maps corto y válido.")
        return url, warnings

    while waypoint_queries and len(url) > max_url_length:
        waypoint_queries.pop()
        url = _compose_route_url(origin_query, destination_query, waypoint_queries)

    if len(url) > max_url_length:
        warnings.append("El link de ruta sigue siendo largo; se generó con el mínimo de waypoints posible.")
    else:
        warnings.append("Se truncaron waypoints para mantener válido el link de Google Maps.")
    return url, warnings


def _compose_route_url(origin: str, destination: str, waypoints: list[str]) -> str:
    """Compose the final Google Maps directions URL."""

    query = [
        f"origin={quote_plus(origin)}",
        f"destination={quote_plus(destination)}",
        "travelmode=driving",
    ]
    if waypoints:
        query.append(f"waypoints={quote_plus('|'.join(waypoints))}")
    return f"{MAPS_DIRECTIONS_BASE}&{'&'.join(query)}"


def _origin_query(
    *,
    origin_label: str | None,
    origin_lat: float | None,
    origin_lon: float | None,
    fallback: SalesCandidate,
    prefer_coordinates: bool = False,
) -> str:
    """Choose the origin query used in a route URL."""

    if origin_lat is not None and origin_lon is not None:
        return f"{origin_lat},{origin_lon}"
    if origin_label and not prefer_coordinates:
        return origin_label
    return _location_query(fallback, prefer_coordinates=prefer_coordinates)


def _location_query(item: DenueRecord | SalesCandidate, prefer_coordinates: bool = False) -> str:
    """Build the best location query for a record or candidate."""

    record = item.record if isinstance(item, SalesCandidate) else item
    if prefer_coordinates and record.latitude is not None and record.longitude is not None:
        return f"{record.latitude},{record.longitude}"
    if record.latitude is not None and record.longitude is not None:
        return f"{record.latitude},{record.longitude}"
    text_bits = [
        record.establishment_name,
        record.address_summary,
        record.municipality,
        record.state,
        "Mexico",
    ]
    return ", ".join(bit for bit in text_bits if bit)


def _extract_candidate(stop: RouteStop | SalesCandidate) -> SalesCandidate:
    """Return the candidate object regardless of the route container."""

    return stop.candidate if isinstance(stop, RouteStop) else stop
