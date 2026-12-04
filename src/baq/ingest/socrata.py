"""Paginated and idempotent Socrata extraction."""

from __future__ import annotations

import hashlib
import json
import random
import time
from datetime import datetime
from typing import Any

import httpx
import structlog
from sqlalchemy import text
from sqlalchemy.engine import Engine

from baq.config import Settings
from baq.db import initialize

logger = structlog.get_logger(__name__)

ENDPOINT = "https://www.datos.gov.co/resource/yb9r-2dsi.json"


def record_hash(record: dict[str, Any]) -> str:
    """Return a stable hash of a Socrata record's canonical JSON."""
    canonical = json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def fetch_pages(
    client: httpx.Client, *, start: str | None = None, page_size: int = 5000, max_retries: int = 5
) -> list[dict[str, Any]]:
    """Fetch all rows after an optional ISO timestamp, with bounded retries."""
    rows: list[dict[str, Any]] = []
    offset = 0
    while True:
        params: dict[str, str | int] = {"$limit": page_size, "$offset": offset, "$order": "fecha_accidente"}
        if start:
            params["$where"] = f"fecha_accidente >= '{start}'"
        for attempt in range(max_retries):
            try:
                response = client.get(ENDPOINT, params=params)
                response.raise_for_status()
                page = response.json()
                break
            except (httpx.HTTPError, ValueError) as exc:
                if attempt + 1 == max_retries:
                    raise
                logger.warning("socrata_page_retry", offset=offset, attempt=attempt + 1,
                               error=str(exc))
                time.sleep(min(2**attempt + random.random(), 30))
        if not page:
            break
        rows.extend(page)
        offset += len(page)
        if len(page) < page_size:
            break
    return rows


def ingest(engine: Engine, settings: Settings | None = None, *, page_size: int = 5000) -> dict[str, int]:
    """Incrementally load source records and persist an audit record."""
    config = settings or Settings()
    initialize(engine)
    headers = {"X-App-Token": config.socrata_app_token} if config.socrata_app_token else {}
    with engine.begin() as conn:
        audit_id: int = conn.execute(text("INSERT INTO load_audit DEFAULT VALUES RETURNING id")).scalar_one()
        last: object = conn.execute(text("SELECT max(fecha_accidente) FROM raw_crashes")).scalar_one()
    watermark = last.isoformat() if isinstance(last, datetime) else None
    try:
        with httpx.Client(timeout=60, headers=headers) as client:
            rows = fetch_pages(client, start=watermark, page_size=page_size)
        values = [{"hash": record_hash(row), "payload": json.dumps(row), "date": row.get("fecha_accidente")} for row in rows]
        upserted = 0
        with engine.begin() as conn:
            if values:
                result = conn.execute(text("""INSERT INTO raw_crashes(record_hash,payload,fecha_accidente)
                    VALUES (:hash, CAST(:payload AS jsonb), CAST(:date AS timestamptz))
                    ON CONFLICT (record_hash) DO NOTHING"""), values)
                upserted = max(result.rowcount or 0, 0)
            conn.execute(text("""UPDATE load_audit SET finished_at=now(), watermark=CAST(:watermark AS timestamptz),
                rows_fetched=:fetched, rows_upserted=:upserted, status='succeeded' WHERE id=:id"""),
                {"watermark": max((row.get("fecha_accidente", "") for row in rows), default=watermark),
                 "fetched": len(rows), "upserted": upserted, "id": audit_id})
        logger.info("socrata_ingest_complete", fetched=len(rows), upserted=upserted,
                    watermark=watermark)
        return {"fetched": len(rows), "upserted": upserted}
    except Exception as exc:
        with engine.begin() as conn:
            conn.execute(text("UPDATE load_audit SET finished_at=now(), status='failed', error=:error WHERE id=:id"),
                         {"error": str(exc)[:2000], "id": audit_id})
        raise
