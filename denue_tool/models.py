"""Typed models for normalized DENUE data and field-sales planning."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class SearchOptions:
    """Common search options used by the higher-level search service."""

    query: str
    entity: str = "08"
    municipality: str | None = None
    only_with_phone: bool = False
    limit: int = 25
    enrich: bool = False
    enrich_limit: int | None = None


@dataclass(slots=True)
class DenueRecord:
    """Normalized DENUE business record with raw payload preserved."""

    denue_id: str | None
    establishment_name: str | None
    razon_social: str | None
    activity: str | None
    phone: str | None
    phone_available: bool
    phone_display: str
    email: str | None
    website: str | None
    establishment_type: str | None
    stratum: str | None
    location_text: str | None
    road_type: str | None
    street: str | None
    exterior_number: str | None
    interior_number: str | None
    neighborhood: str | None
    postal_code: str | None
    locality: str | None
    municipality: str | None
    state: str | None
    latitude: float | None
    longitude: float | None
    shopping_center: str | None
    shopping_center_type: str | None
    store_number: str | None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def address_summary(self) -> str | None:
        """Return a compact human-readable address."""

        pieces = [
            self.road_type,
            self.street,
            self.exterior_number,
            self.interior_number,
            self.neighborhood,
            self.postal_code,
        ]
        clean = [piece for piece in pieces if piece]
        return ", ".join(clean) if clean else None

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export shape for CLI printing and file export."""

        return {
            "denue_id": self.denue_id,
            "establishment_name": self.establishment_name,
            "razon_social": self.razon_social,
            "activity": self.activity,
            "phone": self.phone,
            "phone_display": self.phone_display,
            "phone_available": self.phone_available,
            "email": self.email,
            "website": self.website,
            "establishment_type": self.establishment_type,
            "stratum": self.stratum,
            "location_text": self.location_text,
            "municipality": self.municipality,
            "locality": self.locality,
            "state": self.state,
            "address_summary": self.address_summary,
            "postal_code": self.postal_code,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "raw": self.raw,
        }

    def to_json_dict(self) -> dict[str, Any]:
        """Return the full normalized object as a JSON-serializable dict."""

        payload = asdict(self)
        payload["address_summary"] = self.address_summary
        return payload


@dataclass(slots=True)
class AppProfile:
    """Structured knowledge for a Smart Ink app."""

    app_name: str
    one_line_pitch: str
    description: str
    ideal_business_types: list[str]
    good_fit_signals: list[str]
    weak_fit_signals: list[str]
    common_objections: list[str]
    why_it_matters: str
    short_in_person_pitch: str
    suggested_opening_question: str
    target_tags: list[str]


@dataclass(slots=True)
class SectorProfile:
    """Structured guidance for matching DENUE businesses to sectors."""

    sector_name: str
    denue_keywords: list[str]
    business_type_keywords: list[str]
    recommended_app_order: list[str]
    fit_signals: list[str]
    weak_signals: list[str]
    notes: str
    target_tags: list[str]


@dataclass(slots=True)
class CityRoutingRules:
    """City-specific routing heuristics for field-sales planning."""

    city_name: str
    default_municipality: str
    prefer_compact_routes: bool
    ideal_micro_route_stop_count: int
    ideal_radius_km: float
    soft_max_radius_km: float
    far_jump_km: float
    default_origin_mode: str
    default_output_language: str


@dataclass(slots=True)
class PitchRecommendation:
    """Result of matching a business to an app pitch."""

    app_name: str
    confidence_score: float
    reason: str
    short_pitch: str
    opening_question: str
    mode: str = "app"

    def to_json_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""

        return asdict(self)


@dataclass(slots=True)
class SalesCandidate:
    """Scored sales candidate with app recommendation and route metadata."""

    record: DenueRecord
    business_name: str
    activity: str | None
    phone: str | None
    address: str | None
    municipality: str | None
    locality: str | None
    score: float
    base_score: float
    compactness_score: float = 0.0
    recommended_app: str = "manual_review"
    candidate_reason: str = ""
    app_fit_reason: str = ""
    google_maps_search_url: str = ""
    sector_name: str | None = None
    target_tags: list[str] = field(default_factory=list)
    pitch: PitchRecommendation | None = None
    distance_from_reference_km: float | None = None
    distance_from_seed_km: float | None = None

    @property
    def denue_id(self) -> str | None:
        """Expose the nested DENUE id directly."""

        return self.record.denue_id

    @property
    def identity_key(self) -> str:
        """Return a stable identity used for route ordering and deduplication."""

        if self.record.denue_id:
            return f"denue:{self.record.denue_id}"
        if self.business_name and self.address and self.municipality:
            return "|".join(
                [
                    self.business_name.casefold(),
                    (self.address or "").casefold(),
                    (self.municipality or "").casefold(),
                ]
            )
        if self.record.latitude is not None and self.record.longitude is not None:
            return f"coords:{self.record.latitude:.5f},{self.record.longitude:.5f}"
        return f"name:{(self.business_name or 'unknown').casefold()}"

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export dict for CSV output."""

        return {
            "denue_id": self.denue_id,
            "business_name": self.business_name,
            "activity": self.activity,
            "phone": self.phone,
            "address": self.address,
            "municipality": self.municipality,
            "locality": self.locality,
            "score": round(self.score, 2),
            "base_score": round(self.base_score, 2),
            "compactness_score": round(self.compactness_score, 2),
            "recommended_app": self.recommended_app,
            "candidate_reason": self.candidate_reason,
            "app_fit_reason": self.app_fit_reason,
            "google_maps_search_url": self.google_maps_search_url,
            "sector_name": self.sector_name,
            "target_tags": ", ".join(self.target_tags),
            "distance_from_reference_km": self.distance_from_reference_km,
            "distance_from_seed_km": self.distance_from_seed_km,
        }

    def to_json_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""

        payload = {
            "record": self.record.to_json_dict(),
            "business_name": self.business_name,
            "activity": self.activity,
            "phone": self.phone,
            "address": self.address,
            "municipality": self.municipality,
            "locality": self.locality,
            "score": round(self.score, 2),
            "base_score": round(self.base_score, 2),
            "compactness_score": round(self.compactness_score, 2),
            "recommended_app": self.recommended_app,
            "candidate_reason": self.candidate_reason,
            "app_fit_reason": self.app_fit_reason,
            "google_maps_search_url": self.google_maps_search_url,
            "sector_name": self.sector_name,
            "target_tags": self.target_tags,
            "distance_from_reference_km": self.distance_from_reference_km,
            "distance_from_seed_km": self.distance_from_seed_km,
        }
        payload["pitch"] = self.pitch.to_json_dict() if self.pitch is not None else None
        return payload


@dataclass(slots=True)
class RouteStop:
    """Ordered stop within a generated field-sales route."""

    stop_number: int
    candidate: SalesCandidate
    distance_from_previous_km: float | None = None
    cumulative_distance_km: float | None = None

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export row for CSV output."""

        payload = self.candidate.to_export_dict()
        payload.update(
            {
                "stop_number": self.stop_number,
                "distance_from_previous_km": self.distance_from_previous_km,
                "cumulative_distance_km": self.cumulative_distance_km,
            }
        )
        return payload

    def to_json_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation."""

        return {
            "stop_number": self.stop_number,
            "distance_from_previous_km": self.distance_from_previous_km,
            "cumulative_distance_km": self.cumulative_distance_km,
            "candidate": self.candidate.to_json_dict(),
        }


@dataclass(slots=True)
class RoutePlan:
    """Generated micro-route for in-person field sales."""

    query: str
    municipality: str
    app_mode: str
    stops: list[RouteStop]
    estimated_route_span_km: float
    route_explanation: str
    google_maps_directions_url: str
    origin_label: str | None = None
    origin_lat: float | None = None
    origin_lon: float | None = None
    warnings: list[str] = field(default_factory=list)

    def to_json_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable route payload."""

        return {
            "query": self.query,
            "municipality": self.municipality,
            "app_mode": self.app_mode,
            "origin_label": self.origin_label,
            "origin_lat": self.origin_lat,
            "origin_lon": self.origin_lon,
            "estimated_route_span_km": round(self.estimated_route_span_km, 2),
            "route_explanation": self.route_explanation,
            "google_maps_directions_url": self.google_maps_directions_url,
            "warnings": self.warnings,
            "ordered_stops": [stop.to_json_dict() for stop in self.stops],
        }

    def route_rows(self) -> list[dict[str, Any]]:
        """Return stop rows for CSV export."""

        rows: list[dict[str, Any]] = []
        for stop in self.stops:
            row = stop.to_export_dict()
            row.update(
                {
                    "query": self.query,
                    "route_municipality": self.municipality,
                    "route_app_mode": self.app_mode,
                    "origin_label": self.origin_label,
                    "estimated_route_span_km": round(self.estimated_route_span_km, 2),
                    "route_explanation": self.route_explanation,
                    "google_maps_directions_url": self.google_maps_directions_url,
                    "route_warnings": " | ".join(self.warnings),
                }
            )
            rows.append(row)
        return rows
