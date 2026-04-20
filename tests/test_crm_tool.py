"""Unit tests for the local SQLite CRM layer."""

from __future__ import annotations

from pathlib import Path
import os
import tempfile
import unittest

from crm_tool.models import BusinessQuery
from crm_tool.reporting import crm_route_candidates
from crm_tool.services import CrmService
from denue_tool.models import DenueRecord


def make_denue_record(
    *,
    denue_id: str | None,
    name: str,
    municipality: str = "Chihuahua",
    phone: str | None = "6141111111",
    address: str | None = "CALLE, CENTRO, 31000",
    latitude: float | None = 28.6353,
    longitude: float | None = -106.0889,
) -> DenueRecord:
    """Create a normalized DENUE record for tests."""

    return DenueRecord(
        denue_id=denue_id,
        establishment_name=name,
        razon_social=None,
        activity="Comercio al por menor de articulos de papeleria",
        phone=phone,
        phone_available=phone is not None,
        phone_display=phone or "unavailable in DENUE",
        email=None,
        website=None,
        establishment_type="Fijo",
        stratum="0 a 5 personas",
        location_text=f"{municipality}, Chihuahua, Chihuahua",
        road_type="CALLE",
        street="CENTRO",
        exterior_number=None,
        interior_number=None,
        neighborhood=None,
        postal_code="31000",
        locality=municipality,
        municipality=municipality,
        state="Chihuahua",
        latitude=latitude,
        longitude=longitude,
        shopping_center=None,
        shopping_center_type=None,
        store_number=None,
        raw={},
    )


class CrmToolTests(unittest.TestCase):
    def setUp(self) -> None:
        handle, temp_path = tempfile.mkstemp(prefix="crm-test-", suffix=".sqlite3", dir="tests")
        os.close(handle)
        self.db_path = Path(temp_path)
        self.service = CrmService.from_db_path(self.db_path)

    def tearDown(self) -> None:
        self.service.repository.connection.close()
        self.db_path.unlink(missing_ok=True)

    def test_schema_seeds_products_and_assigns_biz_ids(self) -> None:
        products = self.service.list_products()
        self.assertGreaterEqual(len(products), 7)
        product_codes = {product.product_code for product in products}
        self.assertIn("CHEFIA-ESENCIAL", product_codes)
        self.assertIn("CHEFIA-ANUAL", product_codes)
        self.assertIn("NOMIA", product_codes)
        first = self.service.add_manual_business(
            establishment_name="Papeleria Centro",
            municipality="Chihuahua",
        )
        second = self.service.add_manual_business(
            establishment_name="Ferreteria Norte",
            municipality="Chihuahua",
        )
        self.assertEqual(first.biz_id, "BIZ-0001")
        self.assertEqual(second.biz_id, "BIZ-0002")

    def test_import_denue_merges_public_fields_without_overwriting_internal_notes(self) -> None:
        manual = self.service.add_manual_business(
            establishment_name="Papeleria Centro",
            municipality="Chihuahua",
            address="CALLE, CENTRO, 31000",
            notes_summary="owner asked for callback",
            current_status="discovered",
        )

        imported = self.service.import_denue_records(
            [
                make_denue_record(
                    denue_id="123",
                    name="Papeleria Centro",
                    phone="6142222222",
                )
            ],
            current_status="interested",
        )[0]
        self.assertEqual(imported.biz_id, manual.biz_id)
        self.assertEqual(imported.source, "manual")
        self.assertEqual(imported.denue_id, "123")
        self.assertEqual(imported.phone, "6142222222")
        self.assertEqual(imported.notes_summary, "owner asked for callback")
        self.assertEqual(imported.current_status, "interested")

        again = self.service.import_denue_records(
            [
                make_denue_record(
                    denue_id="123",
                    name="Papeleria Centro",
                    phone=None,
                )
            ]
        )[0]
        self.assertEqual(again.phone, "6142222222")
        self.assertEqual(again.notes_summary, "owner asked for callback")

    def test_interactions_update_summary_filters_and_crm_route_candidates(self) -> None:
        business = self.service.add_manual_business(
            establishment_name="Veterinaria Sol",
            municipality="Chihuahua",
            address="AVENIDA, SOL, 31000",
            latitude=28.6360,
            longitude=-106.0895,
            current_status="pending_visit",
        )

        interaction, updated = self.service.log_interaction(
            biz_id=business.biz_id,
            interaction_type="visited",
            channel="in_person",
            summary="Owner interested in Gestion 360",
            next_follow_up_date="2026-04-22",
            outcome="interested",
        )
        self.assertEqual(interaction.interaction_type, "visited")
        self.assertEqual(updated.visit_count, 1)
        self.assertEqual(updated.contacted_count, 1)
        self.assertTrue(updated.follow_up_needed)
        self.assertEqual(updated.current_status, "follow_up")

        self.service.link_product(
            biz_id=business.biz_id,
            product="Gestion 360",
            relation_type="interested",
            status="hot",
            interest_level="high",
        )
        self.service.add_tag(biz_id=business.biz_id, tag_name="hot", tag_type="lead_temperature")

        rows = self.service.list_businesses(
            BusinessQuery(
                product="Gestion 360",
                relation="interested",
                relation_status="hot",
                follow_up_needed=True,
                tag="hot",
            )
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].biz_id, business.biz_id)

        candidates = crm_route_candidates(
            self.service.repository,
            query=BusinessQuery(follow_up_needed=True, product="Gestion 360"),
        )
        self.assertEqual(len(candidates), 1)
        self.assertIn("360", candidates[0].recommended_app)
        self.assertGreater(candidates[0].score, 0)

    def test_seeded_chefia_products_are_resolvable_by_code(self) -> None:
        esencial = self.service.repository.get_product("CHEFIA-ESENCIAL")
        anual = self.service.repository.get_product("CHEFIA-ANUAL")

        self.assertIn("ChefIA", esencial.product_name)
        self.assertIn("ChefIA", anual.product_name)

    def test_seeded_nomia_product_is_resolvable_by_code(self) -> None:
        nomia = self.service.repository.get_product("NOMIA")

        self.assertEqual(nomia.product_code, "NOMIA")
        self.assertIn("NomIA", nomia.product_name)


if __name__ == "__main__":
    unittest.main()
