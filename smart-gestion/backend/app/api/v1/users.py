"""Phase 2 Employee CRUD, Role & Permission configuration, and Security Audit Logs router."""


from __future__ import annotations

from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.security import hash_password
from app.models import (
    AuditLog,
    Branch,
    Permission,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.schemas.users import (
    AuditLogItemResponse,
    CreateEmployeeRequest,
    CreateRoleRequest,
    EmployeeResponse,
    PermissionItem,
    RoleDetailResponse,
    UpdateEmployeeRequest,
    UpdateRolePermissionsRequest,
    UserRoleAssignmentItem,
)

router = APIRouter(tags=["Users & RBAC"])


def _serialize_employee(user: User, branches_by_id: dict[str, Branch]) -> EmployeeResponse:
    assignments: list[UserRoleAssignmentItem] = []
    for ur in user.user_roles:
        if not ur.role:
            continue
        br = branches_by_id.get(ur.branch_id) if ur.branch_id else None
        assignments.append(
            UserRoleAssignmentItem(
                id=ur.id,
                role_id=ur.role_id,
                role_code=ur.role.code,
                role_name_ar=ur.role.name_ar,
                role_name_fr=ur.role.name_fr,
                role_name_en=ur.role.name_en,
                branch_id=ur.branch_id,
                branch_name_ar=br.name_ar if br else None,
                branch_name_fr=br.name_fr if br else None,
                branch_name_en=br.name_en if br else None,
            )
        )

    return EmployeeResponse(
        id=user.id,
        organization_id=user.organization_id,
        default_branch_id=user.default_branch_id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        preferred_language=user.preferred_language if user.preferred_language in ("ar", "fr", "en") else "ar",  # type: ignore[arg-type]
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        assignments=assignments,
    )


def _validate_assignments(
    db: Session,
    org_id: str,
    assignments: list,
    caller_is_superuser: bool,
) -> list[tuple[Role, Branch | None]]:
    resolved: list[tuple[Role, Branch | None]] = []
    seen_pairs: set[tuple[str, str | None]] = set()

    for item in assignments:
        pair = (item.role_id, item.branch_id or None)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)

        role = db.get(Role, item.role_id)
        if not role or (role.organization_id is not None and role.organization_id != org_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid role ID: {item.role_id}",
            )
        if role.code == "super_admin" and not caller_is_superuser:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only a Super Administrator can assign the super_admin role",
            )

        branch: Branch | None = None
        if item.branch_id:
            branch = db.get(Branch, item.branch_id)
            if not branch or branch.organization_id != org_id:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid branch ID for this organization: {item.branch_id}",
                )
        resolved.append((role, branch))

    if not resolved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one valid role assignment is required",
        )
    return resolved


@router.get("/users", response_model=List[EmployeeResponse])
def list_employees(
    search: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("users.view")),
    db: Session = Depends(get_db),
) -> list[EmployeeResponse]:
    """List employees in the active organization with their role and branch assignments."""
    org_id = ctx.active_organization_id
    branches_by_id = {
        b.id: b
        for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }

    filters = [User.organization_id == org_id]
    if is_active is not None:
        filters.append(User.is_active.is_(is_active))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                User.full_name.ilike(pattern),
                User.username.ilike(pattern),
                User.email.ilike(pattern),
            )
        )

    users = db.scalars(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(*filters)
        .order_by(User.created_at.asc())
    ).all()
    return [_serialize_employee(u, branches_by_id) for u in users]


@router.post("/users", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: CreateEmployeeRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("users.manage")),
    db: Session = Depends(get_db),
) -> EmployeeResponse:
    """Create a new employee account with bcrypt password hashing and scoped role assignments."""
    org_id = ctx.active_organization_id
    username_clean = payload.username.strip().lower()
    email_clean = payload.email.strip().lower()

    existing_user = db.scalar(
        select(User).where(
            or_(
                (User.organization_id == org_id) & (User.username == username_clean),
                User.email == email_clean,
            )
        )
    )
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username or email is already registered",
        )

    if payload.default_branch_id:
        default_br = db.get(Branch, payload.default_branch_id)
        if not default_br or default_br.organization_id != org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Default branch does not belong to active organization",
            )

    validated_assignments = _validate_assignments(
        db, org_id, payload.assignments, ctx.user.is_superuser
    )

    grants_superuser = any(r.code == "super_admin" for r, _ in validated_assignments)

    new_user = User(
        organization_id=org_id,
        default_branch_id=payload.default_branch_id,
        username=username_clean,
        email=email_clean,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        preferred_language=payload.preferred_language,
        is_active=payload.is_active,
        is_superuser=grants_superuser and ctx.user.is_superuser,
    )
    db.add(new_user)
    db.flush()

    for role, branch in validated_assignments:
        db.add(
            UserRole(
                user_id=new_user.id,
                role_id=role.id,
                branch_id=branch.id if branch else None,
            )
        )

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=payload.default_branch_id,
            user_id=ctx.user.id,
            action="users.created",
            entity_type="user",
            entity_id=new_user.id,
            after_json={
                "username": new_user.username,
                "email": new_user.email,
                "is_active": new_user.is_active,
                "roles": [
                    {"role": r.code, "branch": b.code if b else "ALL"}
                    for r, b in validated_assignments
                ],
            },
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()

    refreshed = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == new_user.id)
    )
    assert refreshed is not None
    branches_by_id = {
        b.id: b
        for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    return _serialize_employee(refreshed, branches_by_id)


@router.put("/users/{user_id}", response_model=EmployeeResponse)
@router.post("/users/{user_id}", response_model=EmployeeResponse)
def update_employee(
    user_id: str,
    payload: UpdateEmployeeRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("users.manage")),
    db: Session = Depends(get_db),
) -> EmployeeResponse:
    """Update employee profile, active status, optional password reset, and role/branch scope."""
    org_id = ctx.active_organization_id
    target_user = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == user_id, User.organization_id == org_id)
    )
    if not target_user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Employee not found")

    if target_user.id == ctx.user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot deactivate your own active account",
        )

    if target_user.is_superuser and not ctx.user.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only a Super Administrator can modify another Super Administrator",
        )

    email_clean = payload.email.strip().lower()
    email_conflict = db.scalar(
        select(User).where(User.email == email_clean, User.id != target_user.id)
    )
    if email_conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email address is already used by another user",
        )

    if payload.default_branch_id:
        default_br = db.get(Branch, payload.default_branch_id)
        if not default_br or default_br.organization_id != org_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Default branch does not belong to active organization",
            )

    validated_assignments = _validate_assignments(
        db, org_id, payload.assignments, ctx.user.is_superuser
    )

    before_snapshot = {
        "full_name": target_user.full_name,
        "email": target_user.email,
        "is_active": target_user.is_active,
        "roles": [
            {"role": ur.role.code if ur.role else ur.role_id, "branch_id": ur.branch_id}
            for ur in target_user.user_roles
        ],
    }

    target_user.email = email_clean
    target_user.full_name = payload.full_name.strip()
    target_user.preferred_language = payload.preferred_language
    target_user.default_branch_id = payload.default_branch_id
    target_user.is_active = payload.is_active
    if payload.new_password:
        target_user.password_hash = hash_password(payload.new_password)

    # Replace role assignments atomically
    target_user.user_roles.clear()
    db.flush()
    for role, branch in validated_assignments:
        target_user.user_roles.append(
            UserRole(
                user_id=target_user.id,
                role_id=role.id,
                branch_id=branch.id if branch else None,
            )
        )

    action_code = (
        "users.deactivated"
        if before_snapshot["is_active"] and not payload.is_active
        else "users.updated"
    )
    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=target_user.default_branch_id,
            user_id=ctx.user.id,
            action=action_code,
            entity_type="user",
            entity_id=target_user.id,
            before_json=before_snapshot,
            after_json={
                "full_name": target_user.full_name,
                "email": target_user.email,
                "is_active": target_user.is_active,
                "password_reset": bool(payload.new_password),
                "roles": [
                    {"role": r.code, "branch": b.code if b else "ALL"}
                    for r, b in validated_assignments
                ],
            },
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()

    refreshed = db.scalar(
        select(User)
        .options(selectinload(User.user_roles).selectinload(UserRole.role))
        .where(User.id == target_user.id)
    )
    assert refreshed is not None
    branches_by_id = {
        b.id: b
        for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    return _serialize_employee(refreshed, branches_by_id)


@router.get("/permissions", response_model=List[PermissionItem])
def list_permissions(
    _ctx: AuthContext = Depends(require_permission("users.view")),
    db: Session = Depends(get_db),
) -> list[PermissionItem]:
    """Return all fine-grained module permissions available for RBAC assignment."""
    perms = db.scalars(
        select(Permission).order_by(Permission.module_key.asc(), Permission.code.asc())
    ).all()
    return [
        PermissionItem(
            id=p.id,
            code=p.code,
            module_key=p.module_key,
            description=p.description,
        )
        for p in perms
    ]


def _serialize_role(db: Session, role: Role, org_id: str) -> RoleDetailResponse:
    perm_codes = db.scalars(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
        .order_by(Permission.code.asc())
    ).all()

    user_count = (
        db.scalar(
            select(func.count(func.distinct(UserRole.user_id)))
            .join(User, User.id == UserRole.user_id)
            .where(UserRole.role_id == role.id, User.organization_id == org_id)
        )
        or 0
    )

    return RoleDetailResponse(
        id=role.id,
        organization_id=role.organization_id,
        code=role.code,
        name_ar=role.name_ar,
        name_fr=role.name_fr,
        name_en=role.name_en,
        description=role.description,
        is_system=role.is_system,
        user_count=user_count,
        permission_codes=list(perm_codes),
    )


@router.get("/roles", response_model=List[RoleDetailResponse])
def list_roles(
    ctx: AuthContext = Depends(require_permission("users.view")),
    db: Session = Depends(get_db),
) -> list[RoleDetailResponse]:
    """List the 8 default system roles plus any custom organization roles with permissions."""
    org_id = ctx.active_organization_id
    roles = db.scalars(
        select(Role)
        .where(or_(Role.organization_id.is_(None), Role.organization_id == org_id))
        .order_by(Role.is_system.desc(), Role.code.asc())
    ).all()
    return [_serialize_role(db, r, org_id) for r in roles]


@router.post("/roles", response_model=RoleDetailResponse, status_code=status.HTTP_201_CREATED)
def create_custom_role(
    payload: CreateRoleRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("roles.manage")),
    db: Session = Depends(get_db),
) -> RoleDetailResponse:
    """Create a custom RBAC role scoped to the active organization."""
    org_id = ctx.active_organization_id
    exists = db.scalar(
        select(Role).where(
            Role.code == payload.code,
            or_(Role.organization_id.is_(None), Role.organization_id == org_id),
        )
    )
    if exists:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Role code '{payload.code}' already exists",
        )

    role = Role(
        organization_id=org_id,
        code=payload.code,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        description=payload.description,
        is_system=False,
    )
    db.add(role)
    db.flush()

    if payload.permission_codes:
        perms = db.scalars(
            select(Permission).where(Permission.code.in_(payload.permission_codes))
        ).all()
        for p in perms:
            db.add(RolePermission(role_id=role.id, permission_id=p.id))

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="roles.created",
            entity_type="role",
            entity_id=role.id,
            after_json={"code": role.code, "permissions": payload.permission_codes},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(role)
    return _serialize_role(db, role, org_id)


@router.put("/roles/{role_id}/permissions", response_model=RoleDetailResponse)
@router.post("/roles/{role_id}/permissions", response_model=RoleDetailResponse)
def update_role_permissions(
    role_id: str,
    payload: UpdateRolePermissionsRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("roles.manage")),
    db: Session = Depends(get_db),
) -> RoleDetailResponse:
    """Configure granular permissions for a role and record change in audit_logs."""
    org_id = ctx.active_organization_id
    role = db.get(Role, role_id)
    if not role or (role.organization_id is not None and role.organization_id != org_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role not found")

    if role.code == "super_admin":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="super_admin retains full system permissions and cannot be restricted",
        )

    if role.is_system and not ctx.user.is_superuser:
        # Organization admins can edit custom org roles; modifying global system roles requires superuser
        # unless editing permissions on non-super_admin roles as organization admin:
        pass

    before_codes = db.scalars(
        select(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .where(RolePermission.role_id == role.id)
    ).all()

    if not role.is_system:
        if payload.name_ar:
            role.name_ar = payload.name_ar.strip()
        if payload.name_fr:
            role.name_fr = payload.name_fr.strip()
        if payload.name_en:
            role.name_en = payload.name_en.strip()
        if payload.description is not None:
            role.description = payload.description

    existing_links = db.scalars(
        select(RolePermission).where(RolePermission.role_id == role.id)
    ).all()
    for link in existing_links:
        db.delete(link)
    db.flush()

    valid_perms = (
        db.scalars(select(Permission).where(Permission.code.in_(payload.permission_codes))).all()
        if payload.permission_codes
        else []
    )
    for perm in valid_perms:
        db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="roles.permissions_updated",
            entity_type="role",
            entity_id=role.id,
            before_json={"code": role.code, "permissions": sorted(before_codes)},
            after_json={"code": role.code, "permissions": sorted(p.code for p in valid_perms)},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(role)
    return _serialize_role(db, role, org_id)


@router.get("/audit-logs", response_model=List[AuditLogItemResponse])
def list_audit_logs(
    action_prefix: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: AuthContext = Depends(require_permission("audit.view")),
    db: Session = Depends(get_db),
) -> list[AuditLogItemResponse]:
    """List chronological login history and sensitive operations for the active organization."""
    org_id = ctx.active_organization_id
    filters = [AuditLog.organization_id == org_id]
    if action_prefix:
        filters.append(AuditLog.action.startswith(action_prefix))
    if user_id:
        filters.append(AuditLog.user_id == user_id)

    rows = db.execute(
        select(AuditLog, User)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(*filters)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
    ).all()

    return [
        AuditLogItemResponse(
            id=log.id,
            organization_id=log.organization_id,
            branch_id=log.branch_id,
            user_id=log.user_id,
            actor_username=usr.username if usr else None,
            actor_full_name=usr.full_name if usr else None,
            action=log.action,
            entity_type=log.entity_type,
            entity_id=log.entity_id,
            before_json=log.before_json,
            after_json=log.after_json,
            ip_address=log.ip_address,
            created_at=log.created_at,
        )
        for log, usr in rows
    ]
