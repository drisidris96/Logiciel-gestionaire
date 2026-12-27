"""Catalog entities: Currencies, Units, ItemCategories, unified Items (products/services), and Barcodes."""


from __future__ import annotations

from typing import Optional, Dict
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    MoneyType,
    QuantityType,
    RateType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    ZERO_MONEY,
    ZERO_QTY,
)


class Currency(Base, TimestampMixin):
    """ISO currency registry with Algerian Dinar (DZD / دج) as system default."""

    __tablename__ = "currencies"

    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name_ar: Mapped[str] = mapped_column(String(100), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(100), nullable=False)
    name_en: Mapped[str] = mapped_column(String(100), nullable=False)
    symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    decimal_places: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    exchange_rate_to_base: Mapped[Decimal] = mapped_column(
        RateType, default=Decimal("1.000000"), nullable=False
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Unit(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Unit of measurement (Piece, Kg, Liter, Meter, Box, Service Hour, etc.)."""

    __tablename__ = "units"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_unit_org_code"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(80), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(80), nullable=False)
    name_en: Mapped[str] = mapped_column(String(80), nullable=False)
    allow_decimals: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ItemCategory(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Hierarchical product and service categories."""

    __tablename__ = "item_categories"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    parent_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("item_categories.id", ondelete="SET NULL"), nullable=True
    )
    name_ar: Mapped[str] = mapped_column(String(160), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(160), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Item(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Unified catalog item supporting physical products, services, non-stock items, packages, and custom items."""

    __tablename__ = "items"
    __table_args__ = (UniqueConstraint("organization_id", "sku", name="uq_item_org_sku"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("item_categories.id", ondelete="SET NULL"), nullable=True
    )
    unit_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("units.id", ondelete="SET NULL"), nullable=True
    )
    default_supplier_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True
    )
    business_activity_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("business_activities.id", ondelete="SET NULL"), nullable=True
    )

    item_type: Mapped[str] = mapped_column(
        String(32), default="physical", nullable=False, index=True
    )  # physical | service | non_stock | package | custom
    sku: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    primary_barcode: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)

    name_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(200), nullable=False)
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    purchase_price: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    selling_price: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    wholesale_price: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=ZERO_MONEY, nullable=False)

    track_inventory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_stock_level: Mapped[Decimal] = mapped_column(QuantityType, default=ZERO_QTY, nullable=False)
    image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    custom_attributes_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ItemBarcode(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Multi-barcode registry per product enforcing organization-wide barcode uniqueness."""

    __tablename__ = "item_barcodes"
    __table_args__ = (
        UniqueConstraint("organization_id", "barcode_value", name="uq_org_barcode_value"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    barcode_value: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    barcode_standard: Mapped[str] = mapped_column(
        String(24), default="EAN13", nullable=False
    )  # EAN13 | CODE128
    is_internal_generated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
