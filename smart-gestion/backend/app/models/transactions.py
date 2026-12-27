"""POS Sales, Purchases, Line Items, Payments, and Expenses financial models."""


from __future__ import annotations

from typing import Optional, List
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import (
    Base,
    MoneyType,
    QuantityType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    ZERO_MONEY,
    utc_now,
)


class Sale(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Finalized POS or invoice sale header supporting idempotent offline sync and credit tracking."""

    __tablename__ = "sales"
    __table_args__ = (
        UniqueConstraint("organization_id", "invoice_number", name="uq_sale_org_invoice"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_sale_org_idempotency"),
        Index("ix_sales_org_branch_sold_at", "organization_id", "branch_id", "sold_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True
    )
    cash_session_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("cash_sessions.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    business_activity_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("business_activities.id", ondelete="SET NULL"), nullable=True
    )

    invoice_number: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="completed", nullable=False
    )  # completed | partially_paid | credit | returned | cancelled

    subtotal_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    due_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code"), default="DZD", nullable=False
    )

    idempotency_key: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    cancelled_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    cancel_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    sold_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    items: Mapped[List["SaleItem"]] = relationship(back_populates="sale", cascade="all, delete-orphan")


class SaleItem(Base, UUIDPrimaryKeyMixin):
    """Line item belonging to a Sale, supporting mixed physical items and services."""

    __tablename__ = "sale_items"

    sale_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("sales.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("items.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    item_name_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(QuantityType, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    cost_price: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    discount_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)

    sale: Mapped["Sale"] = relationship(back_populates="items")


class Purchase(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Purchase order or supplier invoice header."""

    __tablename__ = "purchases"
    __table_args__ = (
        UniqueConstraint("organization_id", "reference_number", name="uq_purchase_org_reference"),
        Index("ix_purchases_org_branch_date", "organization_id", "branch_id", "purchased_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    warehouse_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="SET NULL"), nullable=True
    )
    supplier_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("suppliers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    reference_number: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="received", nullable=False
    )  # draft | ordered | received | partially_paid | paid | returned

    subtotal_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    due_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code"), default="DZD", nullable=False
    )

    created_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    purchased_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    items: Mapped[List["PurchaseItem"]] = relationship(
        back_populates="purchase", cascade="all, delete-orphan"
    )


class PurchaseItem(Base, UUIDPrimaryKeyMixin):
    """Line item belonging to a Purchase."""

    __tablename__ = "purchase_items"

    purchase_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("purchases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("items.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    quantity: Mapped[Decimal] = mapped_column(QuantityType, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)

    purchase: Mapped["Purchase"] = relationship(back_populates="items")


class Payment(Base, UUIDPrimaryKeyMixin):
    """Unified inbound/outbound payment receipt across cash, card, and bank transfers."""

    __tablename__ = "payments"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    direction: Mapped[str] = mapped_column(String(16), nullable=False)  # inbound | outbound
    payment_method: Mapped[str] = mapped_column(
        String(32), default="cash", nullable=False
    )  # cash | card | bank_transfer | check
    amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code"), default="DZD", nullable=False
    )

    customer_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True
    )
    supplier_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True
    )
    sale_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("sales.id", ondelete="SET NULL"), nullable=True
    )
    purchase_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("purchases.id", ondelete="SET NULL"), nullable=True
    )
    cash_session_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("cash_sessions.id", ondelete="SET NULL"), nullable=True
    )
    reference_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    paid_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class Expense(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Operating expense voucher scoped by branch and financial category."""

    __tablename__ = "expenses"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    cash_session_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("cash_sessions.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code"), default="DZD", nullable=False
    )
    payment_method: Mapped[str] = mapped_column(String(32), default="cash", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    incurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
