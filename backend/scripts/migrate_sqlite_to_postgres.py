"""Idempotent FK-ordered migration script: SQLite -> Neon PostgreSQL (or SQLite target).

Reads the source SQLite database strictly in read-only mode (never modifies or
deletes it) and inserts records into the target database inside a single
transaction using `ON CONFLICT DO NOTHING` so re-running is safe. On
PostgreSQL, synchronizes `public.detections`'s ID sequence inside the same
transaction before committing. Verifies exact row-count parity per table.

Usage (from repo root, reading target from DATABASE_URL env var):
    python backend/scripts/migrate_sqlite_to_postgres.py --source constructsafe_dev.db
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.models import (  # noqa: E402
    Detection,
    Incident,
    ProcessingJob,
    Report,
    RiskAssessment,
    SafetyScore,
    User,
    Video,
    Zone,
)

# Strict foreign-key dependency order.
MIGRATION_MODELS: tuple[type[Any], ...] = (
    User,
    Video,
    Zone,
    ProcessingJob,
    Detection,
    Incident,
    RiskAssessment,
    SafetyScore,
    Report,
)

DETECTIONS_SEQ_SYNC_SQL = (
    "SELECT setval("
    "pg_get_serial_sequence('public.detections', 'id'), "
    "COALESCE((SELECT MAX(id) FROM public.detections), 1), "
    "(SELECT EXISTS(SELECT 1 FROM public.detections))"
    ")"
)


def build_readonly_sqlite_url(source_path: Path) -> str:
    """Build a Windows-safe SQLAlchemy read-only SQLite URI URL."""
    resolved = source_path.resolve()
    return f"sqlite:///file:{resolved.as_posix()}?mode=ro&uri=true"


def resolve_target_url(target_arg: str | None) -> str:
    """Resolve migration target URL from explicit arg or `DATABASE_URL` env var."""
    candidate = (target_arg or "").strip() or os.environ.get("DATABASE_URL", "").strip()
    if not candidate:
        raise ValueError(
            "Target database URL is required via --target or the DATABASE_URL environment variable."
        )
    return candidate


def describe_target_url_safely(database_url: str) -> str:
    """Return a redacted summary of a database URL without credentials."""
    parsed = make_url(database_url)
    if parsed.drivername.startswith("sqlite"):
        return f"{parsed.drivername} (local file)"
    return f"{parsed.drivername}://{parsed.host or '<unknown>'}/{parsed.database or '<unknown>'}"


def sync_detections_sequence(dst_db: Session, dialect_name: str) -> int | None:
    """Synchronize PostgreSQL `detections.id` sequence with current MAX(id).

    Returns the sequence value returned by `setval` on PostgreSQL, or `None`
    for non-PostgreSQL dialects.
    """
    if dialect_name != "postgresql":
        return None
    result = dst_db.execute(text(DETECTIONS_SEQ_SYNC_SQL)).scalar_one()
    return int(result)


def _source_engine_kwargs(source_url: str) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"future": True}
    if source_url.lower().startswith("sqlite:") and "uri=true" in source_url.lower():
        kwargs["connect_args"] = {"uri": True}
    return kwargs


def migrate_database(
    *,
    source_url: str,
    target_url: str,
    batch_size: int = 500,
    create_target_schema: bool = False,
) -> dict[str, dict[str, int]]:
    """Copy all rows from `source_url` to `target_url` in one transaction.

    Rolls back the entire target transaction if any table copy or PostgreSQL
    sequence synchronization step fails.
    """
    src_engine = create_engine(source_url, **_source_engine_kwargs(source_url))
    dst_engine = create_engine(target_url, future=True, pool_pre_ping=True)

    if create_target_schema:
        Base.metadata.create_all(dst_engine)

    dialect_name = dst_engine.dialect.name
    insert_fn = pg_insert if dialect_name == "postgresql" else sqlite_insert

    report: dict[str, dict[str, int]] = {}
    try:
        with Session(src_engine) as src_db, Session(dst_engine) as dst_db:
            pending_stats: list[tuple[Any, int, int]] = []
            try:
                for model in MIGRATION_MODELS:
                    table = model.__table__
                    src_count = int(src_db.execute(select(func.count()).select_from(table)).scalar_one())

                    rows = src_db.execute(select(table)).mappings().all()
                    inserted_batches = 0
                    for start in range(0, len(rows), batch_size):
                        chunk = [dict(row) for row in rows[start : start + batch_size]]
                        if not chunk:
                            continue
                        stmt = insert_fn(table).values(chunk).on_conflict_do_nothing()
                        dst_db.execute(stmt)
                        inserted_batches += 1
                    pending_stats.append((table, src_count, inserted_batches))

                sync_detections_sequence(dst_db, dialect_name)
                dst_db.commit()
            except Exception:
                dst_db.rollback()
                raise

            for table, src_count, inserted_batches in pending_stats:
                dst_count = int(dst_db.execute(select(func.count()).select_from(table)).scalar_one())
                report[table.name] = {
                    "source": src_count,
                    "target": dst_count,
                    "matches": int(src_count == dst_count),
                    "batches": inserted_batches,
                }
    finally:
        src_engine.dispose()
        dst_engine.dispose()

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Copy ConstructSafe AI SQLite data to PostgreSQL idempotently.")
    parser.add_argument("--source", required=True, help="Path to source SQLite DB file (read-only).")
    parser.add_argument(
        "--target",
        default=None,
        help="Target SQLAlchemy DATABASE_URL (defaults to DATABASE_URL environment variable).",
    )
    parser.add_argument("--batch-size", type=int, default=500, help="Insert batch size (default: 500).")
    parser.add_argument(
        "--create-schema",
        action="store_true",
        help="Run Base.metadata.create_all on target before copying (useful for disposable tests).",
    )
    args = parser.parse_args()

    source_path = Path(args.source).resolve()
    if not source_path.is_file():
        print(f"ERROR: Source SQLite database not found: {source_path}", file=sys.stderr)
        return 1

    try:
        target_url = resolve_target_url(args.target)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    source_url = build_readonly_sqlite_url(source_path)
    print(f"Migrating read-only SQLite source -> {describe_target_url_safely(target_url)}")
    report = migrate_database(
        source_url=source_url,
        target_url=target_url,
        batch_size=args.batch_size,
        create_target_schema=args.create_schema,
    )

    mismatches = 0
    print("=== MIGRATION ROW-COUNT PARITY ===")
    for table_name, counts in report.items():
        status = "OK" if counts["matches"] else "MISMATCH"
        if not counts["matches"]:
            mismatches += 1
        print(f"  {table_name:20s} source={counts['source']:6d} target={counts['target']:6d} [{status}]")
    return 0 if mismatches == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
