"""Ed25519 asymmetric offline licensing and 3-device slot management."""

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
import json
from typing import Any, Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

LicenseType = Literal["7d_trial", "monthly", "3_months", "6_months", "yearly", "lifetime"]

DURATION_DAYS: dict[str, int | None] = {
    "7d_trial": 7,
    "monthly": 30,
    "3_months": 90,
    "6_months": 180,
    "yearly": 365,
    "lifetime": None,
}

# Public Ed25519 verification key (32 bytes, base64url).
# The corresponding private key is NEVER shipped inside the distributed application;
# it lives exclusively in tools/license-admin/ for the software owner.
EMBEDDED_PUBLIC_KEY_B64 = "MCowBQYDK2VwAyEAY289pB0j1Q5Z7vX3nL8mK2qR4tV6wX8yZ0aB2cD4eF6="


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode((text + pad).encode("ascii"))


def canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_expiration(license_type: LicenseType, issued_at: datetime | None = None) -> str | None:
    days = DURATION_DAYS[license_type]
    if days is None:
        return None
    base = issued_at or datetime.now(UTC)
    return (base + timedelta(days=days)).isoformat()


def verify_signed_envelope(
    envelope: dict[str, Any],
    public_key_pem_or_b64: str | None = None,
) -> tuple[bool, str]:
    """Verify an Ed25519-signed license or device token envelope."""
    payload = envelope.get("payload")
    sig_b64 = envelope.get("signature")
    if not isinstance(payload, dict) or not isinstance(sig_b64, str) or not sig_b64:
        return False, "Missing payload or signature"

    key_src = (public_key_pem_or_b64 or envelope.get("public_key") or EMBEDDED_PUBLIC_KEY_B64).strip()
    try:
        if key_src.startswith("-----BEGIN"):
            pub = serialization.load_pem_public_key(key_src.encode("utf-8"))
        else:
            raw = _b64u_decode(key_src)
            if len(raw) == 44 and raw.startswith(b"\x30\x2a"):
                pub = serialization.load_der_public_key(raw)
            else:
                pub = ed25519.Ed25519PublicKey.from_public_bytes(raw)
        if not isinstance(pub, ed25519.Ed25519PublicKey):
            return False, "Invalid public key type"
        pub.verify(_b64u_decode(sig_b64), canonical_json(payload))
        return True, "ok"
    except (InvalidSignature, ValueError, TypeError) as exc:
        return False, f"Invalid cryptographic signature: {exc}"


def get_machine_hardware_id() -> str:
    """Return a deterministic machine hardware fingerprint (HW-XXXXXXXXXXXXXXXX) for license binding."""
    import hashlib
    from pathlib import Path
    import platform
    import sys
    import uuid

    raw_id = ""
    if sys.platform == "win32":
        try:
            import winreg  # type: ignore[import-not-found]

            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                val, _ = winreg.QueryValueEx(key, "MachineGuid")
                if val:
                    raw_id = str(val).strip()
        except Exception:
            pass
    else:
        for p in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            fp = Path(p)
            if fp.is_file():
                try:
                    raw_id = fp.read_text(encoding="utf-8").strip()
                    if raw_id:
                        break
                except Exception:
                    pass

    if not raw_id:
        raw_id = f"{platform.node()}:{uuid.getnode()}"

    digest = hashlib.sha256(f"smart-gestion-hw:{raw_id}".encode("utf-8")).hexdigest()[:16].upper()
    return f"HW-{digest}"


def check_license_active(
    payload: dict[str, Any],
    now: datetime | None = None,
    current_hardware_id: str | None = None,
) -> tuple[bool, str]:
    """Check status, expiration timestamp, and optional hardware_id binding of a verified license payload."""
    status = str(payload.get("status", "active"))
    if status in ("revoked", "suspended"):
        return False, f"License is {status}"

    bound_hw = str(payload.get("hardware_id") or "").strip().upper()
    if bound_hw:
        actual_hw = (current_hardware_id or get_machine_hardware_id()).strip().upper()
        if bound_hw != actual_hw:
            return (
                False,
                f"هذا السيريال مرتبط بجهاز آخر ولا يمكن استخدامه على هذا الجهاز (hardware_id mismatch: expected {bound_hw}, got {actual_hw})",
            )

    exp = payload.get("expires_at")
    if exp:
        try:
            exp_dt = datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
            if (now or datetime.now(UTC)) > exp_dt:
                return False, "License has expired"
        except ValueError:
            return False, "Malformed expiration date"
    return True, "active"
