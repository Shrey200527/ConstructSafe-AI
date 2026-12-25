"""Read-only incident retrieval API router (DRAFT contract — pending team review)."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.auth import require_roles
from ...core.errors import AppAPIError
from ...db.models import Incident
from ...db.session import get_db
from ...schemas.incidents import IncidentListResponse, IncidentResponse

router = APIRouter(prefix="/incidents", tags=["incidents"])

SeverityFilter = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]

DEFAULT_INCIDENT_LIMIT = 20
MAX_INCIDENT_LIMIT = 100


def _to_incident_response(incident: Incident) -> IncidentResponse:
    """Map an ORM Incident row to its public response without internal paths."""
    return IncidentResponse(
        incident_id=incident.id,
        source_incident_id=incident.source_incident_id,
        video_id=incident.video_id,
        job_id=incident.job_id,
        zone_id=incident.zone_id,
        event_key=incident.event_key,
        event_type=incident.event_type,
        track_id=incident.track_id,
        start_timestamp_sec=incident.start_timestamp_sec,
        confirmed_timestamp_sec=incident.confirmed_timestamp_sec,
        duration_sec=incident.duration_sec,
        severity=incident.severity,
        confidence=incident.confidence,
        evidence_frame_index=incident.evidence_frame_index,
        explanation=incident.explanation,
        factors=incident.factors,
        confirmation_status=incident.confirmation_status,
        status=incident.status,
        created_at=incident.created_at,
        updated_at=incident.updated_at,
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=IncidentListResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def list_incidents(
    db: Annotated[Session, Depends(get_db)],
    video_id: Annotated[UUID | None, Query()] = None,
    job_id: Annotated[UUID | None, Query()] = None,
    severity: Annotated[SeverityFilter | None, Query()] = None,
    event_type: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    status_filter: Annotated[
        str | None,
        Query(alias="status", min_length=1, max_length=32),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=MAX_INCIDENT_LIMIT),
    ] = DEFAULT_INCIDENT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> IncidentListResponse:
    """Return a paginated, deterministically ordered list of confirmed incidents."""
    filters = [Incident.confirmation_status == "CONFIRMED"]

    if video_id is not None:
        filters.append(Incident.video_id == video_id)
    if job_id is not None:
        filters.append(Incident.job_id == job_id)
    if severity is not None:
        filters.append(Incident.severity == severity)
    if event_type is not None:
        filters.append(Incident.event_type == event_type)
    if status_filter is not None:
        filters.append(Incident.status == status_filter)

    total = db.execute(
        select(func.count()).select_from(Incident).where(*filters)
    ).scalar_one()

    rows = db.execute(
        select(Incident)
        .where(*filters)
        .order_by(Incident.created_at.desc(), Incident.id.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()

    return IncidentListResponse(
        items=[_to_incident_response(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{incident_id}",
    status_code=status.HTTP_200_OK,
    response_model=IncidentResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def get_incident(
    incident_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> IncidentResponse:
    """Return stored details for a single confirmed incident."""
    incident = db.execute(
        select(Incident).where(
            Incident.id == incident_id,
            Incident.confirmation_status == "CONFIRMED",
        )
    ).scalar_one_or_none()

    if incident is None:
        raise AppAPIError(
            status_code=404,
            code="INCIDENT_NOT_FOUND",
            message=f"Incident '{incident_id}' was not found.",
            details={},
        )

    return _to_incident_response(incident)
