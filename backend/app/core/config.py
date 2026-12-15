from __future__ import annotations

from functools import lru_cache

from pydantic import Field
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
    allowed_hosts: list[str] = ["localhost", "127.0.0.1", "testserver"]
    rate_limit_enabled: bool = True
    rate_limit_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_upload_max: int = Field(default=30, ge=1, le=1000)
    rate_limit_ai_max: int = Field(default=30, ge=1, le=1000)
    rate_limit_auth_max: int = Field(default=60, ge=1, le=1000)
    prescription_worker_enabled: bool = False
    prescription_worker_poll_seconds: float = Field(default=5.0, ge=1.0, le=300.0)
    prescription_worker_stale_seconds: int = Field(default=300, ge=30, le=3600)
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    auth_audience: str = "authenticated"
    auth_issuer: str = ""
    auth_jwks_cache_seconds: int = 600
    supabase_secret_key: str = ""
    storage_max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024, le=10 * 1024 * 1024)
    storage_signed_url_seconds: int = Field(default=120, ge=30, le=300)
    drugsetu_base_url: str = "https://api.drugsetu.in/v1"
    drugsetu_api_key: str = ""
    openfda_base_url: str = "https://api.fda.gov/drug"
    openfda_api_key: str = ""
    dailymed_base_url: str = "https://dailymed.nlm.nih.gov/dailymed/services/v2"
    ingestion_http_timeout_seconds: float = Field(default=10.0, ge=1.0, le=60.0)
    ocr_provider: str = "paddleocr"
    ocr_page_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    tesseract_cmd: str = ""
    groq_enabled: bool = False
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    model_signing_secret: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
