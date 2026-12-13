"""Acceptance tests for Ed25519 offline licensing, 3-device slots, LAN/Bluetooth reuse, and revocation."""

from datetime import UTC, datetime, timedelta
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from tests.test_phase7_to_10_complete import _auth

TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools" / "license-admin"
sys.path.insert(0, str(TOOLS_DIR))
import license_admin  # noqa: E402


def _issue_test_license(tmp_path: Path, license_type: str = "yearly", max_devices: int = 3) -> dict:
    license_admin.PRIV_PATH = tmp_path / "owner_private.pem"
    license_admin.PUB_PATH = tmp_path / "owner_public.b64"
    license_admin.REGISTRY_PATH = tmp_path / "registry.json"
    license_admin.generate_keypair()
    return license_admin.issue_license(
        customer_name="EURL Atlas",
        business_name="Atlas Commerce",
        license_type=license_type,
        max_devices=max_devices,
    )


def test_license_activation_3_device_limit_and_transport_switch(client: TestClient, tmp_path: Path) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")
    env = _issue_test_license(tmp_path, "yearly", 3)

    # Tampered signature must be rejected
    tampered = {**env, "payload": {**env["payload"], "max_devices": 99}}
    assert (
        client.post(
            "/api/v1/license/activate",
            headers=admin,
            json={"envelope": tampered, "server_device_id": "srv-1"},
        ).status_code
        == 400
    )

    # 1. Activate master serial on Primary SERVER (slot 1/3)
    act = client.post(
        "/api/v1/license/activate",
        headers=admin,
        json={"envelope": env, "server_device_id": "srv-1", "server_name": "Office-Main"},
    )
    assert act.status_code == 200, act.text
    assert act.json()["occupied_slots"] == 1

    # 2. Connect 2nd device through LAN (slot 2/3)
    c1 = client.post(
        "/api/v1/license/devices/authorize",
        headers=cashier,
        json={"device_id": "cli-lan-1", "device_name": "Cashier-1", "role": "CLIENT", "transport": "lan"},
    )
    assert c1.status_code == 200, c1.text
    assert c1.json()["token"]

    # 3. Connect 3rd device through LAN (slot 3/3)
    c2 = client.post(
        "/api/v1/license/devices/authorize",
        headers=cashier,
        json={"device_id": "cli-lan-2", "device_name": "Cashier-2", "role": "CLIENT", "transport": "lan"},
    )
    assert c2.status_code == 200, c2.text

    # 4. 4th device must be rejected (403)
    c3 = client.post(
        "/api/v1/license/devices/authorize",
        headers=cashier,
        json={"device_id": "cli-lan-3", "device_name": "Unauthorized-4th", "role": "CLIENT", "transport": "lan"},
    )
    assert c3.status_code == 403

    # 5. Same device switching LAN -> Bluetooth must NOT consume another slot
    c1_bt = client.post(
        "/api/v1/license/devices/authorize",
        headers=cashier,
        json={"device_id": "cli-lan-1", "device_name": "Cashier-1", "role": "CLIENT", "transport": "bluetooth"},
    )
    assert c1_bt.status_code == 200
    assert c1_bt.json()["transport"] == "bluetooth"
    status = client.get("/api/v1/license/status", headers=admin).json()
    assert status["occupied_slots"] == 3

    # 6. Revoke cli-lan-2 -> frees slot so cli-lan-3 can replace it
    assert client.post("/api/v1/license/devices/cli-lan-2/revoke", headers=admin).status_code == 200
    # Revoked device cannot reconnect
    assert (
        client.post(
            "/api/v1/license/devices/authorize",
            headers=cashier,
            json={"device_id": "cli-lan-2", "device_name": "Cashier-2", "role": "CLIENT", "transport": "lan"},
        ).status_code
        == 403
    )
    # Replacement device succeeds
    assert (
        client.post(
            "/api/v1/license/devices/authorize",
            headers=cashier,
            json={"device_id": "cli-lan-3", "device_name": "Replacement-PC", "role": "CLIENT", "transport": "lan"},
        ).status_code
        == 200
    )


def test_expired_license_is_rejected(client: TestClient, tmp_path: Path) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    env = _issue_test_license(tmp_path, "7d_trial", 3)
    # Re-sign with past expiration
    priv = license_admin._load_priv()
    env["payload"]["expires_at"] = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    env["signature"] = license_admin._b64u(priv.sign(license_admin.canonical_json(env["payload"])))

    res = client.post(
        "/api/v1/license/activate",
        headers=admin,
        json={"envelope": env, "server_device_id": "srv-1"},
    )
    assert res.status_code == 403
