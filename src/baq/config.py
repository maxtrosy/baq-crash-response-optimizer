"""Typed application settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment and optional .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://baq:baq@localhost:5432/baq"
    socrata_app_token: str | None = None
    fatal_weight: float = 10.0
    injury_weight: float = 3.0
    damage_weight: float = 1.0
    geocode_min_share: float = 0.75
    osm_place: str = "Barranquilla, Atlantico, Colombia"

