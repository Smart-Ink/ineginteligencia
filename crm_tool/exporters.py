"""CSV and JSON exporters for CRM entities and report rows."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable


def export_rows_json(rows: Iterable[dict], destination: str | Path) -> Path:
    """Write report rows as JSON."""

    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = list(rows)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_rows_csv(rows: Iterable[dict], destination: str | Path) -> Path:
    """Write report rows as CSV."""

    materialized = list(rows)
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames: list[str] = []
    for row in materialized:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in materialized:
            writer.writerow(row)
    return path
