"""Export helpers for DENUE records and field-sales routes."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from denue_tool.models import DenueRecord, RoutePlan, SalesCandidate

DENUE_EXPORT_COLUMNS = [
    "denue_id",
    "establishment_name",
    "razon_social",
    "activity",
    "phone",
    "phone_display",
    "phone_available",
    "email",
    "website",
    "establishment_type",
    "stratum",
    "municipality",
    "locality",
    "state",
    "location_text",
    "address_summary",
    "postal_code",
    "latitude",
    "longitude",
]

SALES_CANDIDATE_COLUMNS = [
    "denue_id",
    "business_name",
    "activity",
    "phone",
    "address",
    "municipality",
    "locality",
    "score",
    "base_score",
    "compactness_score",
    "recommended_app",
    "candidate_reason",
    "app_fit_reason",
    "google_maps_search_url",
    "sector_name",
    "target_tags",
    "distance_from_reference_km",
    "distance_from_seed_km",
]

ROUTE_COLUMNS = [
    "query",
    "route_municipality",
    "route_app_mode",
    "origin_label",
    "estimated_route_span_km",
    "route_explanation",
    "google_maps_directions_url",
    "route_warnings",
    "stop_number",
    "distance_from_previous_km",
    "cumulative_distance_km",
    *SALES_CANDIDATE_COLUMNS,
]


def export_json(records: Iterable[DenueRecord], destination: str | Path) -> Path:
    """Write normalized DENUE records as JSON."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [record.to_json_dict() for record in records]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_csv(records: Iterable[DenueRecord], destination: str | Path) -> Path:
    """Write normalized DENUE records as CSV."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=DENUE_EXPORT_COLUMNS)
        writer.writeheader()
        for record in records:
            export_row = record.to_export_dict()
            writer.writerow({column: export_row.get(column) for column in DENUE_EXPORT_COLUMNS})
    return path


def export_sales_candidates_json(candidates: Iterable[SalesCandidate], destination: str | Path) -> Path:
    """Write scored sales candidates as JSON."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [candidate.to_json_dict() for candidate in candidates]
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_sales_candidates_csv(candidates: Iterable[SalesCandidate], destination: str | Path) -> Path:
    """Write scored sales candidates as CSV."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SALES_CANDIDATE_COLUMNS)
        writer.writeheader()
        for candidate in candidates:
            row = candidate.to_export_dict()
            writer.writerow({column: row.get(column) for column in SALES_CANDIDATE_COLUMNS})
    return path


def export_route_json(route_plan: RoutePlan, destination: str | Path) -> Path:
    """Write a route plan as JSON."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(route_plan.to_json_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_route_csv(route_plan: RoutePlan, destination: str | Path) -> Path:
    """Write a route plan as stop rows in CSV format."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=ROUTE_COLUMNS)
        writer.writeheader()
        for row in route_plan.route_rows():
            writer.writerow({column: row.get(column) for column in ROUTE_COLUMNS})
    return path
