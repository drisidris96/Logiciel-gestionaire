"""Phase 2 Multi-Organization, Multi-Branch, and Business Activities management router."""


from __future__ import annotations

from typing import List
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_permission
from app.core.database import get_db
from app.db.seed import DEFAULT_MODULES
from app.models import (
    AuditLog,
    Branch,
    BusinessActivity,
    CashRegister,
    Organization,
    OrganizationModule,
    User,
    Warehouse,
)
from app.schemas.organizations import (
    BranchDetailResponse,
    BusinessActivityResponse,
    CreateBranchRequest,
    CreateBusinessActivityRequest,
    CreateOrganizationRequest,
    OrganizationListItemResponse,
    UpdateBranchRequest,
)

router = APIRouter(tags=["Organizations & Branches"])


def _serialize_branch(
    db: Session,
    branch: Branch,
    activities_by_id: dict[str, BusinessActivity],
) -> BranchDetailResponse:
    act = activities_by_id.get(branch.business_activity_id) if branch.business_activity_id else None
    wh_count = (
        db.scalar(select(func.count(Warehouse.id)).where(Warehouse.branch_id == branch.id))
        or 0
    )
    reg_count = (
        db.scalar(select(func.count(CashRegister.id)).where(CashRegister.branch_id == branch.id))
        or 0
    )
    return BranchDetailResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        code=branch.code,
        name_ar=branch.name_ar,
        name_fr=branch.name_fr,
        name_en=branch.name_en,
        business_activity_id=branch.business_activity_id,
        activity_name_ar=act.name_ar if act else None,
        activity_name_fr=act.name_fr if act else None,
        activity_name_en=act.name_en if act else None,
        address=branch.address,
        phone=branch.phone,
        is_main=branch.is_main,
        is_active=branch.is_active,
        warehouse_count=wh_count,
        cash_register_count=reg_count,
        created_at=branch.created_at,
    )


@router.get("/organizations", response_model=List[OrganizationListItemResponse])
def list_organizations(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[OrganizationListItemResponse]:
    """List organizations visible to caller (all for Super Admin, isolated tenant for standard users)."""
    query = select(Organization).order_by(Organization.created_at.asc())
    if not ctx.user.is_superuser:
        query = query.where(Organization.id == ctx.user.organization_id)

    orgs = db.scalars(query).all()
    results: list[OrganizationListItemResponse] = []
    for org in orgs:
        b_count = (
            db.scalar(select(func.count(Branch.id)).where(Branch.organization_id == org.id))
            or 0
        )
        u_count = (
            db.scalar(select(func.count(User.id)).where(User.organization_id == org.id))
            or 0
        )
        results.append(
            OrganizationListItemResponse(
                id=org.id,
                code=org.code,
                name_ar=org.name_ar,
                name_fr=org.name_fr,
                name_en=org.name_en,
                tax_id=org.tax_id,
                phone=org.phone,
                default_currency_code=org.default_currency_code,
                default_language=org.default_language if org.default_language in ("ar", "fr", "en") else "ar",  # type: ignore[arg-type]
                timezone=org.timezone,
                brand_color=org.brand_color,
                is_active=org.is_active,
                branch_count=b_count,
                user_count=u_count,
                created_at=org.created_at,
            )
        )
    return results


@router.post(
    "/organizations",
    response_model=OrganizationListItemResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_organization(
    payload: CreateOrganizationRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("organizations.manage")),
    db: Session = Depends(get_db),
) -> OrganizationListItemResponse:
    """Create a new isolated Organization with default modules, main branch, warehouse, and register."""
    if not ctx.user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Administrators can create new organizations",
        )

    code_clean = payload.code.strip().upper()
    existing = db.scalar(select(Organization).where(Organization.code == code_clean))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Organization code '{code_clean}' already exists",
        )

    org = Organization(
        code=code_clean,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        tax_id=payload.tax_id,
        commercial_register=payload.commercial_register,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        default_currency_code="DZD",
        default_language=payload.default_language,
        timezone="Africa/Algiers",
        brand_color=payload.brand_color,
        is_active=True,
    )
    db.add(org)
    db.flush()

    for mod_key, enabled in DEFAULT_MODULES:
        db.add(
            OrganizationModule(
                organization_id=org.id,
                module_key=mod_key,
                is_enabled=enabled,
                config_json={"version": 1},
            )
        )

    main_branch = Branch(
        organization_id=org.id,
        business_activity_id=payload.business_activity_id,
        code="BR-MAIN-01",
        name_ar=f"الفرع الرئيسي — {org.name_ar}",
        name_fr=f"Siège Principal — {org.name_fr}",
        name_en=f"Main Branch — {org.name_en}",
        address=payload.address,
        phone=payload.phone,
        is_main=True,
        is_active=True,
    )
    db.add(main_branch)
    db.flush()

    db.add(
        Warehouse(
            organization_id=org.id,
            branch_id=main_branch.id,
            code="WH-MAIN-01",
            name_ar="المخزن الرئيسي",
            name_fr="Entrepôt Principal",
            name_en="Main Warehouse",
            is_default=True,
            is_active=True,
        )
    )
    db.add(
        CashRegister(
            organization_id=org.id,
            branch_id=main_branch.id,
            code="REG-MAIN-01",
            name="الصندوق الرئيسي 01",
            current_balance=Decimal("0.00"),
            is_active=True,
        )
    )

    db.add(
        AuditLog(
            organization_id=org.id,
            branch_id=main_branch.id,
            user_id=ctx.user.id,
            action="organizations.created",
            entity_type="organization",
            entity_id=org.id,
            after_json={"code": org.code, "name_en": org.name_en},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(org)

    return OrganizationListItemResponse(
        id=org.id,
        code=org.code,
        name_ar=org.name_ar,
        name_fr=org.name_fr,
        name_en=org.name_en,
        tax_id=org.tax_id,
        phone=org.phone,
        default_currency_code=org.default_currency_code,
        default_language=org.default_language if org.default_language in ("ar", "fr", "en") else "ar",  # type: ignore[arg-type]
        timezone=org.timezone,
        brand_color=org.brand_color,
        is_active=org.is_active,
        branch_count=1,
        user_count=0,
        created_at=org.created_at,
    )


@router.get("/branches", response_model=List[BranchDetailResponse])
def list_branches(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[BranchDetailResponse]:
    """List branches in the active organization (filtered by branch access restrictions if scoped)."""
    org_id = ctx.active_organization_id
    activities_by_id = {
        a.id: a for a in db.scalars(select(BusinessActivity)).all()
    }

    filters = [Branch.organization_id == org_id]
    if ctx.allowed_branch_ids is not None:
        filters.append(Branch.id.in_(ctx.allowed_branch_ids))

    branches = db.scalars(
        select(Branch).where(*filters).order_by(Branch.is_main.desc(), Branch.code.asc())
    ).all()
    return [_serialize_branch(db, b, activities_by_id) for b in branches]


@router.post("/branches", response_model=BranchDetailResponse, status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: CreateBranchRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("branches.manage")),
    db: Session = Depends(get_db),
) -> BranchDetailResponse:
    """Create a branch in the active organization with optional warehouse & cash register provisioning."""
    org_id = ctx.active_organization_id
    code_clean = payload.code.strip().upper()

    exists = db.scalar(
        select(Branch).where(Branch.organization_id == org_id, Branch.code == code_clean)
    )
    if exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Branch code '{code_clean}' already exists in this organization",
        )

    if payload.business_activity_id:
        act = db.get(BusinessActivity, payload.business_activity_id)
        if not act:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid business activity ID",
            )

    if payload.is_main:
        for existing_br in db.scalars(
            select(Branch).where(Branch.organization_id == org_id, Branch.is_main.is_(True))
        ).all():
            existing_br.is_main = False

    branch = Branch(
        organization_id=org_id,
        business_activity_id=payload.business_activity_id,
        code=code_clean,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        address=payload.address,
        phone=payload.phone,
        is_main=payload.is_main,
        is_active=True,
    )
    db.add(branch)
    db.flush()

    if payload.auto_create_warehouse_and_register:
        db.add(
            Warehouse(
                organization_id=org_id,
                branch_id=branch.id,
                code=f"WH-{code_clean}",
                name_ar=f"مخزن {branch.name_ar}",
                name_fr=f"Entrepôt {branch.name_fr}",
                name_en=f"{branch.name_en} Warehouse",
                is_default=False,
                is_active=True,
            )
        )
        db.add(
            CashRegister(
                organization_id=org_id,
                branch_id=branch.id,
                code=f"REG-{code_clean}",
                name=f"صندوق {branch.name_ar}",
                current_balance=Decimal("0.00"),
                is_active=True,
            )
        )

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="branches.created",
            entity_type="branch",
            entity_id=branch.id,
            after_json={
                "code": branch.code,
                "name_en": branch.name_en,
                "auto_provisioned": payload.auto_create_warehouse_and_register,
            },
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(branch)

    activities_by_id = {a.id: a for a in db.scalars(select(BusinessActivity)).all()}
    return _serialize_branch(db, branch, activities_by_id)


@router.put("/branches/{branch_id}", response_model=BranchDetailResponse)
@router.post("/branches/{branch_id}", response_model=BranchDetailResponse)
def update_branch(
    branch_id: str,
    payload: UpdateBranchRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("branches.manage")),
    db: Session = Depends(get_db),
) -> BranchDetailResponse:
    """Update branch names, business activity, main designation, or active status."""
    org_id = ctx.active_organization_id
    branch = db.scalar(
        select(Branch).where(Branch.id == branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")

    if branch.is_main and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot deactivate the primary headquarters branch",
        )

    before_snapshot = {
        "name_ar": branch.name_ar,
        "is_active": branch.is_active,
        "is_main": branch.is_main,
    }

    if payload.is_main and not branch.is_main:
        for other in db.scalars(
            select(Branch).where(Branch.organization_id == org_id, Branch.id != branch.id)
        ).all():
            other.is_main = False

    branch.name_ar = payload.name_ar.strip()
    branch.name_fr = payload.name_fr.strip()
    branch.name_en = payload.name_en.strip()
    branch.business_activity_id = payload.business_activity_id
    branch.address = payload.address
    branch.phone = payload.phone
    branch.is_main = payload.is_main
    branch.is_active = payload.is_active

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="branches.updated",
            entity_type="branch",
            entity_id=branch.id,
            before_json=before_snapshot,
            after_json={
                "name_ar": branch.name_ar,
                "is_active": branch.is_active,
                "is_main": branch.is_main,
            },
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(branch)

    activities_by_id = {a.id: a for a in db.scalars(select(BusinessActivity)).all()}
    return _serialize_branch(db, branch, activities_by_id)


@router.get("/business-activities", response_model=List[BusinessActivityResponse])
def list_business_activities(
    _ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[BusinessActivityResponse]:
    """List all active system and custom business activities."""
    activities = db.scalars(
        select(BusinessActivity).order_by(BusinessActivity.is_system.desc(), BusinessActivity.code.asc())
    ).all()
    return [
        BusinessActivityResponse(
            id=a.id,
            code=a.code,
            name_ar=a.name_ar,
            name_fr=a.name_fr,
            name_en=a.name_en,
            is_system=a.is_system,
            is_active=a.is_active,
        )
        for a in activities
    ]


@router.post(
    "/business-activities",
    response_model=BusinessActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_business_activity(
    payload: CreateBusinessActivityRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("branches.manage")),
    db: Session = Depends(get_db),
) -> BusinessActivityResponse:
    """Create a custom business activity vertical in Arabic, French, and English."""
    exists = db.scalar(select(BusinessActivity).where(BusinessActivity.code == payload.code))
    if exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Business activity '{payload.code}' already exists",
        )

    act = BusinessActivity(
        code=payload.code,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        is_system=False,
        is_active=True,
    )
    db.add(act)
    db.flush()

    db.add(
        AuditLog(
            organization_id=ctx.active_organization_id,
            user_id=ctx.user.id,
            action="business_activities.created",
            entity_type="business_activity",
            entity_id=act.id,
            after_json={"code": act.code, "name_en": act.name_en},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(act)

    return BusinessActivityResponse(
        id=act.id,
        code=act.code,
        name_ar=act.name_ar,
        name_fr=act.name_fr,
        name_en=act.name_en,
        is_system=act.is_system,
        is_active=act.is_active,
    )
