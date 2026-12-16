"""Authentication, profile permissions, password change, language preference, and tenant switching."""

from datetime import UTC, datetime
import secrets

from pydantic import BaseModel, Field
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import (
    AuthContext,
    get_auth_context,
    get_user_role_codes,
    resolve_allowed_branch_ids,
    resolve_user_permissions,
)
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models import AuditLog, Organization, User, UserRole
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    SwitchOrganizationRequest,
    TokenResponse,
    UpdatePreferencesRequest,
    UserProfileResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def serialize_user_context(
    db: Session,
    user: User,
    active_org_id: str | None = None,
) -> UserProfileResponse:
    """Build complete RBAC and branch-scoped profile DTO for the frontend."""
    effective_org_id = active_org_id or user.organization_id
    roles = get_user_role_codes(user)
    perms = resolve_user_permissions(db, user)
    allowed_branches = resolve_allowed_branch_ids(user, effective_org_id)

    return UserProfileResponse(
        id=user.id,
        organization_id=user.organization_id,
        active_organization_id=effective_org_id,
        default_branch_id=user.default_branch_id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        preferred_language=user.preferred_language if user.preferred_language in ("ar", "fr", "en") else "ar",  # type: ignore[arg-type]
        is_superuser=user.is_superuser,
        roles=roles,
        permissions=perms,
        allowed_branch_ids=allowed_branches,
        last_login_at=user.last_login_at,
    )


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Authenticate an employee by username or email and record login history in audit_logs."""
    identifier = payload.username_or_email.strip().lower()
    user = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(
            or_(
                func.lower(User.username) == identifier,
                func.lower(User.email) == identifier,
            )
        )
    )

    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials or inactive user account",
        )

    org = db.get(Organization, user.organization_id)
    if not org or not org.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization is inactive",
        )

    user.last_login_at = datetime.now(UTC)
    role_codes = get_user_role_codes(user)

    db.add(
        AuditLog(
            organization_id=user.organization_id,
            branch_id=user.default_branch_id,
            user_id=user.id,
            action="auth.login",
            entity_type="user",
            entity_id=user.id,
            after_json={"username": user.username, "roles": role_codes},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(
        subject=user.id,
        organization_id=user.organization_id,
        roles=role_codes,
        branch_id=user.default_branch_id,
    )
    return TokenResponse(
        access_token=token,
        user=serialize_user_context(db, user, user.organization_id),
    )


@router.get("/me", response_model=UserProfileResponse)
def get_me(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Return the authenticated user's profile, active organization, roles, and permissions."""
    return serialize_user_context(db, ctx.user, ctx.active_organization_id)


@router.patch("/preferences", response_model=UserProfileResponse)
@router.post("/preferences", response_model=UserProfileResponse)
def update_preferences(
    payload: UpdatePreferencesRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Persist user's preferred language (ar, fr, en) immediately without requiring logout."""
    ctx.user.preferred_language = payload.preferred_language
    db.add(ctx.user)
    db.commit()
    db.refresh(ctx.user)
    return serialize_user_context(db, ctx.user, ctx.active_organization_id)


@router.post("/change-password", response_model=UserProfileResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> UserProfileResponse:
    """Verify current password, store new bcrypt hash, and log sensitive operation."""
    if not verify_password(payload.current_password, ctx.user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )

    ctx.user.password_hash = hash_password(payload.new_password)
    db.add(ctx.user)
    db.add(
        AuditLog(
            organization_id=ctx.active_organization_id,
            branch_id=ctx.user.default_branch_id,
            user_id=ctx.user.id,
            action="auth.password_changed",
            entity_type="user",
            entity_id=ctx.user.id,
            after_json={"username": ctx.user.username},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(ctx.user)
    return serialize_user_context(db, ctx.user, ctx.active_organization_id)


@router.post("/switch-organization", response_model=TokenResponse)
def switch_organization(
    payload: SwitchOrganizationRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Allow Super Administrator to switch active tenant context with full audit logging."""
    if not ctx.user.is_superuser and payload.organization_id != ctx.user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Super Administrators may switch across organizations",
        )

    target_org = db.get(Organization, payload.organization_id)
    if not target_org or not target_org.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target organization not found or inactive",
        )

    db.add(
        AuditLog(
            organization_id=target_org.id,
            user_id=ctx.user.id,
            action="auth.organization_switched",
            entity_type="organization",
            entity_id=target_org.id,
            before_json={"organization_id": ctx.active_organization_id},
            after_json={"organization_id": target_org.id, "code": target_org.code},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()

    token = create_access_token(
        subject=ctx.user.id,
        organization_id=target_org.id,
        roles=ctx.role_codes,
        branch_id=None,
    )
    return TokenResponse(
        access_token=token,
        user=serialize_user_context(db, ctx.user, target_org.id),
    )


class FirstRunSetupRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    username: str = Field(..., min_length=3, max_length=64)
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=8, max_length=128)


@router.get("/setup-status")
def get_setup_status(db: Session = Depends(get_db)) -> dict[str, bool]:
    """Return True only when the database has zero users and requires first-run admin setup."""
    has_user = db.scalar(select(User.id).limit(1)) is not None
    return {"needs_setup": not has_user}


@router.post("/setup-admin", response_model=TokenResponse, status_code=201)
def setup_first_admin(
    payload: FirstRunSetupRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> TokenResponse:
    """Create the initial Super Admin on a fresh database (never overwrites existing installations)."""
    if db.scalar(select(User.id).limit(1)) is not None:
        raise HTTPException(status_code=409, detail="Initial administrator setup already completed")
    if payload.password in ("SmartGestion@2026", "Cashier@2026"):
        raise HTTPException(status_code=400, detail="Default development passwords are not allowed")

    from app.db.seed import seed_database

    org = seed_database(db)
    # Disable any seeded dev cashier account (avoid deleting due to FK references in seeded demo rows)
    dev_cashier = db.scalar(select(User).where(User.username == "cashier"))
    if dev_cashier:
        dev_cashier.is_active = False
        dev_cashier.password_hash = hash_password(secrets.token_urlsafe(32))
    admin_user = db.scalar(select(User).where(User.username == "admin"))
    assert admin_user is not None
    admin_user.full_name = payload.full_name.strip()
    admin_user.username = payload.username.strip().lower()
    admin_user.email = payload.email.strip().lower()
    admin_user.password_hash = hash_password(payload.password)
    admin_user.is_active = True
    db.commit()
    db.refresh(admin_user)

    return login(
        payload=LoginRequest(username_or_email=admin_user.username, password=payload.password),
        request=request,
        db=db,
    )
