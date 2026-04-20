"""High-level business logic for imports, updates, and interaction side effects."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from crm_tool.db import connect_db
from crm_tool.models import (
    BUSINESS_STATUSES,
    INTERACTION_CHANNELS,
    INTERACTION_TYPES,
    INTEREST_LEVELS,
    PRODUCT_RELATION_STATUSES,
    PRODUCT_RELATION_TYPES,
    SUPPORT_STATUSES,
    BusinessDetail,
    BusinessProductRecord,
    BusinessQuery,
    BusinessRecord,
    InteractionRecord,
    ProductRecord,
    TagRecord,
)
from crm_tool.repository import CrmRepository
from denue_tool.models import DenueRecord


def today_iso() -> str:
    """Return today's date as an ISO string in local calendar terms."""

    return date.today().isoformat()


class CrmService:
    """High-level CRM services built on the repository layer."""

    def __init__(self, repository: CrmRepository) -> None:
        self.repository = repository

    @classmethod
    def from_db_path(cls, db_path: str | Path | None = None) -> CrmService:
        """Build a service using a configured SQLite file."""

        connection = connect_db(db_path)
        repository = CrmRepository(connection)
        repository.initialize()
        return cls(repository)

    def initialize_database(self) -> None:
        """Ensure the schema exists."""

        self.repository.initialize()

    def import_denue_records(
        self,
        records: list[DenueRecord],
        *,
        product_name: str | None = None,
        relation_type: str | None = None,
        relation_status: str | None = None,
        interest_level: str | None = None,
        tag_name: str | None = None,
        tag_type: str = "general",
        current_status: str | None = None,
    ) -> list[BusinessRecord]:
        """Import or update DENUE records into the local CRM."""

        if current_status is not None:
            self._validate_status(current_status)
        if relation_type is not None:
            self._validate_relation_type(relation_type)
        if relation_status is not None:
            self._validate_relation_status(relation_status)
        if interest_level is not None:
            self._validate_interest_level(interest_level)

        linked_product: ProductRecord | None = None
        if product_name:
            linked_product = self.repository.get_product(product_name)
        businesses: list[BusinessRecord] = []
        for record in records:
            business = self.repository.find_matching_business_for_denue(record)
            if business is None:
                business = self.repository.create_business(
                    {
                        "denue_id": record.denue_id,
                        "establishment_name": record.establishment_name,
                        "razon_social": record.razon_social,
                        "activity": record.activity,
                        "phone": record.phone,
                        "email": record.email,
                        "website": record.website,
                        "address": record.address_summary,
                        "locality": record.locality,
                        "municipality": record.municipality,
                        "state": record.state,
                        "postal_code": record.postal_code,
                        "latitude": record.latitude,
                        "longitude": record.longitude,
                        "source": "denue",
                        "current_status": current_status or "discovered",
                    }
                )
            else:
                updates = self._denue_public_updates(business, record)
                if current_status is not None:
                    updates["current_status"] = current_status
                if updates:
                    business = self.repository.update_business(business.local_id, updates)
            if linked_product is not None:
                self.repository.upsert_business_product(
                    business_id=business.local_id,
                    product_id=linked_product.product_id,
                    relation_type=relation_type or "offered",
                    status=relation_status,
                    interest_level=interest_level,
                    last_discussed_at=today_iso(),
                )
            if tag_name:
                tag = self.repository.get_or_create_tag(tag_name, tag_type)
                self.repository.link_business_tag(business.local_id, tag.tag_id)
            businesses.append(self.repository.get_business_by_local_id(business.local_id))
        return businesses

    def add_manual_business(
        self,
        *,
        establishment_name: str,
        municipality: str,
        phone: str | None = None,
        activity: str | None = None,
        locality: str | None = None,
        state: str = "Chihuahua",
        address: str | None = None,
        postal_code: str | None = None,
        email: str | None = None,
        website: str | None = None,
        owner_name: str | None = None,
        notes_summary: str | None = None,
        current_status: str = "discovered",
        preferred_contact_method: str | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> BusinessRecord:
        """Create a manually entered business."""

        self._validate_status(current_status)
        return self.repository.create_business(
            {
                "establishment_name": establishment_name,
                "activity": activity,
                "phone": phone,
                "locality": locality,
                "municipality": municipality,
                "state": state,
                "address": address,
                "postal_code": postal_code,
                "email": email,
                "website": website,
                "owner_name": owner_name,
                "notes_summary": notes_summary,
                "current_status": current_status,
                "preferred_contact_method": preferred_contact_method,
                "latitude": latitude,
                "longitude": longitude,
                "source": "manual",
            }
        )

    def update_business(self, biz_id: str, updates: dict[str, Any]) -> BusinessRecord:
        """Update editable business fields by `BIZ-####` id."""

        business = self.repository.get_business_by_biz_id(biz_id)
        payload = dict(updates)
        if "current_status" in payload and payload["current_status"] is not None:
            self._validate_status(str(payload["current_status"]))
            if payload["current_status"] == "do_not_contact":
                payload["follow_up_needed"] = 0
                payload["follow_up_date"] = None
        if "support_status" in payload and payload["support_status"] is not None:
            self._validate_support_status(str(payload["support_status"]))
        if "is_customer" in payload and payload["is_customer"] is not None:
            payload["is_customer"] = int(bool(payload["is_customer"]))
        if "is_active" in payload and payload["is_active"] is not None:
            payload["is_active"] = int(bool(payload["is_active"]))
        if "follow_up_needed" in payload and payload["follow_up_needed"] is not None:
            payload["follow_up_needed"] = int(bool(payload["follow_up_needed"]))
            if not payload["follow_up_needed"]:
                payload.setdefault("follow_up_date", None)
        return self.repository.update_business(business.local_id, payload)

    def link_product(
        self,
        *,
        biz_id: str,
        product: str,
        relation_type: str,
        status: str | None = None,
        interest_level: str | None = None,
        last_discussed_at: str | None = None,
        notes: str | None = None,
    ) -> BusinessProductRecord:
        """Link a product to a business."""

        self._validate_relation_type(relation_type)
        if status is not None:
            self._validate_relation_status(status)
        if interest_level is not None:
            self._validate_interest_level(interest_level)
        business = self.repository.get_business_by_biz_id(biz_id)
        product_row = self.repository.get_product(product)
        return self.repository.upsert_business_product(
            business_id=business.local_id,
            product_id=product_row.product_id,
            relation_type=relation_type,
            status=status,
            interest_level=interest_level,
            last_discussed_at=last_discussed_at or today_iso(),
            notes=notes,
        )

    def add_tag(self, *, biz_id: str, tag_name: str, tag_type: str = "general") -> TagRecord:
        """Attach a tag to a business."""

        business = self.repository.get_business_by_biz_id(biz_id)
        tag = self.repository.get_or_create_tag(tag_name, tag_type)
        self.repository.link_business_tag(business.local_id, tag.tag_id)
        return tag

    def remove_tag(self, *, biz_id: str, tag_name: str, tag_type: str = "general") -> None:
        """Remove a tag from a business."""

        business = self.repository.get_business_by_biz_id(biz_id)
        tag = self.repository.get_or_create_tag(tag_name, tag_type)
        self.repository.unlink_business_tag(business.local_id, tag.tag_id)

    def log_interaction(
        self,
        *,
        biz_id: str,
        interaction_type: str,
        channel: str,
        summary: str,
        interaction_date: str | None = None,
        notes: str | None = None,
        next_action: str | None = None,
        next_follow_up_date: str | None = None,
        outcome: str | None = None,
    ) -> tuple[InteractionRecord, BusinessRecord]:
        """Insert an interaction and update derived business summary fields."""

        self._validate_interaction_type(interaction_type)
        self._validate_channel(channel)
        business = self.repository.get_business_by_biz_id(biz_id)
        interaction = self.repository.add_interaction(
            business_id=business.local_id,
            interaction_type=interaction_type,
            interaction_date=interaction_date or today_iso(),
            channel=channel,
            summary=summary,
            notes=notes,
            next_action=next_action,
            next_follow_up_date=next_follow_up_date,
            outcome=outcome,
        )
        updates = self._interaction_side_effects(
            business=business,
            interaction=interaction,
            next_follow_up_date=next_follow_up_date,
            outcome=outcome,
        )
        updated = self.repository.update_business(business.local_id, updates) if updates else business
        return interaction, updated

    def list_businesses(self, query: BusinessQuery | None = None) -> list[BusinessRecord]:
        """List businesses by the supported filters."""

        return self.repository.list_businesses(query)

    def due_followups(self, target_date: str | None = None) -> list[BusinessRecord]:
        """Return businesses with due follow-ups."""

        return self.repository.list_due_followups(target_date or today_iso())

    def business_detail(self, biz_id: str, interaction_limit: int = 20) -> BusinessDetail:
        """Return a business plus related rows."""

        return self.repository.get_business_detail(biz_id, interaction_limit=interaction_limit)

    def list_products(self) -> list[ProductRecord]:
        """Return all known products."""

        return self.repository.list_products()

    def add_product(
        self,
        *,
        product_name: str,
        product_code: str | None = None,
        description: str | None = None,
        is_active: bool = True,
    ) -> ProductRecord:
        """Create a product row."""

        return self.repository.add_product(
            product_name=product_name,
            product_code=product_code,
            description=description,
            is_active=is_active,
        )

    def update_product(self, product: str | int, updates: dict[str, Any]) -> ProductRecord:
        """Update a product row."""

        return self.repository.update_product(product, updates)

    def list_tags(self, tag_type: str | None = None) -> list[TagRecord]:
        """Return available tags."""

        return self.repository.list_tags(tag_type)

    def _denue_public_updates(self, business: BusinessRecord, record: DenueRecord) -> dict[str, Any]:
        """Return allowed DENUE-managed field updates."""

        denue_values = {
            "denue_id": record.denue_id or business.denue_id,
            "establishment_name": record.establishment_name,
            "razon_social": record.razon_social,
            "activity": record.activity,
            "phone": record.phone,
            "email": record.email,
            "website": record.website,
            "address": record.address_summary,
            "locality": record.locality,
            "municipality": record.municipality,
            "state": record.state,
            "postal_code": record.postal_code,
            "latitude": record.latitude,
            "longitude": record.longitude,
        }
        updates: dict[str, Any] = {}
        business_values = business.to_export_dict()
        for key, incoming in denue_values.items():
            if incoming is None or incoming == "":
                continue
            if business_values.get(key) != incoming:
                updates[key] = incoming
        if business.source != "manual":
            updates["source"] = "denue"
        return updates

    def _interaction_side_effects(
        self,
        *,
        business: BusinessRecord,
        interaction: InteractionRecord,
        next_follow_up_date: str | None,
        outcome: str | None,
    ) -> dict[str, Any]:
        """Compute business updates derived from an interaction."""

        updates: dict[str, Any] = {}
        contact_types = {
            "visited",
            "called",
            "whatsapp",
            "email",
            "meeting",
            "demo",
            "follow_up",
            "support",
            "sale",
        }
        if interaction.interaction_type == "visited":
            updates["visit_count"] = business.visit_count + 1
            updates["last_visit_date"] = interaction.interaction_date
            updates["last_contact_date"] = interaction.interaction_date
            updates["contacted_count"] = business.contacted_count + 1
            updates["first_contact_date"] = business.first_contact_date or interaction.interaction_date
            if business.current_status in {None, "discovered", "pending_visit"}:
                updates["current_status"] = "visited"
        elif interaction.interaction_type in contact_types:
            updates["last_contact_date"] = interaction.interaction_date
            updates["contacted_count"] = business.contacted_count + 1
            updates["first_contact_date"] = business.first_contact_date or interaction.interaction_date

        if next_follow_up_date:
            updates["follow_up_needed"] = 1
            updates["follow_up_date"] = next_follow_up_date

        if interaction.interaction_type == "sale" or outcome == "sold":
            updates["current_status"] = "customer"
            updates["is_customer"] = 1
            updates["customer_since"] = business.customer_since or interaction.interaction_date
            updates["follow_up_needed"] = 0
            updates.setdefault("follow_up_date", None)
        elif interaction.interaction_type == "support":
            updates["support_status"] = business.support_status or "requested"
        elif outcome in {"interested", "asked_for_info", "needs_follow_up"}:
            updates["current_status"] = "follow_up" if next_follow_up_date else "interested"
        elif outcome in {"not_interested", "lost"}:
            updates["current_status"] = "inactive"

        if updates.get("current_status") == "do_not_contact":
            updates["follow_up_needed"] = 0
            updates["follow_up_date"] = None
        return updates

    @staticmethod
    def _validate_status(status: str) -> None:
        """Validate business status values."""

        if status not in BUSINESS_STATUSES:
            raise ValueError(f"Invalid business status {status!r}.")

    @staticmethod
    def _validate_support_status(status: str) -> None:
        """Validate support status values."""

        if status not in SUPPORT_STATUSES:
            raise ValueError(f"Invalid support status {status!r}.")

    @staticmethod
    def _validate_relation_type(relation_type: str) -> None:
        """Validate product relation types."""

        if relation_type not in PRODUCT_RELATION_TYPES:
            raise ValueError(f"Invalid relation type {relation_type!r}.")

    @staticmethod
    def _validate_relation_status(status: str) -> None:
        """Validate product relation status values."""

        if status not in PRODUCT_RELATION_STATUSES:
            raise ValueError(f"Invalid relation status {status!r}.")

    @staticmethod
    def _validate_interest_level(level: str) -> None:
        """Validate interest levels."""

        if level not in INTEREST_LEVELS:
            raise ValueError(f"Invalid interest level {level!r}.")

    @staticmethod
    def _validate_interaction_type(interaction_type: str) -> None:
        """Validate interaction type values."""

        if interaction_type not in INTERACTION_TYPES:
            raise ValueError(f"Invalid interaction type {interaction_type!r}.")

    @staticmethod
    def _validate_channel(channel: str) -> None:
        """Validate interaction channel values."""

        if channel not in INTERACTION_CHANNELS:
            raise ValueError(f"Invalid interaction channel {channel!r}.")
