"""SQLAlchemy declarative base and shared PostgreSQL-compatible column types."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, Float, Integer, MetaData
from sqlalchemy.dialects.postgresql import DOUBLE_PRECISION, JSONB
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# Portable column variants: PostgreSQL uses native JSONB / DOUBLE PRECISION / BIGINT,
# while SQLite in-memory tests fall back to JSON / FLOAT / INTEGER (for autoincrement PK).
JSONBType = JSON().with_variant(JSONB(), "postgresql")
DoublePrecision = Float().with_variant(DOUBLE_PRECISION(), "postgresql")
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")


def utc_now() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)  # noqa: UP017 (Python 3.10 compatibility)


class Base(DeclarativeBase):
    """Declarative base for all ConstructSafe AI ORM models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
