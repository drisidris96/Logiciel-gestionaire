"""Pydantic v2 schemas for Phase 3 Unified Items (Products & Services), Categories, Units, Custom Fields, and Barcodes."""


from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field


ItemTypeLiteral = Literal["physical", "service", "non_stock", "package", "custom"]
BarcodeStandardLiteral = Literal["EAN13", "CODE128"]
LabelSizeLiteral = Literal["50x30", "40x25", "38x25", "A4_3x8"]
PrintLanguageLiteral = Literal["ar", "fr", "en"]


# ---------------------------------------------------------------------------
# Units of Measurement
# ---------------------------------------------------------------------------


class UnitResponse(BaseModel):
    id: str
    organization_id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    allow_decimals: bool
    item_count: int = 0
    created_at: datetime


class CreateUnitRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    name_ar: str = Field(..., min_length=1, max_length=80)
    name_fr: str = Field(..., min_length=1, max_length=80)
    name_en: str = Field(..., min_length=1, max_length=80)
    allow_decimals: bool = False


class UpdateUnitRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    name_ar: str = Field(..., min_length=1, max_length=80)
    name_fr: str = Field(..., min_length=1, max_length=80)
    name_en: str = Field(..., min_length=1, max_length=80)
    allow_decimals: bool = False


# ---------------------------------------------------------------------------
# Item Categories (Hierarchical)
# ---------------------------------------------------------------------------


class CategoryResponse(BaseModel):
    id: str
    organization_id: str
    parent_id: str | None
    parent_name_ar: str | None = None
    parent_name_fr: str | None = None
    parent_name_en: str | None = None
    name_ar: str
    name_fr: str
    name_en: str
    is_active: bool
    item_count: int = 0
    created_at: datetime


class CreateCategoryRequest(BaseModel):
    parent_id: str | None = None
    name_ar: str = Field(..., min_length=1, max_length=160)
    name_fr: str = Field(..., min_length=1, max_length=160)
    name_en: str = Field(..., min_length=1, max_length=160)
    is_active: bool = True


class UpdateCategoryRequest(BaseModel):
    parent_id: str | None = None
    name_ar: str = Field(..., min_length=1, max_length=160)
    name_fr: str = Field(..., min_length=1, max_length=160)
    name_en: str = Field(..., min_length=1, max_length=160)
    is_active: bool = True


# ---------------------------------------------------------------------------
# Suppliers Lookup & Activity-based Custom Fields for Items
# ---------------------------------------------------------------------------


class SupplierLookupResponse(BaseModel):
    id: str
    code: str
    company_name: str


class CustomFieldDefinitionResponse(BaseModel):
    id: str
    organization_id: str
    business_activity_id: str | None
    activity_name_ar: str | None = None
    activity_name_fr: str | None = None
    activity_name_en: str | None = None
    entity_type: str
    field_key: str
    label_ar: str
    label_fr: str
    label_en: str
    field_type: str  # text | number | select | date | boolean
    options_json: list[str] | None = None
    is_required: bool
    is_active: bool


class CreateCustomFieldRequest(BaseModel):
    business_activity_id: str | None = None
    field_key: str = Field(..., min_length=2, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    label_ar: str = Field(..., min_length=1, max_length=160)
    label_fr: str = Field(..., min_length=1, max_length=160)
    label_en: str = Field(..., min_length=1, max_length=160)
    field_type: Literal["text", "number", "select", "date", "boolean"] = "text"
    options_json: list[str] | None = None
    is_required: bool = False


# ---------------------------------------------------------------------------
# Item Barcodes
# ---------------------------------------------------------------------------


class ItemBarcodeResponse(BaseModel):
    id: str
    organization_id: str
    item_id: str
    barcode_value: str
    barcode_standard: BarcodeStandardLiteral
    is_internal_generated: bool
    is_primary: bool
    created_at: datetime


class AssignBarcodeRequest(BaseModel):
    barcode_value: str = Field(..., min_length=1, max_length=80)
    barcode_standard: BarcodeStandardLiteral = "EAN13"
    is_primary: bool = False


class GenerateBarcodeRequest(BaseModel):
    barcode_standard: BarcodeStandardLiteral = "EAN13"
    make_primary: bool = True


class GenerateBarcodeResponse(BaseModel):
    barcode: ItemBarcodeResponse
    item_primary_barcode: str | None
    svg: str


class BulkGenerateBarcodesRequest(BaseModel):
    barcode_standard: BarcodeStandardLiteral = "EAN13"
    item_ids: list[str] | None = None  # If None, generates for all active items lacking any barcode


class BulkGenerateBarcodesResponse(BaseModel):
    generated_count: int
    barcodes: list[ItemBarcodeResponse]


# ---------------------------------------------------------------------------
# Unified Items (Products, Services, Non-Stock, Packages, Custom)
# ---------------------------------------------------------------------------


class ItemResponse(BaseModel):
    id: str
    organization_id: str
    category_id: str | None
    category_name_ar: str | None = None
    category_name_fr: str | None = None
    category_name_en: str | None = None
    unit_id: str | None
    unit_code: str | None = None
    unit_name_ar: str | None = None
    unit_name_fr: str | None = None
    unit_name_en: str | None = None
    default_supplier_id: str | None
    supplier_name: str | None = None
    business_activity_id: str | None
    activity_name_ar: str | None = None
    activity_name_fr: str | None = None
    activity_name_en: str | None = None

    item_type: ItemTypeLiteral
    sku: str
    primary_barcode: str | None

    name_ar: str
    name_fr: str
    name_en: str
    description: str | None

    purchase_price: Decimal
    selling_price: Decimal
    wholesale_price: Decimal
    tax_rate: Decimal

    track_inventory: bool
    min_stock_level: Decimal
    stock_on_hand: Decimal = Decimal("0.0000")
    is_low_stock: bool = False

    image_url: str | None
    custom_attributes_json: dict[str, Any] | None = None

    is_active: bool
    version_number: int
    barcodes: list[ItemBarcodeResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class CatalogSummaryStats(BaseModel):
    total_items: int
    active_items: int
    physical_count: int
    service_count: int
    low_stock_count: int
    without_barcode_count: int


class PaginatedItemsResponse(BaseModel):
    items: list[ItemResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    summary: CatalogSummaryStats


class CreateItemRequest(BaseModel):
    item_type: ItemTypeLiteral = "physical"
    sku: str = Field(..., min_length=1, max_length=80)
    name_ar: str = Field(..., min_length=1, max_length=200)
    name_fr: str = Field(..., min_length=1, max_length=200)
    name_en: str = Field(..., min_length=1, max_length=200)
    description: str | None = None

    category_id: str | None = None
    unit_id: str | None = None
    default_supplier_id: str | None = None
    business_activity_id: str | None = None

    purchase_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    selling_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    wholesale_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))

    track_inventory: bool = True
    min_stock_level: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))

    image_url: str | None = None
    custom_attributes_json: dict[str, Any] | None = None
    is_active: bool = True

    initial_barcode: str | None = None
    initial_barcode_standard: BarcodeStandardLiteral = "EAN13"
    auto_generate_barcode: bool = False


class UpdateItemRequest(BaseModel):
    item_type: ItemTypeLiteral = "physical"
    sku: str = Field(..., min_length=1, max_length=80)
    name_ar: str = Field(..., min_length=1, max_length=200)
    name_fr: str = Field(..., min_length=1, max_length=200)
    name_en: str = Field(..., min_length=1, max_length=200)
    description: str | None = None

    category_id: str | None = None
    unit_id: str | None = None
    default_supplier_id: str | None = None
    business_activity_id: str | None = None

    purchase_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    selling_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    wholesale_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"), le=Decimal("100"))

    track_inventory: bool = True
    min_stock_level: Decimal = Field(default=Decimal("0.0000"), ge=Decimal("0"))

    image_url: str | None = None
    custom_attributes_json: dict[str, Any] | None = None
    is_active: bool = True


# ---------------------------------------------------------------------------
# Barcode Lookup & Printable Label PDF Export
# ---------------------------------------------------------------------------


class BarcodeLookupResponse(BaseModel):
    barcode: ItemBarcodeResponse
    item: ItemResponse
    svg: str


class LabelPrintJobItem(BaseModel):
    item_id: str
    barcode_value: str | None = None
    copies: int = Field(default=1, ge=1, le=200)


class BarcodeLabelPdfRequest(BaseModel):
    items: list[LabelPrintJobItem] = Field(..., min_length=1)
    label_size: LabelSizeLiteral = "50x30"
    language: PrintLanguageLiteral = "ar"
    show_price: bool = True
    show_sku: bool = True
    show_org_name: bool = True
