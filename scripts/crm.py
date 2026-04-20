"""CLI entrypoint for the local SQLite CRM."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from crm_tool.db import connect_db, load_crm_settings, resolve_db_path
from crm_tool.exporters import export_rows_csv, export_rows_json
from crm_tool.models import BusinessQuery
from crm_tool.reporting import (
    build_business_rows,
    customers_rows,
    followup_rows,
    group_business_rows,
    quoted_rows,
    support_rows,
    visited_rows,
)
from crm_tool.repository import CrmRepository
from crm_tool.services import CrmService

SORT_CHOICES = [
    "updated_at",
    "created_at",
    "biz_id",
    "name",
    "municipality",
    "locality",
    "status",
    "follow_up_date",
    "last_contact_date",
    "last_visit_date",
]
GROUP_CHOICES = [
    "current_status",
    "municipality",
    "locality",
    "source",
    "support_status",
    "follow_up_needed",
]


def build_parser() -> argparse.ArgumentParser:
    """Create the CRM CLI parser."""

    parser = argparse.ArgumentParser(description="Local SQLite CRM for Chihuahua business tracking.")
    root = parser.add_subparsers(dest="area", required=True)

    db_parser = root.add_parser("db", help="Initialize or inspect the SQLite CRM.")
    db_sub = db_parser.add_subparsers(dest="db_command", required=True)
    db_sub.add_parser("init", help="Create the SQLite schema and seed products.")

    businesses_parser = root.add_parser("businesses", help="Manage tracked businesses.")
    businesses_sub = businesses_parser.add_subparsers(dest="businesses_command", required=True)

    businesses_list = businesses_sub.add_parser("list", help="List businesses with filters.")
    add_business_filters(businesses_list)
    add_export_args(businesses_list)

    businesses_show = businesses_sub.add_parser("show", help="Show one business with products/tags/history.")
    businesses_show.add_argument("--biz-id", required=True, help="Human-readable business id, e.g. BIZ-0001.")
    businesses_show.add_argument("--interaction-limit", type=int, default=20, help="Recent interactions to print.")

    businesses_add = businesses_sub.add_parser("add", help="Create a manual business record.")
    businesses_add.add_argument("--name", required=True, help="Business name.")
    businesses_add.add_argument("--municipality", required=True, help="Municipality.")
    businesses_add.add_argument("--locality", help="Locality.")
    businesses_add.add_argument("--state", default="Chihuahua", help="State. Default: Chihuahua.")
    businesses_add.add_argument("--activity", help="Business activity or category.")
    businesses_add.add_argument("--phone", help="Public or internal phone.")
    businesses_add.add_argument("--email", help="Email.")
    businesses_add.add_argument("--website", help="Website.")
    businesses_add.add_argument("--address", help="Address summary.")
    businesses_add.add_argument("--postal-code", help="Postal code.")
    businesses_add.add_argument("--latitude", type=float, help="Latitude.")
    businesses_add.add_argument("--longitude", type=float, help="Longitude.")
    businesses_add.add_argument("--owner-name", help="Owner or main contact.")
    businesses_add.add_argument("--preferred-contact-method", help="Preferred contact method.")
    businesses_add.add_argument("--notes-summary", help="Short internal summary.")
    businesses_add.add_argument("--status", default="discovered", help="Initial business status.")

    businesses_update = businesses_sub.add_parser("update", help="Update editable business fields.")
    businesses_update.add_argument("--biz-id", required=True, help="Human-readable business id.")
    businesses_update.add_argument("--name", help="Business name.")
    businesses_update.add_argument("--razon-social", help="Business legal name.")
    businesses_update.add_argument("--activity", help="Business activity.")
    businesses_update.add_argument("--phone", help="Phone.")
    businesses_update.add_argument("--email", help="Email.")
    businesses_update.add_argument("--website", help="Website.")
    businesses_update.add_argument("--address", help="Address summary.")
    businesses_update.add_argument("--locality", help="Locality.")
    businesses_update.add_argument("--municipality", help="Municipality.")
    businesses_update.add_argument("--state", help="State.")
    businesses_update.add_argument("--postal-code", help="Postal code.")
    businesses_update.add_argument("--latitude", type=float, help="Latitude.")
    businesses_update.add_argument("--longitude", type=float, help="Longitude.")
    businesses_update.add_argument("--status", help="Current business status.")
    businesses_update.add_argument("--support-status", help="Support status.")
    businesses_update.add_argument("--notes-summary", help="Short internal summary.")
    businesses_update.add_argument("--owner-name", help="Owner name.")
    businesses_update.add_argument("--preferred-contact-method", help="Preferred contact method.")
    businesses_update.add_argument("--follow-up-date", help="Next follow-up date YYYY-MM-DD.")
    businesses_update.add_argument("--customer-since", help="Customer since date YYYY-MM-DD.")
    add_boolean_toggle(businesses_update, "--follow-up-needed", "--clear-follow-up", "follow_up_toggle")
    add_boolean_toggle(businesses_update, "--is-customer", "--not-customer", "customer_toggle")
    add_boolean_toggle(businesses_update, "--active", "--inactive", "active_toggle")

    businesses_link = businesses_sub.add_parser("link-product", help="Link a product to a business.")
    businesses_link.add_argument("--biz-id", required=True, help="Human-readable business id.")
    businesses_link.add_argument("--product", required=True, help="Product name or code.")
    businesses_link.add_argument("--relation", required=True, help="Relation type.")
    businesses_link.add_argument("--status", help="Relation status.")
    businesses_link.add_argument("--interest-level", help="Interest level.")
    businesses_link.add_argument("--last-discussed-at", help="Discussion date YYYY-MM-DD.")
    businesses_link.add_argument("--notes", help="Internal notes.")

    businesses_tag = businesses_sub.add_parser("add-tag", help="Attach a tag to a business.")
    businesses_tag.add_argument("--biz-id", required=True, help="Human-readable business id.")
    businesses_tag.add_argument("--tag", required=True, help="Tag name.")
    businesses_tag.add_argument("--tag-type", default="general", help="Tag type.")

    businesses_untag = businesses_sub.add_parser("remove-tag", help="Detach a tag from a business.")
    businesses_untag.add_argument("--biz-id", required=True, help="Human-readable business id.")
    businesses_untag.add_argument("--tag", required=True, help="Tag name.")
    businesses_untag.add_argument("--tag-type", default="general", help="Tag type.")

    interactions_parser = root.add_parser("interactions", help="Track visits, calls, demos, and notes.")
    interactions_sub = interactions_parser.add_subparsers(dest="interactions_command", required=True)

    interactions_add = interactions_sub.add_parser("add", help="Add one interaction.")
    interactions_add.add_argument("--biz-id", required=True, help="Human-readable business id.")
    interactions_add.add_argument("--type", required=True, help="Interaction type.")
    interactions_add.add_argument("--channel", required=True, help="Interaction channel.")
    interactions_add.add_argument("--summary", required=True, help="Short summary.")
    interactions_add.add_argument("--date", help="Interaction date YYYY-MM-DD.")
    interactions_add.add_argument("--notes", help="Detailed notes.")
    interactions_add.add_argument("--next-action", help="Next action summary.")
    interactions_add.add_argument("--next-follow-up-date", help="Next follow-up date YYYY-MM-DD.")
    interactions_add.add_argument("--outcome", help="Outcome label.")

    interactions_history = interactions_sub.add_parser("history", help="Show interaction history.")
    interactions_history.add_argument("--biz-id", required=True, help="Human-readable business id.")
    interactions_history.add_argument("--limit", type=int, default=20, help="Interactions to print.")

    products_parser = root.add_parser("products", help="Manage the product catalog.")
    products_sub = products_parser.add_subparsers(dest="products_command", required=True)
    products_sub.add_parser("list", help="List products.")

    product_add = products_sub.add_parser("add", help="Add a product.")
    product_add.add_argument("--name", required=True, help="Product name.")
    product_add.add_argument("--code", help="Product code.")
    product_add.add_argument("--description", help="Description.")
    add_boolean_toggle(product_add, "--active", "--inactive", "active_toggle")

    product_update = products_sub.add_parser("update", help="Update a product.")
    product_update.add_argument("--product", required=True, help="Product name, code, or numeric id.")
    product_update.add_argument("--name", help="New product name.")
    product_update.add_argument("--code", help="New product code.")
    product_update.add_argument("--description", help="Description.")
    add_boolean_toggle(product_update, "--active", "--inactive", "active_toggle")

    tags_parser = root.add_parser("tags", help="Manage tags.")
    tags_sub = tags_parser.add_subparsers(dest="tags_command", required=True)
    tags_list = tags_sub.add_parser("list", help="List tags.")
    tags_list.add_argument("--tag-type", help="Optional tag type filter.")
    tags_add = tags_sub.add_parser("add", help="Create a tag.")
    tags_add.add_argument("--tag", required=True, help="Tag name.")
    tags_add.add_argument("--tag-type", default="general", help="Tag type.")

    followups_parser = root.add_parser("followups", help="List businesses with pending follow-ups.")
    followups_sub = followups_parser.add_subparsers(dest="followups_command", required=True)
    followups_due = followups_sub.add_parser("due", help="Show due follow-ups.")
    followups_due.add_argument("--date", help="Reference date YYYY-MM-DD. Default: today.")
    add_export_args(followups_due)

    export_parser = root.add_parser("export", help="Export CRM report rows.")
    export_sub = export_parser.add_subparsers(dest="export_command", required=True)

    export_customers = export_sub.add_parser("customers", help="Export customers.")
    export_customers.add_argument("--product", help="Optional product filter.")
    add_export_args(export_customers)

    export_support = export_sub.add_parser("support", help="Export support list.")
    add_export_args(export_support)

    export_quoted = export_sub.add_parser("quoted", help="Export quoted leads.")
    add_export_args(export_quoted)

    export_visited = export_sub.add_parser("visited", help="Export visited businesses.")
    export_visited.add_argument("--since", required=True, help="Only include visits on/after YYYY-MM-DD.")
    add_export_args(export_visited)

    export_businesses = export_sub.add_parser("businesses", help="Export businesses with filters.")
    add_business_filters(export_businesses)
    add_export_args(export_businesses)

    return parser


def add_business_filters(parser: argparse.ArgumentParser) -> None:
    """Attach the supported business filters to a parser."""

    parser.add_argument("--status", help="Business current_status filter.")
    parser.add_argument("--product", help="Product name or code filter.")
    parser.add_argument("--relation", help="business_products relation type filter.")
    parser.add_argument("--relation-status", help="business_products status filter.")
    parser.add_argument("--interest-level", help="business_products interest level filter.")
    parser.add_argument("--municipality", help="Municipality filter.")
    parser.add_argument("--locality", help="Locality filter.")
    parser.add_argument("--activity-contains", help="Case-insensitive activity substring.")
    parser.add_argument("--tag", help="Tag name filter.")
    parser.add_argument("--source", help="Source filter, e.g. denue or manual.")
    parser.add_argument("--support-status", help="Support status filter.")
    parser.add_argument("--sort-by", default="updated_at", choices=SORT_CHOICES, help="Sort column.")
    sort_group = parser.add_mutually_exclusive_group()
    sort_group.add_argument("--desc", action="store_true", dest="desc", help="Sort descending.")
    sort_group.add_argument("--asc", action="store_false", dest="desc", help="Sort ascending.")
    parser.set_defaults(desc=True)
    parser.add_argument("--group-by", choices=GROUP_CHOICES, help="Optional single-field grouping for display.")
    parser.add_argument("--limit", type=int, help="Optional row limit.")
    add_boolean_toggle(parser, "--is-customer", "--not-customer", "customer_filter")
    add_boolean_toggle(parser, "--follow-up-needed", "--no-follow-up-needed", "follow_up_filter")


def add_export_args(parser: argparse.ArgumentParser) -> None:
    """Attach shared export args."""

    parser.add_argument("--csv", help="CSV export path.")
    parser.add_argument("--json", dest="json_path", help="JSON export path.")


def add_boolean_toggle(
    parser: argparse.ArgumentParser,
    truthy_flag: str,
    falsy_flag: str,
    destination: str,
) -> None:
    """Attach a tri-state boolean toggle pair."""

    group = parser.add_mutually_exclusive_group()
    group.add_argument(truthy_flag, action="store_const", const=True, dest=destination)
    group.add_argument(falsy_flag, action="store_const", const=False, dest=destination)
    parser.set_defaults(**{destination: None})


def build_query(args: argparse.Namespace) -> BusinessQuery:
    """Build a typed business query from CLI args."""

    return BusinessQuery(
        status=getattr(args, "status", None),
        product=getattr(args, "product", None),
        relation=getattr(args, "relation", None),
        relation_status=getattr(args, "relation_status", None),
        interest_level=getattr(args, "interest_level", None),
        municipality=getattr(args, "municipality", None),
        locality=getattr(args, "locality", None),
        activity_contains=getattr(args, "activity_contains", None),
        is_customer=getattr(args, "customer_filter", None),
        follow_up_needed=getattr(args, "follow_up_filter", None),
        tag=getattr(args, "tag", None),
        source=getattr(args, "source", None),
        support_status=getattr(args, "support_status", None),
        sort_by=getattr(args, "sort_by", "updated_at"),
        desc=bool(getattr(args, "desc", False)),
        limit=getattr(args, "limit", None),
    )


def print_business_rows(rows: list[dict], group_by: str | None = None) -> None:
    """Print flat business rows, optionally grouped."""

    if group_by:
        for group_name, group_rows in group_business_rows(rows, group_by):
            print(f"\n== {group_by}: {group_name} ==")
            for row in group_rows:
                print_business_row(row)
    else:
        for row in rows:
            print_business_row(row)


def print_business_row(row: dict) -> None:
    """Print one business row in a compact human-readable format."""

    print(
        f"{row.get('biz_id')} | {row.get('establishment_name') or row.get('razon_social') or 'Sin nombre'}"
    )
    print(
        f"  status: {row.get('current_status') or '-'} | customer: {row.get('is_customer')} | source: {row.get('source')}"
    )
    print(
        f"  phone: {row.get('phone') or 'unavailable in DENUE'} | municipality: {row.get('municipality') or '-'}"
    )
    print(f"  address: {row.get('address') or '-'}")
    print(f"  products: {row.get('products') or '-'}")
    print(f"  tags: {row.get('tags') or '-'}")
    if row.get("follow_up_needed"):
        print(f"  follow_up: {row.get('follow_up_date') or 'pending'}")
    print()


def export_rows(rows: list[dict], args: argparse.Namespace) -> None:
    """Export rows when requested."""

    if getattr(args, "csv", None):
        path = export_rows_csv(rows, args.csv)
        print(f"CSV exported to {path}")
    if getattr(args, "json_path", None):
        path = export_rows_json(rows, args.json_path)
        print(f"JSON exported to {path}")


def main(argv: list[str] | None = None) -> int:
    """CLI main entrypoint."""

    parser = build_parser()
    args = parser.parse_args(argv)
    settings = load_crm_settings()
    service = CrmService.from_db_path(settings.db_path)
    repository = service.repository

    try:
        if args.area == "db" and args.db_command == "init":
            service.initialize_database()
            print(f"Initialized CRM database at {resolve_db_path(settings.db_path)}")
            return 0

        if args.area == "businesses" and args.businesses_command == "list":
            rows = build_business_rows(repository, service.list_businesses(build_query(args)))
            print_business_rows(rows, args.group_by)
            export_rows(rows, args)
            return 0

        if args.area == "businesses" and args.businesses_command == "show":
            detail = service.business_detail(args.biz_id, interaction_limit=args.interaction_limit)
            row = detail.business.to_export_dict()
            row["products"] = "; ".join(
                f"{item.product_name}:{item.relation_type}:{item.status or '-'}" for item in detail.products
            )
            row["tags"] = "; ".join(f"{tag.tag_type}:{tag.tag_name}" for tag in detail.tags)
            print_business_row(row)
            print("Recent interactions:")
            for item in detail.interactions:
                print(
                    f"  {item.interaction_date} | {item.interaction_type} | {item.channel} | {item.summary}"
                )
            return 0

        if args.area == "businesses" and args.businesses_command == "add":
            business = service.add_manual_business(
                establishment_name=args.name,
                municipality=args.municipality,
                phone=args.phone,
                activity=args.activity,
                locality=args.locality,
                state=args.state,
                address=args.address,
                postal_code=args.postal_code,
                email=args.email,
                website=args.website,
                owner_name=args.owner_name,
                notes_summary=args.notes_summary,
                current_status=args.status,
                preferred_contact_method=args.preferred_contact_method,
                latitude=args.latitude,
                longitude=args.longitude,
            )
            print(f"Created {business.biz_id} for {business.display_name()}")
            return 0

        if args.area == "businesses" and args.businesses_command == "update":
            updates = {
                "establishment_name": args.name,
                "razon_social": args.razon_social,
                "activity": args.activity,
                "phone": args.phone,
                "email": args.email,
                "website": args.website,
                "address": args.address,
                "locality": args.locality,
                "municipality": args.municipality,
                "state": args.state,
                "postal_code": args.postal_code,
                "latitude": args.latitude,
                "longitude": args.longitude,
                "current_status": args.status,
                "support_status": args.support_status,
                "notes_summary": args.notes_summary,
                "owner_name": args.owner_name,
                "preferred_contact_method": args.preferred_contact_method,
                "follow_up_date": args.follow_up_date,
                "customer_since": args.customer_since,
            }
            updates = {key: value for key, value in updates.items() if value is not None}
            if args.follow_up_toggle is not None:
                updates["follow_up_needed"] = args.follow_up_toggle
            if args.customer_toggle is not None:
                updates["is_customer"] = args.customer_toggle
            if args.active_toggle is not None:
                updates["is_active"] = args.active_toggle
            business = service.update_business(args.biz_id, updates)
            print(f"Updated {business.biz_id}")
            return 0

        if args.area == "businesses" and args.businesses_command == "link-product":
            link = service.link_product(
                biz_id=args.biz_id,
                product=args.product,
                relation_type=args.relation,
                status=args.status,
                interest_level=args.interest_level,
                last_discussed_at=args.last_discussed_at,
                notes=args.notes,
            )
            print(f"Linked {link.product_name} to {args.biz_id} as {link.relation_type}")
            return 0

        if args.area == "businesses" and args.businesses_command == "add-tag":
            tag = service.add_tag(biz_id=args.biz_id, tag_name=args.tag, tag_type=args.tag_type)
            print(f"Added tag {tag.tag_name} ({tag.tag_type}) to {args.biz_id}")
            return 0

        if args.area == "businesses" and args.businesses_command == "remove-tag":
            service.remove_tag(biz_id=args.biz_id, tag_name=args.tag, tag_type=args.tag_type)
            print(f"Removed tag {args.tag} from {args.biz_id}")
            return 0

        if args.area == "interactions" and args.interactions_command == "add":
            interaction, business = service.log_interaction(
                biz_id=args.biz_id,
                interaction_type=args.type,
                channel=args.channel,
                summary=args.summary,
                interaction_date=args.date,
                notes=args.notes,
                next_action=args.next_action,
                next_follow_up_date=args.next_follow_up_date,
                outcome=args.outcome,
            )
            print(f"Logged {interaction.interaction_type} for {business.biz_id}")
            return 0

        if args.area == "interactions" and args.interactions_command == "history":
            business = repository.get_business_by_biz_id(args.biz_id)
            for item in repository.list_interactions(business.local_id, limit=args.limit):
                print(f"{item.interaction_date} | {item.interaction_type} | {item.channel} | {item.summary}")
            return 0

        if args.area == "products" and args.products_command == "list":
            for product in service.list_products():
                print(f"{product.product_id} | {product.product_name} | {product.product_code} | active={product.is_active}")
            return 0

        if args.area == "products" and args.products_command == "add":
            is_active = True if args.active_toggle is None else bool(args.active_toggle)
            product = service.add_product(
                product_name=args.name,
                product_code=args.code,
                description=args.description,
                is_active=is_active,
            )
            print(f"Added product {product.product_name} ({product.product_code})")
            return 0

        if args.area == "products" and args.products_command == "update":
            updates = {
                "product_name": args.name,
                "product_code": args.code,
                "description": args.description,
            }
            updates = {key: value for key, value in updates.items() if value is not None}
            if args.active_toggle is not None:
                updates["is_active"] = int(bool(args.active_toggle))
            product = service.update_product(args.product, updates)
            print(f"Updated product {product.product_name}")
            return 0

        if args.area == "tags" and args.tags_command == "list":
            for tag in service.list_tags(args.tag_type):
                print(f"{tag.tag_id} | {tag.tag_type} | {tag.tag_name}")
            return 0

        if args.area == "tags" and args.tags_command == "add":
            tag = repository.get_or_create_tag(args.tag, args.tag_type)
            print(f"Ready tag {tag.tag_name} ({tag.tag_type})")
            return 0

        if args.area == "followups" and args.followups_command == "due":
            rows = followup_rows(repository, args.date)
            print_business_rows(rows)
            export_rows(rows, args)
            return 0

        if args.area == "export":
            if args.export_command == "customers":
                rows = customers_rows(repository, args.product)
            elif args.export_command == "support":
                rows = support_rows(repository)
            elif args.export_command == "quoted":
                rows = quoted_rows(repository)
            elif args.export_command == "visited":
                rows = visited_rows(repository, args.since)
            else:
                rows = build_business_rows(repository, service.list_businesses(build_query(args)))
            print_business_rows(rows, getattr(args, "group_by", None))
            export_rows(rows, args)
            return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
