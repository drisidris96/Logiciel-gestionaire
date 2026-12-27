"""Network connectivity info and encrypted Bluetooth offline transfer endpoints."""

from __future__ import annotations

import base64
from datetime import datetime, timezone

UTC = timezone.utc
import hashlib
import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.api.deps import AuthContext, get_auth_context
from app.api.v1.sync import process_sync_batch
from app.core.config import settings
from app.core.database import get_db
from app.models import AuditLog, Setting
from app.schemas.operations import SyncBatchItemInput, SyncBatchRequest
from app.services.lan_discovery import detect_network_interfaces

router = APIRouter(prefix="/network", tags=["network"])


def _bt_fernet(passphrase: str | None) -> Fernet:
    raw = (passphrase or settings.secret_key).encode("utf-8")
    digest = hashlib.sha256(b"sg-bt-transfer:" + raw).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


class BluetoothExportRequest(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=64)
    operations: list[SyncBatchItemInput] = Field(default_factory=list)
    passphrase: str | None = Field(default=None, min_length=4, max_length=128)


class BluetoothImportRequest(BaseModel):
    bundle: str = Field(..., min_length=16)
    passphrase: str | None = Field(default=None, min_length=4, max_length=128)


@router.get("/info")
def get_network_info(
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
) -> dict[str, Any]:
    """Return server LAN interfaces, host scheme, and offline-readiness status."""
    interfaces = detect_network_interfaces()
    return {
        "service": "smart-gestion",
        "version": "1.0.0",
        "organization_id": ctx.active_organization_id,
        "scheme": request.url.scheme,
        "host": request.headers.get("host", "localhost"),
        "interfaces": interfaces,
        "bluetooth_mode": "encrypted_file_transfer_only",
        "postgres_exposed": False,
    }


@router.post("/bluetooth/export")
def export_bluetooth_bundle(
    payload: BluetoothExportRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Package queued operations into an AES-encrypted .sgnet.enc bundle for Bluetooth transfer."""
    envelope = {
        "format": "sgnet-bt-v1",
        "organization_id": ctx.active_organization_id,
        "device_id": payload.device_id,
        "exported_by": ctx.user.username,
        "exported_at": datetime.now(UTC).isoformat(),
        "operations": [op.model_dump(mode="json") for op in payload.operations],
    }
    token = _bt_fernet(payload.passphrase).encrypt(json.dumps(envelope).encode("utf-8"))
    db.add(
        AuditLog(
            organization_id=ctx.active_organization_id,
            user_id=ctx.user.id,
            action="network.bluetooth_export",
            entity_type="sync_bundle",
            entity_id=payload.device_id,
            after_json={"operations_count": len(payload.operations)},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    return {
        "filename": f"smart-gestion-{payload.device_id}.sgnet.enc",
        "bundle": token.decode("ascii"),
        "operations_count": len(payload.operations),
    }


@router.post("/bluetooth/import")
def import_bluetooth_bundle(
    payload: BluetoothImportRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Decrypt a Bluetooth-transferred .sgnet.enc bundle and replay it through /sync/batch."""
    try:
        raw = _bt_fernet(payload.passphrase).decrypt(payload.bundle.encode("ascii"))
        envelope = json.loads(raw.decode("utf-8"))
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupted Bluetooth bundle") from exc

    if envelope.get("organization_id") != ctx.active_organization_id:
        raise HTTPException(status_code=403, detail="Bundle belongs to a different organization")

    batch_req = SyncBatchRequest(
        device_id=str(envelope.get("device_id", "bt-device")),
        operations=[SyncBatchItemInput(**op) for op in envelope.get("operations", [])],
    )
    batch_res = process_sync_batch(payload=batch_req, request=request, ctx=ctx, db=db)
    return batch_res.model_dump(mode="json")


DEVICES_SETTING_KEY = "network_registered_devices"


class DeviceRegisterRequest(BaseModel):
    device_id: str = Field(..., min_length=2, max_length=64)
    label: str = Field(default="Workstation", min_length=1, max_length=120)
    connection_type: str = Field(default="auto", max_length=32)


def _load_devices(db: Session, org_id: str) -> tuple[Setting | None, dict[str, dict[str, Any]]]:
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == DEVICES_SETTING_KEY,
        )
    )
    devices = dict((st.setting_value_json or {}).get("devices", {})) if st else {}
    return st, devices


def _save_devices(db: Session, org_id: str, st: Setting | None, devices: dict[str, dict[str, Any]]) -> None:
    if not st:
        st = Setting(
            organization_id=org_id,
            branch_id=None,
            setting_key=DEVICES_SETTING_KEY,
            setting_value_json={"devices": devices},
        )
        db.add(st)
    else:
        st.setting_value_json = {"devices": devices}
        flag_modified(st, "setting_value_json")
    db.commit()


@router.get("/devices")
def list_network_devices(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """List registered LAN/VPN client devices for the active organization."""
    _, devices = _load_devices(db, ctx.active_organization_id)
    return list(devices.values())


@router.post("/devices/register")
def register_network_device(
    payload: DeviceRegisterRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Register or update heartbeat for a LAN/VPN client device."""
    org_id = ctx.active_organization_id
    st, devices = _load_devices(db, org_id)
    existing = devices.get(payload.device_id)
    if existing and existing.get("authorized") is False:
        raise HTTPException(status_code=403, detail="Device has been revoked by an administrator")
    rec = {
        "device_id": payload.device_id,
        "label": payload.label.strip(),
        "connection_type": payload.connection_type,
        "authorized": True,
        "user": ctx.user.username,
        "last_seen_at": datetime.now(UTC).isoformat(),
        "ip": request.client.host if request.client else None,
    }
    devices[payload.device_id] = rec
    _save_devices(db, org_id, st, devices)
    return rec


@router.post("/devices/{device_id}/revoke")
def revoke_network_device(
    device_id: str,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Revoke a remote/LAN device's authorization (admin/super_admin only)."""
    if not (ctx.user.is_superuser or "super_admin" in ctx.role_codes or "settings.manage" in ctx.permission_codes):
        raise HTTPException(status_code=403, detail="Missing settings.manage permission")
    org_id = ctx.active_organization_id
    st, devices = _load_devices(db, org_id)
    if device_id not in devices:
        raise HTTPException(status_code=404, detail="Device not found")
    devices[device_id]["authorized"] = False
    devices[device_id]["revoked_by"] = ctx.user.username
    devices[device_id]["revoked_at"] = datetime.now(UTC).isoformat()
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="network.device_revoked",
            entity_type="network_device",
            entity_id=device_id,
            after_json={"authorized": False},
            ip_address=request.client.host if request.client else None,
        )
    )
    _save_devices(db, org_id, st, devices)
    return devices[device_id]
