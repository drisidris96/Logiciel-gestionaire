"""Automated Phase 1 backend tests: Health, Schema integrity, Auth, RBAC, Dashboard, and Settings."""

from decimal import Decimal
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.models import AuditLog, Base, User


def test_schema_contains_all_34_domain_tables() -> None:
    """Verify that all 34 normalized relational tables are registered in metadata."""
    expected_tables = {
        "organizations",
        "branches",
        "business_activities",
        "organization_modules",
        "settings",
        "custom_fields",
        "users",
        "roles",
        "permissions",
        "role_permissions",
        "user_roles",
        "audit_logs",
        "currencies",
        "units",
        "item_categories",
        "items",
        "item_barcodes",
        "customers",
        "suppliers",
        "warehouses",
        "inventory",
        "stock_movements",
        "cash_registers",
        "cash_sessions",
        "cash_transactions",
        "sales",
        "sale_items",
        "purchases",
        "purchase_items",
        "payments",
        "expenses",
        "documents",
        "travel_files",
        "sync_operations",
    }
    registered = set(Base.metadata.tables.keys())
    assert expected_tables.issubset(registered)
    assert len(registered) == 34

    # Ensure zero floating-point columns exist anywhere in the schema
    for table in Base.metadata.tables.values():
        for col in table.columns:
            col_type_name = col.type.__class__.__name__.lower()
            assert "float" not in col_type_name, f"Forbidden float column: {table.name}.{col.name}"


def test_health_endpoint(client: TestClient) -> None:
    """Verify GET /api/v1/health reports database connection, DZD currency, and Africa/Algiers timezone."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database_status"] == "connected"
    assert body["offline_lan_ready"] is True
    assert body["default_currency"] == "DZD"
    assert body["default_currency_symbol"] == "دج"
    assert body["default_language"] == "ar"
    assert body["timezone"] == "Africa/Algiers"


def test_login_language_switching_and_audit_trail(client: TestClient, db_session: Session) -> None:
    """Verify bcrypt login, audit log insertion, and instant language switching without logout."""
    # Reject invalid password
    bad_res = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin", "password": "WrongPassword123"},
    )
    assert bad_res.status_code == 401

    # Confirm plaintext password is never stored in DB
    admin_row = db_session.scalar(select(User).where(User.username == "admin"))
    assert admin_row is not None
    assert admin_row.password_hash != "SmartGestion@2026"
    assert admin_row.password_hash.startswith("$2")

    # Successful login
    login_res = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin@smartgestion.local", "password": "SmartGestion@2026"},
    )
    assert login_res.status_code == 200
    token_data = login_res.json()
    token = token_data["access_token"]
    assert token_data["user"]["preferred_language"] == "ar"
    assert "super_admin" in token_data["user"]["roles"]

    # Switch language to French without logging out
    headers = {"Authorization": f"Bearer {token}"}
    pref_res = client.patch(
        "/api/v1/auth/preferences",
        headers=headers,
        json={"preferred_language": "fr"},
    )
    assert pref_res.status_code == 200
    assert pref_res.json()["preferred_language"] == "fr"

    # Verify audit log recorded login
    audit_entry = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "auth.login")
    )
    assert audit_entry is not None


def test_dashboard_summary_and_branch_filtering(client: TestClient) -> None:
    """Verify Main Dashboard returns exact Decimal metrics, low-stock alerts, and branch filtering."""
    login_res = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin", "password": "SmartGestion@2026"},
    )
    headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

    dash_res = client.get("/api/v1/dashboard/summary", headers=headers)
    assert dash_res.status_code == 200
    data = dash_res.json()

    assert data["currency_code"] == "DZD"
    assert data["currency_symbol"] == "دج"
    assert Decimal(str(data["total_sales"])) > Decimal("0.00")
    assert Decimal(str(data["total_purchases"])) > Decimal("0.00")
    assert Decimal(str(data["inventory_value"])) > Decimal("0.00")
    assert Decimal(str(data["cash_register_balance"])) > Decimal("0.00")
    assert data["customer_count"] == 3
    assert data["supplier_count"] == 2
    assert len(data["low_stock_alerts"]) == 2
    assert len(data["sales_chart"]) == 7

    # Filter by Oran branch only -> total sales should strictly be smaller than consolidated org total
    oran_branch = next(b for b in data["branches"] if b["code"] == "BR-ORA-02")
    filtered_res = client.get(
        f"/api/v1/dashboard/summary?branch_id={oran_branch['id']}",
        headers=headers,
    )
    assert filtered_res.status_code == 200
    filtered_data = filtered_res.json()
    assert Decimal(str(filtered_data["total_sales"])) < Decimal(str(data["total_sales"]))


def test_organization_settings_and_rbac_enforcement(client: TestClient) -> None:
    """Verify Admin can toggle Travel Agency module & brand color while Cashier is blocked (403)."""
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "admin", "password": "SmartGestion@2026"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    get_res = client.get("/api/v1/settings/organization", headers=admin_headers)
    assert get_res.status_code == 200
    org_settings = get_res.json()
    assert org_settings["default_currency_code"] == "DZD"

    updated_modules = [
        {
            "module_key": m["module_key"],
            "is_enabled": True if m["module_key"] == "travel_agency" else m["is_enabled"],
        }
        for m in org_settings["modules"]
    ]
    put_payload = {
        "name_ar": org_settings["name_ar"],
        "name_fr": org_settings["name_fr"],
        "name_en": "SMART GESTION Algeria Enterprise",
        "tax_id": org_settings["tax_id"],
        "commercial_register": org_settings["commercial_register"],
        "phone": org_settings["phone"],
        "email": org_settings["email"],
        "address": org_settings["address"],
        "logo_url": org_settings["logo_url"],
        "default_language": "ar",
        "timezone": "Africa/Algiers",
        "date_format": "DD/MM/YYYY",
        "number_format": "1 234,56",
        "brand_color": "#0d9488",
        "modules": updated_modules,
    }
    put_res = client.put("/api/v1/settings/organization", headers=admin_headers, json=put_payload)
    assert put_res.status_code == 200
    updated_body = put_res.json()
    assert updated_body["brand_color"] == "#0d9488"
    travel_mod = next(m for m in updated_body["modules"] if m["module_key"] == "travel_agency")
    assert travel_mod["is_enabled"] is True

    # Cashier role should receive 403 Forbidden on PUT /settings/organization
    cashier_login = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": "cashier", "password": "Cashier@2026"},
    )
    cashier_headers = {"Authorization": f"Bearer {cashier_login.json()['access_token']}"}
    forbidden_res = client.put(
        "/api/v1/settings/organization", headers=cashier_headers, json=put_payload
    )
    assert forbidden_res.status_code == 403
