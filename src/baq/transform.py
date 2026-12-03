"""Raw record normalization and severity weighting."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from baq.config import Settings
from baq.risk.model import time_block


def parse_hour(value: str | None) -> int | None:
    """Parse source values such as 01:30:00:am into hour-of-day."""
    if not value:
        return None
    try:
        normalized = value.strip().lower().replace(":am", " am").replace(":pm", " pm")
        return datetime.strptime(normalized, "%I:%M:%S %p").hour
    except ValueError:
        try:
            return datetime.strptime(value.strip(), "%H:%M:%S").hour
        except ValueError:
            return None


def normalize_record(record: dict[str, Any], settings: Settings | None = None) -> dict[str, Any]:
    """Normalize a raw Socrata row without discarding its source fields."""
    config = settings or Settings()
    severity = str(record.get("gravedad_accidente", "")).strip().casefold()
    if "muert" in severity or "fatal" in severity:
        label, ordinal, weight = "fatal", 3, config.fatal_weight
    elif "herid" in severity or "lesion" in severity:
        label, ordinal, weight = "injury", 2, config.injury_weight
    elif "daño" in severity or "dano" in severity or "solo" in severity:
        label, ordinal, weight = "damage_only", 1, config.damage_weight
    else:
        label, ordinal, weight = "unknown", 0, 0.0
    try:
        crash_count = max(float(record.get("cantidad_accidentes") or 1), 0.0)
    except (TypeError, ValueError):
        crash_count = 1.0
    hour = parse_hour(record.get("hora_accidente"))
    date = record.get("fecha_accidente")
    return {**record, "severity": label, "severity_ordinal": ordinal, "severity_weight": weight,
            "crash_count": crash_count, "weighted_crash_count": weight * crash_count,
            "hour": hour, "time_block": time_block(hour) if hour is not None else None,
            "accident_date": date, "address": record.get("sitio_exacto_accidente")}


def geocoded_share(records: list[dict[str, Any]]) -> float:
    """Return fraction of records with coordinates, or zero for an empty input."""
    return sum(r.get("latitude") is not None and r.get("longitude") is not None for r in records) / len(records) if records else 0.0
