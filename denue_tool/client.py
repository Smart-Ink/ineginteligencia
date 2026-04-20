"""Low-level HTTP client for the official INEGI DENUE API."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

try:
    from dotenv import load_dotenv as external_load_dotenv
except ModuleNotFoundError:  # pragma: no cover
    external_load_dotenv = None


DEFAULT_CONFIG_PATH = Path(".codex/config.toml")
DEFAULT_BASE_URL = "https://www.inegi.org.mx/app/api/denue/v1/consulta"
DEFAULT_ENTITY = "08"
DEFAULT_ENTITY_NAME = "Chihuahua"
DEFAULT_PAGE_SIZE = 50
DEFAULT_PROXIMITY_RADIUS_LIMIT_M = 5000
DEFAULT_TOKEN_ENV_VAR = "INEGI_DENUE_TOKEN"


class DenueError(RuntimeError):
    """Base exception for DENUE lookup errors."""


class MissingTokenError(DenueError):
    """Raised when the DENUE token is not configured."""


class ApiRequestError(DenueError):
    """Raised when the DENUE API request fails."""


class EmptyResultError(DenueError):
    """Raised when the query succeeds but returns no rows."""


@dataclass(slots=True)
class DenueSettings:
    """Configuration values loaded from `.codex/config.toml`."""

    base_url: str = DEFAULT_BASE_URL
    default_entity: str = DEFAULT_ENTITY
    default_entity_name: str = DEFAULT_ENTITY_NAME
    default_page_size: int = DEFAULT_PAGE_SIZE
    max_proximity_radius_m: int = DEFAULT_PROXIMITY_RADIUS_LIMIT_M
    token_env_var: str = DEFAULT_TOKEN_ENV_VAR
    token_fallback: str | None = None
    entities: dict[str, str] | None = None


def load_settings(config_path: str | Path = DEFAULT_CONFIG_PATH) -> DenueSettings:
    """Load DENUE settings from a local TOML config file when present."""

    path = Path(config_path)
    if not path.exists():
        return DenueSettings()
    if tomllib is None:
        return DenueSettings()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    denue_config = raw.get("denue", {})
    return DenueSettings(
        base_url=denue_config.get("base_url", DEFAULT_BASE_URL),
        default_entity=str(denue_config.get("default_entity", DEFAULT_ENTITY)).zfill(2),
        default_entity_name=denue_config.get("default_entity_name", DEFAULT_ENTITY_NAME),
        default_page_size=int(denue_config.get("default_page_size", DEFAULT_PAGE_SIZE)),
        max_proximity_radius_m=int(
            denue_config.get("max_proximity_radius_m", DEFAULT_PROXIMITY_RADIUS_LIMIT_M)
        ),
        token_env_var=denue_config.get("token_env_var", DEFAULT_TOKEN_ENV_VAR),
        token_fallback=denue_config.get("token") or None,
        entities={str(key).zfill(2): str(value) for key, value in denue_config.get("entities", {}).items()},
    )


def resolve_token(settings: DenueSettings) -> str:
    """Resolve the DENUE token from env first, config second."""

    import os

    load_dotenv()
    token = os.getenv(settings.token_env_var)
    if token:
        return token.strip()
    if settings.token_fallback:
        return settings.token_fallback.strip()
    raise MissingTokenError(
        f"Missing DENUE token. Set {settings.token_env_var} or add a local-only token in "
        f"{DEFAULT_CONFIG_PATH.as_posix()}."
    )


def load_dotenv() -> None:
    """Load a local `.env` file without requiring extra dependencies."""

    if external_load_dotenv is not None:
        external_load_dotenv()
        return

    import os

    env_path = Path(".env")
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


class DenueClient:
    """Thin wrapper over the official DENUE API endpoints."""

    def __init__(
        self,
        token: str | None = None,
        *,
        config_path: str | Path = DEFAULT_CONFIG_PATH,
        session: requests.Session | None = None,
        timeout: float = 20.0,
    ) -> None:
        self.settings = load_settings(config_path)
        self.token = token or resolve_token(self.settings)
        self.session = session or requests.Session()
        self.session.headers.update({"Connection": "close", "User-Agent": "denue-tool/1.0"})
        self.timeout = timeout

    def proximity_search(
        self,
        query: str,
        latitude: float,
        longitude: float,
        radius_m: int,
    ) -> list[dict[str, Any]]:
        """Call `consulta/buscar` around coordinates within a radius."""

        radius = min(int(radius_m), self.settings.max_proximity_radius_m)
        path = f"buscar/{quote(query, safe='')}/{latitude},{longitude}/{radius}/{self.token}"
        return self._get(path)

    def name_search(
        self,
        query: str,
        entity: str | None = None,
        pos_ini: int = 1,
        pos_fin: int | None = None,
    ) -> list[dict[str, Any]]:
        """Call `consulta/nombre` for establishment/business name lookup."""

        entity_code = self.normalize_entity(entity)
        final_position = pos_fin or (pos_ini + self.settings.default_page_size - 1)
        path = (
            f"nombre/{quote(query, safe='')}/{entity_code}/{int(pos_ini)}/{int(final_position)}/{self.token}"
        )
        return self._get(path)

    def entity_search(
        self,
        query: str,
        entity: str | None = None,
        pos_ini: int = 1,
        pos_fin: int | None = None,
    ) -> list[dict[str, Any]]:
        """Call `consulta/buscarEntidad` for keyword/category lookup inside an entity."""

        entity_code = self.normalize_entity(entity)
        final_position = pos_fin or (pos_ini + self.settings.default_page_size - 1)
        path = (
            f"buscarEntidad/{quote(query, safe='')}/{entity_code}/{int(pos_ini)}/{int(final_position)}/{self.token}"
        )
        return self._get(path)

    def detail(self, denue_id: str | int) -> dict[str, Any]:
        """Call `consulta/ficha` for a specific DENUE establishment id."""

        path = f"ficha/{quote(str(denue_id), safe='')}/{self.token}"
        payload = self._get(path)
        if isinstance(payload, list):
            if not payload:
                raise EmptyResultError(f"No DENUE detail found for id {denue_id}.")
            return payload[0]
        if isinstance(payload, dict):
            return payload
        raise ApiRequestError(f"Unexpected detail payload for id {denue_id}: {type(payload)!r}")

    def normalize_entity(self, entity: str | None) -> str:
        """Normalize the entity/state code to two digits."""

        entity_code = str(entity or self.settings.default_entity).strip()
        if not entity_code:
            return self.settings.default_entity
        if len(entity_code) == 1 and entity_code.isdigit():
            return f"0{entity_code}"
        return entity_code

    def entity_name(self, entity: str | None) -> str | None:
        """Return the human-readable name for a configured entity code."""

        entities = self.settings.entities or {}
        return entities.get(self.normalize_entity(entity))

    def _get(self, path: str) -> Any:
        """Perform an HTTP GET and return JSON content or raise a clear error."""

        url = f"{self.settings.base_url}/{path}"
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ApiRequestError(f"DENUE request failed for {url}: {exc}") from exc

        try:
            payload = json.loads(response.content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiRequestError(f"DENUE returned non-JSON content for {url}.") from exc

        if isinstance(payload, dict) and any(key in payload for key in ("Message", "message", "error")):
            raise ApiRequestError(f"DENUE API error for {url}: {payload}")
        return payload
