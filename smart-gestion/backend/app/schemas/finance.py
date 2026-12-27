"""Pydantic v2 schemas for Phase 6 Customer Management, Accounting & Treasury, Expenses, Debts, and Multi-Report PDF/Excel Analytics."""


from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


PaymentMethodLiteral = Literal["cash", "card", "ccp", "bank_transfer", "check"]
DocumentLanguageLiteral = Literal["ar", "fr", "en"]
CustomerCategoryLiteral = Literal["regular", "wholesale", "vip", "corporate"]
ReportTypeLiteral = Literal[
    "sales",
    "purchases",
    "profit",
    "expenses",
    "inventory",
    "customers",
    "suppliers",
    "cashier",
    "user_activity",
    "branches",
    "products",
    "activities",
]


# ---------------------------------------------------------------------------
# 1. Customer Management, Attachments, Payments & Account Statements
# ---------------------------------------------------------------------------


class CustomerCreateRequest(BaseModel):
    code: str | None = Field(default=None, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    address: str | None = None
    national_id_number: str | None = Field(default=None, max_length=80)
    category: str = Field(default="regular", max_length=64)
    opening_balance: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0"))
    credit_limit: Decimal = Field(default=Decimal("50000.00"), ge=Decimal("0"))
    notes: str | None = None


class CustomerUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=160)
    address: str | None = None
    national_id_number: str | None = Field(default=None, max_length=80)
    category: str = Field(default="regular", max_length=64)
    credit_limit: Decimal = Field(default=Decimal("50000.00"), ge=Decimal("0"))
    notes: str | None = None
    is_archived: bool = False


class CustomerAttachmentResponse(BaseModel):
    id: str
    file_name: str
    file_url: str
    created_at: datetime


class CustomerResponse(BaseModel):
    id: str
    organization_id: str
    code: str
    full_name: str
    phone: str | None
    email: str | None
    address: str | None
    national_id_number: str | None
    category: str
    opening_balance: Decimal
    current_balance: Decimal
    credit_limit: Decimal
    total_sales: Decimal = Decimal("0.00")
    total_paid: Decimal = Decimal("0.00")
    sales_count: int = 0
    attachments_count: int = 0
    notes: str | None
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class CustomersSummaryStats(BaseModel):
    total_customers: int
    active_customers: int
    customers_with_debt: int
    over_limit_count: int
    total_receivable_debt: Decimal


class PaginatedCustomersResponse(BaseModel):
    customers: list[CustomerResponse]
    total: int
    summary: CustomersSummaryStats


class CustomerPaymentRequest(BaseModel):
    branch_id: str
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    sale_id: str | None = None
    cash_session_id: str | None = None
    reference_note: str | None = Field(default=None, max_length=500)


class CustomerPaymentResponse(BaseModel):
    payment_id: str
    customer_id: str
    sale_id: str | None
    amount: Decimal
    payment_method: str
    customer_balance_after: Decimal
    sale_due_after: Decimal | None = None
    sale_status_after: str | None = None
    paid_at: datetime


class CustomerStatementEntry(BaseModel):
    entry_date: datetime
    entry_type: Literal[
        "opening_balance",
        "sale_invoice",
        "sale_return",
        "payment",
        "travel_file",
        "travel_cancellation",
    ]
    reference: str
    description: str
    debit_amount: Decimal  # Increases customer debt owed to us
    credit_amount: Decimal  # Decreases customer debt (payments or returns)
    running_balance: Decimal


class CustomerStatementResponse(BaseModel):
    customer: CustomerResponse
    attachments: list[CustomerAttachmentResponse] = Field(default_factory=list)
    opening_balance: Decimal
    total_debit: Decimal
    total_credit: Decimal
    closing_balance: Decimal
    entries: list[CustomerStatementEntry]


# ---------------------------------------------------------------------------
# 2. Accounting, Treasury/Bank Accounts, Expenses, Income, Transfers & P&L
# ---------------------------------------------------------------------------


class FinancialCategoryConfig(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    kind: Literal["income", "expense"]
    name_ar: str = Field(..., min_length=2, max_length=120)
    name_fr: str = Field(..., min_length=2, max_length=120)
    name_en: str = Field(..., min_length=2, max_length=120)


class TreasuryAccountConfig(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    account_type: Literal["bank", "ccp", "treasury"]
    name_ar: str = Field(..., min_length=2, max_length=160)
    name_fr: str = Field(..., min_length=2, max_length=160)
    name_en: str = Field(..., min_length=2, max_length=160)
    account_number: str | None = Field(default=None, max_length=80)
    opening_balance: Decimal = Field(default=Decimal("0.00"))
    current_balance: Decimal = Decimal("0.00")
    is_active: bool = True


class AccountingStructureUpdateRequest(BaseModel):
    categories: list[FinancialCategoryConfig]
    accounts: list[TreasuryAccountConfig]


class AccountingStructureResponse(BaseModel):
    categories: list[FinancialCategoryConfig]
    accounts: list[TreasuryAccountConfig]


class ExpenseCreateRequest(BaseModel):
    branch_id: str
    category: str = Field(..., min_length=2, max_length=80)
    title: str = Field(..., min_length=2, max_length=200)
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    account_code: str | None = Field(default=None, max_length=64)
    cash_session_id: str | None = None
    notes: str | None = Field(default=None, max_length=500)


class ExpenseResponse(BaseModel):
    id: str
    organization_id: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    cash_session_id: str | None
    category: str
    title: str
    amount: Decimal
    currency_code: str
    payment_method: str
    notes: str | None
    created_by_name: str
    incurred_at: datetime


class IncomeCreateRequest(BaseModel):
    branch_id: str
    category: str = Field(..., min_length=2, max_length=80)
    title: str = Field(..., min_length=2, max_length=200)
    amount: Decimal = Field(..., gt=Decimal("0"))
    payment_method: PaymentMethodLiteral = "cash"
    account_code: str | None = Field(default=None, max_length=64)
    cash_session_id: str | None = None
    notes: str | None = Field(default=None, max_length=500)


class IncomeRecordResponse(BaseModel):
    id: str
    branch_id: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    category: str
    title: str
    amount: Decimal
    payment_method: str
    account_code: str | None
    paid_at: datetime


class CashTransferCreateRequest(BaseModel):
    branch_id: str
    from_account_code: str = Field(..., min_length=2, max_length=64)
    to_account_code: str = Field(..., min_length=2, max_length=64)
    amount: Decimal = Field(..., gt=Decimal("0"))
    cash_session_id: str | None = None
    cash_session_direction: Literal["none", "outflow", "inflow"] = "none"
    notes: str = Field(..., min_length=2, max_length=500)


class CashTransferRecordResponse(BaseModel):
    id: str
    branch_id: str
    from_account_code: str
    to_account_code: str
    amount: Decimal
    notes: str
    created_by_name: str
    transferred_at: str


class CategoryAmountBreakdown(BaseModel):
    category: str
    total_amount: Decimal
    count: int


class PeriodFinancialPoint(BaseModel):
    period: str
    sales_revenue: Decimal
    purchases_total: Decimal
    expenses_total: Decimal
    net_profit: Decimal


class BranchFinancialRow(BaseModel):
    branch_id: str
    branch_code: str
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    sales_revenue: Decimal
    expenses_total: Decimal
    purchases_total: Decimal
    net_profit: Decimal


class FinancialSummaryResponse(BaseModel):
    date_from: str | None
    date_to: str | None
    branch_id: str | None
    gross_sales_revenue: Decimal
    sales_discounts: Decimal
    sales_tax_collected: Decimal
    net_sales_revenue: Decimal
    cost_of_goods_sold: Decimal
    gross_profit: Decimal
    other_income_total: Decimal
    operating_expenses_total: Decimal
    net_profit: Decimal
    total_customer_receivables: Decimal
    total_supplier_payables: Decimal
    cash_registers_balance: Decimal
    treasury_accounts_balance: Decimal
    expenses_by_category: list[CategoryAmountBreakdown]
    daily_series: list[PeriodFinancialPoint]
    monthly_series: list[PeriodFinancialPoint]
    branch_breakdown: list[BranchFinancialRow]


class DebtsOverviewResponse(BaseModel):
    total_customer_receivables: Decimal
    total_supplier_payables: Decimal
    net_debt_position: Decimal
    customer_debtors: list[CustomerResponse]
    supplier_creditors: list[dict[str, object]]


# ---------------------------------------------------------------------------
# 3. Unified Reports & Analytics Hub (12 Report Types + PDF / Excel Export)
# ---------------------------------------------------------------------------


class ReportKpiItem(BaseModel):
    key: str
    label_ar: str
    label_fr: str
    label_en: str
    value: str
    is_money: bool = True


class ReportColumnDef(BaseModel):
    key: str
    label_ar: str
    label_fr: str
    label_en: str
    align: Literal["start", "end"] = "start"
    is_money: bool = False


class AnalyticsReportResponse(BaseModel):
    report_type: ReportTypeLiteral
    title_ar: str
    title_fr: str
    title_en: str
    date_from: str | None
    date_to: str | None
    branch_id: str | None
    kpis: list[ReportKpiItem]
    columns: list[ReportColumnDef]
    rows: list[dict[str, str]]
