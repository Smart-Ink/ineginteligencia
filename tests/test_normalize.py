"""Lightweight smoke tests for DENUE normalization helpers."""

import unittest

from denue_tool.normalize import deduplicate_records, normalize_record


class NormalizeTests(unittest.TestCase):
    def test_normalize_record_handles_missing_phone(self) -> None:
        payload = {
            "Id": "123",
            "Nombre": "  Veterinaria Centro ",
            "Clase_actividad": "Consultorios veterinarios",
            "Telefono": " ",
            "Ubicacion": "Chihuahua, Chihuahua, Chihuahua",
        }

        record = normalize_record(payload)

        self.assertEqual(record.denue_id, "123")
        self.assertEqual(record.establishment_name, "Veterinaria Centro")
        self.assertIsNone(record.phone)
        self.assertEqual(record.phone_display, "unavailable in DENUE")
        self.assertEqual(record.municipality, "Chihuahua")

    def test_deduplicate_records_prefers_denue_id(self) -> None:
        left = normalize_record({"Id": "123", "Nombre": "Papeleria Uno"})
        right = normalize_record({"Id": "123", "Nombre": "Papeleria Uno"})

        deduped = deduplicate_records([left, right])

        self.assertEqual(len(deduped), 1)


if __name__ == "__main__":
    unittest.main()
