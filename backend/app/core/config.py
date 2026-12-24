"""Application and local development settings for ConstructSafe AI backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed configuration loaded from environment variables and root `.env`."""

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application metadata
    app_name: str = "ConstructSafe AI"
    app_description: str = "Construction Site Safety Intelligence API"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"

    # Server
    host: str = "127.0.0.1"
    port: int = 8000

    # CORS
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ]
    )

    # Database configuration (connection layer not initialized yet)
    database_url: str = (
        "postgresql+psycopg://postgres:CHANGE_ME@localhost:5432/constructsafe"
    )
    db_echo: bool = False

    # Storage paths (reserved for future video/evidence ingestion work)
    data_dir: Path = Path("data")
    video_upload_dir: Path = Path("data/raw/uploads")
    evidence_storage_dir: Path = Path("data/processed/evidence")
    max_video_upload_size_bytes: int = 104_857_600  # 100 MiB

    def resolve_path(self, path: Path) -> Path:
        """Resolve a configured relative path against the repository root."""
        return path if path.is_absolute() else REPO_ROOT / path


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
