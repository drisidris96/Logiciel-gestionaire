"""Tests for LAN interface detection, network info, and encrypted Bluetooth transfer."""

import uuid

from fastapi.testclient import TestClient

from tests.test_phase7_to_10_complete import _auth


def test_network_info_and_bluetooth_encrypted_transfer(client: TestClient) -> None:
    h = _auth(client, "admin", "SmartGestion@2026")
    info = client.get("/api/v1/network/info", headers=h)
    assert info.status_code == 200, info.text
    data = info.json()
    assert data["postgres_exposed"] is False
    assert data["bluetooth_mode"] == "encrypted_file_transfer_only"
    assert any(i["ip"] == "127.0.0.1" for i in data["interfaces"])

    br = client.get("/api/v1/branches", headers=h).json()[0]["id"]
    cid = client.get("/api/v1/customers", headers=h).json()["customers"][0]["id"]
    key = f"bt-{uuid.uuid4().hex[:8]}"

    exp = client.post(
        "/api/v1/network/bluetooth/export",
        headers=h,
        json={
            "device_id": "bt-tablet-1",
            "passphrase": "secret-bt-key",
            "operations": [
                {
                    "idempotency_key": key,
                    "operation_type": "customer_payment",
                    "payload": {
                        "branch_id": br,
                        "customer_id": cid,
                        "amount": "15.00",
                        "payment_method": "cash",
                    },
                }
            ],
        },
    )
    assert exp.status_code == 200, exp.text
    bundle = exp.json()["bundle"]

    # Wrong passphrase must be rejected
    bad = client.post(
        "/api/v1/network/bluetooth/import",
        headers=h,
        json={"bundle": bundle, "passphrase": "wrong-key"},
    )
    assert bad.status_code == 400

    # Valid passphrase applies once and deduplicates on replay
    imp1 = client.post(
        "/api/v1/network/bluetooth/import",
        headers=h,
        json={"bundle": bundle, "passphrase": "secret-bt-key"},
    )
    assert imp1.status_code == 200, imp1.text
    assert imp1.json()["applied_count"] == 1

    imp2 = client.post(
        "/api/v1/network/bluetooth/import",
        headers=h,
        json={"bundle": bundle, "passphrase": "secret-bt-key"},
    )
    assert imp2.status_code == 200
    assert imp2.json()["duplicate_count"] == 1


def test_device_registration_and_revocation(client: TestClient) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    reg = client.post(
        "/api/v1/network/devices/register",
        headers=cashier,
        json={"device_id": "vpn-laptop-1", "label": "Remote Laptop", "connection_type": "vpn"},
    )
    assert reg.status_code == 200, reg.text
    assert reg.json()["authorized"] is True

    # Cashier cannot revoke devices
    assert client.post("/api/v1/network/devices/vpn-laptop-1/revoke", headers=cashier).status_code == 403

    # Admin revokes device
    rev = client.post("/api/v1/network/devices/vpn-laptop-1/revoke", headers=admin)
    assert rev.status_code == 200
    assert rev.json()["authorized"] is False

    # Revoked device cannot re-register
    assert (
        client.post(
            "/api/v1/network/devices/register",
            headers=cashier,
            json={"device_id": "vpn-laptop-1", "label": "Remote Laptop", "connection_type": "vpn"},
        ).status_code
        == 403
    )
