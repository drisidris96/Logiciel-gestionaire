"""Application configuration for SMART GESTION local server."""


from __future__ import annotations
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Typed environment settings with Algeria / DZD offline-first defaults."""

    app_name: str = "SMART GESTION"
    app_version: str = "1.0.0"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    default_timezone: str = "Africa/Algiers"
    default_currency: str = "DZD"
    default_currency_symbol: str = "دج"
    default_language: str = "ar"
    supported_languages: tuple[str, ...] = ("ar", "fr", "en")

    database_url: str = (
        "postgresql+psycopg://smartgestion:smartgestion_local_2026@localhost:5432/smart_gestion"
    )

    secret_key: str = "smart-gestion-local-lan-signing-key-change-in-production-2026"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 720
    cors_allow_all_lan: bool = True

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV_PATH), ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
