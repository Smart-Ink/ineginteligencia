"""Business scoring and app-fit matching for local field sales."""

from __future__ import annotations

from dataclasses import replace
import json
from pathlib import Path
import re
from typing import Any

from denue_tool.models import (
    AppProfile,
    CityRoutingRules,
    DenueRecord,
    PitchRecommendation,
    SalesCandidate,
    SectorProfile,
)
from route_tool.explain import build_app_fit_reason, build_candidate_reason
from route_tool.maps_urls import build_business_search_url

try:
    import yaml
except ModuleNotFoundError:  # pragma: no cover
    yaml = None


APPS_PATH = Path("sales_knowledge/apps")
SECTORS_PATH = Path("sales_knowledge/sectors")
CITY_RULES_PATH = Path("sales_knowledge/city_rules/chihuahua_city.yaml")
_TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9]+")


def load_app_profiles(root: str | Path = APPS_PATH) -> dict[str, AppProfile]:
    """Load all app profiles from local YAML files."""

    profiles: dict[str, AppProfile] = {}
    for path in sorted(Path(root).glob("*.yaml")):
        raw = _load_structured_file(path)
        profile = AppProfile(**raw)
        profiles[profile.app_name] = profile
    return profiles


def load_sector_profiles(root: str | Path = SECTORS_PATH) -> dict[str, SectorProfile]:
    """Load sector profiles from local YAML files."""

    profiles: dict[str, SectorProfile] = {}
    for path in sorted(Path(root).glob("*.yaml")):
        raw = _load_structured_file(path)
        profile = SectorProfile(**raw)
        profiles[profile.sector_name] = profile
    return profiles


def load_city_rules(path: str | Path = CITY_RULES_PATH) -> CityRoutingRules:
    """Load city-specific routing heuristics."""

    raw = _load_structured_file(Path(path))
    return CityRoutingRules(**raw)


def score_records(
    records: list[DenueRecord],
    *,
    query: str,
    app_mode: str = "auto",
    apps: dict[str, AppProfile] | None = None,
    sectors: dict[str, SectorProfile] | None = None,
) -> list[SalesCandidate]:
    """Score DENUE records as in-person sales candidates."""

    loaded_apps = apps or load_app_profiles()
    loaded_sectors = sectors or load_sector_profiles()
    candidates = [
        _score_record(
            record,
            query=query,
            app_mode=app_mode,
            apps=loaded_apps,
            sectors=loaded_sectors,
        )
        for record in records
    ]
    ranked = sorted(candidates, key=lambda candidate: candidate.score, reverse=True)
    return _deduplicate_candidates(ranked)


def _score_record(
    record: DenueRecord,
    *,
    query: str,
    app_mode: str,
    apps: dict[str, AppProfile],
    sectors: dict[str, SectorProfile],
) -> SalesCandidate:
    """Create a scored sales candidate from a normalized DENUE record."""

    combined_text = _combined_text(record, query)
    sector_profile, sector_score, sector_signals = _match_sector(combined_text, sectors)
    pitch, app_fit_score, app_signals, app_profile = _match_app(
        record=record,
        sector_profile=sector_profile,
        combined_text=combined_text,
        app_mode=app_mode,
        apps=apps,
    )

    query_score = _query_relevance_score(record, query)
    smb_score, is_smb = _smb_score(record)
    phone_score = 10 if record.phone_available else 0
    address_score = _address_score(record)
    coordinates_score = 5 if record.latitude is not None and record.longitude is not None else 0
    category_bonus = _explicit_category_bonus(record, query)
    fit_score = min(35.0, sector_score + app_fit_score)
    base_score = round(
        fit_score + query_score + smb_score + phone_score + address_score + coordinates_score + category_bonus,
        2,
    )

    matched_signals = sector_signals + app_signals
    business_name = record.establishment_name or record.razon_social or "Negocio sin nombre"
    candidate_reason = build_candidate_reason(
        business_name=business_name,
        sector_name=sector_profile.sector_name if sector_profile is not None else None,
        query=query,
        is_smb=is_smb,
        has_phone=record.phone_available,
        has_address=record.address_summary is not None,
    )
    app_fit_reason = build_app_fit_reason(
        app_profile=app_profile,
        pitch=pitch,
        matched_signals=matched_signals,
    )
    target_tags = sorted(
        set((sector_profile.target_tags if sector_profile is not None else []))
        | set(app_profile.target_tags if app_profile is not None else [])
    )

    return SalesCandidate(
        record=record,
        business_name=business_name,
        activity=record.activity,
        phone=record.phone,
        address=record.address_summary,
        municipality=record.municipality,
        locality=record.locality,
        score=base_score,
        base_score=base_score,
        recommended_app=pitch.app_name,
        candidate_reason=candidate_reason,
        app_fit_reason=app_fit_reason,
        google_maps_search_url=build_business_search_url(record),
        sector_name=sector_profile.sector_name if sector_profile is not None else None,
        target_tags=target_tags,
        pitch=pitch,
    )


def _match_sector(
    combined_text: str,
    sectors: dict[str, SectorProfile],
) -> tuple[SectorProfile | None, float, list[str]]:
    """Choose the best sector profile for a business."""

    best_profile: SectorProfile | None = None
    best_score = 0.0
    best_signals: list[str] = []

    for profile in sectors.values():
        score = 0.0
        signals: list[str] = []
        for keyword in profile.denue_keywords:
            if keyword.casefold() in combined_text:
                score += 4
                signals.append(keyword)
        for keyword in profile.business_type_keywords:
            if keyword.casefold() in combined_text:
                score += 3
                signals.append(keyword)
        for weak_signal in profile.weak_signals:
            if weak_signal.casefold() in combined_text:
                score -= 2
        if profile.sector_name.casefold() in combined_text:
            score += 2
        score = max(0.0, min(15.0, score))
        if score > best_score:
            best_profile = profile
            best_score = score
            best_signals = signals[:3]
    return best_profile, best_score, best_signals


def _match_app(
    *,
    record: DenueRecord,
    sector_profile: SectorProfile | None,
    combined_text: str,
    app_mode: str,
    apps: dict[str, AppProfile],
) -> tuple[PitchRecommendation, float, list[str], AppProfile | None]:
    """Choose the app to pitch first for a business."""

    if app_mode != "auto":
        profile = apps.get(app_mode)
        if profile is None:
            raise ValueError(f"Unknown app {app_mode!r}. Available apps: {', '.join(sorted(apps))}")
        score, matched_signals = _app_fit_score(profile, sector_profile, combined_text)
        pitch = PitchRecommendation(
            app_name=profile.app_name,
            confidence_score=round((score / 20) * 100, 1),
            reason=f"Se forzó el pitch a {profile.app_name}.",
            short_pitch=profile.short_in_person_pitch,
            opening_question=profile.suggested_opening_question,
        )
        return pitch, score, matched_signals, profile

    if sector_profile is not None and sector_profile.sector_name == "beauty":
        pitch = PitchRecommendation(
            app_name="manual_review",
            confidence_score=45.0,
            reason="El giro de belleza se detectó, pero en v1 no hay una app de agenda/booking confirmada en el catálogo.",
            short_pitch="Conviene revisar manualmente si se debe ofrecer NovaMind u otra app futura de booking.",
            opening_question="¿Hoy cómo llevan citas, clientes frecuentes y seguimiento por WhatsApp?",
            mode="manual_review",
        )
        return pitch, 8.0, ["beauty", "manual_review"], None

    best_profile: AppProfile | None = None
    best_score = -1.0
    best_signals: list[str] = []
    for profile in apps.values():
        score, matched_signals = _app_fit_score(profile, sector_profile, combined_text)
        if score > best_score:
            best_profile = profile
            best_score = score
            best_signals = matched_signals

    if best_profile is None:
        pitch = PitchRecommendation(
            app_name="manual_review",
            confidence_score=0.0,
            reason="No se encontró un app match claro en el catálogo local.",
            short_pitch="Revisar manualmente antes de salir a campo.",
            opening_question="¿Qué parte del negocio les cuesta más trabajo controlar hoy?",
            mode="manual_review",
        )
        return pitch, 0.0, [], None

    pitch = PitchRecommendation(
        app_name=best_profile.app_name,
        confidence_score=round((best_score / 20) * 100, 1),
        reason=f"{best_profile.app_name} es el mejor match disponible en el catálogo local.",
        short_pitch=best_profile.short_in_person_pitch,
        opening_question=best_profile.suggested_opening_question,
    )
    return pitch, best_score, best_signals, best_profile


def _app_fit_score(
    profile: AppProfile,
    sector_profile: SectorProfile | None,
    combined_text: str,
) -> tuple[float, list[str]]:
    """Score how well a business fits a specific app profile."""

    score = 0.0
    matched_signals: list[str] = []

    if sector_profile is not None:
        try:
            order_index = sector_profile.recommended_app_order.index(profile.app_name)
        except ValueError:
            order_index = None
        if order_index == 0:
            score += 8
            matched_signals.append("prioridad_sector")
        elif order_index == 1:
            score += 5
            matched_signals.append("segundo_app_sector")
        elif order_index is not None:
            score += 3

    for business_type in profile.ideal_business_types:
        if business_type.casefold() in combined_text:
            score += 3
            matched_signals.append(business_type)

    for signal in profile.good_fit_signals:
        if signal.casefold() in combined_text:
            score += 2
            matched_signals.append(signal)

    for signal in profile.weak_fit_signals:
        if signal.casefold() in combined_text:
            score -= 2

    if sector_profile is not None:
        overlap = set(profile.target_tags) & set(sector_profile.target_tags)
        score += min(4, len(overlap) * 2)
        matched_signals.extend(sorted(overlap))

    score = max(0.0, min(20.0, score))
    return score, matched_signals[:4]


def _query_relevance_score(record: DenueRecord, query: str) -> float:
    """Score how directly the business matches the user query."""

    query_tokens = _tokenize(query)
    if not query_tokens:
        return 0.0
    fields = [
        (record.establishment_name or "").casefold(),
        (record.activity or "").casefold(),
        (record.razon_social or "").casefold(),
    ]
    full_query = " ".join(query_tokens)
    if any(full_query in field for field in fields if full_query):
        return 20.0
    token_hits = sum(field.count(token) for field in fields for token in query_tokens)
    return min(18.0, float(token_hits * 4))


def _smb_score(record: DenueRecord) -> tuple[float, bool]:
    """Estimate whether the record looks like an SMB target."""

    small_strata = {"0 a 5 personas", "6 a 10 personas", "11 a 30 personas"}
    large_clues = {"corporativo", "mayorista", "planta", "fabricación a gran escala"}
    activity = (record.activity or "").casefold()
    looks_large = any(clue in activity for clue in large_clues)
    is_fixed = (record.establishment_type or "").casefold() == "fijo"
    has_small_stratum = (record.stratum or "").casefold() in {value.casefold() for value in small_strata}

    if looks_large:
        return 3.0, False
    if is_fixed and has_small_stratum:
        return 15.0, True
    if is_fixed:
        return 10.0, True
    if has_small_stratum:
        return 10.0, True
    if any(term in activity for term in ("comercio al por menor", "servicios", "cafeterías", "restaurantes")):
        return 8.0, True
    return 5.0, False


def _address_score(record: DenueRecord) -> float:
    """Score how usable the address is for field visits."""

    if record.address_summary and record.municipality and record.postal_code:
        return 10.0
    if record.address_summary and record.municipality:
        return 7.0
    if record.location_text:
        return 4.0
    return 0.0


def _explicit_category_bonus(record: DenueRecord, query: str) -> float:
    """Bonus for businesses that explicitly look like the target category."""

    query_tokens = _tokenize(query)
    fields = [
        (record.establishment_name or "").casefold(),
        (record.activity or "").casefold(),
    ]
    if any(all(token in field for token in query_tokens) for field in fields):
        return 5.0
    if any(token in field for field in fields for token in query_tokens):
        return 2.0
    return 0.0


def _combined_text(record: DenueRecord, query: str) -> str:
    """Create a lowercased text block used for sector and app matching."""

    parts = [
        query,
        record.establishment_name or "",
        record.razon_social or "",
        record.activity or "",
        record.address_summary or "",
        record.municipality or "",
        record.locality or "",
    ]
    return " ".join(parts).casefold()


def _tokenize(value: str) -> list[str]:
    """Tokenize a free-text string into lowercase alphanumeric chunks."""

    return [token for token in _TOKEN_SPLIT_RE.split(value.casefold()) if token]


def _load_structured_file(path: Path) -> dict[str, Any]:
    """Load a YAML file, allowing JSON-formatted YAML as a dependency-free default."""

    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        if yaml is None:
            raise RuntimeError(
                f"{path} is not JSON-compatible YAML. Install PyYAML to read conventional YAML files."
            )
        data = yaml.safe_load(text)
        if not isinstance(data, dict):
            raise ValueError(f"Expected a top-level mapping in {path}.")
        return data


def _deduplicate_candidates(candidates: list[SalesCandidate]) -> list[SalesCandidate]:
    """Deduplicate scored candidates by DENUE id and stable place identity."""

    seen_ids: set[str] = set()
    seen_secondary: set[tuple[str, ...]] = set()
    deduped: list[SalesCandidate] = []
    for candidate in candidates:
        if candidate.denue_id and candidate.denue_id in seen_ids:
            continue
        secondary_key = _secondary_candidate_key(candidate)
        if secondary_key in seen_secondary:
            continue
        if candidate.denue_id:
            seen_ids.add(candidate.denue_id)
        seen_secondary.add(secondary_key)
        deduped.append(candidate)
    return deduped


def _secondary_candidate_key(candidate: SalesCandidate) -> tuple[str, ...]:
    """Build a stable place identity key for route-safe deduplication."""

    record = candidate.record
    phone = (candidate.phone or "").strip()
    address = (candidate.address or "").strip().casefold()
    municipality = (candidate.municipality or "").strip().casefold()
    if phone and address:
        return (phone, address, municipality)
    lat = f"{record.latitude:.3f}" if record.latitude is not None else ""
    lon = f"{record.longitude:.3f}" if record.longitude is not None else ""
    return (
        phone,
        address,
        municipality,
        lat,
        lon,
    )
