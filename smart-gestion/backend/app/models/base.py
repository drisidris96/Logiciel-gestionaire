"""Declarative base and shared mixins for SMART GESTION relational schema."""


from __future__ import annotations
from datetime import datetime, timezone

UTC = timezone.utc
from decimal import Decimal
import uuid

from sqlalchemy import DateTime, Numeric, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def new_uuid() -> str:
    """Generate canonical 36-char UUID string for offline-safe distributed PKs."""
    return str(uuid.uuid4())


MoneyType = Numeric(18, 2)
QuantityType = Numeric(18, 4)
RateType = Numeric(18, 6)


class Base(DeclarativeBase):
    """Unified SQLAlchemy 2.0 declarative base."""


class UUIDPrimaryKeyMixin:
    """Standard UUID primary key mixin."""

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)


class TimestampMixin:
    """Created and updated audit timestamp mixin."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


ZERO_MONEY = Decimal("0.00")
ZERO_QTY = Decimal("0.0000")
