"""Local SQLite CRM helpers layered on top of DENUE discovery."""

from crm_tool.db import CrmSettings, connect_db, load_crm_settings, resolve_db_path
from crm_tool.models import (
    BusinessDetail,
    BusinessProductRecord,
    BusinessQuery,
    BusinessRecord,
    InteractionRecord,
    ProductRecord,
    TagRecord,
)
from crm_tool.repository import CrmRepository
from crm_tool.services import CrmService

__all__ = [
    "BusinessDetail",
    "BusinessProductRecord",
    "BusinessQuery",
    "BusinessRecord",
    "CrmRepository",
    "CrmService",
    "CrmSettings",
    "InteractionRecord",
    "ProductRecord",
    "TagRecord",
    "connect_db",
    "load_crm_settings",
    "resolve_db_path",
]
