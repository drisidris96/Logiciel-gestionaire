"""Offline Ed25519 Licensing & 3-Device Slot Authorization API."""

from __future__ import annotations

from datetime import datetime, timezone

UTC = timezone.utc
import hashlib
import secrets
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.api.deps import AuthContext, get_auth_context
from app.core.config import settings
from app.core.database import get_db
from app.models import AuditLog, Setting
from app.services.licensing import check_license_active, get_machine_hardware_id, verify_signed_envelope

router = APIRouter(prefix="/license", tags=["license"])

LICENSE_SETTING_KEY = "master_license_state"


def _load_state(db: Session, org_id: str) -> tuple[Setting | None, dict[str, Any]]:
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == LICENSE_SETTING_KEY,
        )
    )
    if st and isinstance(st.setting_value_json, dict):
        return st, dict(st.setting_value_json)
    return st, {"license": None, "devices": {}}


def _save_state(db: Session, org_id: str, st: Setting | None, state: dict[str, Any]) -> None:
    if not st:
        st = Setting(
            organization_id=org_id,
            branch_id=None,
            setting_key=LICENSE_SETTING_KEY,
            setting_value_json=state,
        )
        db.add(st)
    else:
        st.setting_value_json = state
        flag_modified(st, "setting_value_json")
    db.commit()


def _sign_device_token(serial: str, device_id: str, role: str) -> str:
    # Server-local HMAC-SHA256 session token bound to the activated master serial & device_id
    raw = f"{serial}:{device_id}:{role}:{settings.secret_key}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


class LicenseActivateRequest(BaseModel):
    envelope: dict[str, Any]
    server_device_id: str = Field(..., min_length=2, max_length=64)
    server_name: str = Field(default="Primary-Office-Server", min_length=1, max_length=120)
    public_key_override: str | None = None


class DeviceAuthorizeRequest(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=64)
    device_name: str = Field(..., min_length=1, max_length=120)
    role: str = Field(default="CLIENT", pattern="^(SERVER|CLIENT)$")
    transport: str = Field(default="lan", pattern="^(lan|bluetooth)$")


@router.get("/status")
def get_license_status(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return active master license details, expiration status, machine hardware ID, and occupied device slots."""
    _, state = _load_state(db, ctx.active_organization_id)
    lic = state.get("license")
    devices: dict[str, dict[str, Any]] = state.get("devices", {})
    active_devices = [d for d in devices.values() if d.get("status") == "authorized"]
    machine_hw = get_machine_hardware_id()

    if not lic:
        return {
            "activated": False,
            "active": False,
            "reason": "No master license activated",
            "machine_hardware_id": machine_hw,
            "max_devices": 3,
            "occupied_slots": len(active_devices),
            "devices": list(devices.values()),
        }

    is_active, reason = check_license_active(lic["payload"], current_hardware_id=machine_hw)
    max_dev = int(lic["payload"].get("max_devices", 3))
    return {
        "activated": True,
        "active": is_active,
        "reason": reason,
        "machine_hardware_id": machine_hw,
        "bound_hardware_id": lic["payload"].get("hardware_id"),
        "serial_number": lic["payload"].get("serial_number"),
        "license_type": lic["payload"].get("license_type"),
        "customer_name": lic["payload"].get("customer_name"),
        "business_name": lic["payload"].get("business_name"),
        "issued_at": lic["payload"].get("issued_at"),
        "expires_at": lic["payload"].get("expires_at"),
        "max_devices": max_dev,
        "occupied_slots": len(active_devices),
        "devices": list(devices.values()),
    }


@router.post("/activate")
def activate_master_license(
    payload: LicenseActivateRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Verify an Ed25519-signed offline .sglic envelope and bind the Primary SERVER device."""
    if not (ctx.user.is_superuser or "super_admin" in ctx.role_codes or "settings.manage" in ctx.permission_codes):
        raise HTTPException(status_code=403, detail="Missing settings.manage permission")

    ok, msg = verify_signed_envelope(payload.envelope, payload.public_key_override)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    lic_payload = payload.envelope["payload"]
    active, reason = check_license_active(lic_payload, current_hardware_id=get_machine_hardware_id())
    if not active:
        raise HTTPException(status_code=403, detail=reason)

    org_id = ctx.active_organization_id
    st, state = _load_state(db, org_id)
    now_iso = datetime.now(UTC).isoformat()

    devices: dict[str, dict[str, Any]] = state.get("devices", {})
    devices[payload.server_device_id] = {
        "device_id": payload.server_device_id,
        "device_name": payload.server_name.strip(),
        "role": "SERVER",
        "transport": "lan",
        "first_activated_at": devices.get(payload.server_device_id, {}).get("first_activated_at", now_iso),
        "last_connected_at": now_iso,
        "status": "authorized",
        "token": _sign_device_token(lic_payload["serial_number"], payload.server_device_id, "SERVER"),
    }

    state["license"] = payload.envelope
    state["devices"] = devices
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="license.activated",
            entity_type="license",
            entity_id=str(lic_payload.get("serial_number")),
            after_json={"license_type": lic_payload.get("license_type"), "max_devices": lic_payload.get("max_devices", 3)},
            ip_address=request.client.host if request.client else None,
        )
    )
    _save_state(db, org_id, st, state)
    return {"activated": True, "serial_number": lic_payload.get("serial_number"), "occupied_slots": len([d for d in devices.values() if d.get("status") == "authorized"])}


@router.post("/devices/authorize")
def authorize_device(
    payload: DeviceAuthorizeRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Authorize a secondary CLIENT (or heartbeat an existing device) within the 3-device limit."""
    org_id = ctx.active_organization_id
    st, state = _load_state(db, org_id)
    lic = state.get("license")
    if not lic:
        raise HTTPException(status_code=403, detail="No master license activated on Primary Server")

    active, reason = check_license_active(lic["payload"])
    if not active:
        raise HTTPException(status_code=403, detail=reason)

    max_devices = int(lic["payload"].get("max_devices", 3))
    devices: dict[str, dict[str, Any]] = state.get("devices", {})
    existing = devices.get(payload.device_id)
    now_iso = datetime.now(UTC).isoformat()

    if existing:
        if existing.get("status") == "revoked":
            raise HTTPException(status_code=403, detail="Device authorization has been revoked")
        # Same device switching transport (e.g. LAN <-> Bluetooth) reuses its slot!
        existing["transport"] = payload.transport
        existing["device_name"] = payload.device_name.strip()
        existing["last_connected_at"] = now_iso
        _save_state(db, org_id, st, state)
        return existing

    occupied = sum(1 for d in devices.values() if d.get("status") == "authorized")
    if occupied >= max_devices:
        raise HTTPException(
            status_code=403,
            detail=f"Maximum authorized devices reached ({occupied}/{max_devices}). Revoke or remove a device first.",
        )

    rec = {
        "device_id": payload.device_id,
        "device_name": payload.device_name.strip(),
        "role": payload.role,
        "transport": payload.transport,
        "first_activated_at": now_iso,
        "last_connected_at": now_iso,
        "status": "authorized",
        "token": _sign_device_token(lic["payload"]["serial_number"], payload.device_id, payload.role),
    }
    devices[payload.device_id] = rec
    state["devices"] = devices
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="license.device_authorized",
            entity_type="license_device",
            entity_id=payload.device_id,
            after_json={"role": payload.role, "transport": payload.transport},
            ip_address=request.client.host if request.client else None,
        )
    )
    _save_state(db, org_id, st, state)
    return rec


@router.post("/devices/{device_id}/revoke")
def revoke_licensed_device(
    device_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Revoke a device slot so it can no longer connect and frees a slot for replacement."""
    if not (ctx.user.is_superuser or "super_admin" in ctx.role_codes or "settings.manage" in ctx.permission_codes):
        raise HTTPException(status_code=403, detail="Missing settings.manage permission")
    org_id = ctx.active_organization_id
    st, state = _load_state(db, org_id)
    devices: dict[str, dict[str, Any]] = state.get("devices", {})
    if device_id not in devices:
        raise HTTPException(status_code=404, detail="Device not found")
    devices[device_id]["status"] = "revoked"
    devices[device_id]["token"] = secrets.token_hex(16)
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="license.device_revoked",
            entity_type="license_device",
            entity_id=device_id,
            after_json={"status": "revoked"},
            ip_address=request.client.host if request.client else None,
        )
    )
    _save_state(db, org_id, st, state)
    return devices[device_id]


@router.delete("/devices/{device_id}")
def remove_licensed_device(
    device_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Remove a damaged/decommissioned device record completely."""
    if not (ctx.user.is_superuser or "super_admin" in ctx.role_codes or "settings.manage" in ctx.permission_codes):
        raise HTTPException(status_code=403, detail="Missing settings.manage permission")
    org_id = ctx.active_organization_id
    st, state = _load_state(db, org_id)
    devices: dict[str, dict[str, Any]] = state.get("devices", {})
    if device_id not in devices:
        raise HTTPException(status_code=404, detail="Device not found")
    del devices[device_id]
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="license.device_removed",
            entity_type="license_device",
            entity_id=device_id,
            after_json={"removed": True},
            ip_address=request.client.host if request.client else None,
        )
    )
    _save_state(db, org_id, st, state)
    return {"status": "removed", "device_id": device_id}
