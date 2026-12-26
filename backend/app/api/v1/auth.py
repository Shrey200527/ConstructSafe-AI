"""Authentication API router (Argon2id + short-lived JWT access tokens)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.auth import DemoPrincipal, get_current_user
from ...core.config import Settings, get_settings
from ...core.errors import AppAPIError
from ...core.security import create_access_token, verify_password
from ...db.base import utc_now
from ...db.models import User
from ...db.session import get_db
from ...schemas.auth import (
    DemoUserResponse,
    LoginRequest,
    LoginResponse,
    LogoutResponse,
)
from ...schemas.users import UserResponse

router = APIRouter(prefix="/auth", tags=["auth"])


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


@router.post(
    "/login",
    status_code=status.HTTP_200_OK,
    response_model=LoginResponse,
)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> LoginResponse:
    """Authenticate email/password and issue a short-lived signed JWT."""
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()

    # Use a single generic error message to prevent user enumeration.
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise AppAPIError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
            details={},
        )

    token, expires_in = create_access_token(
        user_id=user.id,
        role=user.role,
        app_settings=app_settings,
    )
    user.last_login_at = utc_now()
    db.commit()
    db.refresh(user)

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        user=_to_user_response(user),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    response_model=LogoutResponse,
)
def logout() -> LogoutResponse:
    """Stateless JWT logout endpoint; client must discard the access token."""
    return LogoutResponse(message="Logged out. Discard the client access token.")


@router.get(
    "/me",
    status_code=status.HTTP_200_OK,
    response_model=UserResponse | DemoUserResponse,
)
def get_me(
    current_user: Annotated[User | DemoPrincipal, Depends(get_current_user)],
) -> UserResponse | DemoUserResponse:
    """Return the currently authenticated active user's profile (or synthetic demo identity)."""
    if isinstance(current_user, DemoPrincipal):
        return DemoUserResponse(
            full_name=current_user.full_name,
            email=current_user.email,
            role=current_user.role,
            is_active=current_user.is_active,
        )
    return _to_user_response(current_user)
