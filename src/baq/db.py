"""Database schema and connection helpers."""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from baq.config import Settings


def get_engine(settings: Settings | None = None) -> Engine:
    """Create a SQLAlchemy engine from application settings."""
    return create_engine((settings or Settings()).database_url, pool_pre_ping=True)


def initialize(engine: Engine) -> None:
    """Create durable raw and audit tables if they do not exist."""
    statements = [
        "CREATE EXTENSION IF NOT EXISTS postgis",
        "CREATE TABLE IF NOT EXISTS raw_crashes (record_hash text PRIMARY KEY, payload jsonb NOT NULL, fecha_accidente timestamptz, loaded_at timestamptz NOT NULL DEFAULT now())",
        "CREATE INDEX IF NOT EXISTS raw_crashes_fecha_idx ON raw_crashes(fecha_accidente)",
        "CREATE TABLE IF NOT EXISTS cleaned_crashes (record_hash text PRIMARY KEY REFERENCES raw_crashes(record_hash), accident_at timestamptz, hour integer, time_block text, severity text, severity_ordinal integer, severity_weight double precision, crash_count double precision, address text, latitude double precision, longitude double precision, geocode_confidence text, geocode_failure_reason text)",
        "CREATE TABLE IF NOT EXISTS load_audit (id bigserial PRIMARY KEY, started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz, watermark timestamptz, rows_fetched integer NOT NULL DEFAULT 0, rows_upserted integer NOT NULL DEFAULT 0, status text NOT NULL DEFAULT 'running', error text)",
        "CREATE TABLE IF NOT EXISTS optimization_runs (id bigserial PRIMARY KEY, parameters jsonb NOT NULL, objective double precision, lp_bound double precision, integrality_gap double precision, solve_seconds double precision, git_sha text, created_at timestamptz NOT NULL DEFAULT now(), result jsonb)",
    ]
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))

