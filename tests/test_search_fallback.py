"""Tests for nearby fallback behavior in the DENUE search service."""

import unittest

from denue_tool.client import ApiRequestError
from denue_tool.search import DenueSearchService


class FakeSettings:
    default_page_size = 2
    default_entity = "08"


class FakeClient:
    def __init__(self) -> None:
        self.settings = FakeSettings()

    def proximity_search(self, query: str, latitude: float, longitude: float, radius_m: int) -> list[dict]:
        raise ApiRequestError("simulated nearby failure")

    def entity_search(self, query: str, entity: str | None, pos_ini: int, pos_fin: int) -> list[dict]:
        payload = [
            {
                "Id": "1",
                "Nombre": "PAPELERIA CENTRO",
                "Clase_actividad": "Comercio al por menor de artículos de papelería",
                "Telefono": "6141111111",
                "Tipo": "Fijo",
                "Estrato": "0 a 5 personas",
                "Ubicacion": "CHIHUAHUA, Chihuahua, CHIHUAHUA",
                "Municipio": "Chihuahua",
                "CP": "31000",
                "Latitud": "28.6353",
                "Longitud": "-106.0889"
            },
            {
                "Id": "2",
                "Nombre": "PAPELERIA LEJANA",
                "Clase_actividad": "Comercio al por menor de artículos de papelería",
                "Telefono": "6142222222",
                "Tipo": "Fijo",
                "Estrato": "0 a 5 personas",
                "Ubicacion": "CHIHUAHUA, Chihuahua, CHIHUAHUA",
                "Municipio": "Chihuahua",
                "CP": "31000",
                "Latitud": "28.8000",
                "Longitud": "-106.3000"
            },
        ]
        return payload if pos_ini == 1 else []

    def detail(self, denue_id: str | int) -> dict:
        raise AssertionError("detail should not be called in this test")

    def entity_name(self, entity: str | None) -> str | None:
        return "Chihuahua"


class SearchFallbackTests(unittest.TestCase):
    def test_search_nearby_fallback_uses_entity_search_and_distance_filter(self) -> None:
        service = DenueSearchService(FakeClient())

        results = service.search_nearby(
            query="papeleria",
            latitude=28.6353,
            longitude=-106.0889,
            radius_m=3000,
            entity="08",
            municipality="Chihuahua",
            only_with_phone=True,
            limit=5,
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].denue_id, "1")


if __name__ == "__main__":
    unittest.main()
