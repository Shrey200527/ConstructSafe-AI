"""Authentication and RBAC dependencies.

- Worker endpoints (`POST /jobs/{id}/status`, `/results`) use `require_worker_token`
  with `WORKER_API_TOKEN` exclusively — never browser JWTs.
- User-facing endpoints use `get_current_user` / `require_active_user` /
  `require_roles(...)` backed by signed JWTs and the `users` table.
"""

from __future__ import annotations

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from ..db.models import User
from ..db.session import get_db
from .config import Settings, get_settings
from .errors import AppAPIError
from .security import decode_access_token


def _extract_presented_token(
    header_token: str | None,
    authorization: str | None,
) -> str | None:
    if header_token is not None:
        stripped = header_token.strip()
        if stripped:
            return stripped
    if authorization is not None:
        parts = authorization.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            candidate = parts[1].strip()
            if candidate:
                return candidate
    return None


def require_worker_token(
    app_settings: Annotated[Settings, Depends(get_settings)],
    x_worker_token: Annotated[str | None, Header(alias="X-Worker-Token")] = None,
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> None:
    """Fail-closed constant-time verification for worker-only endpoints."""
    configured = (app_settings.worker_api_token or "").strip()
    if not configured:
        raise AppAPIError(
            status_code=503,
            code="WORKER_AUTH_NOT_CONFIGURED",
            message="Worker authentication is not configured on this server.",
            details={},
        )

    presented = _extract_presented_token(x_worker_token, authorization)
    if presented is None or not secrets.compare_digest(presented, configured):
        raise AppAPIError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Valid worker service token required.",
            details={},
        )


@dataclass(frozen=True)
class DemoPrincipal:
    """Synthetic non-ADMIN identity used only when DEMO_MODE=true outside production."""

    id: UUID | None = None
    full_name: str = "Demo Safety Officer"
    email: str = "demo@constructsafe.local"
    role: str = "SAFETY_OFFICER"
    is_active: bool = True
    is_demo: bool = True


DEMO_PRINCIPAL = DemoPrincipal()


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> User | DemoPrincipal:
    """Authenticate a Bearer JWT and return the active User record.

    When `DEMO_MODE=true` in a non-production environment and no Authorization
    token is presented, returns a synthetic SAFETY_OFFICER identity (`id=None`).
    Never grants ADMIN privileges and never bypasses worker token checks.
    """
    token = _extract_presented_token(None, authorization)
    if token is None:
        if app_settings.demo_mode:
            if app_settings.app_env == "production":
                raise AppAPIError(
                    status_code=403,
                    code="DEMO_MODE_FORBIDDEN",
                    message="DEMO_MODE is not permitted in production.",
                    details={},
                )
            return DEMO_PRINCIPAL
        raise AppAPIError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Authentication required.",
            details={},
        )

    payload = decode_access_token(token, app_settings)
    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError as exc:
        raise AppAPIError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Invalid authentication token.",
            details={},
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AppAPIError(
            status_code=401,
            code="UNAUTHORIZED",
            message="User account is inactive or no longer exists.",
            details={},
        )
    return user


require_active_user = get_current_user


def require_roles(*allowed_roles: str) -> Callable[..., User]:
    """Return a FastAPI dependency enforcing that the active user holds one of `allowed_roles`."""
    allowed = frozenset(allowed_roles)

    def _dependency(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in allowed:
            raise AppAPIError(
                status_code=403,
                code="FORBIDDEN",
                message="You do not have permission to perform this action.",
                details={},
            )
        return current_user

    return _dependency
