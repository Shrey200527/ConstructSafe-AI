"""Zone Configuration API router (reads public, mutations require admin auth)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.auth import require_roles
from ...core.errors import AppAPIError
from ...db.base import utc_now
from ...db.models import Zone
from ...db.session import get_db
from ...schemas.zones import (
    ZoneCreateRequest,
    ZoneCriticality,
    ZoneDeactivateResponse,
    ZoneListResponse,
    ZoneResponse,
    ZoneUpdateRequest,
)

router = APIRouter(prefix="/zones", tags=["zones"])

DEFAULT_ZONE_LIMIT = 20
MAX_ZONE_LIMIT = 100


def _to_zone_response(zone: Zone) -> ZoneResponse:
    return ZoneResponse(
        id=zone.id,
        zone_id=zone.zone_id,
        name=zone.name,
        zone_type=zone.zone_type,
        criticality=zone.criticality,
        polygon=zone.polygon,
        site_name=zone.site_name,
        is_active=zone.is_active,
        created_at=zone.created_at,
        updated_at=zone.updated_at,
    )


def _zone_not_found(zone_pk: UUID) -> AppAPIError:
    return AppAPIError(
        status_code=404,
        code="ZONE_NOT_FOUND",
        message=f"Zone '{zone_pk}' was not found.",
        details={},
    )


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=ZoneListResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def list_zones(
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    zone_type: Annotated[str | None, Query(min_length=1, max_length=64)] = None,
    criticality: Annotated[ZoneCriticality | None, Query()] = None,
    site_name: Annotated[str | None, Query(min_length=1, max_length=150)] = None,
    is_active: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_ZONE_LIMIT)] = DEFAULT_ZONE_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ZoneListResponse:
    """Return a paginated list of configured safety zones."""
    filters = []
    if search is not None and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(or_(Zone.zone_id.ilike(pattern), Zone.name.ilike(pattern)))
    if zone_type is not None and zone_type.strip():
        filters.append(Zone.zone_type == zone_type.strip())
    if criticality is not None:
        filters.append(Zone.criticality == criticality)
    if site_name is not None and site_name.strip():
        filters.append(Zone.site_name == site_name.strip())
    if is_active is not None:
        filters.append(Zone.is_active.is_(is_active))

    total = db.execute(select(func.count()).select_from(Zone).where(*filters)).scalar_one()
    rows = db.execute(
        select(Zone)
        .where(*filters)
        .order_by(Zone.created_at.desc(), Zone.id.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()

    return ZoneListResponse(
        items=[_to_zone_response(row) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{zone_pk}",
    status_code=status.HTTP_200_OK,
    response_model=ZoneResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER", "VIEWER"))],
)
def get_zone(
    zone_pk: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> ZoneResponse:
    """Return a single configured safety zone by its UUID primary key."""
    zone = db.get(Zone, zone_pk)
    if zone is None:
        raise _zone_not_found(zone_pk)
    return _to_zone_response(zone)


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=ZoneResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER"))],
)
def create_zone(
    payload: ZoneCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> ZoneResponse:
    """Create a new safety zone (requires admin authorization)."""
    existing = db.execute(
        select(Zone.id).where(Zone.zone_id == payload.zone_id)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppAPIError(
            status_code=409,
            code="DUPLICATE_ZONE_ID",
            message=f"Zone with zone_id '{payload.zone_id}' already exists.",
            details={"zone_id": payload.zone_id},
        )

    zone = Zone(
        zone_id=payload.zone_id,
        name=payload.name,
        zone_type=payload.zone_type,
        criticality=payload.criticality,
        polygon=payload.polygon,
        site_name=payload.site_name,
        is_active=payload.is_active,
    )
    try:
        db.add(zone)
        db.commit()
        db.refresh(zone)
    except IntegrityError as exc:
        db.rollback()
        raise AppAPIError(
            status_code=409,
            code="DUPLICATE_ZONE_ID",
            message=f"Zone with zone_id '{payload.zone_id}' already exists.",
            details={"zone_id": payload.zone_id},
        ) from exc
    except Exception as exc:
        db.rollback()
        raise AppAPIError(
            status_code=500,
            code="INTERNAL_ERROR",
            message="Failed to create safety zone.",
            details={},
        ) from exc

    return _to_zone_response(zone)


@router.patch(
    "/{zone_pk}",
    status_code=status.HTTP_200_OK,
    response_model=ZoneResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER"))],
)
def update_zone(
    zone_pk: UUID,
    payload: ZoneUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> ZoneResponse:
    """Partially update an existing safety zone (requires admin authorization)."""
    zone = db.get(Zone, zone_pk)
    if zone is None:
        raise _zone_not_found(zone_pk)

    updates = payload.model_dump(exclude_unset=True)
    for field_name, value in updates.items():
        setattr(zone, field_name, value)
    zone.updated_at = utc_now()

    try:
        db.commit()
        db.refresh(zone)
    except Exception as exc:
        db.rollback()
        raise AppAPIError(
            status_code=500,
            code="INTERNAL_ERROR",
            message="Failed to update safety zone.",
            details={},
        ) from exc

    return _to_zone_response(zone)


@router.delete(
    "/{zone_pk}",
    status_code=status.HTTP_200_OK,
    response_model=ZoneDeactivateResponse,
    dependencies=[Depends(require_roles("ADMIN", "SAFETY_OFFICER"))],
)
def deactivate_zone(
    zone_pk: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> ZoneDeactivateResponse:
    """Soft-deactivate a safety zone to preserve historical incident/score links."""
    zone = db.get(Zone, zone_pk)
    if zone is None:
        raise _zone_not_found(zone_pk)

    if zone.is_active:
        zone.is_active = False
        zone.updated_at = utc_now()
        try:
            db.commit()
            db.refresh(zone)
        except Exception as exc:
            db.rollback()
            raise AppAPIError(
                status_code=500,
                code="INTERNAL_ERROR",
                message="Failed to deactivate safety zone.",
                details={},
            ) from exc

    return ZoneDeactivateResponse(
        id=zone.id,
        zone_id=zone.zone_id,
        is_active=zone.is_active,
        deactivated=True,
    )
