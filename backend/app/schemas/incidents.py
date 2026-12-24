"""Pydantic schemas for read-only incident retrieval API responses (DRAFT contract)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import BaseModel

from .common import UTCDatetime


class IncidentResponse(BaseModel):
    """Stored confirmed incident payload (excludes internal storage paths and FKs)."""

    # Canonical backend UUID (distinct from Member 2's temporary `source_incident_id`).
    incident_id: UUID
    # [PROVISIONAL] Retains Member 2's temporary `incident_id` (`INC-...`).
    source_incident_id: str | None = None
    video_id: UUID
    job_id: UUID | None = None
    zone_id: str | None = None
    # Opaque unique occurrence key from Member 2; never parsed by backend.
    event_key: str
    event_type: str
    track_id: str | None = None
    start_timestamp_sec: float
    confirmed_timestamp_sec: float
    duration_sec: float
    severity: str
    confidence: float
    evidence_frame_index: int | None = None
    explanation: str
    factors: dict[str, Any]
    # [PROVISIONAL] Engine eligibility flag kept separate from workflow lifecycle `status`.
    confirmation_status: str
    # Initial value from Member 2 is "OPEN"; further transitions remain [PROVISIONAL].
    status: str
    created_at: UTCDatetime
    updated_at: UTCDatetime


class IncidentListResponse(BaseModel):
    """Paginated response wrapper for `GET /api/v1/incidents` (DRAFT)."""

    items: list[IncidentResponse]
    total: int
    limit: int
    offset: int
