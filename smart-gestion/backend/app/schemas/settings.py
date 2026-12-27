"""Pydantic schemas for Organization, Regional/DZD, Branding, and Modular Activation settings."""


from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field


class ModuleToggleItem(BaseModel):
    module_key: str
    is_enabled: bool


class BranchSummaryItem(BaseModel):
    id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    is_main: bool
    is_active: bool


class OrganizationSettingsResponse(BaseModel):
    id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    tax_id: str | None
    commercial_register: str | None
    phone: str | None
    email: str | None
    address: str | None
    logo_url: str | None
    default_currency_code: str
    default_currency_symbol: str
    default_language: Literal["ar", "fr", "en"]
    timezone: str
    date_format: str
    number_format: str
    brand_color: str
    modules: list[ModuleToggleItem]
    branches: list[BranchSummaryItem]


class UpdateOrganizationSettingsRequest(BaseModel):
    name_ar: str = Field(..., min_length=2, max_length=200)
    name_fr: str = Field(..., min_length=2, max_length=200)
    name_en: str = Field(..., min_length=2, max_length=200)
    tax_id: str | None = None
    commercial_register: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    logo_url: str | None = None
    default_language: Literal["ar", "fr", "en"] = "ar"
    timezone: str = "Africa/Algiers"
    date_format: str = "DD/MM/YYYY"
    number_format: str = "1 234,56"
    brand_color: str = Field(default="#2563eb", pattern=r"^#[0-9a-fA-F]{6}$")
    modules: list[ModuleToggleItem]
