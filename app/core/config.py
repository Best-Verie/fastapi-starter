"""Application settings.

All configuration comes from environment variables (or a local `.env` file).
Nothing else in the app reads `os.environ` directly: import `get_settings()` instead.
"""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "test", "staging", "production"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Tickets API"
    environment: Environment = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_v1_prefix: str = "/api/v1"

    # JSON list in the environment, e.g. CORS_ORIGINS='["http://localhost:5173"]'
    cors_origins: list[str] = ["http://localhost:5173"]

    # SQLAlchemy URL. The default matches compose.yaml; override it in .env.
    database_url: str = "postgresql+psycopg://tickets:tickets@localhost:5432/tickets"
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_echo: bool = False

    # Auth. JWT_SECRET_KEY has no default on purpose: the app refuses to start without it.
    # Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_issuer: str = "fastapi-starter"
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 14
    refresh_cookie_name: str = "refresh_token"
    # Must be true anywhere served over HTTPS. Set false only for plain-HTTP local dev.
    refresh_cookie_secure: bool = True

    # Brute-force protection for /auth/login (per email + client IP, in-process memory).
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    @property
    def docs_enabled(self) -> bool:
        return self.environment != "production"

    @property
    def refresh_cookie_path(self) -> str:
        # The browser sends the refresh cookie to the auth endpoints only.
        return f"{self.api_v1_prefix}/auth"


@lru_cache
def get_settings() -> Settings:
    """Cached so the environment is read once. Tests set env vars before the first call."""
    return Settings()  # required fields (JWT_SECRET_KEY) come from the environment
