"""Typed models for the local SQLite CRM."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import sqlite3
from typing import Any

BUSINESS_STATUSES = {
    "discovered",
    "pending_visit",
    "visited",
    "talked",
    "follow_up",
    "interested",
    "quoted",
    "customer",
    "inactive",
    "do_not_contact",
}
SUPPORT_STATUSES = {"requested", "active", "resolved", "monitoring"}
PRODUCT_RELATION_TYPES = {
    "offered",
    "interested",
    "demo_requested",
    "quoted",
    "purchased",
    "support",
    "upsell_target",
}
PRODUCT_RELATION_STATUSES = {
    "new",
    "contacted",
    "interested",
    "warm",
    "hot",
    "quoted",
    "negotiating",
    "won",
    "lost",
    "inactive",
    "support",
}
INTEREST_LEVELS = {"low", "medium", "high"}
INTERACTION_TYPES = {
    "visited",
    "called",
    "whatsapp",
    "email",
    "meeting",
    "demo",
    "follow_up",
    "support",
    "sale",
    "note",
}
INTERACTION_CHANNELS = {"in_person", "phone", "whatsapp", "email", "social", "other"}


def _row_value(row: sqlite3.Row | dict[str, Any], key: str) -> Any:
    """Return a row value from sqlite or plain dict payloads."""

    if isinstance(row, sqlite3.Row):
        return row[key]
    return row.get(key)


@dataclass(slots=True)
class CrmSettings:
    """Project settings for the SQLite CRM."""

    db_path: str = "data/chihuahua_crm.sqlite3"
    sample_customers_csv: str = "output/sample_customers.csv"
    sample_followups_csv: str = "output/sample_followups.csv"
    sample_support_csv: str = "output/sample_support.csv"
    sample_businesses_json: str = "output/sample_businesses.json"
    sample_quoted_csv: str = "output/sample_quoted.csv"
    sample_visited_csv: str = "output/sample_visited.csv"


@dataclass(slots=True)
class ProductRecord:
    """Tracked product offered or sold by Smart Ink."""

    product_id: int
    product_name: str
    product_code: str
    description: str | None
    is_active: bool

    @classmethod
    def from_row(cls, row: sqlite3.Row | dict[str, Any]) -> ProductRecord:
        """Build a typed product object from a DB row."""

        return cls(
            product_id=int(_row_value(row, "product_id")),
            product_name=str(_row_value(row, "product_name")),
            product_code=str(_row_value(row, "product_code")),
            description=_row_value(row, "description"),
            is_active=bool(_row_value(row, "is_active")),
        )

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export row."""

        return asdict(self)


@dataclass(slots=True)
class TagRecord:
    """Flexible business tag."""

    tag_id: int
    tag_name: str
    tag_type: str

    @classmethod
    def from_row(cls, row: sqlite3.Row | dict[str, Any]) -> TagRecord:
        """Build a tag record from a DB row."""

        return cls(
            tag_id=int(_row_value(row, "tag_id")),
            tag_name=str(_row_value(row, "tag_name")),
            tag_type=str(_row_value(row, "tag_type")),
        )

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export row."""

        return asdict(self)


@dataclass(slots=True)
class BusinessProductRecord:
    """Many-to-many product relation tracked for a business."""

    id: int
    business_id: int
    product_id: int
    product_name: str
    product_code: str
    relation_type: str
    status: str | None
    interest_level: str | None
    last_discussed_at: str | None
    notes: str | None

    @classmethod
    def from_row(cls, row: sqlite3.Row | dict[str, Any]) -> BusinessProductRecord:
        """Build a product-link record from a DB row."""

        return cls(
            id=int(_row_value(row, "id")),
            business_id=int(_row_value(row, "business_id")),
            product_id=int(_row_value(row, "product_id")),
            product_name=str(_row_value(row, "product_name")),
            product_code=str(_row_value(row, "product_code")),
            relation_type=str(_row_value(row, "relation_type")),
            status=_row_value(row, "status"),
            interest_level=_row_value(row, "interest_level"),
            last_discussed_at=_row_value(row, "last_discussed_at"),
            notes=_row_value(row, "notes"),
        )

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export row."""

        return asdict(self)


@dataclass(slots=True)
class InteractionRecord:
    """Logged business interaction."""

    interaction_id: int
    business_id: int
    interaction_type: str
    interaction_date: str
    channel: str
    summary: str
    notes: str | None
    next_action: str | None
    next_follow_up_date: str | None
    outcome: str | None
    created_at: str

    @classmethod
    def from_row(cls, row: sqlite3.Row | dict[str, Any]) -> InteractionRecord:
        """Build an interaction from a DB row."""

        return cls(
            interaction_id=int(_row_value(row, "interaction_id")),
            business_id=int(_row_value(row, "business_id")),
            interaction_type=str(_row_value(row, "interaction_type")),
            interaction_date=str(_row_value(row, "interaction_date")),
            channel=str(_row_value(row, "channel")),
            summary=str(_row_value(row, "summary")),
            notes=_row_value(row, "notes"),
            next_action=_row_value(row, "next_action"),
            next_follow_up_date=_row_value(row, "next_follow_up_date"),
            outcome=_row_value(row, "outcome"),
            created_at=str(_row_value(row, "created_at")),
        )

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export row."""

        return asdict(self)


@dataclass(slots=True)
class BusinessRecord:
    """Tracked business entity in the local CRM."""

    local_id: int
    biz_id: str
    denue_id: str | None
    establishment_name: str | None
    razon_social: str | None
    activity: str | None
    phone: str | None
    email: str | None
    website: str | None
    address: str | None
    locality: str | None
    municipality: str | None
    state: str | None
    postal_code: str | None
    latitude: float | None
    longitude: float | None
    source: str
    created_at: str
    updated_at: str
    is_customer: bool
    is_active: bool
    customer_since: str | None
    support_status: str | None
    notes_summary: str | None
    first_contact_date: str | None
    last_contact_date: str | None
    last_visit_date: str | None
    visit_count: int
    contacted_count: int
    current_status: str | None
    follow_up_needed: bool
    follow_up_date: str | None
    owner_name: str | None
    preferred_contact_method: str | None

    @classmethod
    def from_row(cls, row: sqlite3.Row | dict[str, Any]) -> BusinessRecord:
        """Build a typed business object from a DB row."""

        latitude = _row_value(row, "latitude")
        longitude = _row_value(row, "longitude")
        return cls(
            local_id=int(_row_value(row, "local_id")),
            biz_id=str(_row_value(row, "biz_id")),
            denue_id=_row_value(row, "denue_id"),
            establishment_name=_row_value(row, "establishment_name"),
            razon_social=_row_value(row, "razon_social"),
            activity=_row_value(row, "activity"),
            phone=_row_value(row, "phone"),
            email=_row_value(row, "email"),
            website=_row_value(row, "website"),
            address=_row_value(row, "address"),
            locality=_row_value(row, "locality"),
            municipality=_row_value(row, "municipality"),
            state=_row_value(row, "state"),
            postal_code=_row_value(row, "postal_code"),
            latitude=float(latitude) if latitude is not None else None,
            longitude=float(longitude) if longitude is not None else None,
            source=str(_row_value(row, "source")),
            created_at=str(_row_value(row, "created_at")),
            updated_at=str(_row_value(row, "updated_at")),
            is_customer=bool(_row_value(row, "is_customer")),
            is_active=bool(_row_value(row, "is_active")),
            customer_since=_row_value(row, "customer_since"),
            support_status=_row_value(row, "support_status"),
            notes_summary=_row_value(row, "notes_summary"),
            first_contact_date=_row_value(row, "first_contact_date"),
            last_contact_date=_row_value(row, "last_contact_date"),
            last_visit_date=_row_value(row, "last_visit_date"),
            visit_count=int(_row_value(row, "visit_count") or 0),
            contacted_count=int(_row_value(row, "contacted_count") or 0),
            current_status=_row_value(row, "current_status"),
            follow_up_needed=bool(_row_value(row, "follow_up_needed")),
            follow_up_date=_row_value(row, "follow_up_date"),
            owner_name=_row_value(row, "owner_name"),
            preferred_contact_method=_row_value(row, "preferred_contact_method"),
        )

    def display_name(self) -> str:
        """Return the best human-readable business name."""

        return self.establishment_name or self.razon_social or self.biz_id

    def to_export_dict(self) -> dict[str, Any]:
        """Return a flat export row."""

        return {
            "local_id": self.local_id,
            "biz_id": self.biz_id,
            "denue_id": self.denue_id,
            "establishment_name": self.establishment_name,
            "razon_social": self.razon_social,
            "activity": self.activity,
            "phone": self.phone,
            "email": self.email,
            "website": self.website,
            "address": self.address,
            "locality": self.locality,
            "municipality": self.municipality,
            "state": self.state,
            "postal_code": self.postal_code,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "source": self.source,
            "is_customer": self.is_customer,
            "is_active": self.is_active,
            "customer_since": self.customer_since,
            "support_status": self.support_status,
            "notes_summary": self.notes_summary,
            "first_contact_date": self.first_contact_date,
            "last_contact_date": self.last_contact_date,
            "last_visit_date": self.last_visit_date,
            "visit_count": self.visit_count,
            "contacted_count": self.contacted_count,
            "current_status": self.current_status,
            "follow_up_needed": self.follow_up_needed,
            "follow_up_date": self.follow_up_date,
            "owner_name": self.owner_name,
            "preferred_contact_method": self.preferred_contact_method,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_json_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable shape."""

        return asdict(self)


@dataclass(slots=True)
class BusinessDetail:
    """Business record plus linked data."""

    business: BusinessRecord
    products: list[BusinessProductRecord] = field(default_factory=list)
    tags: list[TagRecord] = field(default_factory=list)
    interactions: list[InteractionRecord] = field(default_factory=list)

    def to_json_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable shape."""

        return {
            "business": self.business.to_json_dict(),
            "products": [item.to_export_dict() for item in self.products],
            "tags": [item.to_export_dict() for item in self.tags],
            "interactions": [item.to_export_dict() for item in self.interactions],
        }


@dataclass(slots=True)
class BusinessQuery:
    """Supported business filters for list/report commands."""

    status: str | None = None
    product: str | None = None
    relation: str | None = None
    relation_status: str | None = None
    interest_level: str | None = None
    municipality: str | None = None
    locality: str | None = None
    activity_contains: str | None = None
    is_customer: bool | None = None
    follow_up_needed: bool | None = None
    tag: str | None = None
    source: str | None = None
    support_status: str | None = None
    sort_by: str = "updated_at"
    desc: bool = True
    limit: int | None = None
