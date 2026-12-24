"""Admin-only user management API router (no public registration)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ...core.auth import require_roles
from ...core.errors import AppAPIError
from ...core.security import hash_password
from ...db.base import utc_now
from ...db.models import User
from ...db.session import get_db
from ...schemas.users import (
    UserCreateRequest,
    UserListResponse,
    UserResponse,
    UserRole,
    UserStatusUpdateRequest,
    UserUpdateRequest,
)

router = APIRouter(
    prefix="/users",
    tags=["users"],
    dependencies=[Depends(require_roles("ADMIN"))],
)

DEFAULT_LIMIT = 20
MAX_LIMIT = 100


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def _user_not_found(user_id: UUID) -> AppAPIError:
    return AppAPIError(
        status_code=404,
        code="USER_NOT_FOUND",
        message=f"User '{user_id}' was not found.",
        details={},
    )


def _ensure_not_last_active_admin(db: Session, target: User) -> None:
    if target.role != "ADMIN" or not target.is_active:
        return
    active_admin_count = db.execute(
        select(func.count())
        .select_from(User)
        .where(User.role == "ADMIN", User.is_active.is_(True))
    ).scalar_one()
    if active_admin_count <= 1:
        raise AppAPIError(
            status_code=409,
            code="LAST_ADMIN_PROTECTED",
            message="Cannot deactivate or demote the last active administrator.",
            details={},
        )


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
)
def create_user(
    payload: UserCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    existing = db.execute(
        select(User.id).where(User.email == payload.email)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppAPIError(
            status_code=409,
            code="DUPLICATE_EMAIL",
            message="A user with this email already exists.",
            details={},
        )

    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    try:
        db.add(user)
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise AppAPIError(
            status_code=409,
            code="DUPLICATE_EMAIL",
            message="A user with this email already exists.",
            details={},
        ) from exc
    return _to_user_response(user)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=UserListResponse,
)
def list_users(
    db: Annotated[Session, Depends(get_db)],
    role: Annotated[UserRole | None, Query()] = None,
    is_active: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> UserListResponse:
    filters = []
    if role is not None:
        filters.append(User.role == role)
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))

    total = db.execute(select(func.count()).select_from(User).where(*filters)).scalar_one()
    rows = db.execute(
        select(User)
        .where(*filters)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    ).scalars().all()
    return UserListResponse(
        items=[_to_user_response(r) for r in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    response_model=UserResponse,
)
def get_user(
    user_id: UUID,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise _user_not_found(user_id)
    return _to_user_response(user)


@router.patch(
    "/{user_id}",
    status_code=status.HTTP_200_OK,
    response_model=UserResponse,
)
def update_user(
    user_id: UUID,
    payload: UserUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise _user_not_found(user_id)

    demoting = payload.role is not None and payload.role != "ADMIN"
    deactivating = payload.is_active is False
    if demoting or deactivating:
        _ensure_not_last_active_admin(db, user)

    for field_name, value in payload.model_dump(exclude_unset=True).items():
        setattr(user, field_name, value)
    user.updated_at = utc_now()
    db.commit()
    db.refresh(user)
    return _to_user_response(user)


@router.patch(
    "/{user_id}/status",
    status_code=status.HTTP_200_OK,
    response_model=UserResponse,
)
def update_user_status(
    user_id: UUID,
    payload: UserStatusUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> UserResponse:
    user = db.get(User, user_id)
    if user is None:
        raise _user_not_found(user_id)

    if not payload.is_active:
        _ensure_not_last_active_admin(db, user)

    user.is_active = payload.is_active
    user.updated_at = utc_now()
    db.commit()
    db.refresh(user)
    return _to_user_response(user)
