"""Application settings.

All configuration comes from environment variables (or a local `.env` file).
Nothing else in the app reads `os.environ` directly: import `get_settings()` instead.
"""

from functools import lru_cache
from typing import Literal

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

    @property
    def docs_enabled(self) -> bool:
        return self.environment != "production"


@lru_cache
def get_settings() -> Settings:
    """Cached so the environment is read once. Tests set env vars before the first call."""
    return Settings()
