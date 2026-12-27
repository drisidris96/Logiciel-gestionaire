"""Customer and Supplier commercial partner models with exact Decimal balances and credit limits."""


from __future__ import annotations

from typing import Optional
from decimal import Decimal
from sqlalchemy import Boolean, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, MoneyType, TimestampMixin, UUIDPrimaryKeyMixin, ZERO_MONEY


class Customer(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Customer profile, credit limit, and running account balance."""

    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_customer_org_code"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    national_id_number: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    category: Mapped[str] = mapped_column(String(64), default="regular", nullable=False)

    opening_balance: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    credit_limit: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Supplier(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Supplier profile and running payable balance."""

    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_supplier_org_code"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    contact_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    tax_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

    opening_balance: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    current_balance: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
