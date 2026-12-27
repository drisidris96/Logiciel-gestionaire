"""Pydantic schemas for Employees, Roles, Permissions, and Security Audit Logs (Phase 2)."""


from __future__ import annotations
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


SupportedLanguage = Literal["ar", "fr", "en"]


class RoleAssignmentInput(BaseModel):
    role_id: str
    branch_id: str | None = None


class UserRoleAssignmentItem(BaseModel):
    id: str
    role_id: str
    role_code: str
    role_name_ar: str
    role_name_fr: str
    role_name_en: str
    branch_id: str | None = None
    branch_name_ar: str | None = None
    branch_name_fr: str | None = None
    branch_name_en: str | None = None


class EmployeeResponse(BaseModel):
    id: str
    organization_id: str
    default_branch_id: str | None
    username: str
    email: str
    full_name: str
    preferred_language: SupportedLanguage
    is_active: bool
    is_superuser: bool
    last_login_at: datetime | None
    created_at: datetime
    assignments: list[UserRoleAssignmentItem]


class CreateEmployeeRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=80)
    email: str = Field(..., min_length=5, max_length=160)
    full_name: str = Field(..., min_length=2, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)
    preferred_language: SupportedLanguage = "ar"
    default_branch_id: str | None = None
    is_active: bool = True
    assignments: list[RoleAssignmentInput] = Field(..., min_length=1)


class UpdateEmployeeRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    full_name: str = Field(..., min_length=2, max_length=160)
    new_password: str | None = Field(default=None, min_length=8, max_length=128)
    preferred_language: SupportedLanguage = "ar"
    default_branch_id: str | None = None
    is_active: bool = True
    assignments: list[RoleAssignmentInput] = Field(..., min_length=1)


class PermissionItem(BaseModel):
    id: str
    code: str
    module_key: str
    description: str


class RoleDetailResponse(BaseModel):
    id: str
    organization_id: str | None
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    description: str | None
    is_system: bool
    user_count: int
    permission_codes: list[str]


class CreateRoleRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9_]+$")
    name_ar: str = Field(..., min_length=2, max_length=140)
    name_fr: str = Field(..., min_length=2, max_length=140)
    name_en: str = Field(..., min_length=2, max_length=140)
    description: str | None = None
    permission_codes: list[str] = Field(default_factory=list)


class UpdateRolePermissionsRequest(BaseModel):
    name_ar: str | None = Field(default=None, min_length=2, max_length=140)
    name_fr: str | None = Field(default=None, min_length=2, max_length=140)
    name_en: str | None = Field(default=None, min_length=2, max_length=140)
    description: str | None = None
    permission_codes: list[str]


class AuditLogItemResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str | None
    user_id: str | None
    actor_username: str | None
    actor_full_name: str | None
    action: str
    entity_type: str
    entity_id: str | None
    before_json: dict[str, Any] | None
    after_json: dict[str, Any] | None
    ip_address: str | None
    created_at: datetime
