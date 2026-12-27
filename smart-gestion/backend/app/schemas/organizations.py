"""Pydantic schemas for Organizations, Branches, and Business Activities management (Phase 2)."""


from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class BusinessActivityResponse(BaseModel):
    id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    is_system: bool
    is_active: bool


class CreateBusinessActivityRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9_]+$")
    name_ar: str = Field(..., min_length=2, max_length=160)
    name_fr: str = Field(..., min_length=2, max_length=160)
    name_en: str = Field(..., min_length=2, max_length=160)


class BranchDetailResponse(BaseModel):
    id: str
    organization_id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    business_activity_id: str | None
    activity_name_ar: str | None
    activity_name_fr: str | None
    activity_name_en: str | None
    address: str | None
    phone: str | None
    is_main: bool
    is_active: bool
    warehouse_count: int
    cash_register_count: int
    created_at: datetime


class CreateBranchRequest(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    name_ar: str = Field(..., min_length=2, max_length=160)
    name_fr: str = Field(..., min_length=2, max_length=160)
    name_en: str = Field(..., min_length=2, max_length=160)
    business_activity_id: str | None = None
    address: str | None = None
    phone: str | None = None
    is_main: bool = False
    auto_create_warehouse_and_register: bool = True


class UpdateBranchRequest(BaseModel):
    name_ar: str = Field(..., min_length=2, max_length=160)
    name_fr: str = Field(..., min_length=2, max_length=160)
    name_en: str = Field(..., min_length=2, max_length=160)
    business_activity_id: str | None = None
    address: str | None = None
    phone: str | None = None
    is_main: bool = False
    is_active: bool = True


class OrganizationListItemResponse(BaseModel):
    id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    tax_id: str | None
    phone: str | None
    default_currency_code: str
    default_language: Literal["ar", "fr", "en"]
    timezone: str
    brand_color: str
    is_active: bool
    branch_count: int
    user_count: int
    created_at: datetime


class CreateOrganizationRequest(BaseModel):
    code: str = Field(..., min_length=3, max_length=64)
    name_ar: str = Field(..., min_length=2, max_length=200)
    name_fr: str = Field(..., min_length=2, max_length=200)
    name_en: str = Field(..., min_length=2, max_length=200)
    tax_id: str | None = None
    commercial_register: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    default_language: Literal["ar", "fr", "en"] = "ar"
    brand_color: str = Field(default="#2563eb", pattern=r"^#[0-9a-fA-F]{6}$")
    business_activity_id: str | None = None
