"""Pydantic schemas for authentication, RBAC profile, password change, and organization switching."""


from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


SupportedLanguage = Literal["ar", "fr", "en"]


class LoginRequest(BaseModel):
    username_or_email: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=6, max_length=128)


class UserProfileResponse(BaseModel):
    id: str
    organization_id: str
    active_organization_id: str
    default_branch_id: str | None
    username: str
    email: str
    full_name: str
    preferred_language: SupportedLanguage
    is_superuser: bool
    roles: list[str]
    permissions: list[str]
    allowed_branch_ids: list[str] | None = None
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserProfileResponse


class UpdatePreferencesRequest(BaseModel):
    preferred_language: SupportedLanguage


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=6, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class SwitchOrganizationRequest(BaseModel):
    organization_id: str = Field(..., min_length=8, max_length=64)
