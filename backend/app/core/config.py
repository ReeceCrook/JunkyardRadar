"""Application settings, loaded from environment variables (and `.env` in dev).

Every tunable lives here so the rest of the code never reads `os.environ` directly.
"""

from functools import lru_cache
from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-insecure-secret-change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    app_name: str = "Junkyard Radar"

    database_url: str = "postgresql+psycopg://radar:radar@localhost:5432/radar"
    redis_url: str = "redis://localhost:6379/0"

    # Comma-separated list in the env var, e.g. "http://localhost:5173,http://127.0.0.1:5173"
    cors_origins: str = "http://localhost:5173"

    # --- Auth ---------------------------------------------------------------------------
    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30
    # Secure cookies are only sent over HTTPS, so they must be off for http://localhost.
    cookie_secure: bool = False

    # --- Ingestion ------------------------------------------------------------------------
    ingest_interval_seconds: int = 900
    # Refuse a feed smaller than this fraction of currently active vehicles…
    ingest_guard_min_ratio: float = 0.5
    # …but only once a yard has at least this many active (small yards swing a lot).
    ingest_guard_min_active: int = 20
    # A tripped guard is accepted once this many consecutive runs have tripped it: a drop
    # that persists (~45 min at the default interval) is real, not a source hiccup.
    ingest_guard_confirm_runs: int = 3

    # --- Alerts -----------------------------------------------------------------------------
    # How often beat sweeps for unmatched cars/parts and unsent emails. Ingestion also
    # triggers a sweep, so this mostly bounds the delay after a wanted-list edit.
    alert_interval_seconds: int = 60
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    smtp_timeout_seconds: float = 15
    email_from: str = "Junkyard Radar <alerts@junkyard-radar.example>"
    # Stop retrying an email after the server has refused it this many times.
    email_max_attempts: int = 5
    # Base URL for links in emails.
    frontend_url: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _refuse_insecure_prod(self) -> Self:
        # Fail fast at startup rather than silently signing prod tokens with a known key.
        if self.env == "prod" and (self.jwt_secret == DEV_JWT_SECRET or not self.cookie_secure):
            raise ValueError("In prod, JWT_SECRET must be set and COOKIE_SECURE must be true")
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached so settings are parsed once; tests can call `get_settings.cache_clear()`."""
    return Settings()
