"""Pydantic v2 schemas for Phase 4 Point of Sale (POS), Sales Invoices, Payments, Returns, and Cash Register Management."""


from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


PaymentMethodLiteral = Literal["cash", "card", "ccp", "bank_transfer", "check"]
SaleStatusLiteral = Literal["completed", "partially_paid", "credit", "returned", "cancelled"]
CashTransactionTypeLiteral = Literal[
    "inflow", "outflow", "sale_payment", "expense_payment", "transfer"
]
ReceiptFormatLiteral = Literal["a4", "80mm", "58mm"]
DocumentLanguageLiteral = Literal["ar", "fr", "en"]


# ---------------------------------------------------------------------------
# POS Bootstrap & Reference Lookups
# ---------------------------------------------------------------------------


class PosCustomerLookup(BaseModel):
    id: str
    code: str
    full_name: str
    phone: str | None
    category: str
    current_balance: Decimal
    credit_limit: Decimal


class PosWarehouseLookup(BaseModel):
    id: str
    branch_id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str
    is_default: bool


class PosRegisterSummary(BaseModel):
    id: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    code: str
    name: str
    current_balance: Decimal
    is_active: bool
    open_session_id: str | None = None
    open_session_user_name: str | None = None
    open_session_opened_at: datetime | None = None


class PosBootstrapResponse(BaseModel):
    customers: list[PosCustomerLookup]
    warehouses: list[PosWarehouseLookup]
    registers: list[PosRegisterSummary]
    active_session_id: str | None
    payment_methods: list[PaymentMethodLiteral]


# ---------------------------------------------------------------------------
# Cash Register Sessions & Cash Ledger
# ---------------------------------------------------------------------------


class OpenCashSessionRequest(BaseModel):
    cash_register_id: str
    opening_balance: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    notes: str | None = None


class CloseCashSessionRequest(BaseModel):
    actual_counted_balance: Decimal = Field(..., ge=Decimal("0"))
    notes: str | None = None


class CreateCashTransactionRequest(BaseModel):
    transaction_type: Literal["inflow", "outflow", "expense_payment", "transfer"]
    amount: Decimal = Field(..., gt=Decimal("0"))
    description: str = Field(..., min_length=2, max_length=500)


class CashTransactionResponse(BaseModel):
    id: str
    cash_session_id: str
    transaction_type: str
    amount: Decimal
    reference_type: str | None
    reference_id: str | None
    description: str | None
    created_by_name: str | None = None
    created_at: datetime


class CashSessionResponse(BaseModel):
    id: str
    organization_id: str
    cash_register_id: str
    register_code: str
    register_name: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    user_id: str
    cashier_name: str
    status: Literal["open", "closed"]
    opening_balance: Decimal
    total_sales_cash: Decimal = Decimal("0.00")
    total_inflows: Decimal = Decimal("0.00")
    total_outflows: Decimal = Decimal("0.00")
    expected_closing_balance: Decimal
    actual_counted_balance: Decimal | None = None
    difference_amount: Decimal | None = None
    opened_at: datetime
    closed_at: datetime | None = None
    notes: str | None = None
    transactions: list[CashTransactionResponse] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# POS Sales Checkout, Split/Partial Payments, Returns & Cancellations
# ---------------------------------------------------------------------------


class SaleLineInput(BaseModel):
    item_id: str
    quantity: Decimal = Field(..., gt=Decimal("0"))
    unit_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))


class SalePaymentInput(BaseModel):
    payment_method: PaymentMethodLiteral = "cash"
    amount: Decimal = Field(..., gt=Decimal("0"))
    reference_note: str | None = None


class CreateSaleRequest(BaseModel):
    branch_id: str
    warehouse_id: str | None = None
    cash_session_id: str | None = None
    customer_id: str | None = None
    business_activity_id: str | None = None
    items: list[SaleLineInput] = Field(..., min_length=1)
    order_discount_amount: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    payments: list[SalePaymentInput] = Field(default_factory=list)
    allow_credit: bool = False
    idempotency_key: str | None = Field(default=None, max_length=80)


class SaleItemResponse(BaseModel):
    id: str
    item_id: str
    sku: str | None = None
    item_type: str = "physical"
    track_inventory: bool = True
    item_name_snapshot: str
    quantity: Decimal
    unit_price: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    line_total: Decimal


class SalePaymentResponse(BaseModel):
    id: str
    direction: str
    payment_method: str
    amount: Decimal
    reference_note: str | None = None
    paid_at: datetime


class SaleResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    warehouse_id: str | None
    cash_session_id: str | None
    customer_id: str | None
    customer_name: str | None = None
    customer_balance_after: Decimal | None = None
    invoice_number: str
    status: str
    subtotal_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    due_amount: Decimal
    change_due: Decimal = Decimal("0.00")
    currency_code: str
    idempotency_key: str | None = None
    cancel_reason: str | None = None
    created_by_id: str
    cashier_name: str
    sold_at: datetime
    items: list[SaleItemResponse] = Field(default_factory=list)
    payments: list[SalePaymentResponse] = Field(default_factory=list)


class PaginatedSalesResponse(BaseModel):
    sales: list[SaleResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ReturnSaleRequest(BaseModel):
    reason: str = Field(..., min_length=2, max_length=500)
    refund_method: PaymentMethodLiteral = "cash"
    cash_session_id: str | None = None


class CancelSaleRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class PaymentMethodBreakdown(BaseModel):
    payment_method: str
    total_amount: Decimal
    transaction_count: int


class DailySalesReportResponse(BaseModel):
    report_date: str
    branch_id: str | None = None
    total_sales_count: int
    completed_count: int
    returned_count: int
    cancelled_count: int
    gross_sales_total: Decimal
    total_discounts: Decimal
    total_tax: Decimal
    total_collected: Decimal
    total_credit_due: Decimal
    payment_breakdown: list[PaymentMethodBreakdown]
