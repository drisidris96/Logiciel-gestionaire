"""Organization, branch, business activity, module activation, settings, and custom field models."""


from __future__ import annotations

from typing import Optional, List, Dict
from typing import Any
from sqlalchemy import Boolean, ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class BusinessActivity(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Supported business verticals (Retail, Supermarket, Clothing, Travel Agency, Services, etc.)."""

    __tablename__ = "business_activities"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name_ar: Mapped[str] = mapped_column(String(160), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(160), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Organization(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Isolated tenant company/organization entity."""

    __tablename__ = "organizations"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name_ar: Mapped[str] = mapped_column(String(200), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(200), nullable=False)
    name_en: Mapped[str] = mapped_column(String(200), nullable=False)
    tax_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    commercial_register: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    logo_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    default_currency_code: Mapped[str] = mapped_column(
        String(3), ForeignKey("currencies.code"), default="DZD", nullable=False
    )
    default_language: Mapped[str] = mapped_column(String(5), default="ar", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Algiers", nullable=False)
    date_format: Mapped[str] = mapped_column(String(32), default="DD/MM/YYYY", nullable=False)
    number_format: Mapped[str] = mapped_column(String(32), default="1 234,56", nullable=False)
    brand_color: Mapped[str] = mapped_column(String(24), default="#2563eb", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    branches: Mapped[List["Branch"]] = relationship(back_populates="organization")
    modules: Mapped[List["OrganizationModule"]] = relationship(back_populates="organization")


class Branch(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Physical store, agency office, or warehouse branch belonging to an organization."""

    __tablename__ = "branches"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_branch_org_code"),)

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    business_activity_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("business_activities.id"), nullable=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(160), nullable=False)
    name_fr: Mapped[str] = mapped_column(String(160), nullable=False)
    name_en: Mapped[str] = mapped_column(String(160), nullable=False)
    address: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    is_main: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    organization: Mapped["Organization"] = relationship(back_populates="branches")
    business_activity: Mapped["BusinessActivity | None"] = relationship()


class OrganizationModule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-organization feature flags activating/deactivating functional modules."""

    __tablename__ = "organization_modules"
    __table_args__ = (
        UniqueConstraint("organization_id", "module_key", name="uq_org_module_key"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    module_key: Mapped[str] = mapped_column(String(64), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)

    organization: Mapped["Organization"] = relationship(back_populates="modules")


class Setting(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Key-value structured settings scoped to organization and optional branch."""

    __tablename__ = "settings"
    __table_args__ = (
        UniqueConstraint("organization_id", "branch_id", "setting_key", name="uq_org_branch_setting"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    branch_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("branches.id", ondelete="CASCADE"), nullable=True
    )
    setting_key: Mapped[str] = mapped_column(String(120), nullable=False)
    setting_value_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)


class CustomField(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Administrator-defined custom fields per business activity and entity type."""

    __tablename__ = "custom_fields"
    __table_args__ = (
        UniqueConstraint("organization_id", "entity_type", "field_key", name="uq_org_entity_custom_field"),
    )

    organization_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    business_activity_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("business_activities.id"), nullable=True
    )
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    field_key: Mapped[str] = mapped_column(String(80), nullable=False)
    label_ar: Mapped[str] = mapped_column(String(160), nullable=False)
    label_fr: Mapped[str] = mapped_column(String(160), nullable=False)
    label_en: Mapped[str] = mapped_column(String(160), nullable=False)
    field_type: Mapped[str] = mapped_column(String(32), default="text", nullable=False)
    options_json: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
