"""Database configuration helpers (no models, migrations, or active sessions yet)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy.engine import make_url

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
    """Return the configured SQLAlchemy database URL.

    Relative SQLite file paths are resolved against the repository root so CLI
    scripts run from `backend/` and the server run from repo root always share
    the same database file.
    """
    raw_url = app_settings.database_url
    if not is_sqlite_url(raw_url):
        return raw_url

    parsed = make_url(raw_url)
    db_path = parsed.database
    if not db_path or db_path == ":memory:" or db_path.startswith("file:"):
        return raw_url

    candidate = Path(db_path)
    if candidate.is_absolute():
        return raw_url

    resolved = app_settings.resolve_path(candidate).resolve()
    return parsed.set(database=resolved.as_posix()).render_as_string(hide_password=False)
