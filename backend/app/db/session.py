"""Lazy SQLAlchemy engine and session management.

Importing this module does NOT open a database connection or require PostgreSQL
to be running. Engine creation is deferred until `get_engine()` or `get_db()`
is explicitly called.
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from ..core.config import Settings
from .config import build_engine_kwargs, get_database_url

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def create_db_engine(app_settings: Settings | None = None) -> Engine:
    """Create a new SQLAlchemy Engine from application settings."""
    if app_settings is None:
        return create_engine(get_database_url(), **build_engine_kwargs())
    return create_engine(
        get_database_url(app_settings),
        **build_engine_kwargs(app_settings),
    )


def get_engine() -> Engine:
    """Return the lazily initialized process-wide SQLAlchemy Engine."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the lazily initialized SQLAlchemy sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session (for future FastAPI dependency injection)."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def dispose_engine() -> None:
    """Dispose the cached engine and reset session factory state."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
