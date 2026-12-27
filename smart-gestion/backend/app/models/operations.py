"""Generated printable documents, optional Travel Agency files, and offline sync deduplication log."""


from __future__ import annotations

from typing import Optional, Dict
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Date, DateTime, ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    MoneyType,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    ZERO_MONEY,
    utc_now,
)


class Document(Base, UUIDPrimaryKeyMixin):
    """Generated multilingual PDF/receipt/label record (ar, fr, en; A4, 80mm, 58mm, label)."""

    __tablename__ = "documents"

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(String(64), nullable=False)
    language: Mapped[str] = mapped_column(String(5), default="ar", nullable=False)
    format_size: Mapped[str] = mapped_column(String(24), default="A4", nullable=False)
    reference_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reference_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )


class TravelFile(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Optional Travel Agency & Tourism reservation file (Flight, Hotel, Visa, Umrah, Hajj)."""

    __tablename__ = "travel_files"
    __table_args__ = (
        UniqueConstraint("organization_id", "file_number", name="uq_travel_org_file_number"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="RESTRICT"), nullable=False
    )
    customer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    file_number: Mapped[str] = mapped_column(String(64), nullable=False)
    package_type: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # flight | hotel | visa | umrah | hajj | custom_tour
    destination: Mapped[str] = mapped_column(String(160), nullable=False)
    passport_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    visa_status: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    departure_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    return_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    ticket_price: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    service_charge: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(MoneyType, default=ZERO_MONEY, nullable=False)

    reservation_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    restricted_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )


class SyncOperation(Base, UUIDPrimaryKeyMixin):
    """Idempotency ledger preventing duplicate mutations during offline device synchronization."""

    __tablename__ = "sync_operations"
    __table_args__ = (
        UniqueConstraint("organization_id", "idempotency_key", name="uq_sync_org_idempotency"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_id: Mapped[str] = mapped_column(String(100), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    operation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="applied", nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    response_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
