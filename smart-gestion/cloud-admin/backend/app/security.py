"""Isolated Ed25519 signing service, password hashing, JWT sessions, TOTP 2FA, and RBAC."""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
from typing import Any

import bcrypt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
import jwt

JWT_SECRET = os.environ.get("CLOUD_JWT_SECRET") or secrets.token_hex(32)
JWT_ALG = "HS256"
SESSION_MINUTES = int(os.environ.get("CLOUD_SESSION_MINUTES", "480"))

ROLE_DEFAULT_PERMISSIONS: dict[str, list[str]] = {
    "super_admin": [
        "customers.view", "customers.manage",
        "licenses.view", "licenses.issue", "licenses.renew", "licenses.revoke",
        "devices.view", "devices.manage",
        "employees.manage", "sales.view", "sales.manage",
        "reports.view", "audit.view", "backups.manage", "security.manage",
    ],
    "admin": [
        "customers.view", "customers.manage",
        "licenses.view", "licenses.issue", "licenses.renew", "licenses.revoke",
        "devices.view", "devices.manage", "sales.view", "sales.manage",
        "reports.view", "audit.view",
    ],
    "sales": [
        "customers.view", "customers.manage",
        "licenses.view", "sales.view", "sales.manage",
    ],
    "support": [
        "customers.view", "licenses.view", "devices.view",
    ],
    "custom": [],
}

DURATION_DAYS: dict[str, int | None] = {
    "7d_trial": 7,
    "monthly": 30,
    "3_months": 90,
    "6_months": 180,
    "yearly": 365,
    "lifetime": None,
}


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))


def create_access_token(user_id: str, username: str, role: str) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=SESSION_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


def decode_access_token(token: str) -> dict[str, Any]:
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])


def verify_totp(secret_b32: str, code: str) -> bool:
    """RFC 6238 TOTP verification (±1 30s window)."""
    try:
        key = base64.b32decode(secret_b32.upper().strip() + "=" * (-len(secret_b32.strip()) % 8))
        counter = int(time.time() // 30)
        for offset in (-1, 0, 1):
            msg = struct.pack(">Q", counter + offset)
            digest = hmac.new(key, msg, hashlib.sha1).digest()
            pos = digest[-1] & 0x0F
            otp = (struct.unpack(">I", digest[pos : pos + 4])[0] & 0x7FFFFFFF) % 1_000_000
            if f"{otp:06d}" == code.strip():
                return True
    except Exception:
        return False
    return False


# Isolated Ed25519 signing key (loaded from env/secret manager, never exposed to browsers)
_SIGNING_KEY: ed25519.Ed25519PrivateKey | None = None


def _get_signing_key() -> ed25519.Ed25519PrivateKey:
    global _SIGNING_KEY
    if _SIGNING_KEY is not None:
        return _SIGNING_KEY
    pem_env = os.environ.get("OWNER_ED25519_PRIVATE_KEY_PEM")
    if pem_env:
        key = serialization.load_pem_private_key(pem_env.encode("utf-8"), password=None)
        assert isinstance(key, ed25519.Ed25519PrivateKey)
        _SIGNING_KEY = key
    else:
        _SIGNING_KEY = ed25519.Ed25519PrivateKey.generate()
    return _SIGNING_KEY


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def sign_license_envelope(payload: dict[str, Any]) -> dict[str, Any]:
    priv = _get_signing_key()
    pub_der = priv.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    sig = _b64u(priv.sign(canonical))
    return {"payload": payload, "signature": sig, "public_key": _b64u(pub_der)}
