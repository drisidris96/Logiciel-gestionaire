"""Cash register terminals, cashier sessions, and cash drawer transaction ledger."""


from __future__ import annotations

from typing import Optional
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    MoneyType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    ZERO_MONEY,
    utc_now,
)


class CashRegister(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Branch-specific physical or logical cash register drawer."""

    __tablename__ = "cash_registers"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_cash_register_org_code"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CashSession(Base, UUIDPrimaryKeyMixin):
    """Identifiable cashier shift session tracking expected vs counted DZD cash."""

    __tablename__ = "cash_sessions"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cash_register_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cash_registers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)  # open | closed
    opening_balance: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    expected_closing_balance: Mapped[Decimal] = mapped_column(
        MoneyType, default=ZERO_MONEY, nullable=False
    )
    actual_counted_balance: Mapped[Optional[Decimal]] = mapped_column(MoneyType, nullable=True)
    difference_amount: Mapped[Optional[Decimal]] = mapped_column(MoneyType, nullable=True)
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class CashTransaction(Base, UUIDPrimaryKeyMixin):
    """Append-only cash inflow/outflow ledger inside an active CashSession."""

    __tablename__ = "cash_transactions"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cash_session_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cash_sessions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    transaction_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # inflow | outflow | sale_payment | expense_payment | transfer
    amount: Mapped[Decimal] = mapped_column(MoneyType, nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
