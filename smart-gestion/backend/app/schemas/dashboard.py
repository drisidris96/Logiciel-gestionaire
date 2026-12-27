"""Pydantic schemas for Main Dashboard KPIs, charts, alerts, and filter options."""


from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel


class LowStockAlertItem(BaseModel):
    item_id: str
    sku: str
    name_ar: str
    name_fr: str
    name_en: str
    warehouse_name_ar: str
    warehouse_name_fr: str
    warehouse_name_en: str
    quantity_on_hand: Decimal
    min_stock_level: Decimal


class RecentTransactionItem(BaseModel):
    id: str
    reference_number: str
    transaction_type: str  # sale | purchase | expense
    branch_name_ar: str
    branch_name_fr: str
    branch_name_en: str
    partner_name: str | None
    amount: Decimal
    status: str
    occurred_at: datetime


class DailySalesPoint(BaseModel):
    date_label: str
    sales_total: Decimal
    purchases_total: Decimal
    profit_estimate: Decimal


class FilterOption(BaseModel):
    id: str
    code: str
    name_ar: str
    name_fr: str
    name_en: str


class UserFilterOption(BaseModel):
    id: str
    full_name: str
    username: str


class PerformanceIndicators(BaseModel):
    gross_margin_percent: Decimal
    collection_rate_percent: Decimal
    average_basket_dzd: Decimal
    active_sessions_count: int


class DashboardSummaryResponse(BaseModel):
    currency_code: str
    currency_symbol: str

    total_sales: Decimal
    total_purchases: Decimal
    daily_revenue: Decimal
    monthly_revenue: Decimal
    total_expenses: Decimal
    net_profit: Decimal
    outstanding_customer_debts: Decimal
    outstanding_supplier_debts: Decimal
    customer_count: int
    supplier_count: int
    inventory_value: Decimal
    cash_register_balance: Decimal

    low_stock_alerts: list[LowStockAlertItem]
    recent_transactions: list[RecentTransactionItem]
    sales_chart: list[DailySalesPoint]
    performance_indicators: PerformanceIndicators

    branches: list[FilterOption]
    business_activities: list[FilterOption]
    users: list[UserFilterOption]
