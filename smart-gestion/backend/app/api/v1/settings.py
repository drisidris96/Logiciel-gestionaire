"""Organization settings, DZD regional config, company logo/identity, and modular activation endpoints."""


from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_permission
from app.core.database import get_db
from app.models import AuditLog, Branch, Currency, Organization, OrganizationModule
from app.schemas.settings import (
    BranchSummaryItem,
    ModuleToggleItem,
    OrganizationSettingsResponse,
    UpdateOrganizationSettingsRequest,
)

router = APIRouter(prefix="/settings", tags=["Settings"])


def _build_settings_response(db: Session, org: Organization) -> OrganizationSettingsResponse:
    currency = db.get(Currency, org.default_currency_code)
    modules = db.scalars(
        select(OrganizationModule)
        .where(OrganizationModule.organization_id == org.id)
        .order_by(OrganizationModule.module_key)
    ).all()
    branches = db.scalars(
        select(Branch)
        .where(Branch.organization_id == org.id)
        .order_by(Branch.is_main.desc(), Branch.code.asc())
    ).all()

    return OrganizationSettingsResponse(
        id=org.id,
        code=org.code,
        name_ar=org.name_ar,
        name_fr=org.name_fr,
        name_en=org.name_en,
        tax_id=org.tax_id,
        commercial_register=org.commercial_register,
        phone=org.phone,
        email=org.email,
        address=org.address,
        logo_url=org.logo_url,
        default_currency_code=org.default_currency_code,
        default_currency_symbol=currency.symbol if currency else "دج",
        default_language=org.default_language if org.default_language in ("ar", "fr", "en") else "ar",  # type: ignore[arg-type]
        timezone=org.timezone,
        date_format=org.date_format,
        number_format=org.number_format,
        brand_color=org.brand_color,
        modules=[
            ModuleToggleItem(module_key=m.module_key, is_enabled=m.is_enabled)
            for m in modules
        ],
        branches=[
            BranchSummaryItem(
                id=b.id,
                code=b.code,
                name_ar=b.name_ar,
                name_fr=b.name_fr,
                name_en=b.name_en,
                is_main=b.is_main,
                is_active=b.is_active,
            )
            for b in branches
        ],
    )


@router.get("/organization", response_model=OrganizationSettingsResponse)
def get_organization_settings(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> OrganizationSettingsResponse:
    """Fetch organization identity, regional DZD formatting, brand color, and enabled modules."""
    org = db.get(Organization, ctx.active_organization_id)
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return _build_settings_response(db, org)


@router.put("/organization", response_model=OrganizationSettingsResponse)
@router.post("/organization", response_model=OrganizationSettingsResponse)
def update_organization_settings(
    payload: UpdateOrganizationSettingsRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("settings.manage")),
    db: Session = Depends(get_db),
) -> OrganizationSettingsResponse:
    """Update organization profile, regional format, brand color, and module toggles (Admin/settings.manage)."""
    current_user = ctx.user
    org = db.get(Organization, ctx.active_organization_id)
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    before_snapshot = {
        "name_ar": org.name_ar,
        "brand_color": org.brand_color,
        "default_language": org.default_language,
    }

    org.name_ar = payload.name_ar
    org.name_fr = payload.name_fr
    org.name_en = payload.name_en
    org.tax_id = payload.tax_id
    org.commercial_register = payload.commercial_register
    org.phone = payload.phone
    org.email = payload.email
    org.address = payload.address
    org.logo_url = payload.logo_url
    org.default_language = payload.default_language
    org.timezone = payload.timezone
    org.date_format = payload.date_format
    org.number_format = payload.number_format
    org.brand_color = payload.brand_color

    existing_modules = {
        m.module_key: m
        for m in db.scalars(
            select(OrganizationModule).where(OrganizationModule.organization_id == org.id)
        ).all()
    }
    for mod_item in payload.modules:
        if mod_item.module_key in existing_modules:
            existing_modules[mod_item.module_key].is_enabled = mod_item.is_enabled
        else:
            db.add(
                OrganizationModule(
                    organization_id=org.id,
                    module_key=mod_item.module_key,
                    is_enabled=mod_item.is_enabled,
                )
            )

    db.add(
        AuditLog(
            organization_id=org.id,
            branch_id=current_user.default_branch_id,
            user_id=current_user.id,
            action="settings.organization_updated",
            entity_type="organization",
            entity_id=org.id,
            before_json=before_snapshot,
            after_json={
                "name_ar": org.name_ar,
                "brand_color": org.brand_color,
                "modules": [m.model_dump() for m in payload.modules],
            },
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(org)
    return _build_settings_response(db, org)
