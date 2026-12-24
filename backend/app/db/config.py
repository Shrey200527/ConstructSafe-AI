"""Database configuration helpers (no models, migrations, or active sessions yet)."""

from __future__ import annotations

from typing import Any

from ..core.config import Settings, settings


def is_sqlite_url(database_url: str) -> bool:
    """Return True when the configured URL targets SQLite."""
    return database_url.lower().startswith("sqlite:")


def build_engine_kwargs(app_settings: Settings = settings) -> dict[str, Any]:
    """Build SQLAlchemy engine options from settings without opening a connection."""
    kwargs: dict[str, Any] = {
        "echo": app_settings.db_echo,
        "pool_pre_ping": True,
    }
    if is_sqlite_url(app_settings.database_url):
        kwargs["connect_args"] = {"check_same_thread": False}
    return kwargs


def get_database_url(app_settings: Settings = settings) -> str:
    """Return the configured SQLAlchemy database URL."""
    return app_settings.database_url
