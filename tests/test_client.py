"""Smoke tests for config and token handling."""

import os
import unittest
from pathlib import Path

from denue_tool.client import MissingTokenError, load_settings, resolve_token


class ClientTests(unittest.TestCase):
    def test_load_settings_reads_default_entity(self) -> None:
        config_path = Path("tests/sample_config.toml")
        settings = load_settings(config_path)

        self.assertEqual(settings.default_entity, "08")
        self.assertEqual(settings.default_entity_name, "Chihuahua")

    def test_resolve_token_raises_when_missing(self) -> None:
        previous = os.environ.pop("INEGI_DENUE_TOKEN_TEST", None)
        try:
            settings = load_settings()
            settings.token_env_var = "INEGI_DENUE_TOKEN_TEST"
            settings.token_fallback = None
            with self.assertRaises(MissingTokenError):
                resolve_token(settings)
        finally:
            if previous is not None:
                os.environ["INEGI_DENUE_TOKEN_TEST"] = previous


if __name__ == "__main__":
    unittest.main()
