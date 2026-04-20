"""Route ordering heuristics for compact in-person field-sales visits."""

from __future__ import annotations

import math
from typing import Any

from denue_tool.models import CityRoutingRules, RoutePlan, RouteStop, SalesCandidate
from route_tool.explain import build_route_explanation
from route_tool.maps_urls import build_route_url


def build_route_plan(
    *,
    query: str,
    municipality: str,
    app_mode: str,
    candidates: list[SalesCandidate],
    rules: CityRoutingRules,
    cluster_meta: dict[str, Any] | None = None,
    origin_label: str | None = None,
    origin_lat: float | None = None,
    origin_lon: float | None = None,
) -> RoutePlan:
    """Create a practical ordered route from a selected candidate cluster."""

    if not candidates:
        return RoutePlan(
            query=query,
            municipality=municipality,
            app_mode=app_mode,
            stops=[],
            estimated_route_span_km=0.0,
            route_explanation="No hubo candidatos suficientes para construir una ruta.",
            google_maps_directions_url="",
            origin_label=origin_label,
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            warnings=["No hubo candidatos suficientes para construir una ruta."],
        )

    warnings = list((cluster_meta or {}).get("warnings", []))
    used_origin_coordinates = origin_lat is not None and origin_lon is not None

    if used_origin_coordinates:
        starting_candidate = min(
            candidates,
            key=lambda candidate: _distance_from_origin(candidate, origin_lat, origin_lon),
        )
        ordered_candidates = _order_from_start(candidates, starting_candidate)
        initial_leg = _distance_from_origin(ordered_candidates[0], origin_lat, origin_lon)
    else:
        ordered_candidates, initial_leg = _best_order_without_origin(candidates)
        if origin_label and not used_origin_coordinates:
            warnings.append(
                "El origen textual no tiene coordenadas; el orden se optimizó por compactación local y el texto se dejó para Google Maps."
            )

    stops = _build_route_stops(ordered_candidates, initial_leg if used_origin_coordinates else None)
    route_url, url_warnings = build_route_url(
        stops,
        origin_label=origin_label,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
    )
    warnings.extend(url_warnings)

    estimated_route_span_km = 0.0
    if stops:
        estimated_route_span_km = round(stops[-1].cumulative_distance_km or 0.0, 2)

    route_explanation = build_route_explanation(
        stops=ordered_candidates,
        estimated_route_span_km=estimated_route_span_km,
        ideal_radius_km=rules.ideal_radius_km,
        soft_max_radius_km=rules.soft_max_radius_km,
        origin_label=origin_label,
        used_origin_coordinates=used_origin_coordinates,
        far_candidates_avoided=int((cluster_meta or {}).get("far_candidates_avoided", 0)),
        warnings=warnings,
    )

    return RoutePlan(
        query=query,
        municipality=municipality,
        app_mode=app_mode,
        stops=stops,
        estimated_route_span_km=estimated_route_span_km,
        route_explanation=route_explanation,
        google_maps_directions_url=route_url,
        origin_label=origin_label,
        origin_lat=origin_lat,
        origin_lon=origin_lon,
        warnings=warnings,
    )


def _best_order_without_origin(candidates: list[SalesCandidate]) -> tuple[list[SalesCandidate], float]:
    """Try each stop as a starting point and keep the shortest nearest-neighbor path."""

    best_order = candidates
    best_distance = math.inf
    for candidate in candidates:
        ordered = _order_from_start(candidates, candidate)
        distance = _path_distance(ordered)
        if distance < best_distance:
            best_order = ordered
            best_distance = distance
    return best_order, 0.0


def _order_from_start(candidates: list[SalesCandidate], start: SalesCandidate) -> list[SalesCandidate]:
    """Order candidates by greedy nearest-neighbor starting from a chosen stop."""

    ordered = [start]
    remaining = [candidate for candidate in candidates if candidate.identity_key != start.identity_key]
    while remaining:
        current = ordered[-1]
        next_candidate = min(remaining, key=lambda candidate: _distance_between(current, candidate))
        ordered.append(next_candidate)
        remaining = [candidate for candidate in remaining if candidate.identity_key != next_candidate.identity_key]
    return ordered


def _build_route_stops(candidates: list[SalesCandidate], first_leg_km: float | None) -> list[RouteStop]:
    """Build ordered route stops with cumulative distance metadata."""

    stops: list[RouteStop] = []
    cumulative = 0.0
    for index, candidate in enumerate(candidates, start=1):
        if index == 1:
            distance_from_previous = round(first_leg_km, 2) if first_leg_km is not None else 0.0
        else:
            distance_from_previous = round(_distance_between(candidates[index - 2], candidate), 2)
        cumulative += distance_from_previous
        stops.append(
            RouteStop(
                stop_number=index,
                candidate=candidate,
                distance_from_previous_km=distance_from_previous,
                cumulative_distance_km=round(cumulative, 2),
            )
        )
    return stops


def _path_distance(candidates: list[SalesCandidate]) -> float:
    """Estimate the full span of an ordered candidate sequence."""

    distance = 0.0
    for left, right in zip(candidates, candidates[1:]):
        distance += _distance_between(left, right)
    return distance


def _distance_between(left: SalesCandidate, right: SalesCandidate) -> float:
    """Estimate distance between two route candidates."""

    lat_a = left.record.latitude
    lon_a = left.record.longitude
    lat_b = right.record.latitude
    lon_b = right.record.longitude
    if lat_a is None or lon_a is None or lat_b is None or lon_b is None:
        return 0.0
    return _haversine_km(lat_a, lon_a, lat_b, lon_b)


def _distance_from_origin(candidate: SalesCandidate, origin_lat: float, origin_lon: float) -> float:
    """Estimate distance from a coordinate origin to a candidate."""

    lat = candidate.record.latitude
    lon = candidate.record.longitude
    if lat is None or lon is None:
        return math.inf
    return _haversine_km(origin_lat, origin_lon, lat, lon)


def _haversine_km(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    """Compute a straight-line distance in kilometers."""

    radius = 6371.0
    phi_a = math.radians(lat_a)
    phi_b = math.radians(lat_b)
    d_phi = math.radians(lat_b - lat_a)
    d_lambda = math.radians(lon_b - lon_a)
    value = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi_a) * math.cos(phi_b) * math.sin(d_lambda / 2) ** 2
    )
    return 2 * radius * math.asin(math.sqrt(value))
