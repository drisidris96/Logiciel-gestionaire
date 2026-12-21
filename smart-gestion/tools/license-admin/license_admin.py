#!/usr/bin/env python3
"""SMART GESTION — Owner License Administrator CLI (keeps Ed25519 private key outside customer builds)."""

from __future__ import annotations

import argparse
import base64
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import secrets
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

DURATION_DAYS: dict[str, int | None] = {
    "7d_trial": 7,
    "monthly": 30,
    "3_months": 90,
    "6_months": 180,
    "yearly": 365,
    "lifetime": None,
}

BASE_DIR = Path(__file__).resolve().parent
PRIV_PATH = BASE_DIR / "owner_private.pem"
PUB_PATH = BASE_DIR / "owner_public.b64"
REGISTRY_PATH = BASE_DIR / "owner_licenses_registry.json"


def _b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def generate_keypair() -> tuple[str, str]:
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_pem = priv.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("utf-8")
    pub_der = pub.public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    pub_b64 = _b64u(pub_der)
    PRIV_PATH.write_text(priv_pem, encoding="utf-8")
    PUB_PATH.write_text(pub_b64, encoding="utf-8")
    return str(PRIV_PATH), pub_b64


def _load_priv() -> ed25519.Ed25519PrivateKey:
    if not PRIV_PATH.is_file():
        generate_keypair()
    key = serialization.load_pem_private_key(PRIV_PATH.read_bytes(), password=None)
    assert isinstance(key, ed25519.Ed25519PrivateKey)
    return key


def _load_registry() -> dict[str, Any]:
    if REGISTRY_PATH.is_file():
        return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
    return {"licenses": [], "history": []}


def _save_registry(reg: dict[str, Any]) -> None:
    REGISTRY_PATH.write_text(json.dumps(reg, indent=2, ensure_ascii=False), encoding="utf-8")


def issue_license(
    *,
    customer_name: str,
    business_name: str,
    license_type: str,
    max_devices: int = 3,
    hardware_id: str | None = None,
    out_file: str | None = None,
) -> dict[str, Any]:
    if license_type not in DURATION_DAYS:
        raise ValueError(f"Unsupported license_type: {license_type}")
    priv = _load_priv()
    pub_b64 = PUB_PATH.read_text(encoding="utf-8").strip()
    now = datetime.now(UTC)
    days = DURATION_DAYS[license_type]
    expires_at = (now + timedelta(days=days)).isoformat() if days is not None else None
    serial = f"SG-{now.year}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"

    payload: dict[str, Any] = {
        "serial_number": serial,
        "license_type": license_type,
        "max_devices": max_devices,
        "customer_name": customer_name.strip(),
        "business_name": business_name.strip(),
        "issued_at": now.isoformat(),
        "expires_at": expires_at,
        "status": "active",
    }
    if hardware_id and hardware_id.strip():
        payload["hardware_id"] = hardware_id.strip().upper()
    sig = _b64u(priv.sign(canonical_json(payload)))
    envelope = {"payload": payload, "signature": sig, "public_key": pub_b64}

    reg = _load_registry()
    reg["licenses"].append(envelope)
    reg["history"].append({"action": "issued", "serial_number": serial, "at": now.isoformat()})
    _save_registry(reg)

    if out_file:
        Path(out_file).write_text(json.dumps(envelope, indent=2, ensure_ascii=False), encoding="utf-8")
    return envelope


def main() -> None:
    p = argparse.ArgumentParser(description="SMART GESTION Owner License Administrator")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keygen")
    iss = sub.add_parser("issue")
    iss.add_argument("--customer", required=True)
    iss.add_argument("--business", required=True)
    iss.add_argument("--type", required=True, choices=list(DURATION_DAYS.keys()))
    iss.add_argument("--max-devices", type=int, default=3)
    iss.add_argument("--hardware-id", default=None, help="Bind license to a specific machine hardware_id (e.g. HW-XXXX)")
    iss.add_argument("--out", default=None)
    sub.add_parser("list")

    args = p.parse_args()
    if args.cmd == "keygen":
        priv_p, pub = generate_keypair()
        print(f"Generated Ed25519 keypair. Private: {priv_p}\nPublic (embed in app): {pub}")
    elif args.cmd == "issue":
        env = issue_license(
            customer_name=args.customer,
            business_name=args.business,
            license_type=args.type,
            max_devices=args.max_devices,
            hardware_id=args.hardware_id,
            out_file=args.out,
        )
        print(json.dumps(env, indent=2, ensure_ascii=False))
    elif args.cmd == "list":
        print(json.dumps(_load_registry(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
