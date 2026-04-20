"""SQLite connection helpers and config loading for the local CRM."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
import sqlite3

from crm_tool.models import CrmSettings

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

DEFAULT_CONFIG_PATH = Path(".codex/config.toml")
DEFAULT_CRM_SETTINGS = CrmSettings()


def load_crm_settings(config_path: str | Path = DEFAULT_CONFIG_PATH) -> CrmSettings:
    """Load CRM settings from `.codex/config.toml` when available."""

    path = Path(config_path)
    if not path.exists() or tomllib is None:
        return CrmSettings()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    crm = raw.get("crm", {})
    return CrmSettings(
        db_path=str(crm.get("db_path", DEFAULT_CRM_SETTINGS.db_path)),
        sample_customers_csv=str(
            crm.get("sample_customers_csv", DEFAULT_CRM_SETTINGS.sample_customers_csv)
        ),
        sample_followups_csv=str(
            crm.get("sample_followups_csv", DEFAULT_CRM_SETTINGS.sample_followups_csv)
        ),
        sample_support_csv=str(
            crm.get("sample_support_csv", DEFAULT_CRM_SETTINGS.sample_support_csv)
        ),
        sample_businesses_json=str(
            crm.get("sample_businesses_json", DEFAULT_CRM_SETTINGS.sample_businesses_json)
        ),
        sample_quoted_csv=str(
            crm.get("sample_quoted_csv", DEFAULT_CRM_SETTINGS.sample_quoted_csv)
        ),
        sample_visited_csv=str(
            crm.get("sample_visited_csv", DEFAULT_CRM_SETTINGS.sample_visited_csv)
        ),
    )


def resolve_db_path(
    db_path: str | Path | None = None,
    *,
    config_path: str | Path = DEFAULT_CONFIG_PATH,
) -> Path:
    """Resolve the SQLite file path used by the CRM."""

    if db_path is not None:
        return Path(db_path)
    settings = load_crm_settings(config_path)
    return Path(settings.db_path)


def connect_db(
    db_path: str | Path | None = None,
    *,
    config_path: str | Path = DEFAULT_CONFIG_PATH,
) -> sqlite3.Connection:
    """Open a SQLite connection configured for local CRM usage."""

    path = resolve_db_path(db_path, config_path=config_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


@contextmanager
def transaction(connection: sqlite3.Connection):
    """Wrap a sequence of DB operations in a transaction."""

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
