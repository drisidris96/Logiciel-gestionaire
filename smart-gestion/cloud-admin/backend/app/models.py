"""Cloud Owner Platform — SQLAlchemy 2.0 Models."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class OwnerUser(Base):
    __tablename__ = "owner_users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # super_admin|admin|sales|support|custom
    permissions_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    totp_secret: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CloudCustomer(Base):
    __tablename__ = "cloud_customers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone: Mapped[str] = mapped_column(String(40), nullable=False)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    assigned_employee_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("owner_users.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class CloudLicense(Base):
    __tablename__ = "cloud_licenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    serial_number: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    customer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cloud_customers.id", ondelete="CASCADE"), nullable=False, index=True
    )
    issued_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("owner_users.id", ondelete="RESTRICT"), nullable=False
    )
    license_type: Mapped[str] = mapped_column(String(32), nullable=False)
    max_devices: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="unused", nullable=False)  # unused|active|expired|suspended|revoked
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    signed_envelope_json: Mapped[dict] = mapped_column(JSON, nullable=False)


class CloudDevice(Base):
    __tablename__ = "cloud_devices"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    license_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cloud_licenses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    device_id: Mapped[str] = mapped_column(String(64), nullable=False)
    device_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(16), default="CLIENT", nullable=False)
    transport: Mapped[str] = mapped_column(String(16), default="lan", nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="authorized", nullable=False)
    first_activated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PlanPrice(Base):
    __tablename__ = "plan_prices"

    license_type: Mapped[str] = mapped_column(String(32), primary_key=True)
    price_dzd: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class LicenseSale(Base):
    __tablename__ = "license_sales"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    license_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cloud_licenses.id", ondelete="CASCADE"), nullable=False
    )
    customer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("cloud_customers.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("owner_users.id", ondelete="RESTRICT"), nullable=False
    )
    sale_type: Mapped[str] = mapped_column(String(24), default="new", nullable=False)  # new|renewal
    amount_dzd: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    paid_dzd: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)
    payment_status: Mapped[str] = mapped_column(String(24), default="unpaid", nullable=False)  # paid|partial|unpaid
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class CloudAuditLog(Base):
    """Append-only immutable audit trail."""
    __tablename__ = "cloud_audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    actor_username: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    target_type: Mapped[str] = mapped_column(String(40), nullable=False)
    target_id: Mapped[str] = mapped_column(String(64), nullable=False)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
