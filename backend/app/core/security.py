"""Password hashing (Argon2id) and signed JWT helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from .config import Settings
from .errors import AppAPIError

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash."""
    try:
        return bool(_password_hasher.verify(password_hash, plain_password))
    except (VerifyMismatchError, InvalidHashError):
        return False


def _get_jwt_secret(app_settings: Settings) -> str:
    secret = (app_settings.jwt_secret_key or "").strip()
    if not secret:
        raise AppAPIError(
            status_code=503,
            code="JWT_NOT_CONFIGURED",
            message="User authentication is not configured on this server.",
            details={},
        )
    return secret


def create_access_token(
    *,
    user_id: UUID,
    role: str,
    app_settings: Settings,
    expires_delta: timedelta | None = None,
) -> tuple[str, int]:
    """Create a short-lived signed JWT access token. Returns (token, expires_in_sec)."""
    secret = _get_jwt_secret(app_settings)
    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=app_settings.jwt_access_token_expire_minutes)
    )
    exp = now + delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    token = jwt.encode(payload, secret, algorithm=app_settings.jwt_algorithm)
    return token, max(0, int(delta.total_seconds()))


def decode_access_token(token: str, app_settings: Settings) -> dict[str, Any]:
    """Verify JWT signature and expiration and return claims."""
    secret = _get_jwt_secret(app_settings)
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[app_settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat", "role"]},
        )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise AppAPIError(
            status_code=401,
            code="TOKEN_EXPIRED",
            message="Authentication token has expired.",
            details={},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise AppAPIError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Invalid authentication token.",
            details={},
        ) from exc
