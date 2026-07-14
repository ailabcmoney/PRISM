"""Validated runtime settings for PRISM backend processes."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Immutable settings loaded from PRISM-prefixed environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="PRISM_",
        env_file=".env",
        extra="ignore",
        frozen=True,
    )

    database_url: str = "postgresql+psycopg://prism:prism@localhost:5432/prism"
    object_store_root: Path = Path(".local/prism-artifacts")
    cors_origins: tuple[str, ...] = (
        "http://localhost:3000",
        "http://localhost:5173",
    )
    sse_poll_interval_ms: int = Field(default=250, ge=10)
    sse_heartbeat_ms: int = Field(default=15_000, ge=1_000)
    worker_lease_ms: int = Field(default=30_000, ge=1_000)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-local immutable settings instance."""

    return Settings()
