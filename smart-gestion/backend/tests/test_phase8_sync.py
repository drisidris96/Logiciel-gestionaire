"""Phase 8: offline sync conflict handling must never lose or duplicate operations."""

import uuid

from fastapi.testclient import TestClient

from tests.test_phase7_to_10_complete import _auth


def _batch(client: TestClient, h: dict, key: str, op_type: str, payload: dict) -> dict:
    r = client.post(
        "/api/v1/sync/batch",
        headers=h,
        json={
            "device_id": "dev-1",
            "operations": [{"idempotency_key": key, "operation_type": op_type, "payload": payload}],
        },
    )
    assert r.status_code == 200, r.text
    return r.json()["results"][0]


def test_rejected_operation_stays_conflict_and_can_be_retried(client: TestClient) -> None:
    h = _auth(client, "admin", "SmartGestion@2026")
    br = client.get("/api/v1/branches", headers=h).json()[0]["id"]
    key = f"pay-{uuid.uuid4().hex[:8]}"
    bad = {"branch_id": br, "customer_id": str(uuid.uuid4()), "amount": "100.00", "payment_method": "cash"}

    assert _batch(client, h, key, "customer_payment", bad)["status"] == "conflict"
    # Replaying the identical rejected op must NOT be reported as duplicate (client would drop it)
    assert _batch(client, h, key, "customer_payment", bad)["status"] == "conflict"

    ops = client.get("/api/v1/sync/operations?status_filter=conflict", headers=h).json()
    op = next(o for o in ops if o["idempotency_key"] == key)
    r = client.post(f"/api/v1/sync/operations/{op['id']}/retry", headers=h)
    assert r.status_code == 200, r.text
    # After retry the op is re-evaluated (still invalid customer -> conflict again, new ledger row)
    assert _batch(client, h, key, "customer_payment", bad)["status"] == "conflict"


def test_applied_operation_cannot_be_retried(client: TestClient) -> None:
    h = _auth(client, "admin", "SmartGestion@2026")
    cid = client.get("/api/v1/customers", headers=h).json()["customers"][0]["id"]
    br = client.get("/api/v1/branches", headers=h).json()[0]["id"]
    key = f"pay-{uuid.uuid4().hex[:8]}"
    ok = {"branch_id": br, "customer_id": cid, "amount": "10.00", "payment_method": "cash"}
    assert _batch(client, h, key, "customer_payment", ok)["status"] == "applied"
    assert _batch(client, h, key, "customer_payment", ok)["status"] == "duplicate"

    ops = client.get("/api/v1/sync/operations", headers=h).json()
    op = next(o for o in ops if o["idempotency_key"] == key)
    assert client.post(f"/api/v1/sync/operations/{op['id']}/retry", headers=h).status_code == 409
