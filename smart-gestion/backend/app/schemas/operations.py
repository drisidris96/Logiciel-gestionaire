"""Pydantic v2 schemas for Phase 7 (Travel Agency & Custom Document Templates), Phase 8 (Offline Edge Sync & Conflict Inspector), and Phase 10 (Encrypted Backups & Restore)."""


from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field


DocumentLanguageLiteral = Literal["ar", "fr", "en"]
PaymentMethodLiteral = Literal["cash", "card", "ccp", "bank_transfer", "check"]
TravelPackageTypeLiteral = Literal["flight", "hotel", "visa", "umrah", "hajj", "custom_tour"]
TravelReservationStatusLiteral = Literal[
    "pending", "confirmed", "ticketed", "completed", "cancelled"
]
VisaStatusLiteral = Literal["not_required", "preparing", "submitted", "approved", "rejected"]
DocumentTemplateKindLiteral = Literal[
    "invoice", "receipt", "travel_voucher", "expense_voucher", "statement"
]
PaperSizeLiteral = Literal["a4", "80mm", "58mm"]


# ---------------------------------------------------------------------------
# Phase 7: Travel Agency & Tourism Module
# ---------------------------------------------------------------------------


class TravelFileCreateRequest(BaseModel):
    branch_id: str
    customer_id: str
    package_type: TravelPackageTypeLiteral = "umrah"
    destination: str = Field(..., min_length=2, max_length=160)
    passport_number: str | None = Field(default=None, max_length=64)
    visa_status: VisaStatusLiteral = "not_required"
    departure_date: date | None = None
    return_date: date | None = None
    ticket_price: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    service_charge: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    initial_payment: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    reservation_status: TravelReservationStatusLiteral = "pending"
    restricted_notes: str | None = Field(default=None, max_length=1000)


class TravelFileUpdateRequest(BaseModel):
    package_type: TravelPackageTypeLiteral
    destination: str = Field(..., min_length=2, max_length=160)
    passport_number: str | None = Field(default=None, max_length=64)
    visa_status: VisaStatusLiteral = "not_required"
    departure_date: date | None = None
    return_date: date | None = None
    ticket_price: Decimal = Field(..., ge=Decimal("0"))
    service_charge: Decimal = Field(..., ge=Decimal("0"))
    reservation_status: TravelReservationStatusLiteral = "pending"
    restricted_notes: str | None = Field(default=None, max_length=1000)


class TravelPaymentRequest(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    reference_note: str | None = Field(default=None, max_length=500)


class TravelFileResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    customer_id: str
    customer_code: str
    customer_name: str
    file_number: str
    package_type: str
    destination: str
    passport_number: str | None
    passport_masked: bool = False
    visa_status: str | None
    departure_date: date | None
    return_date: date | None
    ticket_price: Decimal
    service_charge: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    due_amount: Decimal
    reservation_status: str
    restricted_notes: str | None
    created_by_name: str
    created_at: datetime
    updated_at: datetime


class TravelSummaryStats(BaseModel):
    total_files: int
    active_files: int
    umrah_hajj_count: int
    total_revenue: Decimal
    total_collected: Decimal
    total_due: Decimal


class PaginatedTravelFilesResponse(BaseModel):
    files: list[TravelFileResponse]
    total: int
    summary: TravelSummaryStats


# ---------------------------------------------------------------------------
# Phase 7: Custom Multilingual Document Templates
# ---------------------------------------------------------------------------


class DocumentTemplateConfig(BaseModel):
    template_key: DocumentTemplateKindLiteral
    paper_size: PaperSizeLiteral = "a4"
    accent_color: str = Field(default="#2563eb", max_length=16)
    show_logo: bool = True
    show_tax_id: bool = True
    show_qr_code: bool = False
    header_ar: str = Field(..., min_length=2, max_length=200)
    header_fr: str = Field(..., min_length=2, max_length=200)
    header_en: str = Field(..., min_length=2, max_length=200)
    footer_ar: str = Field(default="", max_length=300)
    footer_fr: str = Field(default="", max_length=300)
    footer_en: str = Field(default="", max_length=300)


class DocumentTemplatesResponse(BaseModel):
    templates: list[DocumentTemplateConfig]


class DocumentTemplatesUpdateRequest(BaseModel):
    templates: list[DocumentTemplateConfig]


# ---------------------------------------------------------------------------
# Phase 8: Offline Edge Queue, LAN Sync & Conflict Inspector
# ---------------------------------------------------------------------------


class OfflineSnapshotResponse(BaseModel):
    organization_id: str
    generated_at: datetime
    items_count: int
    customers_count: int
    warehouses_count: int
    items: list[dict[str, Any]]
    customers: list[dict[str, Any]]
    warehouses: list[dict[str, Any]]
    business_activities: list[dict[str, Any]]


class SyncBatchItemInput(BaseModel):
    idempotency_key: str = Field(..., min_length=4, max_length=100)
    operation_type: Literal["pos_sale", "customer_payment", "expense"]
    payload: dict[str, Any]


class SyncBatchRequest(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=100)
    operations: list[SyncBatchItemInput] = Field(..., min_length=1, max_length=100)


class SyncBatchItemResult(BaseModel):
    idempotency_key: str
    operation_type: str
    status: Literal["applied", "duplicate", "conflict", "error"]
    message: str
    response_json: dict[str, Any] | None = None


class SyncBatchResponse(BaseModel):
    device_id: str
    processed_count: int
    applied_count: int
    duplicate_count: int
    conflict_count: int
    results: list[SyncBatchItemResult]


class SyncOperationRecordResponse(BaseModel):
    id: str
    device_id: str
    idempotency_key: str
    operation_type: str
    status: str
    payload_hash: str
    response_json: dict[str, Any] | None
    processed_at: datetime


# ---------------------------------------------------------------------------
# Phase 10: Encrypted Backups, Verification, Restore & Auto-Backup Schedule
# ---------------------------------------------------------------------------


class BackupCreateRequest(BaseModel):
    label: str | None = Field(default=None, max_length=64)
    passphrase: str | None = Field(default=None, max_length=128)


class BackupRecordResponse(BaseModel):
    filename: str
    label: str
    engine: str
    size_bytes: int
    sha256: str
    encrypted: bool = True
    created_by: str
    created_at: str


class BackupVerifyResponse(BaseModel):
    filename: str
    verified: bool
    sha256_match: bool
    decryption_ok: bool
    decompressed_bytes: int
    engine: str
    detail: str


class BackupRestoreRequest(BaseModel):
    confirm_restore: bool = False
    passphrase: str | None = Field(default=None, max_length=128)
    dry_run: bool = True


class BackupRestoreResponse(BaseModel):
    filename: str
    dry_run: bool
    restored: bool
    verified_checksum: bool
    detail: str


class BackupScheduleConfig(BaseModel):
    enabled: bool = True
    interval_hours: int = Field(default=24, ge=1, le=720)
    retention_count: int = Field(default=14, ge=1, le=365)
    usb_export_path: str = Field(default="E:\\SmartGestionBackups", max_length=260)
