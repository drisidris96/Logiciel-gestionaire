"""Cloud Owner Administration Platform — FastAPI Application."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import os
import secrets
import time
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Base,
    CloudAuditLog,
    CloudCustomer,
    CloudDevice,
    CloudLicense,
    LicenseSale,
    OwnerUser,
    PlanPrice,
)
from app.security import (
    DURATION_DAYS,
    ROLE_DEFAULT_PERMISSIONS,
    create_access_token,
    decode_access_token,
    hash_password,
    sign_license_envelope,
    verify_password,
    verify_totp,
)

DATABASE_URL = os.environ.get("CLOUD_DATABASE_URL", "sqlite:///./cloud_owner.db")
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="SMART GESTION — Cloud Owner Administration Platform", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

bearer = HTTPBearer(auto_error=False)
_LOGIN_ATTEMPTS: dict[str, list[float]] = defaultdict(list)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _audit(
    db: Session,
    actor: OwnerUser | None,
    action: str,
    target_type: str,
    target_id: str,
    details: dict[str, Any] | None = None,
    ip: str | None = None,
) -> None:
    db.add(
        CloudAuditLog(
            actor_id=actor.id if actor else None,
            actor_username=actor.username if actor else "system",
            action=action,
            target_type=target_type,
            target_id=target_id,
            details_json=details or {},
            ip_address=ip,
        )
    )


def seed_owner(db: Session) -> None:
    if not db.scalar(select(OwnerUser).where(OwnerUser.role == "super_admin")):
        owner_pw = os.environ.get("CLOUD_OWNER_PASSWORD", "OwnerAdmin@2026")
        db.add(
            OwnerUser(
                full_name="Software Owner (Super Admin)",
                username="owner",
                email="owner@smartgestion.local",
                password_hash=hash_password(owner_pw),
                role="super_admin",
                permissions_json=ROLE_DEFAULT_PERMISSIONS["super_admin"],
                is_active=True,
            )
        )
        for ptype, price in [
            ("7d_trial", "0.00"),
            ("monthly", "4500.00"),
            ("3_months", "12000.00"),
            ("6_months", "22000.00"),
            ("yearly", "38000.00"),
            ("lifetime", "95000.00"),
        ]:
            if not db.get(PlanPrice, ptype):
                db.add(PlanPrice(license_type=ptype, price_dzd=Decimal(price)))
        db.commit()


with SessionLocal() as _db:
    seed_owner(_db)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> OwnerUser:
    if not creds:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = decode_access_token(creds.credentials)
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc
    user = db.get(OwnerUser, payload.get("sub"))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account inactive")
    return user


def require_perm(perm: str):
    def _dep(user: OwnerUser = Depends(get_current_user)) -> OwnerUser:
        if user.role == "super_admin" or perm in (user.permissions_json or []):
            return user
        raise HTTPException(status_code=403, detail=f"Missing permission: {perm}")
    return _dep


# --- Auth ---
class LoginRequest(BaseModel):
    username: str
    password: str
    totp_code: str | None = None


@app.post("/api/cloud/auth/login")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    _LOGIN_ATTEMPTS[ip] = [t for t in _LOGIN_ATTEMPTS[ip] if now - t < 60]
    if len(_LOGIN_ATTEMPTS[ip]) >= 15:
        raise HTTPException(status_code=429, detail="Too many login attempts")
    _LOGIN_ATTEMPTS[ip].append(now)

    user = db.scalar(select(OwnerUser).where(OwnerUser.username == payload.username.strip()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")
    if user.totp_secret and not verify_totp(user.totp_secret, payload.totp_code or ""):
        raise HTTPException(status_code=401, detail="Valid 2FA TOTP code required")

    user.last_login_at = datetime.now(UTC)
    _audit(db, user, "auth.login", "owner_user", user.id, {}, ip)
    db.commit()
    return {
        "access_token": create_access_token(user.id, user.username, user.role),
        "user": {
            "id": user.id,
            "full_name": user.full_name,
            "username": user.username,
            "role": user.role,
            "permissions": user.permissions_json,
        },
    }


# --- Employees (Owner Super Admin only) ---
class EmployeeCreateRequest(BaseModel):
    full_name: str
    username: str
    email: str
    password: str = Field(..., min_length=8)
    role: str = Field(..., pattern="^(admin|sales|support|custom)$")
    permissions: list[str] | None = None


@app.get("/api/cloud/employees")
def list_employees(user: OwnerUser = Depends(require_perm("employees.manage")), db: Session = Depends(get_db)):
    rows = db.scalars(select(OwnerUser).order_by(OwnerUser.created_at.desc())).all()
    return [
        {
            "id": r.id, "full_name": r.full_name, "username": r.username, "email": r.email,
            "role": r.role, "permissions": r.permissions_json, "is_active": r.is_active,
            "created_at": r.created_at, "last_login_at": r.last_login_at,
        }
        for r in rows
    ]


@app.post("/api/cloud/employees", status_code=201)
def create_employee(
    payload: EmployeeCreateRequest,
    request: Request,
    user: OwnerUser = Depends(require_perm("employees.manage")),
    db: Session = Depends(get_db),
):
    if user.role != "super_admin" and payload.role == "admin":
        raise HTTPException(status_code=403, detail="Only Super Admin can create Administrator accounts")
    perms = payload.permissions if payload.permissions is not None else ROLE_DEFAULT_PERMISSIONS[payload.role]
    emp = OwnerUser(
        full_name=payload.full_name.strip(),
        username=payload.username.strip(),
        email=payload.email.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        permissions_json=perms,
    )
    db.add(emp)
    db.flush()
    _audit(db, user, "employee.created", "owner_user", emp.id, {"role": emp.role, "permissions": perms}, request.client.host if request.client else None)
    db.commit()
    return {"id": emp.id, "username": emp.username, "role": emp.role, "permissions": emp.permissions_json}


# --- Customers ---
class CustomerCreateRequest(BaseModel):
    customer_name: str
    business_name: str
    phone: str
    email: str | None = None
    address: str | None = None
    notes: str | None = None


@app.get("/api/cloud/customers")
def list_customers(
    search: str | None = None,
    user: OwnerUser = Depends(require_perm("customers.view")),
    db: Session = Depends(get_db),
):
    stmt = select(CloudCustomer).order_by(CloudCustomer.created_at.desc())
    if user.role == "sales":
        stmt = stmt.where(CloudCustomer.assigned_employee_id == user.id)
    rows = db.scalars(stmt).all()
    if search:
        q = search.lower()
        rows = [r for r in rows if q in r.customer_name.lower() or q in r.business_name.lower() or q in r.phone.lower()]
    return [
        {
            "id": r.id, "customer_name": r.customer_name, "business_name": r.business_name,
            "phone": r.phone, "email": r.email, "address": r.address, "notes": r.notes,
            "assigned_employee_id": r.assigned_employee_id, "created_at": r.created_at,
        }
        for r in rows
    ]


@app.post("/api/cloud/customers", status_code=201)
def create_customer(
    payload: CustomerCreateRequest,
    request: Request,
    user: OwnerUser = Depends(require_perm("customers.manage")),
    db: Session = Depends(get_db),
):
    c = CloudCustomer(
        customer_name=payload.customer_name.strip(),
        business_name=payload.business_name.strip(),
        phone=payload.phone.strip(),
        email=payload.email,
        address=payload.address,
        notes=payload.notes,
        assigned_employee_id=user.id,
    )
    db.add(c)
    db.flush()
    _audit(db, user, "customer.created", "cloud_customer", c.id, {"business_name": c.business_name}, request.client.host if request.client else None)
    db.commit()
    return {"id": c.id, "customer_name": c.customer_name, "business_name": c.business_name}


# --- Licenses & Signed .sglic Issuance ---
class LicenseIssueRequest(BaseModel):
    customer_id: str
    license_type: str = Field(..., pattern="^(7d_trial|monthly|3_months|6_months|yearly|lifetime)$")
    max_devices: int = Field(default=3, ge=1, le=3)
    paid_dzd: Decimal = Field(default=Decimal("0.00"), ge=0)


@app.get("/api/cloud/licenses")
def list_licenses(user: OwnerUser = Depends(require_perm("licenses.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(CloudLicense).order_by(CloudLicense.issued_at.desc())).all()
    return [
        {
            "id": r.id, "serial_number": r.serial_number, "customer_id": r.customer_id,
            "license_type": r.license_type, "max_devices": r.max_devices, "status": r.status,
            "issued_at": r.issued_at, "expires_at": r.expires_at,
        }
        for r in rows
    ]


@app.post("/api/cloud/licenses/issue", status_code=201)
def issue_license(
    payload: LicenseIssueRequest,
    request: Request,
    user: OwnerUser = Depends(require_perm("licenses.issue")),
    db: Session = Depends(get_db),
):
    cust = db.get(CloudCustomer, payload.customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    now = datetime.now(UTC)
    days = DURATION_DAYS[payload.license_type]
    exp_dt = (now + timedelta(days=days)) if days is not None else None
    serial = f"SG-{now.year}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"

    lic_payload = {
        "serial_number": serial,
        "license_type": payload.license_type,
        "max_devices": payload.max_devices,
        "customer_name": cust.customer_name,
        "business_name": cust.business_name,
        "issued_at": now.isoformat(),
        "expires_at": exp_dt.isoformat() if exp_dt else None,
        "status": "active",
    }
    envelope = sign_license_envelope(lic_payload)

    lic = CloudLicense(
        serial_number=serial,
        customer_id=cust.id,
        issued_by_id=user.id,
        license_type=payload.license_type,
        max_devices=payload.max_devices,
        status="unused",
        issued_at=now,
        expires_at=exp_dt,
        signed_envelope_json=envelope,
    )
    db.add(lic)
    db.flush()

    plan = db.get(PlanPrice, payload.license_type)
    price = plan.price_dzd if plan else Decimal("0.00")
    pay_status = "paid" if payload.paid_dzd >= price else ("partial" if payload.paid_dzd > 0 else "unpaid")
    db.add(
        LicenseSale(
            license_id=lic.id,
            customer_id=cust.id,
            employee_id=user.id,
            sale_type="new",
            amount_dzd=price,
            paid_dzd=payload.paid_dzd,
            payment_status=pay_status,
        )
    )
    _audit(db, user, "license.issued", "cloud_license", lic.id, {"serial": serial, "type": payload.license_type}, request.client.host if request.client else None)
    db.commit()
    return {"id": lic.id, "serial_number": serial, "status": lic.status, "envelope": envelope}


@app.post("/api/cloud/licenses/{license_id}/status")
def update_license_status(
    license_id: str,
    status: str,
    request: Request,
    user: OwnerUser = Depends(require_perm("licenses.revoke")),
    db: Session = Depends(get_db),
):
    if status not in ("active", "suspended", "revoked"):
        raise HTTPException(status_code=400, detail="Invalid status")
    lic = db.get(CloudLicense, license_id)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    lic.status = status
    _audit(db, user, f"license.{status}", "cloud_license", lic.id, {"serial": lic.serial_number}, request.client.host if request.client else None)
    db.commit()
    return {"id": lic.id, "status": lic.status}


# --- Financial Reports & Immutable Audit Logs ---
@app.get("/api/cloud/reports/summary")
def get_financial_summary(user: OwnerUser = Depends(require_perm("reports.view")), db: Session = Depends(get_db)):
    sales = db.scalars(select(LicenseSale)).all()
    total_rev = sum((s.amount_dzd for s in sales), Decimal("0.00"))
    total_paid = sum((s.paid_dzd for s in sales), Decimal("0.00"))
    return {
        "total_sales_count": len(sales),
        "total_revenue_dzd": str(total_rev),
        "total_collected_dzd": str(total_paid),
        "outstanding_dzd": str(total_rev - total_paid),
    }


@app.get("/api/cloud/audit-logs")
def list_audit_logs(user: OwnerUser = Depends(require_perm("audit.view")), db: Session = Depends(get_db)):
    rows = db.scalars(select(CloudAuditLog).order_by(CloudAuditLog.created_at.desc()).limit(200)).all()
    return [
        {
            "id": r.id, "actor": r.actor_username, "action": r.action,
            "target_type": r.target_type, "target_id": r.target_id,
            "details": r.details_json, "ip": r.ip_address, "created_at": r.created_at,
        }
        for r in rows
    ]
