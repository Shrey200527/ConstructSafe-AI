"""Initialize the ConstructSafe AI database schema (development only).

Creates every table defined in ``backend.app.db.models`` via SQLAlchemy
``Base.metadata.create_all``. The operation is idempotent and
non-destructive: existing tables and data are never dropped or altered.

Migration strategy: versioned SQL files under ``backend/migrations/`` are
the production schema path (idempotent ``CREATE TABLE IF NOT EXISTS``
statements, safe to re-run, non-destructive). This script is a
development/bootstrap convenience only — it uses ``create_all`` and does
not track applied migrations. Do NOT use it against production databases;
apply the SQL migration files there instead (see docs/backend-setup.md).

For local development, run this once (or any time) before starting the
backend against a fresh database:

    python backend/scripts/init_db.py

Requires DATABASE_URL (or the default in backend/app/core/config.py) to
point at a reachable database.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import create_engine, inspect, text

import backend.app.db.models  # noqa: F401  (import registers all models)
from backend.app.db.base import Base
from backend.app.db.config import build_engine_kwargs, get_database_url

# Additive columns introduced after the baseline schema. `create_all` never
# ALTERs existing tables, so databases created before these columns existed
# must be upgraded explicitly (equivalent to the versioned SQL migrations in
# backend/migrations/, which remain the production path).
ADDITIVE_COLUMNS: tuple[tuple[str, str, str], ...] = (
    # (table_name, column_name, column_ddl)
    ("processing_jobs", "analysis_metadata", "JSON"),
)


def _ensure_additive_columns(engine) -> list[str]:
    """Add missing additive columns to existing tables. Returns applied changes."""
    applied: list[str] = []
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table_name, column_name, column_ddl in ADDITIVE_COLUMNS:
            if table_name not in inspector.get_table_names():
                continue
            existing = {col["name"] for col in inspector.get_columns(table_name)}
            if column_name in existing:
                continue
            conn.execute(
                text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_ddl}")
            )
            applied.append(f"{table_name}.{column_name}")
    return applied


def main() -> int:
    """Create all missing tables, apply additive columns, and report the schema."""
    engine = create_engine(get_database_url(), **build_engine_kwargs())
    try:
        table_names = sorted(Base.metadata.tables)
        Base.metadata.create_all(engine)
        additive = _ensure_additive_columns(engine)
        suffix = (
            f"; additive columns ensured: {', '.join(additive)}"
            if additive
            else ""
        )
        print(
            f"Database schema ensured: {len(table_names)} table(s) "
            f"({', '.join(table_names)}){suffix}."
        )
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
