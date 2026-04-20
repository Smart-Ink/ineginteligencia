"""CLI entrypoint for local DENUE business lookup workflows."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crm_tool.services import CrmService
from denue_tool.client import ApiRequestError, DenueClient, DenueError, EmptyResultError, MissingTokenError
from denue_tool.export import export_csv, export_json
from denue_tool.models import DenueRecord, SearchOptions
from denue_tool.search import DenueSearchService


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI parser."""

    parser = argparse.ArgumentParser(
        description="Lookup public business contact info from the official INEGI DENUE API.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    search_parser = subparsers.add_parser("search", help="Search businesses by keyword/category within an entity.")
    add_common_search_arguments(search_parser)

    name_parser = subparsers.add_parser("name", help="Search businesses by establishment or razon social.")
    add_common_search_arguments(name_parser)

    import_search_parser = subparsers.add_parser(
        "import-search",
        help="Search businesses by keyword/category and import them into the local CRM.",
    )
    add_common_search_arguments(import_search_parser)
    add_import_arguments(import_search_parser)

    import_name_parser = subparsers.add_parser(
        "import-name",
        help="Search businesses by name and import them into the local CRM.",
    )
    add_common_search_arguments(import_name_parser)
    add_import_arguments(import_name_parser)

    nearby_parser = subparsers.add_parser("nearby", help="Search businesses around coordinates within a radius.")
    nearby_parser.add_argument("--query", required=True, help="Keyword or category to search around coordinates.")
    nearby_parser.add_argument("--lat", required=True, type=float, help="Latitude for the search center.")
    nearby_parser.add_argument("--lon", required=True, type=float, help="Longitude for the search center.")
    radius_group = nearby_parser.add_mutually_exclusive_group(required=True)
    radius_group.add_argument("--radius-m", type=int, help="Search radius in meters.")
    radius_group.add_argument("--radius-km", type=float, help="Search radius in kilometers.")
    nearby_parser.add_argument("--municipality", help="Optional municipality filter applied client-side.")
    nearby_parser.add_argument("--only-with-phone", action="store_true", help="Keep only records with a phone in DENUE.")
    nearby_parser.add_argument("--limit", type=int, default=25, help="Maximum records to print/export.")
    add_enrichment_and_export_arguments(nearby_parser)

    import_nearby_parser = subparsers.add_parser(
        "import-nearby",
        help="Search nearby businesses and import them into the local CRM.",
    )
    import_nearby_parser.add_argument("--query", required=True, help="Keyword or category to search around coordinates.")
    import_nearby_parser.add_argument("--lat", required=True, type=float, help="Latitude for the search center.")
    import_nearby_parser.add_argument("--lon", required=True, type=float, help="Longitude for the search center.")
    import_radius_group = import_nearby_parser.add_mutually_exclusive_group(required=True)
    import_radius_group.add_argument("--radius-m", type=int, help="Search radius in meters.")
    import_radius_group.add_argument("--radius-km", type=float, help="Search radius in kilometers.")
    import_nearby_parser.add_argument("--entity", default=None, help="Two-digit state/entity code. Defaults to Chihuahua (08).")
    import_nearby_parser.add_argument("--municipality", help="Optional municipality filter applied client-side.")
    import_nearby_parser.add_argument("--only-with-phone", action="store_true", help="Keep only records with a phone in DENUE.")
    import_nearby_parser.add_argument("--limit", type=int, default=25, help="Maximum records to import.")
    add_enrichment_and_export_arguments(import_nearby_parser)
    add_import_arguments(import_nearby_parser)

    detail_parser = subparsers.add_parser("detail", help="Fetch DENUE detail for a known establishment id.")
    detail_parser.add_argument("--id", required=True, help="DENUE establishment id.")
    detail_parser.add_argument("--json", dest="json_path", help="Optional JSON export path.")

    return parser


def add_common_search_arguments(parser: argparse.ArgumentParser) -> None:
    """Add shared arguments for entity-based searches."""

    parser.add_argument("--query", required=True, help="Business name, keyword, or category.")
    parser.add_argument("--entity", default=None, help="Two-digit state/entity code. Defaults to Chihuahua (08).")
    parser.add_argument("--municipality", help="Optional municipality filter applied client-side.")
    parser.add_argument("--only-with-phone", action="store_true", help="Keep only records with a phone in DENUE.")
    parser.add_argument("--limit", type=int, default=25, help="Maximum records to print/export.")
    add_enrichment_and_export_arguments(parser)


def add_enrichment_and_export_arguments(parser: argparse.ArgumentParser) -> None:
    """Add optional enrichment and export arguments."""

    parser.add_argument("--enrich", action="store_true", help="Enrich top results with the ficha endpoint.")
    parser.add_argument(
        "--enrich-limit",
        type=int,
        default=None,
        help="Limit how many returned records are enriched via ficha.",
    )
    parser.add_argument("--csv", help="Optional CSV export path.")
    parser.add_argument("--json", dest="json_path", help="Optional JSON export path.")


def add_import_arguments(parser: argparse.ArgumentParser) -> None:
    """Add optional CRM import metadata for DENUE results."""

    parser.add_argument("--product", help="Optional product name/code to link on import.")
    parser.add_argument("--relation", help="Optional product relation type, defaults to offered when product is set.")
    parser.add_argument("--relation-status", help="Optional product relation status.")
    parser.add_argument("--interest-level", help="Optional product interest level.")
    parser.add_argument("--tag", help="Optional tag to attach to imported businesses.")
    parser.add_argument("--tag-type", default="general", help="Optional tag type. Default: general.")
    parser.add_argument("--status", help="Optional business current_status to set on import.")


def validate_limit(limit: int) -> int:
    """Validate CLI result limits."""

    if limit <= 0:
        raise argparse.ArgumentTypeError("--limit must be greater than zero.")
    return limit


def validate_entity(entity: str | None) -> str | None:
    """Validate the entity code when provided."""

    if entity is None:
        return None
    value = entity.strip()
    if not value:
        return None
    if not value.isdigit() or len(value) not in {1, 2}:
        raise argparse.ArgumentTypeError("--entity must be a one- or two-digit numeric code.")
    return value.zfill(2)


def format_record(record: DenueRecord, index: int | None = None) -> str:
    """Format a normalized record for terminal output."""

    prefix = f"[{index}] " if index is not None else ""
    lines = [
        f"{prefix}{record.establishment_name or 'Unnamed establishment'}",
        f"  phone: {record.phone_display}",
        f"  activity: {record.activity or 'unavailable in DENUE'}",
        f"  municipality/location: {record.municipality or record.location_text or 'unavailable in DENUE'}",
        f"  address: {record.address_summary or 'unavailable in DENUE'}",
        f"  website/email: {record.website or 'no website'} | {record.email or 'no email'}",
        f"  denue_id: {record.denue_id or 'unavailable in DENUE'}",
    ]
    return "\n".join(lines)


def print_records(records: list[DenueRecord]) -> None:
    """Print records to stdout."""

    for index, record in enumerate(records, start=1):
        if index > 1:
            print()
        print(format_record(record, index=index))


def export_if_requested(records: list[DenueRecord], csv_path: str | None, json_path: str | None) -> None:
    """Write CSV/JSON files when requested."""

    if csv_path:
        destination = export_csv(records, csv_path)
        print(f"\nCSV exported to {destination}")
    if json_path:
        destination = export_json(records, json_path)
        print(f"\nJSON exported to {destination}")


def print_imported_businesses(businesses) -> None:
    """Print a compact summary of imported/upserted CRM businesses."""

    for business in businesses:
        print(f"{business.biz_id} | {business.display_name()}")
        print(
            f"  status: {business.current_status or '-'} | source: {business.source} | phone: {business.phone or 'unavailable in DENUE'}"
        )
        print(f"  municipality: {business.municipality or '-'} | address: {business.address or '-'}")
        print()


def main(argv: list[str] | None = None) -> int:
    """CLI main function."""

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        args.limit = validate_limit(getattr(args, "limit", 1))
        if hasattr(args, "entity"):
            args.entity = validate_entity(args.entity)
        if getattr(args, "enrich_limit", None) is not None and args.enrich_limit <= 0:
            raise argparse.ArgumentTypeError("--enrich-limit must be greater than zero.")
        if args.command == "nearby":
            radius_value = args.radius_m if args.radius_m is not None else args.radius_km
            if radius_value is None or radius_value <= 0:
                raise argparse.ArgumentTypeError("Nearby searches require a positive radius.")

        client = DenueClient()
        service = DenueSearchService(client)

        if args.command == "search":
            options = SearchOptions(
                query=args.query,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            records = service.search_by_keyword(options)
            print_records(records)
            export_if_requested(records, args.csv, args.json_path)
            return 0

        if args.command == "name":
            options = SearchOptions(
                query=args.query,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            records = service.search_by_name(options)
            print_records(records)
            export_if_requested(records, args.csv, args.json_path)
            return 0

        if args.command == "import-search":
            crm_service = CrmService.from_db_path()
            options = SearchOptions(
                query=args.query,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            records = service.search_by_keyword(options)
            businesses = crm_service.import_denue_records(
                records,
                product_name=args.product,
                relation_type=args.relation,
                relation_status=args.relation_status,
                interest_level=args.interest_level,
                tag_name=args.tag,
                tag_type=args.tag_type,
                current_status=args.status,
            )
            print_imported_businesses(businesses)
            export_if_requested(records, args.csv, args.json_path)
            return 0

        if args.command == "import-name":
            crm_service = CrmService.from_db_path()
            options = SearchOptions(
                query=args.query,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            records = service.search_by_name(options)
            businesses = crm_service.import_denue_records(
                records,
                product_name=args.product,
                relation_type=args.relation,
                relation_status=args.relation_status,
                interest_level=args.interest_level,
                tag_name=args.tag,
                tag_type=args.tag_type,
                current_status=args.status,
            )
            print_imported_businesses(businesses)
            export_if_requested(records, args.csv, args.json_path)
            return 0

        if args.command == "nearby":
            radius_m = args.radius_m if args.radius_m is not None else int(args.radius_km * 1000)
            records = service.search_nearby(
                query=args.query,
                latitude=args.lat,
                longitude=args.lon,
                radius_m=radius_m,
                municipality=args.municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            print_records(records)
            export_if_requested(records, args.csv, args.json_path)
            return 0

        if args.command == "import-nearby":
            crm_service = CrmService.from_db_path()
            radius_m = args.radius_m if args.radius_m is not None else int(args.radius_km * 1000)
            records = service.search_nearby(
                query=args.query,
                latitude=args.lat,
                longitude=args.lon,
                radius_m=radius_m,
                entity=args.entity or client.settings.default_entity,
                municipality=args.municipality,
                only_with_phone=args.only_with_phone,
                limit=args.limit,
                enrich=args.enrich,
                enrich_limit=args.enrich_limit,
            )
            businesses = crm_service.import_denue_records(
                records,
                product_name=args.product,
                relation_type=args.relation,
                relation_status=args.relation_status,
                interest_level=args.interest_level,
                tag_name=args.tag,
                tag_type=args.tag_type,
                current_status=args.status,
            )
            print_imported_businesses(businesses)
            export_if_requested(records, args.csv, args.json_path)
            return 0

        if args.command == "detail":
            record = service.detail(args.id)
            print(format_record(record))
            if args.json_path:
                export_json([record], args.json_path)
                print(f"\nJSON exported to {Path(args.json_path)}")
            else:
                print("\nJSON:")
                print(json.dumps(record.to_json_dict(), ensure_ascii=False, indent=2))
            return 0
    except MissingTokenError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except EmptyResultError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    except (ApiRequestError, DenueError, argparse.ArgumentTypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 4

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
