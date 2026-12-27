"""Multi-warehouse inventory balances and immutable append-only stock movement ledger."""


from __future__ import annotations

from typing import Optional
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    QuantityType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    ZERO_QTY,
    utc_now,
)


class Warehouse(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Physical storage warehouse tied to an organization and branch."""

    __tablename__ = "warehouses"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_warehouse_org_code"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(160), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(160), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Inventory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Materialized per-warehouse stock level locked via SELECT ... FOR UPDATE on POS sales."""

    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("warehouse_id", "item_id", name="uq_inventory_warehouse_item"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity_on_hand: Mapped[Decimal] = mapped_column(QuantityType, default=ZERO_QTY, nullable=False)
    reserved_quantity: Mapped[Decimal] = mapped_column(QuantityType, default=ZERO_QTY, nullable=False)
    average_cost: Mapped[Decimal] = mapped_column(QuantityType, default=ZERO_QTY, nullable=False)


class StockMovement(Base, UUIDPrimaryKeyMixin):
    """Immutable append-only stock movement ledger recording every inventory mutation."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        Index("ix_stock_movements_org_item_date", "organization_id", "item_id", "created_at"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    warehouse_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("items.id", ondelete="CASCADE"), nullable=False
    )
    movement_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # entry | sale | purchase | return | transfer_in | transfer_out | adjustment | damaged | expired
    quantity_delta: Mapped[Decimal] = mapped_column(QuantityType, nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(QuantityType, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(QuantityType, default=ZERO_QTY, nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    expiry_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
