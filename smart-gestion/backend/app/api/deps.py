"""FastAPI authentication, tenant isolation, branch scoping, and fine-grained RBAC dependencies."""


from __future__ import annotations
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Organization, Permission, RolePermission, User, UserRole


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    """Resolved request identity carrying active tenant organization, permissions, and branch scope."""

    user: User
    active_organization_id: str
    role_codes: list[str]
    permission_codes: list[str]
    allowed_branch_ids: list[str] | None  # None means unrestricted across all branches of the org


def get_user_role_codes(user: User) -> list[str]:
    """Extract unique role codes assigned to a user."""
    codes: list[str] = []
    for ur in user.user_roles:
        if ur.role and ur.role.code not in codes:
            codes.append(ur.role.code)
    return codes


def resolve_user_permissions(db: Session, user: User) -> list[str]:
    """Compute effective permission codes granted to the user via RBAC roles."""
    role_codes = get_user_role_codes(user)
    if user.is_superuser or "super_admin" in role_codes:
        all_codes = db.scalars(select(Permission.code).order_by(Permission.code)).all()
        return list(all_codes)

    role_ids = [ur.role_id for ur in user.user_roles if ur.role_id]
    if not role_ids:
        return []

    codes = db.scalars(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id.in_(role_ids))
        .distinct()
        .order_by(Permission.code)
    ).all()
    return list(codes)


def resolve_allowed_branch_ids(user: User, active_org_id: str) -> list[str] | None:
    """Return None if user has organization-wide branch visibility, else list of allowed branch IDs."""
    role_codes = get_user_role_codes(user)
    if user.is_superuser or any(r in ("super_admin", "admin") for r in role_codes):
        return None
    if user.organization_id != active_org_id:
        return []

    branch_ids: list[str] = []
    for ur in user.user_roles:
        if ur.branch_id is None:
            return None
        if ur.branch_id not in branch_ids:
            branch_ids.append(ur.branch_id)

    if not branch_ids and user.default_branch_id:
        branch_ids.append(user.default_branch_id)
    return branch_ids


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Validate Bearer JWT token and resolve active tenant, roles, permissions, and branch access."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        ) from exc

    user_id = payload.get("sub")
    token_org_id = payload.get("org_id")
    if not user_id or not token_org_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token payload",
        )

    user = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id)
    )
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account inactive or not found",
        )

    # Strict tenant isolation: non-superusers can NEVER operate outside their own organization_id
    if user.organization_id != token_org_id and not user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cross-organization access denied",
        )

    org = db.get(Organization, token_org_id)
    if not org or not org.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Target organization is inactive or does not exist",
        )

    role_codes = get_user_role_codes(user)
    perm_codes = resolve_user_permissions(db, user)
    allowed_branches = resolve_allowed_branch_ids(user, token_org_id)

    return AuthContext(
        user=user,
        active_organization_id=token_org_id,
        role_codes=role_codes,
        permission_codes=perm_codes,
        allowed_branch_ids=allowed_branches,
    )


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    """Backward-compatible dependency yielding the authenticated User ORM entity."""
    return ctx.user


def require_permission(permission_code: str) -> Callable[[AuthContext], AuthContext]:
    """Dependency factory enforcing a specific fine-grained permission code."""

    def _guard(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        if ctx.user.is_superuser or "super_admin" in ctx.role_codes:
            return ctx
        if permission_code not in ctx.permission_codes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return ctx

    return _guard
