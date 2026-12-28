"""Centralized application settings."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "AirSense BiH"
    app_env: str = "development"
    log_level: str = "INFO"

    postgres_db: str = "airsense"
    postgres_user: str = "airsense"
    postgres_password: SecretStr
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5433, ge=1, le=65535)

    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)

    http_timeout_seconds: float = Field(default=30, gt=0)
    http_max_retries: int = Field(default=3, ge=0)
    http_retry_backoff_seconds: float = Field(default=2, ge=0)

    openaq_api_key: SecretStr = SecretStr("")

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def database_url(self) -> URL:
        """Construct a PostgreSQL connection URL."""
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
