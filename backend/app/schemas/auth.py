"""Pydantic schemas for authentication endpoints."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .users import UserResponse, UserRole


class DemoUserResponse(BaseModel):
    """Consistent /auth/me profile for synthetic DEMO_MODE principal (no DB row)."""

    id: None = None
    full_name: str
    email: str
    role: UserRole
    is_active: bool
    is_demo: Literal[True] = True
    last_login_at: None = None
    created_at: None = None
    updated_at: None = None


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class LogoutResponse(BaseModel):
    message: str
