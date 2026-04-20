"""Normalization helpers for DENUE payloads."""

from __future__ import annotations

import re
from typing import Any

from denue_tool.models import DenueRecord

_BLANK_RE = re.compile(r"\s+")
_LOCATION_SPLIT_RE = re.compile(r"\s*,\s*")

_FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "denue_id": ("Id", "id", "ID", "id_establecimiento", "idesta"),
    "establishment_name": ("Nombre", "nom_estab", "nombre"),
    "razon_social": ("Razon_social", "raz_social", "razon_social"),
    "activity": (
        "Clase_actividad",
        "clase_actividad",
        "Nombre_act",
        "nom_act",
        "actividad",
    ),
    "stratum": ("Estrato", "estrato"),
    "road_type": ("Tipo_vialidad", "tipo_vial", "nom_vial", "tipo_vialidad"),
    "street": ("Calle", "vialidad", "calle"),
    "exterior_number": ("Num_Exterior", "num_ext", "numero_exterior"),
    "interior_number": ("Num_Interior", "num_int", "numero_interior"),
    "neighborhood": ("Colonia", "colonia", "asentamiento_humano"),
    "postal_code": ("CP", "codigo_postal", "cp"),
    "location_text": ("Ubicacion", "ubicacion"),
    "phone": ("Telefono", "telefono", "teléfono"),
    "email": ("Correo_e", "correo_e", "email", "correo"),
    "website": ("Sitio_internet", "sitio_internet", "www", "pagina_internet"),
    "establishment_type": ("Tipo", "tipo", "tipo_establecimiento"),
    "longitude": ("Longitud", "longitud", "lng"),
    "latitude": ("Latitud", "latitud", "lat"),
    "shopping_center": (
        "CentroComercial",
        "centro_comercial",
        "nom_corredor_industrial",
    ),
    "shopping_center_type": (
        "Tipo_CentroComercial",
        "tipo_centro_comercial",
        "tipo_corredor_industrial",
        "tipoCorredorIndustrial",
    ),
    "store_number": ("NumLocal", "num_local", "numero_local"),
    "locality": ("Localidad", "localidad"),
    "municipality": ("Municipio", "municipio"),
    "state": ("Entidad", "entidad", "estado"),
}


def normalize_text(value: Any) -> str | None:
    """Trim and collapse whitespace; return None for empty-like values."""

    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if text.lower() in {"null", "none", "nan", "s/n", "sn", "nd", "n/d"}:
        return None
    return _BLANK_RE.sub(" ", text)


def normalize_phone(value: Any) -> str | None:
    """Normalize phone text without reformatting digits."""

    text = normalize_text(value)
    if text is None:
        return None
    return re.sub(r"\s*[,;/]\s*", " / ", text)


def normalize_float(value: Any) -> float | None:
    """Return a float when possible, otherwise None."""

    text = normalize_text(value)
    if text is None:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def raw_value(payload: dict[str, Any], field_name: str) -> Any:
    """Return the first matching raw value from a set of aliases."""

    for alias in _FIELD_ALIASES[field_name]:
        if alias in payload:
            return payload[alias]
    return None


def split_location(location_text: str | None) -> tuple[str | None, str | None, str | None]:
    """Split DENUE's location text into locality, municipality, and state."""

    if not location_text:
        return None, None, None
    parts = [part for part in _LOCATION_SPLIT_RE.split(location_text) if part]
    if len(parts) >= 3:
        return parts[0], parts[1], parts[2]
    if len(parts) == 2:
        return parts[0], parts[0], parts[1]
    return parts[0], None, None


def normalize_record(payload: dict[str, Any]) -> DenueRecord:
    """Normalize a DENUE API object into a stable dataclass."""

    location_text = normalize_text(raw_value(payload, "location_text"))
    location_locality, location_municipality, location_state = split_location(location_text)
    phone = normalize_phone(raw_value(payload, "phone"))

    return DenueRecord(
        denue_id=normalize_text(raw_value(payload, "denue_id")),
        establishment_name=normalize_text(raw_value(payload, "establishment_name")),
        razon_social=normalize_text(raw_value(payload, "razon_social")),
        activity=normalize_text(raw_value(payload, "activity")),
        phone=phone,
        phone_available=phone is not None,
        phone_display=phone if phone is not None else "unavailable in DENUE",
        email=normalize_text(raw_value(payload, "email")),
        website=normalize_text(raw_value(payload, "website")),
        establishment_type=normalize_text(raw_value(payload, "establishment_type")),
        stratum=normalize_text(raw_value(payload, "stratum")),
        location_text=location_text,
        road_type=normalize_text(raw_value(payload, "road_type")),
        street=normalize_text(raw_value(payload, "street")),
        exterior_number=normalize_text(raw_value(payload, "exterior_number")),
        interior_number=normalize_text(raw_value(payload, "interior_number")),
        neighborhood=normalize_text(raw_value(payload, "neighborhood")),
        postal_code=normalize_text(raw_value(payload, "postal_code")),
        locality=normalize_text(raw_value(payload, "locality")) or location_locality,
        municipality=normalize_text(raw_value(payload, "municipality")) or location_municipality,
        state=normalize_text(raw_value(payload, "state")) or location_state,
        latitude=normalize_float(raw_value(payload, "latitude")),
        longitude=normalize_float(raw_value(payload, "longitude")),
        shopping_center=normalize_text(raw_value(payload, "shopping_center")),
        shopping_center_type=normalize_text(raw_value(payload, "shopping_center_type")),
        store_number=normalize_text(raw_value(payload, "store_number")),
        raw=dict(payload),
    )


def deduplicate_records(records: list[DenueRecord]) -> list[DenueRecord]:
    """Deduplicate records primarily by DENUE id, secondarily by stable fields."""

    seen: set[tuple[str, ...]] = set()
    deduped: list[DenueRecord] = []
    for record in records:
        key = dedupe_key(record)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(record)
    return deduped


def dedupe_key(record: DenueRecord) -> tuple[str, ...]:
    """Build a stable dedupe key from normalized identity fields."""

    if record.denue_id:
        return ("id", record.denue_id)
    return (
        "identity",
        record.establishment_name or "",
        record.razon_social or "",
        record.activity or "",
        record.street or "",
        record.exterior_number or "",
        record.postal_code or "",
        record.municipality or "",
        record.state or "",
    )


def municipality_matches(record: DenueRecord, municipality: str | None) -> bool:
    """Return True when the record matches the requested municipality."""

    target = normalize_text(municipality)
    if target is None:
        return True
    folded_target = target.casefold()
    candidates = [
        record.municipality,
        record.locality,
        normalize_text(record.raw.get("Municipio")),
        normalize_text(record.raw.get("Localidad")),
    ]
    return any(candidate and folded_target in candidate.casefold() for candidate in candidates)
