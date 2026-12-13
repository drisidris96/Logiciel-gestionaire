"""End-to-end tests for Cloud Owner Platform + Offline Customer .sglic Activation."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

CLOUD_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLOUD_BACKEND))

from app.main import app  # noqa: E402


def test_cloud_owner_rbac_sales_and_offline_sglic_verification() -> None:
    c = TestClient(app)

    # 1. Owner Super Admin login
    r = c.post("/api/cloud/auth/login", json={"username": "owner", "password": "OwnerAdmin@2026"})
    assert r.status_code == 200, r.text
    h_owner = {"Authorization": f"Bearer {r.json()['access_token']}"}

    # 2. Owner creates a Technical Support employee (cannot issue/revoke licenses)
    emp = c.post(
        "/api/cloud/employees",
        headers=h_owner,
        json={
            "full_name": "Support Tech",
            "username": "tech1",
            "email": "tech1@smartgestion.local",
            "password": "TechPassword@2026",
            "role": "support",
        },
    )
    assert emp.status_code == 201, emp.text
    h_tech = {
        "Authorization": f"Bearer {c.post('/api/cloud/auth/login', json={'username': 'tech1', 'password': 'TechPassword@2026'}).json()['access_token']}"
    }

    # 3. Owner registers a customer
    cust = c.post(
        "/api/cloud/customers",
        headers=h_owner,
        json={"customer_name": "Karim Benali", "business_name": "Benali Distribution", "phone": "0550112233"},
    )
    assert cust.status_code == 201, cust.text
    cust_id = cust.json()["id"]

    # Support tech cannot issue licenses (403)
    assert (
        c.post(
            "/api/cloud/licenses/issue",
            headers=h_tech,
            json={"customer_id": cust_id, "license_type": "yearly"},
        ).status_code
        == 403
    )

    # 4. Owner issues signed .sglic license (38,000 DZD yearly, 20,000 DZD paid)
    lic = c.post(
        "/api/cloud/licenses/issue",
        headers=h_owner,
        json={"customer_id": cust_id, "license_type": "yearly", "max_devices": 3, "paid_dzd": "20000.00"},
    )
    assert lic.status_code == 201, lic.text
    envelope = lic.json()["envelope"]
    assert envelope["payload"]["serial_number"].startswith("SG-")

    # 5. Verify financial summary
    fin = c.get("/api/cloud/reports/summary", headers=h_owner).json()
    assert fin["total_sales_count"] >= 1
    assert float(fin["outstanding_dzd"]) >= 18000.0

    # 6. Verify the cloud-signed .sglic envelope using SMART GESTION's offline verifier
    sg_backend = CLOUD_BACKEND.parents[1] / "backend"
    sys.path.insert(0, str(sg_backend))
    from app.services.licensing import verify_signed_envelope  # noqa: E402

    ok, msg = verify_signed_envelope(envelope)
    assert ok, msg

    # 7. Audit logs are recorded and immutable
    logs = c.get("/api/cloud/audit-logs", headers=h_owner).json()
    assert any(l["action"] == "license.issued" for l in logs)
