"""CLI entrypoint for the local field-sales assistant workflow."""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crm_tool.models import BusinessQuery
from crm_tool.reporting import crm_route_candidates
from crm_tool.services import CrmService
from denue_tool.client import ApiRequestError, DenueClient, DenueError, EmptyResultError, MissingTokenError
from denue_tool.export import (
    export_route_csv,
    export_route_json,
    export_sales_candidates_csv,
    export_sales_candidates_json,
)
from denue_tool.models import RoutePlan, SalesCandidate, SearchOptions
from denue_tool.search import DenueSearchService
from route_tool.cluster import select_compact_cluster
from route_tool.planner import build_route_plan
from route_tool.scorer import load_app_profiles, load_city_rules, load_sector_profiles, score_records

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


DEFAULT_CONFIG_PATH = REPO_ROOT / ".codex" / "config.toml"


def build_parser() -> argparse.ArgumentParser:
    """Create the field-sales CLI parser."""

    defaults = load_cli_defaults()
    parser = argparse.ArgumentParser(
        description="Asistente local de field sales para descubrir, rankear y rutear visitas con DENUE.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    category_parser = subparsers.add_parser("category", help="Rankea candidatos por categoría/giro.")
    add_common_candidate_arguments(category_parser, defaults)

    nearby_parser = subparsers.add_parser("nearby", help="Rankea candidatos cercanos a un punto dado.")
    add_common_candidate_arguments(nearby_parser, defaults)
    nearby_parser.add_argument("--lat", required=True, type=float, help="Latitud del punto de búsqueda.")
    nearby_parser.add_argument("--lon", required=True, type=float, help="Longitud del punto de búsqueda.")
    radius_group = nearby_parser.add_mutually_exclusive_group(required=True)
    radius_group.add_argument("--radius-m", type=int, help="Radio de búsqueda en metros.")
    radius_group.add_argument("--radius-km", type=float, help="Radio de búsqueda en kilómetros.")

    business_parser = subparsers.add_parser("business", help="Busca por nombre de negocio y recomienda app.")
    business_parser.add_argument("--query", required=True, help="Nombre o razón social a buscar.")
    business_parser.add_argument("--entity", default=defaults["entity"], help="Entidad DENUE. Default: 08.")
    business_parser.add_argument("--municipality", default=defaults["municipality"], help="Municipio preferido.")
    business_parser.add_argument("--app", default=defaults["app_mode"], help="App a pitchar o auto.")
    business_parser.add_argument("--limit", type=int, default=5, help="Resultados máximos a evaluar.")
    add_export_arguments(business_parser)

    route_parser = subparsers.add_parser("route", help="Construye una micro-ruta comercial compacta.")
    add_common_candidate_arguments(route_parser, defaults)
    route_parser.add_argument("--origin", help="Origen textual para el link de Google Maps.")
    route_parser.add_argument("--origin-lat", type=float, help="Latitud del origen.")
    route_parser.add_argument("--origin-lon", type=float, help="Longitud del origen.")

    crm_route_parser = subparsers.add_parser("crm-route", help="Construye una micro-ruta desde negocios guardados en el CRM.")
    crm_route_parser.add_argument("--status", help="Filtro current_status del CRM.")
    crm_route_parser.add_argument("--product", help="Filtro por producto.")
    crm_route_parser.add_argument("--relation", help="Filtro por relation_type.")
    crm_route_parser.add_argument("--relation-status", help="Filtro por status de business_products.")
    crm_route_parser.add_argument("--interest-level", help="Filtro por interest_level.")
    crm_route_parser.add_argument("--follow-up-needed", action="store_true", help="Solo negocios con seguimiento pendiente.")
    crm_route_parser.add_argument("--municipality", default=defaults["municipality"], help="Municipio objetivo.")
    crm_route_parser.add_argument("--tag", help="Filtro por tag.")
    crm_route_parser.add_argument("--pick", type=int, default=defaults["pick"], help="Cantidad de stops a seleccionar.")
    crm_route_parser.add_argument("--limit", type=int, default=defaults["limit"], help="Candidatos CRM a evaluar antes del clustering.")
    crm_route_parser.add_argument("--origin", help="Origen textual para el link de Google Maps.")
    crm_route_parser.add_argument("--origin-lat", type=float, help="Latitud del origen.")
    crm_route_parser.add_argument("--origin-lon", type=float, help="Longitud del origen.")
    add_export_arguments(crm_route_parser)

    return parser


def add_common_candidate_arguments(parser: argparse.ArgumentParser, defaults: dict[str, object]) -> None:
    """Add arguments shared by category/nearby/route commands."""

    parser.add_argument("--query", required=True, help="Categoría o giro a buscar.")
    parser.add_argument("--entity", default=defaults["entity"], help="Entidad DENUE. Default: 08.")
    parser.add_argument("--municipality", default=defaults["municipality"], help="Municipio objetivo.")
    parser.add_argument("--app", default=defaults["app_mode"], help="App a pitchar o auto.")
    parser.add_argument("--limit", type=int, default=defaults["limit"], help="Resultados DENUE a evaluar.")
    parser.add_argument("--pick", type=int, default=defaults["pick"], help="Cantidad de candidatos/stops a seleccionar.")
    parser.add_argument("--only-with-phone", action="store_true", help="Solo conservar negocios con teléfono en DENUE.")
    parser.add_argument("--enrich", action="store_true", help="Enriquecer top resultados con ficha.")
    parser.add_argument("--enrich-limit", type=int, default=None, help="Cuántos resultados enriquecer por ficha.")
    add_export_arguments(parser)


def add_export_arguments(parser: argparse.ArgumentParser) -> None:
    """Add export arguments to a parser."""

    parser.add_argument("--json", dest="json_path", help="Ruta explícita para export JSON.")
    parser.add_argument("--csv", dest="csv_path", help="Ruta explícita para export CSV.")
    parser.add_argument("--export-json", action="store_true", help="Exporta usando la ruta sample definida en config.")
    parser.add_argument("--export-csv", action="store_true", help="Exporta usando la ruta sample definida en config.")


def load_cli_defaults() -> dict[str, object]:
    """Load project defaults from `.codex/config.toml` when available."""

    defaults: dict[str, object] = {
        "entity": "08",
        "municipality": "Chihuahua",
        "app_mode": "auto",
        "limit": 30,
        "pick": 4,
        "sample_route_json": "output/sample_route.json",
        "sample_route_csv": "output/sample_route.csv",
        "apps_path": "sales_knowledge/apps",
        "sectors_path": "sales_knowledge/sectors",
        "city_rules_path": "sales_knowledge/city_rules/chihuahua_city.yaml",
    }
    if tomllib is None or not DEFAULT_CONFIG_PATH.exists():
        return defaults
    raw = tomllib.loads(DEFAULT_CONFIG_PATH.read_text(encoding="utf-8"))
    sales = raw.get("sales", {})
    defaults.update(
        {
            "entity": str(sales.get("default_entity", defaults["entity"])),
            "municipality": str(sales.get("default_municipality", defaults["municipality"])),
            "app_mode": str(sales.get("default_app_mode", defaults["app_mode"])),
            "limit": int(sales.get("default_limit", defaults["limit"])),
            "pick": int(sales.get("default_pick", defaults["pick"])),
            "sample_route_json": str(sales.get("sample_route_json", defaults["sample_route_json"])),
            "sample_route_csv": str(sales.get("sample_route_csv", defaults["sample_route_csv"])),
            "apps_path": str(sales.get("apps_path", defaults["apps_path"])),
            "sectors_path": str(sales.get("sectors_path", defaults["sectors_path"])),
            "city_rules_path": str(sales.get("city_rules_path", defaults["city_rules_path"])),
        }
    )
    return defaults


def validate_args(args: argparse.Namespace) -> None:
    """Validate common CLI arguments."""

    if hasattr(args, "limit") and args.limit <= 0:
        raise argparse.ArgumentTypeError("--limit debe ser mayor que cero.")
    if hasattr(args, "pick") and args.pick <= 0:
        raise argparse.ArgumentTypeError("--pick debe ser mayor que cero.")
    if hasattr(args, "entity") and args.entity:
        entity = str(args.entity).strip()
        if not entity.isdigit() or len(entity) not in {1, 2}:
            raise argparse.ArgumentTypeError("--entity debe ser un código numérico de 1 o 2 dígitos.")
        args.entity = entity.zfill(2)
    if getattr(args, "enrich_limit", None) is not None and args.enrich_limit <= 0:
        raise argparse.ArgumentTypeError("--enrich-limit debe ser mayor que cero.")
    if getattr(args, "origin_lat", None) is not None and getattr(args, "origin_lon", None) is None:
        raise argparse.ArgumentTypeError("--origin-lat requiere --origin-lon.")
    if getattr(args, "origin_lon", None) is not None and getattr(args, "origin_lat", None) is None:
        raise argparse.ArgumentTypeError("--origin-lon requiere --origin-lat.")
    if args.command == "nearby":
        radius_value = args.radius_m if args.radius_m is not None else args.radius_km
        if radius_value is None or radius_value <= 0:
            raise argparse.ArgumentTypeError("Nearby requiere un radio positivo.")


def print_candidate(candidate: SalesCandidate, index: int) -> None:
    """Print a scored sales candidate."""

    print(f"[{index}] {candidate.business_name}")
    print(f"  score: {candidate.score:.1f} | app sugerida: {candidate.recommended_app}")
    print(f"  teléfono: {candidate.phone or 'unavailable in DENUE'}")
    print(f"  actividad: {candidate.activity or 'unavailable in DENUE'}")
    print(f"  ubicación: {candidate.municipality or candidate.locality or 'unavailable in DENUE'}")
    print(f"  dirección: {candidate.address or 'unavailable in DENUE'}")
    if candidate.distance_from_reference_km is not None:
        print(f"  distancia estimada: ~{candidate.distance_from_reference_km:.2f} km")
    print(f"  por qué es candidato: {candidate.candidate_reason}")
    print(f"  por qué encaja el app: {candidate.app_fit_reason}")
    print(f"  maps: {candidate.google_maps_search_url}")
    print(f"  denue_id: {candidate.denue_id or 'unavailable in DENUE'}")


def print_route(route: RoutePlan) -> None:
    """Print a route plan."""

    print(f"Ruta estimada: ~{route.estimated_route_span_km:.2f} km")
    print(f"Explicación: {route.route_explanation}")
    print(f"Google Maps: {route.google_maps_directions_url}")
    for stop in route.stops:
        print()
        print_candidate(stop.candidate, stop.stop_number)
        print(f"  pierna estimada previa: ~{(stop.distance_from_previous_km or 0.0):.2f} km")
        print(f"  acumulado estimado: ~{(stop.cumulative_distance_km or 0.0):.2f} km")


def annotate_reference_distance(
    candidates: list[SalesCandidate],
    *,
    ref_lat: float,
    ref_lon: float,
) -> list[SalesCandidate]:
    """Attach distance-from-reference metadata and sort accordingly."""

    annotated: list[SalesCandidate] = []
    for candidate in candidates:
        lat = candidate.record.latitude
        lon = candidate.record.longitude
        if lat is None or lon is None:
            annotated.append(candidate)
            continue
        distance_km = haversine_km(ref_lat, ref_lon, lat, lon)
        candidate.distance_from_reference_km = round(distance_km, 2)
        annotated.append(candidate)
    return sorted(
        annotated,
        key=lambda candidate: (
            candidate.distance_from_reference_km if candidate.distance_from_reference_km is not None else math.inf,
            -candidate.score,
        ),
    )


def export_candidates_if_requested(
    candidates: list[SalesCandidate],
    *,
    json_path: str | None,
    csv_path: str | None,
    export_json_default: bool,
    export_csv_default: bool,
    defaults: dict[str, object],
) -> None:
    """Export candidate lists when requested."""

    if json_path:
        destination = export_sales_candidates_json(candidates, json_path)
        print(f"\nJSON exportado a {destination}")
    elif export_json_default:
        destination = export_sales_candidates_json(candidates, defaults["sample_route_json"])
        print(f"\nJSON exportado a {destination}")

    if csv_path:
        destination = export_sales_candidates_csv(candidates, csv_path)
        print(f"\nCSV exportado a {destination}")
    elif export_csv_default:
        destination = export_sales_candidates_csv(candidates, defaults["sample_route_csv"])
        print(f"\nCSV exportado a {destination}")


def export_route_if_requested(
    route: RoutePlan,
    *,
    json_path: str | None,
    csv_path: str | None,
    export_json_default: bool,
    export_csv_default: bool,
    defaults: dict[str, object],
) -> None:
    """Export route plans when requested."""

    if json_path:
        destination = export_route_json(route, json_path)
        print(f"\nJSON exportado a {destination}")
    elif export_json_default:
        destination = export_route_json(route, defaults["sample_route_json"])
        print(f"\nJSON exportado a {destination}")

    if csv_path:
        destination = export_route_csv(route, csv_path)
        print(f"\nCSV exportado a {destination}")
    elif export_csv_default:
        destination = export_route_csv(route, defaults["sample_route_csv"])
        print(f"\nCSV exportado a {destination}")


def build_crm_query(args: argparse.Namespace) -> BusinessQuery:
    """Build a business query for CRM route planning."""

    return BusinessQuery(
        status=args.status,
        product=args.product,
        relation=args.relation,
        relation_status=args.relation_status,
        interest_level=args.interest_level,
        municipality=args.municipality,
        follow_up_needed=True if args.follow_up_needed else None,
        tag=args.tag,
        sort_by="updated_at",
        desc=True,
        limit=args.limit,
    )


def crm_route_label(args: argparse.Namespace) -> str:
    """Build a short label describing the CRM route filters."""

    parts = ["crm"]
    if args.status:
        parts.append(args.status)
    if args.product:
        parts.append(args.product)
    if args.follow_up_needed:
        parts.append("follow_up")
    if args.tag:
        parts.append(args.tag)
    return ":".join(parts)


def main(argv: list[str] | None = None) -> int:
    """CLI main entrypoint."""

    defaults = load_cli_defaults()
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        validate_args(args)
        apps = load_app_profiles(defaults["apps_path"])
        sectors = load_sector_profiles(defaults["sectors_path"])
        city_rules = load_city_rules(defaults["city_rules_path"])
        crm_service = CrmService.from_db_path()

        if args.command == "category":
            client = DenueClient()
            service = DenueSearchService(client)
            options = SearchOptions(
                query=args.query,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality or city_rules.default_municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            records = service.search_by_keyword(options)
            candidates = score_records(records, query=args.query, app_mode=args.app, apps=apps, sectors=sectors)
            shortlisted = candidates[: args.pick]
            for index, candidate in enumerate(shortlisted, start=1):
                if index > 1:
                    print()
                print_candidate(candidate, index)
            export_candidates_if_requested(
                shortlisted,
                json_path=args.json_path,
                csv_path=args.csv_path,
                export_json_default=args.export_json,
                export_csv_default=args.export_csv,
                defaults=defaults,
            )
            return 0

        if args.command == "nearby":
            client = DenueClient()
            service = DenueSearchService(client)
            radius_m = args.radius_m if args.radius_m is not None else int(args.radius_km * 1000)
            records = service.search_nearby(
                query=args.query,
                latitude=args.lat,
                longitude=args.lon,
                radius_m=radius_m,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality or city_rules.default_municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            candidates = score_records(records, query=args.query, app_mode=args.app, apps=apps, sectors=sectors)
            nearby_ranked = annotate_reference_distance(candidates, ref_lat=args.lat, ref_lon=args.lon)
            shortlisted = nearby_ranked[: args.pick]
            for index, candidate in enumerate(shortlisted, start=1):
                if index > 1:
                    print()
                print_candidate(candidate, index)
            export_candidates_if_requested(
                shortlisted,
                json_path=args.json_path,
                csv_path=args.csv_path,
                export_json_default=args.export_json,
                export_csv_default=args.export_csv,
                defaults=defaults,
            )
            return 0

        if args.command == "business":
            client = DenueClient()
            service = DenueSearchService(client)
            options = SearchOptions(
                query=args.query,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality or city_rules.default_municipality,
                only_with_phone=False,
                limit=args.limit,
                enrich=True,
                enrich_limit=min(5, args.limit),
            )
            records = service.search_by_name(options)
            candidates = score_records(records, query=args.query, app_mode=args.app, apps=apps, sectors=sectors)
            for index, candidate in enumerate(candidates[: args.limit], start=1):
                if index > 1:
                    print()
                print_candidate(candidate, index)
            export_candidates_if_requested(
                candidates[: args.limit],
                json_path=args.json_path,
                csv_path=args.csv_path,
                export_json_default=args.export_json,
                export_csv_default=args.export_csv,
                defaults=defaults,
            )
            return 0

        if args.command == "route":
            client = DenueClient()
            service = DenueSearchService(client)
            options = SearchOptions(
                query=args.query,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality or city_rules.default_municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            records = service.search_by_keyword(options)
            candidates = score_records(records, query=args.query, app_mode=args.app, apps=apps, sectors=sectors)
            selected, cluster_meta = select_compact_cluster(candidates, pick=args.pick, rules=city_rules)
            route = build_route_plan(
                query=args.query,
                municipality=args.municipality or city_rules.default_municipality,
                app_mode=args.app,
                candidates=selected,
                rules=city_rules,
                cluster_meta=cluster_meta,
                origin_label=args.origin,
                origin_lat=args.origin_lat,
                origin_lon=args.origin_lon,
            )
            print_route(route)
            export_route_if_requested(
                route,
                json_path=args.json_path,
                csv_path=args.csv_path,
                export_json_default=args.export_json,
                export_csv_default=args.export_csv,
                defaults=defaults,
            )
            return 0

        if args.command == "crm-route":
            candidates = crm_route_candidates(crm_service.repository, query=build_crm_query(args))
            selected, cluster_meta = select_compact_cluster(candidates, pick=args.pick, rules=city_rules)
            route = build_route_plan(
                query=crm_route_label(args),
                municipality=args.municipality or city_rules.default_municipality,
                app_mode="crm",
                candidates=selected,
                rules=city_rules,
                cluster_meta=cluster_meta,
                origin_label=args.origin,
                origin_lat=args.origin_lat,
                origin_lon=args.origin_lon,
            )
            print_route(route)
            export_route_if_requested(
                route,
                json_path=args.json_path,
                csv_path=args.csv_path,
                export_json_default=args.export_json,
                export_csv_default=args.export_csv,
                defaults=defaults,
            )
            return 0
    except MissingTokenError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except EmptyResultError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    except (ApiRequestError, DenueError, argparse.ArgumentTypeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 4

    parser.print_help()
    return 1


def haversine_km(lat_a: float, lon_a: float, lat_b: float, lon_b: float) -> float:
    """Compute an approximate straight-line distance in kilometers."""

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


if __name__ == "__main__":
    raise SystemExit(main())
