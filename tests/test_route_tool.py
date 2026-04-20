"""Unit tests for scoring, clustering, planning, and Google Maps URLs."""

import unittest

from denue_tool.models import (
    CityRoutingRules,
    DenueRecord,
    PitchRecommendation,
    SalesCandidate,
)
from route_tool.cluster import select_compact_cluster
from route_tool.maps_urls import build_route_url
from route_tool.planner import build_route_plan
from route_tool.scorer import load_city_rules, score_records


def make_record(
    *,
    denue_id: str,
    name: str,
    activity: str,
    municipality: str = "Chihuahua",
    latitude: float | None = 28.6353,
    longitude: float | None = -106.0889,
    phone: str | None = "6140000000",
    establishment_type: str = "Fijo",
    stratum: str = "0 a 5 personas",
) -> DenueRecord:
    return DenueRecord(
        denue_id=denue_id,
        establishment_name=name,
        razon_social=None,
        activity=activity,
        phone=phone,
        phone_available=phone is not None,
        phone_display=phone or "unavailable in DENUE",
        email=None,
        website=None,
        establishment_type=establishment_type,
        stratum=stratum,
        location_text=f"{municipality}, Chihuahua, Chihuahua",
        road_type="CALLE",
        street="Principal",
        exterior_number="1",
        interior_number=None,
        neighborhood="Centro",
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


def make_candidate(
    *,
    denue_id: str,
    name: str,
    activity: str,
    latitude: float,
    longitude: float,
    score: float,
) -> SalesCandidate:
    record = make_record(
        denue_id=denue_id,
        name=name,
        activity=activity,
        latitude=latitude,
        longitude=longitude,
    )
    pitch = PitchRecommendation(
        app_name="gestion_360",
        confidence_score=80.0,
        reason="fit retail",
        short_pitch="pitch",
        opening_question="pregunta",
    )
    return SalesCandidate(
        record=record,
        business_name=name,
        activity=activity,
        phone=record.phone,
        address=record.address_summary,
        municipality=record.municipality,
        locality=record.locality,
        score=score,
        base_score=score,
        recommended_app="gestion_360",
        candidate_reason="candidato",
        app_fit_reason="fit",
        google_maps_search_url="https://www.google.com/maps/search/?api=1&query=test",
        sector_name="retail",
        target_tags=["retail"],
        pitch=pitch,
    )


class RouteToolTests(unittest.TestCase):
    def test_score_records_manufacturing_wholesale_prefers_nomia(self) -> None:
        record = make_record(
            denue_id="11",
            name="INDUSTRIAS DEL NORTE",
            activity="Empresa de manufactura con empleados, asistencia, nomina, IMSS y cumplimiento SAT",
        )

        candidates = score_records([record], query="manufactura", app_mode="auto")

        self.assertEqual(candidates[0].recommended_app, "nomia")
        self.assertGreaterEqual(candidates[0].score, 60)

    def test_score_records_restaurants_prefers_chefia(self) -> None:
        record = make_record(
            denue_id="10",
            name="RESTAURANTE EL SAZON",
            activity="Restaurante con servicio de alimentos, control de inventario de ingredientes y horarios de personal",
        )

        candidates = score_records([record], query="restaurante", app_mode="auto")

        self.assertEqual(candidates[0].recommended_app, "chefia")
        self.assertGreaterEqual(candidates[0].score, 60)

    def test_score_records_retail_prefers_gestion_360(self) -> None:
        record = make_record(
            denue_id="1",
            name="FERRETERIA CENTRAL",
            activity="Comercio al por menor en ferreterías y tlapalerías",
        )

        candidates = score_records([record], query="ferreteria", app_mode="auto")

        self.assertEqual(candidates[0].recommended_app, "gestion_360")
        self.assertGreaterEqual(candidates[0].score, 60)

    def test_score_records_beauty_auto_returns_manual_review(self) -> None:
        record = make_record(
            denue_id="2",
            name="ESTETICA LUPITA",
            activity="Salones y clínicas de belleza y peluquerías",
        )

        candidates = score_records([record], query="estetica", app_mode="auto")

        self.assertEqual(candidates[0].recommended_app, "manual_review")
        self.assertEqual(candidates[0].pitch.mode, "manual_review")

    def test_select_compact_cluster_avoids_far_high_score_when_nearby_cluster_exists(self) -> None:
        rules = load_city_rules()
        candidates = [
            make_candidate(
                denue_id="1",
                name="FERRETERIA A",
                activity="Comercio al por menor en ferreterías y tlapalerías",
                latitude=28.6350,
                longitude=-106.0890,
                score=82,
            ),
            make_candidate(
                denue_id="2",
                name="FERRETERIA B",
                activity="Comercio al por menor en ferreterías y tlapalerías",
                latitude=28.6360,
                longitude=-106.0875,
                score=79,
            ),
            make_candidate(
                denue_id="3",
                name="FERRETERIA C",
                activity="Comercio al por menor en ferreterías y tlapalerías",
                latitude=28.6345,
                longitude=-106.0901,
                score=77,
            ),
            make_candidate(
                denue_id="4",
                name="FERRETERIA LEJANA",
                activity="Comercio al por menor en ferreterías y tlapalerías",
                latitude=28.7200,
                longitude=-106.2200,
                score=95,
            ),
        ]

        selected, meta = select_compact_cluster(candidates, pick=3, rules=rules)
        selected_ids = {candidate.denue_id for candidate in selected}

        self.assertEqual(len(selected), 3)
        self.assertNotIn("4", selected_ids)
        self.assertGreaterEqual(meta["far_candidates_avoided"], 1)

    def test_build_route_plan_without_origin_chooses_compact_order(self) -> None:
        rules = load_city_rules()
        candidates = [
            make_candidate(
                denue_id="1",
                name="PAPELERIA A",
                activity="Comercio al por menor de artículos de papelería",
                latitude=28.6350,
                longitude=-106.0890,
                score=80,
            ),
            make_candidate(
                denue_id="2",
                name="PAPELERIA B",
                activity="Comercio al por menor de artículos de papelería",
                latitude=28.6360,
                longitude=-106.0870,
                score=79,
            ),
            make_candidate(
                denue_id="3",
                name="PAPELERIA C",
                activity="Comercio al por menor de artículos de papelería",
                latitude=28.6370,
                longitude=-106.0855,
                score=78,
            ),
        ]

        route = build_route_plan(
            query="papeleria",
            municipality="Chihuahua",
            app_mode="gestion_360",
            candidates=candidates,
            rules=rules,
        )

        self.assertEqual(len(route.stops), 3)
        self.assertGreater(route.estimated_route_span_km, 0)
        self.assertIn("google.com/maps/dir", route.google_maps_directions_url)

    def test_build_route_url_truncates_waypoints_when_url_is_too_long(self) -> None:
        stops = [
            make_candidate(
                denue_id=str(index),
                name=f"NEGOCIO {index}",
                activity="Comercio al por menor en tiendas de abarrotes, ultramarinos y misceláneas",
                latitude=28.63 + (index * 0.001),
                longitude=-106.08 - (index * 0.001),
                score=70 + index,
            )
            for index in range(1, 10)
        ]

        url, warnings = build_route_url(
            stops,
            origin_label="Un origen textual exageradamente largo " * 20,
            max_url_length=250,
        )

        self.assertIn("google.com/maps/dir", url)
        self.assertLessEqual(len(url), 1800)
        self.assertTrue(warnings)


if __name__ == "__main__":
    unittest.main()
