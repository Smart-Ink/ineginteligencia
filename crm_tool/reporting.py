"""Reporting helpers, grouped views, and CRM-based route candidates."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Iterable

from crm_tool.models import BusinessQuery, BusinessRecord
from crm_tool.repository import CrmRepository
from denue_tool.models import DenueRecord, SalesCandidate
from route_tool.maps_urls import build_business_search_url


def build_business_rows(
    repository: CrmRepository,
    businesses: Iterable[BusinessRecord],
) -> list[dict]:
    """Create export/print rows enriched with linked products and tags."""

    rows: list[dict] = []
    for business in businesses:
        products = repository.list_business_products(business.local_id)
        tags = repository.list_business_tags(business.local_id)
        row = business.to_export_dict()
        row["products"] = "; ".join(
            f"{item.product_name}:{item.relation_type}:{item.status or '-'}"
            for item in products
        )
        row["tags"] = "; ".join(f"{tag.tag_type}:{tag.tag_name}" for tag in tags)
        rows.append(row)
    return rows


def group_business_rows(rows: list[dict], group_by: str) -> list[tuple[str, list[dict]]]:
    """Group flat business rows by a single requested field."""

    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        key = str(row.get(group_by) or "unassigned")
        grouped[key].append(row)
    return [(key, grouped[key]) for key in sorted(grouped, key=str.casefold)]


def customers_rows(repository: CrmRepository, product: str | None = None) -> list[dict]:
    """Build export rows for customers."""

    query = BusinessQuery(is_customer=True, product=product, relation="purchased" if product else None)
    return build_business_rows(repository, repository.list_businesses(query))


def support_rows(repository: CrmRepository) -> list[dict]:
    """Build export rows for businesses with support state."""

    return build_business_rows(repository, repository.list_support_businesses())


def quoted_rows(repository: CrmRepository) -> list[dict]:
    """Build export rows for quoted businesses."""

    return build_business_rows(repository, repository.list_quoted_businesses())


def visited_rows(repository: CrmRepository, since: str) -> list[dict]:
    """Build export rows for businesses visited since the requested date."""

    return build_business_rows(repository, repository.list_visited_businesses(since))


def followup_rows(repository: CrmRepository, target_date: str | None = None) -> list[dict]:
    """Build export rows for due follow-ups."""

    return build_business_rows(repository, repository.list_due_followups(target_date or date.today().isoformat()))


def crm_route_candidates(
    repository: CrmRepository,
    *,
    query: BusinessQuery,
) -> list[SalesCandidate]:
    """Convert saved CRM businesses into route candidates."""

    today_value = date.today().isoformat()
    candidates: list[SalesCandidate] = []
    for business in repository.list_businesses(query):
        products = repository.list_business_products(business.local_id)
        tags = repository.list_business_tags(business.local_id)
        base_score, candidate_reason, app_fit_reason, recommended_app = _score_crm_business(
            business=business,
            products=products,
            today_value=today_value,
        )
        record = DenueRecord(
            denue_id=business.denue_id or business.biz_id,
            establishment_name=business.establishment_name,
            razon_social=business.razon_social,
            activity=business.activity,
            phone=business.phone,
            phone_available=bool(business.phone),
            phone_display=business.phone or "unavailable in DENUE",
            email=business.email,
            website=business.website,
            establishment_type=None,
            stratum=None,
            location_text=", ".join(
                part for part in [business.locality, business.municipality, business.state] if part
            )
            or None,
            road_type=None,
            street=None,
            exterior_number=None,
            interior_number=None,
            neighborhood=None,
            postal_code=business.postal_code,
            locality=business.locality,
            municipality=business.municipality,
            state=business.state,
            latitude=business.latitude,
            longitude=business.longitude,
            shopping_center=None,
            shopping_center_type=None,
            store_number=None,
            raw={"biz_id": business.biz_id, "source": business.source},
        )
        candidate = SalesCandidate(
            record=record,
            business_name=business.display_name(),
            activity=business.activity,
            phone=business.phone,
            address=business.address,
            municipality=business.municipality,
            locality=business.locality,
            score=base_score,
            base_score=base_score,
            recommended_app=recommended_app,
            candidate_reason=candidate_reason,
            app_fit_reason=app_fit_reason,
            google_maps_search_url=build_business_search_url(record),
            sector_name="crm",
            target_tags=[tag.tag_name for tag in tags],
        )
        candidates.append(candidate)
    return sorted(candidates, key=lambda item: item.score, reverse=True)


def _score_crm_business(
    *,
    business: BusinessRecord,
    products,
    today_value: str,
) -> tuple[float, str, str, str]:
    """Score a saved CRM business for route priority."""

    score = 0.0
    reasons: list[str] = []
    recommended_app = "manual_review"
    app_reason = "No hay producto ligado; conviene revisar manualmente antes de salir."

    if business.follow_up_needed:
        if business.follow_up_date and business.follow_up_date <= today_value:
            score += 25
            reasons.append("tiene seguimiento vencido o activo")
        else:
            score += 15
            reasons.append("tiene seguimiento programado")

    status_boosts = {
        "pending_visit": 18,
        "follow_up": 22,
        "interested": 20,
        "quoted": 20,
        "talked": 12,
        "visited": 10,
        "customer": 8,
        "discovered": 6,
    }
    if business.current_status:
        score += status_boosts.get(business.current_status, 0)
        reasons.append(f"estatus actual: {business.current_status}")

    if business.address:
        score += 10
    if business.latitude is not None and business.longitude is not None:
        score += 10
    if business.phone:
        score += 5

    relation_boosts = {
        "offered": 4,
        "interested": 10,
        "demo_requested": 12,
        "quoted": 14,
        "purchased": 6,
        "support": 18,
        "upsell_target": 9,
    }
    status_boosts_products = {
        "new": 3,
        "contacted": 8,
        "interested": 12,
        "warm": 14,
        "hot": 20,
        "quoted": 18,
        "negotiating": 16,
        "won": 8,
        "support": 18,
    }
    best_link = None
    best_link_score = -1.0
    for link in products:
        link_score = relation_boosts.get(link.relation_type, 0) + status_boosts_products.get(link.status or "", 0)
        if link.interest_level == "high":
            link_score += 8
        elif link.interest_level == "medium":
            link_score += 4
        if link_score > best_link_score:
            best_link = link
            best_link_score = link_score
    if best_link is not None:
        score += best_link_score
        recommended_app = best_link.product_name
        app_reason = (
            f"Se prioriza {best_link.product_name} porque ya existe relacion {best_link.relation_type}"
            f" con estatus {best_link.status or 'sin_estatus'}."
        )
        reasons.append(f"producto ligado: {best_link.product_name}")

    score = round(min(100.0, score), 2)
    candidate_reason = ". ".join(reasons) + "." if reasons else "Negocio guardado en el CRM local."
    return score, candidate_reason, app_reason, recommended_app
