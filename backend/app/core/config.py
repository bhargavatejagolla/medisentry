from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./medisentry.db"
    migration_database_url: str = ""
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    auth_audience: str = "authenticated"
    auth_issuer: str = ""
    auth_jwks_cache_seconds: int = 600


@lru_cache
def get_settings() -> Settings:
    return Settings()
