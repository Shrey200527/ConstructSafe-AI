"""Shared Pydantic types and provisional summary schemas."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from pydantic import BaseModel, PlainSerializer


def _serialize_utc_iso(value: datetime | None) -> str | None:
    """Serialize datetimes as UTC ISO 8601 strings ending with `Z`."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)  # noqa: UP017 (Python 3.10 compatibility)
    else:
        value = value.astimezone(timezone.utc)  # noqa: UP017 (Python 3.10 compatibility)
    return value.isoformat().replace("+00:00", "Z")


UTCDatetime = Annotated[datetime, PlainSerializer(_serialize_utc_iso, return_type=str)]


class SafetyScoreSummary(BaseModel):
    """[PROVISIONAL] Compact view of a persisted SafetyScore row."""

    score: float | None
    status: str
    score_version: str


class ResultSummary(BaseModel):
    """[PROVISIONAL] Summary derived strictly from persisted DB rows (no invented values)."""

    confirmed_incident_count: int
    safety_score: SafetyScoreSummary | None = None
    # Populated only when a single RiskAssessment row exists for the scope;
    # multi-zone rollup rules remain pending Member 2 confirmation.
    risk_status: str | None = None
