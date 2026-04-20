"""Repository layer for the local SQLite CRM."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import sqlite3
import unicodedata
from uuid import uuid4

from crm_tool.models import (
    BusinessDetail,
    BusinessProductRecord,
    BusinessQuery,
    BusinessRecord,
    InteractionRecord,
    ProductRecord,
    TagRecord,
)
from crm_tool.schema import initialize_schema, slug_product_code
from denue_tool.models import DenueRecord


def utc_now_iso() -> str:
    """Return a stable UTC timestamp string."""

    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def normalize_text(value: str | None) -> str:
    """Normalize free text for identity matching."""

    return " ".join((value or "").strip().casefold().split())


def normalize_lookup_text(value: str | None) -> str:
    """Normalize lookup text with accent folding for user-facing identifiers."""

    collapsed = normalize_text(value)
    decomposed = unicodedata.normalize("NFKD", collapsed)
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def format_biz_id(local_id: int) -> str:
    """Return the human-readable business id."""

    return f"BIZ-{local_id:04d}"


class CrmRepository:
    """Raw CRUD and query access for the SQLite CRM."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def initialize(self) -> None:
        """Ensure the schema exists."""

        initialize_schema(self.connection)

    def create_business(self, payload: dict[str, Any]) -> BusinessRecord:
        """Insert a new business row and assign its `BIZ-####` id."""

        now = utc_now_iso()
        values = {
            "biz_id": f"TEMP-{uuid4().hex}",
            "denue_id": payload.get("denue_id"),
            "establishment_name": payload.get("establishment_name"),
            "razon_social": payload.get("razon_social"),
            "activity": payload.get("activity"),
            "phone": payload.get("phone"),
            "email": payload.get("email"),
            "website": payload.get("website"),
            "address": payload.get("address"),
            "locality": payload.get("locality"),
            "municipality": payload.get("municipality"),
            "state": payload.get("state"),
            "postal_code": payload.get("postal_code"),
            "latitude": payload.get("latitude"),
            "longitude": payload.get("longitude"),
            "source": payload.get("source", "manual"),
            "created_at": payload.get("created_at", now),
            "updated_at": payload.get("updated_at", now),
            "is_customer": int(bool(payload.get("is_customer", False))),
            "is_active": int(bool(payload.get("is_active", True))),
            "customer_since": payload.get("customer_since"),
            "support_status": payload.get("support_status"),
            "notes_summary": payload.get("notes_summary"),
            "first_contact_date": payload.get("first_contact_date"),
            "last_contact_date": payload.get("last_contact_date"),
            "last_visit_date": payload.get("last_visit_date"),
            "visit_count": int(payload.get("visit_count", 0)),
            "contacted_count": int(payload.get("contacted_count", 0)),
            "current_status": payload.get("current_status", "discovered"),
            "follow_up_needed": int(bool(payload.get("follow_up_needed", False))),
            "follow_up_date": payload.get("follow_up_date"),
            "owner_name": payload.get("owner_name"),
            "preferred_contact_method": payload.get("preferred_contact_method"),
        }
        columns = ", ".join(values.keys())
        placeholders = ", ".join("?" for _ in values)
        cursor = self.connection.execute(
            f"INSERT INTO businesses ({columns}) VALUES ({placeholders})",
            tuple(values.values()),
        )
        local_id = int(cursor.lastrowid)
        biz_id = format_biz_id(local_id)
        self.connection.execute(
            "UPDATE businesses SET biz_id = ?, updated_at = ? WHERE local_id = ?",
            (biz_id, utc_now_iso(), local_id),
        )
        self.connection.commit()
        return self.get_business_by_local_id(local_id)

    def update_business(self, local_id: int, updates: dict[str, Any]) -> BusinessRecord:
        """Update a business row and return the fresh record."""

        if not updates:
            return self.get_business_by_local_id(local_id)
        payload = dict(updates)
        payload["updated_at"] = utc_now_iso()
        assignments = ", ".join(f"{column} = ?" for column in payload)
        values = list(payload.values()) + [local_id]
        self.connection.execute(
            f"UPDATE businesses SET {assignments} WHERE local_id = ?",
            values,
        )
        self.connection.commit()
        return self.get_business_by_local_id(local_id)

    def get_business_by_local_id(self, local_id: int) -> BusinessRecord:
        """Fetch a business by numeric local id."""

        row = self.connection.execute(
            "SELECT * FROM businesses WHERE local_id = ?",
            (local_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown business local_id={local_id}.")
        return BusinessRecord.from_row(row)

    def get_business_by_biz_id(self, biz_id: str) -> BusinessRecord:
        """Fetch a business by its human-readable id."""

        row = self.connection.execute(
            "SELECT * FROM businesses WHERE biz_id = ?",
            (biz_id,),
        ).fetchone()
        if row is None:
            raise ValueError(f"Unknown business {biz_id!r}.")
        return BusinessRecord.from_row(row)

    def get_business_by_denue_id(self, denue_id: str) -> BusinessRecord | None:
        """Fetch a business by DENUE id when present."""

        row = self.connection.execute(
            "SELECT * FROM businesses WHERE denue_id = ?",
            (denue_id,),
        ).fetchone()
        return BusinessRecord.from_row(row) if row is not None else None

    def find_matching_business_for_denue(self, record: DenueRecord) -> BusinessRecord | None:
        """Resolve the best local business match for a DENUE record."""

        if record.denue_id:
            matched = self.get_business_by_denue_id(record.denue_id)
            if matched is not None:
                return matched

        name = normalize_text(record.establishment_name)
        municipality = normalize_text(record.municipality)
        address = normalize_text(record.address_summary)
        if name and record.phone and municipality:
            row = self.connection.execute(
                """
                SELECT * FROM businesses
                WHERE LOWER(TRIM(COALESCE(establishment_name, ''))) = ?
                  AND TRIM(COALESCE(phone, '')) = ?
                  AND LOWER(TRIM(COALESCE(municipality, ''))) = ?
                LIMIT 1
                """,
                (name, record.phone.strip(), municipality),
            ).fetchone()
            if row is not None:
                return BusinessRecord.from_row(row)

        if name and address and municipality:
            row = self.connection.execute(
                """
                SELECT * FROM businesses
                WHERE LOWER(TRIM(COALESCE(establishment_name, ''))) = ?
                  AND LOWER(TRIM(COALESCE(address, ''))) = ?
                  AND LOWER(TRIM(COALESCE(municipality, ''))) = ?
                LIMIT 1
                """,
                (name, address, municipality),
            ).fetchone()
            if row is not None:
                return BusinessRecord.from_row(row)
        return None

    def list_businesses(self, query: BusinessQuery | None = None) -> list[BusinessRecord]:
        """Return businesses filtered by the supported query fields."""

        filters = query or BusinessQuery()
        sql = ["SELECT b.* FROM businesses b WHERE 1=1"]
        params: list[Any] = []
        if filters.status:
            sql.append("AND b.current_status = ?")
            params.append(filters.status)
        if filters.municipality:
            sql.append("AND LOWER(COALESCE(b.municipality, '')) = ?")
            params.append(normalize_text(filters.municipality))
        if filters.locality:
            sql.append("AND LOWER(COALESCE(b.locality, '')) = ?")
            params.append(normalize_text(filters.locality))
        if filters.activity_contains:
            sql.append("AND LOWER(COALESCE(b.activity, '')) LIKE ?")
            params.append(f"%{normalize_text(filters.activity_contains)}%")
        if filters.is_customer is not None:
            sql.append("AND b.is_customer = ?")
            params.append(int(filters.is_customer))
        if filters.follow_up_needed is not None:
            sql.append("AND b.follow_up_needed = ?")
            params.append(int(filters.follow_up_needed))
        if filters.source:
            sql.append("AND b.source = ?")
            params.append(filters.source)
        if filters.support_status:
            sql.append("AND b.support_status = ?")
            params.append(filters.support_status)
        if filters.tag:
            sql.append(
                """
                AND EXISTS (
                    SELECT 1
                    FROM business_tags bt
                    JOIN tags t ON t.tag_id = bt.tag_id
                    WHERE bt.business_id = b.local_id
                      AND LOWER(t.tag_name) = ?
                )
                """
            )
            params.append(normalize_text(filters.tag))
        if any((filters.product, filters.relation, filters.relation_status, filters.interest_level)):
            product_row = self.get_product(filters.product) if filters.product else None
            sql.append(
                """
                AND EXISTS (
                    SELECT 1
                    FROM business_products bp
                    JOIN products p ON p.product_id = bp.product_id
                    WHERE bp.business_id = b.local_id
                """
            )
            if filters.product:
                sql.append("AND bp.product_id = ?")
                params.append(product_row.product_id)
            if filters.relation:
                sql.append("AND bp.relation_type = ?")
                params.append(filters.relation)
            if filters.relation_status:
                sql.append("AND bp.status = ?")
                params.append(filters.relation_status)
            if filters.interest_level:
                sql.append("AND bp.interest_level = ?")
                params.append(filters.interest_level)
            sql.append(")")

        sort_map = {
            "biz_id": "b.biz_id",
            "name": "LOWER(COALESCE(b.establishment_name, b.razon_social, b.biz_id))",
            "municipality": "LOWER(COALESCE(b.municipality, ''))",
            "locality": "LOWER(COALESCE(b.locality, ''))",
            "status": "LOWER(COALESCE(b.current_status, ''))",
            "follow_up_date": "COALESCE(b.follow_up_date, '')",
            "last_contact_date": "COALESCE(b.last_contact_date, '')",
            "last_visit_date": "COALESCE(b.last_visit_date, '')",
            "created_at": "b.created_at",
            "updated_at": "b.updated_at",
        }
        sort_sql = sort_map.get(filters.sort_by, sort_map["updated_at"])
        direction = "DESC" if filters.desc else "ASC"
        sql.append(f"ORDER BY {sort_sql} {direction}")
        if filters.limit:
            sql.append("LIMIT ?")
            params.append(filters.limit)
        rows = self.connection.execute("\n".join(sql), params).fetchall()
        return [BusinessRecord.from_row(row) for row in rows]

    def list_due_followups(self, target_date: str) -> list[BusinessRecord]:
        """Return businesses whose follow-up date is due on or before the target date."""

        rows = self.connection.execute(
            """
            SELECT * FROM businesses
            WHERE follow_up_needed = 1
              AND follow_up_date IS NOT NULL
              AND follow_up_date <= ?
              AND current_status != 'do_not_contact'
            ORDER BY follow_up_date ASC, updated_at DESC
            """,
            (target_date,),
        ).fetchall()
        return [BusinessRecord.from_row(row) for row in rows]

    def list_support_businesses(self) -> list[BusinessRecord]:
        """Return businesses that currently need support or have support relations."""

        rows = self.connection.execute(
            """
            SELECT DISTINCT b.*
            FROM businesses b
            LEFT JOIN business_products bp ON bp.business_id = b.local_id
            WHERE b.support_status IS NOT NULL
               OR bp.relation_type = 'support'
               OR bp.status = 'support'
            ORDER BY b.updated_at DESC
            """
        ).fetchall()
        return [BusinessRecord.from_row(row) for row in rows]

    def list_quoted_businesses(self) -> list[BusinessRecord]:
        """Return businesses with quoted state either globally or per product."""

        rows = self.connection.execute(
            """
            SELECT DISTINCT b.*
            FROM businesses b
            LEFT JOIN business_products bp ON bp.business_id = b.local_id
            WHERE b.current_status = 'quoted'
               OR bp.relation_type = 'quoted'
               OR bp.status = 'quoted'
            ORDER BY b.updated_at DESC
            """
        ).fetchall()
        return [BusinessRecord.from_row(row) for row in rows]

    def list_visited_businesses(self, since: str) -> list[BusinessRecord]:
        """Return businesses visited on or after the requested date."""

        rows = self.connection.execute(
            """
            SELECT * FROM businesses
            WHERE last_visit_date IS NOT NULL
              AND last_visit_date >= ?
            ORDER BY last_visit_date DESC, updated_at DESC
            """,
            (since,),
        ).fetchall()
        return [BusinessRecord.from_row(row) for row in rows]

    def list_products(self) -> list[ProductRecord]:
        """Return all products sorted by name."""

        rows = self.connection.execute(
            "SELECT * FROM products ORDER BY LOWER(product_name) ASC"
        ).fetchall()
        return [ProductRecord.from_row(row) for row in rows]

    def get_product(self, product: str | int) -> ProductRecord:
        """Resolve a product by id, code, or name."""

        if isinstance(product, int) or str(product).isdigit():
            row = self.connection.execute(
                "SELECT * FROM products WHERE product_id = ?",
                (int(product),),
            ).fetchone()
        else:
            value = normalize_text(str(product))
            row = self.connection.execute(
                """
                SELECT * FROM products
                WHERE LOWER(product_name) = ?
                   OR LOWER(product_code) = ?
                LIMIT 1
                """,
                (value, value),
            ).fetchone()
            if row is None:
                lookup_value = normalize_lookup_text(str(product))
                for product_row in self.list_products():
                    if lookup_value in {
                        normalize_lookup_text(product_row.product_name),
                        normalize_lookup_text(product_row.product_code),
                    }:
                        return product_row
        if row is None:
            raise ValueError(f"Unknown product {product!r}.")
        return ProductRecord.from_row(row)

    def add_product(
        self,
        *,
        product_name: str,
        product_code: str | None = None,
        description: str | None = None,
        is_active: bool = True,
    ) -> ProductRecord:
        """Create a product row."""

        code = (product_code or slug_product_code(product_name)).upper()
        self.connection.execute(
            """
            INSERT INTO products (product_name, product_code, description, is_active)
            VALUES (?, ?, ?, ?)
            """,
            (product_name, code, description, int(is_active)),
        )
        self.connection.commit()
        return self.get_product(product_name)

    def update_product(self, product: str | int, updates: dict[str, Any]) -> ProductRecord:
        """Update a product row."""

        product_row = self.get_product(product)
        if not updates:
            return product_row
        payload = dict(updates)
        if "product_code" in payload and payload["product_code"]:
            payload["product_code"] = str(payload["product_code"]).upper()
        assignments = ", ".join(f"{column} = ?" for column in payload)
        values = list(payload.values()) + [product_row.product_id]
        self.connection.execute(
            f"UPDATE products SET {assignments} WHERE product_id = ?",
            values,
        )
        self.connection.commit()
        return self.get_product(product_row.product_id)

    def upsert_business_product(
        self,
        *,
        business_id: int,
        product_id: int,
        relation_type: str,
        status: str | None = None,
        interest_level: str | None = None,
        last_discussed_at: str | None = None,
        notes: str | None = None,
    ) -> BusinessProductRecord:
        """Create or update a business-product relation."""

        self.connection.execute(
            """
            INSERT INTO business_products (
                business_id,
                product_id,
                relation_type,
                status,
                interest_level,
                last_discussed_at,
                notes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(business_id, product_id, relation_type) DO UPDATE SET
                status = COALESCE(excluded.status, business_products.status),
                interest_level = COALESCE(excluded.interest_level, business_products.interest_level),
                last_discussed_at = COALESCE(excluded.last_discussed_at, business_products.last_discussed_at),
                notes = CASE
                    WHEN excluded.notes IS NULL OR excluded.notes = '' THEN business_products.notes
                    ELSE excluded.notes
                END
            """,
            (
                business_id,
                product_id,
                relation_type,
                status,
                interest_level,
                last_discussed_at,
                notes,
            ),
        )
        self.connection.commit()
        row = self.connection.execute(
            """
            SELECT bp.*, p.product_name, p.product_code
            FROM business_products bp
            JOIN products p ON p.product_id = bp.product_id
            WHERE bp.business_id = ? AND bp.product_id = ? AND bp.relation_type = ?
            """,
            (business_id, product_id, relation_type),
        ).fetchone()
        if row is None:
            raise RuntimeError("Failed to upsert business product relation.")
        return BusinessProductRecord.from_row(row)

    def list_business_products(self, business_id: int) -> list[BusinessProductRecord]:
        """Return all product links for a business."""

        rows = self.connection.execute(
            """
            SELECT bp.*, p.product_name, p.product_code
            FROM business_products bp
            JOIN products p ON p.product_id = bp.product_id
            WHERE bp.business_id = ?
            ORDER BY LOWER(p.product_name), bp.relation_type
            """,
            (business_id,),
        ).fetchall()
        return [BusinessProductRecord.from_row(row) for row in rows]

    def get_or_create_tag(self, tag_name: str, tag_type: str = "general") -> TagRecord:
        """Resolve or create a tag."""

        row = self.connection.execute(
            """
            SELECT * FROM tags
            WHERE LOWER(tag_name) = ? AND LOWER(tag_type) = ?
            LIMIT 1
            """,
            (normalize_text(tag_name), normalize_text(tag_type)),
        ).fetchone()
        if row is not None:
            return TagRecord.from_row(row)
        self.connection.execute(
            "INSERT INTO tags (tag_name, tag_type) VALUES (?, ?)",
            (tag_name, tag_type),
        )
        self.connection.commit()
        return self.get_or_create_tag(tag_name, tag_type)

    def list_tags(self, tag_type: str | None = None) -> list[TagRecord]:
        """Return tags, optionally filtered by type."""

        if tag_type:
            rows = self.connection.execute(
                "SELECT * FROM tags WHERE LOWER(tag_type) = ? ORDER BY LOWER(tag_name)",
                (normalize_text(tag_type),),
            ).fetchall()
        else:
            rows = self.connection.execute(
                "SELECT * FROM tags ORDER BY LOWER(tag_type), LOWER(tag_name)"
            ).fetchall()
        return [TagRecord.from_row(row) for row in rows]

    def link_business_tag(self, business_id: int, tag_id: int) -> None:
        """Attach a tag to a business."""

        self.connection.execute(
            "INSERT OR IGNORE INTO business_tags (business_id, tag_id) VALUES (?, ?)",
            (business_id, tag_id),
        )
        self.connection.commit()

    def unlink_business_tag(self, business_id: int, tag_id: int) -> None:
        """Detach a tag from a business."""

        self.connection.execute(
            "DELETE FROM business_tags WHERE business_id = ? AND tag_id = ?",
            (business_id, tag_id),
        )
        self.connection.commit()

    def list_business_tags(self, business_id: int) -> list[TagRecord]:
        """Return all tags attached to a business."""

        rows = self.connection.execute(
            """
            SELECT t.*
            FROM business_tags bt
            JOIN tags t ON t.tag_id = bt.tag_id
            WHERE bt.business_id = ?
            ORDER BY LOWER(t.tag_type), LOWER(t.tag_name)
            """,
            (business_id,),
        ).fetchall()
        return [TagRecord.from_row(row) for row in rows]

    def add_interaction(
        self,
        *,
        business_id: int,
        interaction_type: str,
        interaction_date: str,
        channel: str,
        summary: str,
        notes: str | None = None,
        next_action: str | None = None,
        next_follow_up_date: str | None = None,
        outcome: str | None = None,
    ) -> InteractionRecord:
        """Insert an interaction row."""

        created_at = utc_now_iso()
        cursor = self.connection.execute(
            """
            INSERT INTO interactions (
                business_id,
                interaction_type,
                interaction_date,
                channel,
                summary,
                notes,
                next_action,
                next_follow_up_date,
                outcome,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                business_id,
                interaction_type,
                interaction_date,
                channel,
                summary,
                notes,
                next_action,
                next_follow_up_date,
                outcome,
                created_at,
            ),
        )
        self.connection.commit()
        row = self.connection.execute(
            "SELECT * FROM interactions WHERE interaction_id = ?",
            (int(cursor.lastrowid),),
        ).fetchone()
        if row is None:
            raise RuntimeError("Failed to create interaction.")
        return InteractionRecord.from_row(row)

    def list_interactions(self, business_id: int, limit: int | None = None) -> list[InteractionRecord]:
        """Return interactions for a business."""

        sql = [
            """
            SELECT * FROM interactions
            WHERE business_id = ?
            ORDER BY interaction_date DESC, interaction_id DESC
            """
        ]
        params: list[Any] = [business_id]
        if limit:
            sql.append("LIMIT ?")
            params.append(limit)
        rows = self.connection.execute("\n".join(sql), params).fetchall()
        return [InteractionRecord.from_row(row) for row in rows]

    def get_business_detail(self, biz_id: str, interaction_limit: int = 20) -> BusinessDetail:
        """Return a business plus products, tags, and recent interactions."""

        business = self.get_business_by_biz_id(biz_id)
        return BusinessDetail(
            business=business,
            products=self.list_business_products(business.local_id),
            tags=self.list_business_tags(business.local_id),
            interactions=self.list_interactions(business.local_id, limit=interaction_limit),
        )
