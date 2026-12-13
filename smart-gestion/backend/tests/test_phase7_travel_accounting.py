"""Phase 7: travel dossier debits and cancellation reversals in customer statements."""

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.test_phase7_to_10_complete import _auth


def _stmt(client: TestClient, h: dict, cid: str) -> dict:
    r = client.get(f"/api/v1/customers/{cid}/statement", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_travel_debits_and_cancellation_reverse_in_statement(client: TestClient) -> None:
    h = _auth(client, "admin", "SmartGestion@2026")
    org = client.get("/api/v1/settings/organization", headers=h).json()
    for m in org["modules"]:
        if m["module_key"] == "travel_agency":
            m["is_enabled"] = True
    assert client.post("/api/v1/settings/organization", headers=h, json=org).status_code == 200

    br = client.get("/api/v1/branches", headers=h).json()[0]["id"]
    cid = client.get("/api/v1/customers", headers=h).json()["customers"][0]["id"]
    base = Decimal(_stmt(client, h, cid)["closing_balance"])

    body = {
        "branch_id": br, "customer_id": cid, "package_type": "flight",
        "destination": "Paris", "ticket_price": "50000.00", "service_charge": "5000.00",
        "initial_payment": "20000.00", "payment_method": "cash",
        "reservation_status": "confirmed",
    }
    tf = client.post("/api/v1/travel/files", headers=h, json=body)
    assert tf.status_code == 201, tf.text
    tf = tf.json()

    s = _stmt(client, h, cid)
    assert any(e["entry_type"] == "travel_file" for e in s["entries"])
    assert Decimal(s["closing_balance"]) == base + Decimal("35000.00")
    assert s["entries"][-1]["running_balance"] == s["closing_balance"]

    upd = {k: body[k] for k in ("package_type", "destination", "ticket_price", "service_charge")}
    upd["reservation_status"] = "cancelled"
    r = client.post(f"/api/v1/travel/files/{tf['id']}/update", headers=h, json=upd)
    assert r.status_code == 200, r.text

    s = _stmt(client, h, cid)
    assert any(e["entry_type"] == "travel_cancellation" for e in s["entries"])
    # Only the 20,000 deposit remains as customer credit
    assert Decimal(s["closing_balance"]) == base - Decimal("20000.00")
    assert s["entries"][-1]["running_balance"] == s["closing_balance"]

    # Cancelled files are frozen
    assert client.post(f"/api/v1/travel/files/{tf['id']}/update", headers=h, json=upd).status_code == 400
    pay = {"amount": "1.00", "payment_method": "cash"}
    assert client.post(f"/api/v1/travel/files/{tf['id']}/payments", headers=h, json=pay).status_code == 400
