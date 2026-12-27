"""Pydantic v2 schemas for Phase 5 Suppliers, Multi-Warehouse Inventory, Stock Movements, Physical Counts, and Purchases."""


from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


PaymentMethodLiteral = Literal["cash", "card", "ccp", "bank_transfer", "check"]
DocumentLanguageLiteral = Literal["ar", "fr", "en"]
PurchaseStatusLiteral = Literal[
    "draft", "ordered", "received", "partially_paid", "paid", "returned"
]
StockOperationTypeLiteral = Literal["entry", "exit", "adjustment", "damaged", "expired"]


# ---------------------------------------------------------------------------
# 1. Supplier Management, Payments & Account Statements
# ---------------------------------------------------------------------------


class SupplierCreateRequest(BaseModel):
    code: str | None = Field(default=None, max_length=64)
    company_name: str = Field(..., min_length=2, max_length=200)
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    address: str | None = None
    tax_id: str | None = Field(default=None, max_length=80)
    opening_balance: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    notes: str | None = None


class SupplierUpdateRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=200)
    contact_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    address: str | None = None
    tax_id: str | None = Field(default=None, max_length=80)
    notes: str | None = None
    is_archived: bool = False


class SupplierResponse(BaseModel):
    id: str
    organization_id: str
    code: str
    company_name: str
    contact_name: str | None
    phone: str | None
    email: str | None
    address: str | None
    tax_id: str | None
    opening_balance: Decimal
    current_balance: Decimal
    total_purchased: Decimal = Decimal("0.00")
    total_paid: Decimal = Decimal("0.00")
    purchase_count: int = 0
    notes: str | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class SuppliersSummaryStats(BaseModel):
    total_suppliers: int
    active_suppliers: int
    suppliers_with_debt: int
    total_payable_debt: Decimal


class PaginatedSuppliersResponse(BaseModel):
    suppliers: list[SupplierResponse]
    total: int
    summary: SuppliersSummaryStats


class SupplierPaymentRequest(BaseModel):
    branch_id: str
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    purchase_id: str | None = None
    cash_session_id: str | None = None
    reference_note: str | None = Field(default=None, max_length=500)


class SupplierPaymentResponse(BaseModel):
    payment_id: str
    supplier_id: str
    purchase_id: str | None
    amount: Decimal
    payment_method: str
    supplier_balance_after: Decimal
    purchase_due_after: Decimal | None = None
    purchase_status_after: str | None = None
    paid_at: datetime


class SupplierStatementEntry(BaseModel):
    entry_date: datetime
    entry_type: Literal["opening_balance", "purchase_invoice", "purchase_return", "payment"]
    reference: str
    description: str
    debit_amount: Decimal  # Increases payable debt to supplier
    credit_amount: Decimal  # Decreases payable debt (payments or returns)
    running_balance: Decimal


class SupplierStatementResponse(BaseModel):
    supplier: SupplierResponse
    opening_balance: Decimal
    total_debit: Decimal
    total_credit: Decimal
    closing_balance: Decimal
    entries: list[SupplierStatementEntry]


# ---------------------------------------------------------------------------
# 2. Multi-Warehouse Inventory, Transfers, Physical Count & Movement Ledger
# ---------------------------------------------------------------------------


class WarehouseCreateRequest(BaseModel):
    branch_id: str
    code: str | None = Field(default=None, max_length=64)
    name_ar: str = Field(..., min_length=2, max_length=160)
    name_fr: str = Field(..., min_length=2, max_length=160)
    name_en: str = Field(..., min_length=2, max_length=160)
    is_default: bool = False
    is_active: bool = True


class WarehouseUpdateRequest(BaseModel):
    name_ar: str = Field(..., min_length=2, max_length=160)
    name_fr: str = Field(..., min_length=2, max_length=160)
    name_en: str = Field(..., min_length=2, max_length=160)
    is_default: bool = False
    is_active: bool = True


class WarehouseResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    is_default: bool
    is_active: bool
    distinct_items_count: int = 0
    total_units: Decimal = Decimal("0.0000")
    total_cost_value: Decimal = Decimal("0.00")


class InventoryLevelResponse(BaseModel):
    warehouse_id: str
    warehouse_code: str
    warehouse_name_ar: str
    warehouse_name_fr: str
    warehouse_name_en: str
    item_id: str
    sku: str
    primary_barcode: str | None
    name_ar: str
    name_fr: str
    name_en: str
    unit_code: str | None
    quantity_on_hand: Decimal
    reserved_quantity: Decimal
    min_stock_level: Decimal
    is_low_stock: bool
    average_cost: Decimal
    purchase_price: Decimal
    selling_price: Decimal
    cost_valuation: Decimal
    retail_valuation: Decimal


class InventorySummaryStats(BaseModel):
    warehouse_count: int
    tracked_items_count: int
    low_stock_count: int
    damaged_expired_movements_count: int
    total_cost_valuation: Decimal
    total_retail_valuation: Decimal


class InventoryOverviewResponse(BaseModel):
    levels: list[InventoryLevelResponse]
    summary: InventorySummaryStats


class StockOperationRequest(BaseModel):
    warehouse_id: str
    item_id: str
    operation_type: StockOperationTypeLiteral
    quantity: Decimal = Field(..., ge=Decimal("0"))
    unit_cost: Decimal | None = Field(default=None, ge=Decimal("0"))
    expiry_date: date | None = None
    notes: str = Field(..., min_length=2, max_length=500)


class StockTransferRequest(BaseModel):
    source_warehouse_id: str
    target_warehouse_id: str
    item_id: str
    quantity: Decimal = Field(..., gt=Decimal("0"))
    notes: str | None = Field(default=None, max_length=500)


class PhysicalCountLineInput(BaseModel):
    item_id: str
    counted_quantity: Decimal = Field(..., ge=Decimal("0"))


class PhysicalCountCommitRequest(BaseModel):
    warehouse_id: str
    notes: str | None = Field(default=None, max_length=500)
    lines: list[PhysicalCountLineInput] = Field(..., min_length=1)


class PhysicalCountVarianceItem(BaseModel):
    item_id: str
    sku: str
    system_quantity: Decimal
    counted_quantity: Decimal
    variance_delta: Decimal


class PhysicalCountCommitResponse(BaseModel):
    warehouse_id: str
    adjusted_items_count: int
    unchanged_items_count: int
    variances: list[PhysicalCountVarianceItem]


class StockMovementResponse(BaseModel):
    id: str
    warehouse_id: str
    warehouse_code: str
    warehouse_name_ar: str
    warehouse_name_fr: str
    warehouse_name_en: str
    item_id: str
    sku: str
    item_name_ar: str
    item_name_fr: str
    item_name_en: str
    movement_type: str
    quantity_delta: Decimal
    balance_after: Decimal
    unit_cost: Decimal
    reference_type: str | None
    reference_id: str | None
    expiry_date: date | None
    notes: str | None
    created_by_name: str | None
    created_at: datetime


class PaginatedStockMovementsResponse(BaseModel):
    movements: list[StockMovementResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ---------------------------------------------------------------------------
# 3. Purchase Orders, Supplier Invoices, Receipts, Payments & Returns
# ---------------------------------------------------------------------------


class PurchaseLineInput(BaseModel):
    item_id: str
    quantity: Decimal = Field(..., gt=Decimal("0"))
    unit_cost: Decimal = Field(..., ge=Decimal("0"))
    tax_rate: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    expiry_date: date | None = None


class CreatePurchaseRequest(BaseModel):
    branch_id: str
    warehouse_id: str
    supplier_id: str
    mode: Literal["order", "receipt"] = "receipt"
    items: list[PurchaseLineInput] = Field(..., min_length=1)
    paid_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    cash_session_id: str | None = None
    reference_note: str | None = Field(default=None, max_length=500)


class ReceivePurchaseOrderRequest(BaseModel):
    warehouse_id: str | None = None
    paid_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    cash_session_id: str | None = None
    reference_note: str | None = Field(default=None, max_length=500)


class PurchasePaymentInput(BaseModel):
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    cash_session_id: str | None = None
    reference_note: str | None = Field(default=None, max_length=500)


class PurchaseReturnRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)
    refund_method: PaymentMethodLiteral = "cash"
    cash_session_id: str | None = None


class PurchaseItemResponse(BaseModel):
    id: str
    item_id: str
    sku: str
    item_name_ar: str
    item_name_fr: str
    item_name_en: str
    track_inventory: bool
    quantity: Decimal
    unit_cost: Decimal
    tax_amount: Decimal
    line_total: Decimal


class PurchasePaymentRecordResponse(BaseModel):
    id: str
    direction: str
    payment_method: str
    amount: Decimal
    reference_note: str | None
    paid_at: datetime


class PurchaseResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    warehouse_id: str | None
    warehouse_code: str | None
    warehouse_name_ar: str | None
    warehouse_name_fr: str | None
    warehouse_name_en: str | None
    supplier_id: str
    supplier_code: str
    supplier_name: str
    supplier_balance_after: Decimal
    reference_number: str
    status: str
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    due_amount: Decimal
    currency_code: str
    created_by_id: str
    created_by_name: str
    purchased_at: datetime
    items: list[PurchaseItemResponse] = Field(default_factory=list)
    payments: list[PurchasePaymentRecordResponse] = Field(default_factory=list)


class PurchasesSummaryStats(BaseModel):
    total_purchases_count: int
    pending_orders_count: int
    received_total_amount: Decimal
    total_paid_amount: Decimal
    total_due_amount: Decimal


class PaginatedPurchasesResponse(BaseModel):
    purchases: list[PurchaseResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    summary: PurchasesSummaryStats


class PurchasesBootstrapResponse(BaseModel):
    suppliers: list[SupplierResponse]
    warehouses: list[WarehouseResponse]
    active_session_id: str | None
    payment_methods: list[PaymentMethodLiteral]
