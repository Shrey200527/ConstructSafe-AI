"""Application and local development settings for ConstructSafe AI backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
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
    report_storage_dir: Path = Path("data/processed/reports")
    max_video_upload_size_bytes: int = 104_857_600  # 100 MiB

    # Shared cloud object storage (default: local disk for offline dev/tests)
    storage_backend: Literal["local", "neon"] = "local"
    neon_storage_bucket: str | None = None
    aws_endpoint_url_s3: str | None = None
    aws_region: str = "ap-southeast-1"
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    storage_presigned_url_expires_sec: int = 3600

    # Worker authentication (required for POST /jobs/{id}/status and /results)
    worker_api_token: str | None = None

    # Temporary demo bypass (disabled by default; strictly forbidden in production)
    demo_mode: bool = False

    # JWT Access Token settings (browser/user authentication)
    jwt_secret_key: str | None = None
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30

    # Background worker and AI pipeline settings
    worker_poll_interval_sec: float = 2.0
    worker_output_dir: Path = Path("data/processed/jobs")
    # A RUNNING job with no updated_at heartbeat for this long is considered
    # stale (e.g. worker crash) and re-queued. Must exceed the longest
    # single inference stage; the worker heartbeats during inference.
    worker_stale_job_timeout_sec: float = 1800.0
    worker_heartbeat_interval_sec: float = 15.0
    ai_model_weights: Path | None = None
    ai_frame_stride: int = 1
    ai_confidence: float = 0.25
    ai_image_size: int = 640
    ai_device: str | None = None

    @model_validator(mode="after")
    def _reject_demo_mode_in_production(self) -> Settings:
        if self.demo_mode and self.app_env == "production":
            raise ValueError("DEMO_MODE cannot be enabled when APP_ENV is 'production'.")
        return self

    def resolve_path(self, path: Path) -> Path:
        """Resolve a configured relative path against the repository root."""
        return path if path.is_absolute() else REPO_ROOT / path


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()


settings = get_settings()
