"""Automated Phase 2 backend tests: Employees CRUD, 8-Role RBAC & Permissions, Branch Restriction, Multi-Organization Isolation, and Audit Logs."""

from decimal import Decimal
from fastapi.testclient import TestClient


def _auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_employee_lifecycle_deactivation_and_audit_trail(client: TestClient) -> None:
    """Verify creating, editing, branch-scoping, and deactivating employees + audit logs."""
    admin_headers = _auth_headers(client, "admin", "SmartGestion@2026")

    roles_res = client.get("/api/v1/roles", headers=admin_headers)
    assert roles_res.status_code == 200
    roles = roles_res.json()
    assert len(roles) >= 8
    manager_role = next(r for r in roles if r["code"] == "manager")

    branches_res = client.get("/api/v1/branches", headers=admin_headers)
    assert branches_res.status_code == 200
    oran_branch = next(b for b in branches_res.json() if b["code"] == "BR-ORA-02")

    # Create a branch-scoped Manager for Oran
    create_res = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "username": "oran_mgr",
            "email": "oran.mgr@smartgestion.local",
            "full_name": "رشيد بلقاسم",
            "password": "Manager@2026",
            "preferred_language": "fr",
            "default_branch_id": oran_branch["id"],
            "is_active": True,
            "assignments": [{"role_id": manager_role["id"], "branch_id": oran_branch["id"]}],
        },
    )
    assert create_res.status_code == 201, create_res.text
    new_emp = create_res.json()
    assert new_emp["username"] == "oran_mgr"
    assert new_emp["assignments"][0]["role_code"] == "manager"
    assert new_emp["assignments"][0]["branch_id"] == oran_branch["id"]

    # Login as the new Oran manager and verify branch restriction on Dashboard!
    mgr_headers = _auth_headers(client, "oran_mgr", "Manager@2026")
    mgr_dash = client.get("/api/v1/dashboard/summary", headers=mgr_headers).json()
    assert len(mgr_dash["branches"]) == 1
    assert mgr_dash["branches"][0]["code"] == "BR-ORA-02"

    # Attempting to query Algiers branch as Oran-only manager returns 403 Forbidden
    algiers_branch = next(b for b in branches_res.json() if b["code"] == "BR-ALG-01")
    forbidden_branch = client.get(
        f"/api/v1/dashboard/summary?branch_id={algiers_branch['id']}",
        headers=mgr_headers,
    )
    assert forbidden_branch.status_code == 403

    # Deactivate the employee -> login must immediately be rejected
    deactivate_res = client.put(
        f"/api/v1/users/{new_emp['id']}",
        headers=admin_headers,
        json={
            "email": "oran.mgr@smartgestion.local",
            "full_name": "رشيد بلقاسم",
            "preferred_language": "fr",
            "default_branch_id": oran_branch["id"],
            "is_active": False,
            "assignments": [{"role_id": manager_role["id"], "branch_id": oran_branch["id"]}],
        },
    )
    assert deactivate_res.status_code == 200
    assert deactivate_res.json()["is_active"] is False

    blocked_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "oran_mgr", "password": "Manager@2026"},
    )
    assert blocked_login.status_code == 401

    # Self-deactivation by admin must be blocked (400)
    me = client.get("/api/v1/auth/me", headers=admin_headers).json()
    super_role = next(r for r in roles if r["code"] == "super_admin")
    self_deact = client.put(
        f"/api/v1/users/{me['id']}",
        headers=admin_headers,
        json={
            "email": me["email"],
            "full_name": me["full_name"],
            "preferred_language": "ar",
            "default_branch_id": me["default_branch_id"],
            "is_active": False,
            "assignments": [{"role_id": super_role["id"], "branch_id": None}],
        },
    )
    assert self_deact.status_code == 400

    # Verify audit logs captured users.created and users.deactivated
    audit_res = client.get("/api/v1/audit-logs?action_prefix=users.", headers=admin_headers)
    assert audit_res.status_code == 200
    actions = [a["action"] for a in audit_res.json()]
    assert "users.created" in actions
    assert "users.deactivated" in actions


def test_custom_role_and_permission_matrix_updates(client: TestClient) -> None:
    """Verify creating a custom role, updating permissions, and blocking unauthorized users."""
    admin_headers = _auth_headers(client, "admin", "SmartGestion@2026")
    cashier_headers = _auth_headers(client, "cashier", "Cashier@2026")

    # Cashier lacks users.view -> 403
    assert client.get("/api/v1/users", headers=cashier_headers).status_code == 403

    # Create custom role 'branch_auditor'
    role_res = client.post(
        "/api/v1/roles",
        headers=admin_headers,
        json={
            "code": "branch_auditor",
            "name_ar": "مراقب فرعي",
            "name_fr": "Auditeur de Succursale",
            "name_en": "Branch Auditor",
            "description": "Read-only branch auditor",
            "permission_codes": ["dashboard.view", "audit.view"],
        },
    )
    assert role_res.status_code == 201
    role_body = role_res.json()
    assert sorted(role_body["permission_codes"]) == ["audit.view", "dashboard.view"]

    # Update permissions on custom role
    upd_res = client.put(
        f"/api/v1/roles/{role_body['id']}/permissions",
        headers=admin_headers,
        json={"permission_codes": ["dashboard.view", "audit.view", "inventory.view"]},
    )
    assert upd_res.status_code == 200
    assert "inventory.view" in upd_res.json()["permission_codes"]


def test_multi_organization_isolation_branches_and_activities(client: TestClient) -> None:
    """Verify creating branches with auto-provisioned warehouse/register, custom activities, and isolated organizations."""
    admin_headers = _auth_headers(client, "admin", "SmartGestion@2026")
    cashier_headers = _auth_headers(client, "cashier", "Cashier@2026")

    # Add custom business activity (Pharmacy / Parapharmacy)
    act_res = client.post(
        "/api/v1/business-activities",
        headers=admin_headers,
        json={
            "code": "parapharmacy",
            "name_ar": "شبه صيدلية ومستلزمات طبية",
            "name_fr": "Parapharmacie & Matériel Médical",
            "name_en": "Parapharmacy & Medical Supplies",
        },
    )
    assert act_res.status_code == 201
    new_act = act_res.json()

    # Create new Constantine branch with auto warehouse & cash register
    br_res = client.post(
        "/api/v1/branches",
        headers=admin_headers,
        json={
            "code": "BR-CST-03",
            "name_ar": "فرع قسنطينة الجهوي",
            "name_fr": "Succursale Régionale — Constantine",
            "name_en": "Regional Branch — Constantine",
            "business_activity_id": new_act["id"],
            "address": "وسط مدينة قسنطينة",
            "phone": "+213 31 92 10 00",
            "is_main": False,
            "auto_create_warehouse_and_register": True,
        },
    )
    assert br_res.status_code == 201
    br_body = br_res.json()
    assert br_body["warehouse_count"] == 1
    assert br_body["cash_register_count"] == 1

    # Create a second completely isolated Organization
    org2_res = client.post(
        "/api/v1/organizations",
        headers=admin_headers,
        json={
            "code": "ATLAS-TOUR-02",
            "name_ar": "وكالة الأطلس للسياحة والأسفار",
            "name_fr": "Atlas Voyages & Tourisme SARL",
            "name_en": "Atlas Travel & Tourism LLC",
            "default_language": "ar",
            "brand_color": "#1d4ed8",
            "business_activity_id": new_act["id"],
        },
    )
    assert org2_res.status_code == 201
    org2 = org2_res.json()
    assert org2["branch_count"] == 1

    # Cashier in org 1 cannot switch to org 2 (403) and only sees org 1 in /organizations
    assert (
        client.post(
            "/api/v1/auth/switch-organization",
            headers=cashier_headers,
            json={"organization_id": org2["id"]},
        ).status_code
        == 403
    )
    cashier_orgs = client.get("/api/v1/organizations", headers=cashier_headers).json()
    assert len(cashier_orgs) == 1

    # Super Admin switches context to org 2 -> Dashboard shows 0 sales (strict tenant isolation!)
    switch_res = client.post(
        "/api/v1/auth/switch-organization",
        headers=admin_headers,
        json={"organization_id": org2["id"]},
    )
    assert switch_res.status_code == 200
    org2_headers = {"Authorization": f"Bearer {switch_res.json()['access_token']}"}
    org2_dash = client.get("/api/v1/dashboard/summary", headers=org2_headers).json()
    assert Decimal(str(org2_dash["total_sales"])) == Decimal("0.00")
    assert org2_dash["customer_count"] == 0
