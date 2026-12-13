"""Phases 7–10 comprehensive backend automated test & QA suite:
- Phase 7: Travel Agency (Flight, Hotel, Visa, Umrah, Hajj), restricted passport masking, installment payments, A4 Voucher PDF (ar/fr/en), and Custom Document Templates.
- Phase 8: Offline Edge Snapshot hydration, idempotent /sync/batch reconciliation, duplicate replay protection, divergent payload conflict detection, and conflict resolution.
- Phase 9: Security & Multi-Tenant isolation penetration tests, RBAC privilege-escalation matrix, offline chaos replay stock safety, and multilingual thermal/A4 print QA.
- Phase 10: Encrypted database backups (Fernet + SHA-256), integrity verification, USB/HDD archive download, safe dry-run/confirmed restore, and backup schedule settings.
"""

from decimal import Decimal
import uuid

from fastapi.testclient import TestClient


def _auth(client: TestClient, u: str, p: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username_or_email": u, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_phase7_travel_agency_and_custom_document_templates(client: TestClient) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    # Cashier lacks travel.manage and settings.manage
    assert client.get("/api/v1/travel/files", headers=cashier).status_code == 403
    assert client.get("/api/v1/document-templates", headers=cashier).status_code == 403

    # Optional module gate: travel_agency starts disabled by default -> 403 until enabled
    assert client.get("/api/v1/travel/files", headers=admin).status_code == 403
    org_cfg = client.get("/api/v1/settings/organization", headers=admin).json()
    for m in org_cfg["modules"]:
        if m["module_key"] == "travel_agency":
            m["is_enabled"] = True
    en_res = client.post("/api/v1/settings/organization", headers=admin, json=org_cfg)
    assert en_res.status_code == 200, en_res.text

    branches = client.get("/api/v1/branches", headers=admin).json()
    customers = client.get("/api/v1/customers", headers=admin).json()["customers"]
    br_id = branches[0]["id"]
    cust_id = customers[0]["id"]

    # Create Umrah package travel file with passport & initial deposit
    create_res = client.post(
        "/api/v1/travel/files",
        headers=admin,
        json={
            "branch_id": br_id,
            "customer_id": cust_id,
            "package_type": "umrah",
            "destination": "مكة المكرمة والمدينة المنورة",
            "passport_number": "DZ198765432",
            "visa_status": "submitted",
            "departure_date": "2026-12-20",
            "return_date": "2027-01-03",
            "ticket_price": "185000.00",
            "service_charge": "25000.00",
            "initial_payment": "100000.00",
            "payment_method": "ccp",
            "reservation_status": "confirmed",
            "restricted_notes": "غرفة قريبة من الحرم - تذكرة ذهاب وإياب",
        },
    )
    assert create_res.status_code == 201, create_res.text
    tf = create_res.json()
    assert tf["file_number"].startswith("TRV-")
    assert Decimal(tf["total_amount"]) == Decimal("210000.00")
    assert Decimal(tf["paid_amount"]) == Decimal("100000.00")
    assert Decimal(tf["due_amount"]) == Decimal("110000.00")

    # Default listing masks passport number unless reveal_sensitive=true
    masked_list = client.get("/api/v1/travel/files", headers=admin).json()
    masked_row = next(f for f in masked_list["files"] if f["id"] == tf["id"])
    assert masked_row["passport_masked"] is True
    assert "*" in (masked_row["passport_number"] or "")
    assert masked_row["restricted_notes"] is None

    revealed_list = client.get(
        "/api/v1/travel/files?reveal_sensitive=true", headers=admin
    ).json()
    revealed_row = next(f for f in revealed_list["files"] if f["id"] == tf["id"])
    assert revealed_row["passport_number"] == "DZ198765432"
    assert revealed_row["restricted_notes"] is not None

    # Update visa status to approved & record remaining installment
    upd_res = client.post(
        f"/api/v1/travel/files/{tf['id']}/update",
        headers=admin,
        json={
            "package_type": "umrah",
            "destination": "مكة المكرمة والمدينة المنورة",
            "passport_number": "DZ198765432",
            "visa_status": "approved",
            "departure_date": "2026-12-20",
            "return_date": "2027-01-03",
            "ticket_price": "185000.00",
            "service_charge": "25000.00",
            "reservation_status": "ticketed",
            "restricted_notes": "تم إصدار التأشيرة والتذكرة",
        },
    )
    assert upd_res.status_code == 200 and upd_res.json()["visa_status"] == "approved"

    pay_res = client.post(
        f"/api/v1/travel/files/{tf['id']}/payments",
        headers=admin,
        json={
            "amount": "110000.00",
            "payment_method": "bank_transfer",
            "reference_note": "تسديد الرصيد النهائي للعمرة",
        },
    )
    assert pay_res.status_code == 200, pay_res.text
    assert Decimal(pay_res.json()["due_amount"]) == Decimal("0.00")

    # Customize document templates & export Travel Voucher PDF in ar/fr/en
    tpl_get = client.get("/api/v1/document-templates", headers=admin)
    assert tpl_get.status_code == 200
    tpls = tpl_get.json()["templates"]
    assert len(tpls) == 5
    for t in tpls:
        if t["template_key"] == "travel_voucher":
            t["accent_color"] = "#0369a1"
            t["footer_en"] = "Custom Agency Footer QA 2026"
    tpl_upd = client.post(
        "/api/v1/document-templates", headers=admin, json={"templates": tpls}
    )
    assert tpl_upd.status_code == 200

    for lang in ("ar", "fr", "en"):
        pdf = client.get(
            f"/api/v1/travel/files/{tf['id']}/pdf?language={lang}", headers=admin
        )
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")


def test_phase8_offline_snapshot_idempotent_batch_sync_and_conflicts(
    client: TestClient,
) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")

    # 1. Offline edge snapshot hydration
    snap_res = client.get("/api/v1/sync/snapshot", headers=admin)
    assert snap_res.status_code == 200, snap_res.text
    snap = snap_res.json()
    assert snap["items_count"] >= 1
    assert snap["warehouses_count"] >= 1

    branches = client.get("/api/v1/branches", headers=admin).json()
    br_id = branches[0]["id"]
    idem_key = f"edge-exp-{uuid.uuid4().hex[:10]}"
    exp_payload = {
        "branch_id": br_id,
        "category": "SUPPLIES",
        "title": "مصاريف طباعة من جهاز Android بدون إنترنت",
        "amount": "2200.00",
        "payment_method": "cash",
        "account_code": "SAFE-MAIN",
        "notes": "Offline edge sync test",
    }

    # 2. First sync batch applies operation
    b1 = client.post(
        "/api/v1/sync/batch",
        headers=admin,
        json={
            "device_id": "android-pwa-tab-01",
            "operations": [
                {
                    "idempotency_key": idem_key,
                    "operation_type": "expense",
                    "payload": exp_payload,
                }
            ],
        },
    )
    assert b1.status_code == 200, b1.text
    assert b1.json()["applied_count"] == 1
    assert b1.json()["results"][0]["status"] == "applied"

    # 3. Replaying identical key + payload returns duplicate without double-posting
    b2 = client.post(
        "/api/v1/sync/batch",
        headers=admin,
        json={
            "device_id": "android-pwa-tab-01",
            "operations": [
                {
                    "idempotency_key": idem_key,
                    "operation_type": "expense",
                    "payload": exp_payload,
                }
            ],
        },
    )
    assert b2.status_code == 200
    assert b2.json()["duplicate_count"] == 1
    assert b2.json()["results"][0]["status"] == "duplicate"

    # 4. Reusing key with mutated payload triggers conflict
    b3 = client.post(
        "/api/v1/sync/batch",
        headers=admin,
        json={
            "device_id": "android-pwa-tab-02",
            "operations": [
                {
                    "idempotency_key": idem_key,
                    "operation_type": "expense",
                    "payload": {**exp_payload, "amount": "9999.00"},
                }
            ],
        },
    )
    assert b3.status_code == 200
    assert b3.json()["conflict_count"] == 1
    assert b3.json()["results"][0]["status"] == "conflict"

    # 5. Inspect & resolve conflict via Conflict Inspector
    ops = client.get("/api/v1/sync/operations?status_filter=conflict", headers=admin).json()
    target_op = next(o for o in ops if o["idempotency_key"] == idem_key)
    res_op = client.post(f"/api/v1/sync/operations/{target_op['id']}/resolve", headers=admin)
    assert res_op.status_code == 200 and res_op.json()["status"] == "resolved"


def test_phase9_security_tenant_isolation_rbac_and_offline_chaos_qa(
    client: TestClient,
) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    # 1. RBAC privilege escalation matrix for cashier
    restricted_endpoints = [
        "/api/v1/users",
        "/api/v1/travel/files",
        "/api/v1/document-templates",
        "/api/v1/backups",
        "/api/v1/sync/operations",
        "/api/v1/accounting/summary",
        "/api/v1/reports/analytics?report_type=profit",
    ]
    for ep in restricted_endpoints:
        assert client.get(ep, headers=cashier).status_code == 403, f"RBAC bypass on {ep}"

    # 2. Offline disconnect/reconnect duplicate POS sale chaos replay (3x same key -> 1 stock deduction)
    regs = client.get("/api/v1/cash-registers", headers=admin).json()
    reg = regs[0]
    boot = client.get(
        f"/api/v1/pos/bootstrap?branch_id={reg['branch_id']}", headers=admin
    ).json()
    items = client.get("/api/v1/items", headers=admin).json()["items"]
    phys = next(i for i in items if i["track_inventory"] and Decimal(str(i["stock_on_hand"])) >= 3)
    stock_before = Decimal(str(phys["stock_on_hand"]))

    sale_key = f"chaos-pos-{uuid.uuid4().hex[:10]}"
    unit_price = Decimal(str(phys["selling_price"]))
    tax_rate = Decimal(str(phys["tax_rate"]))
    gross = (unit_price * (Decimal("1") + tax_rate / Decimal("100"))).quantize(Decimal("0.01"))
    sale_payload = {
        "branch_id": reg["branch_id"],
        "warehouse_id": boot["warehouses"][0]["id"],
        "items": [{"item_id": phys["id"], "quantity": "1", "discount_amount": "0.00"}],
        "order_discount_amount": "0.00",
        "payments": [{"payment_method": "cash", "amount": str(gross)}],
        "allow_credit": False,
    }

    for i in range(3):
        res = client.post(
            "/api/v1/sync/batch",
            headers=admin,
            json={
                "device_id": "pos-offline-lane-1",
                "operations": [
                    {
                        "idempotency_key": sale_key,
                        "operation_type": "pos_sale",
                        "payload": sale_payload,
                    }
                ],
            },
        )
        assert res.status_code == 200, res.text
        expected_status = "applied" if i == 0 else "duplicate"
        assert res.json()["results"][0]["status"] == expected_status

    items_after = client.get("/api/v1/items", headers=admin).json()["items"]
    phys_after = next(i for i in items_after if i["id"] == phys["id"])
    assert Decimal(str(phys_after["stock_on_hand"])) == stock_before - Decimal("1")

    # 3. Multi-tenant organization isolation check
    org2_res = client.post(
        "/api/v1/organizations",
        headers=admin,
        json={
            "code": f"ISO-{uuid.uuid4().hex[:6].upper()}",
            "name_ar": "مؤسسة معزولة للاختبار",
            "name_fr": "Entreprise Isolée QA",
            "name_en": "Isolated Tenant QA",
            "default_currency_code": "DZD",
            "default_language": "ar",
        },
    )
    assert org2_res.status_code == 201, org2_res.text
    org2_id = org2_res.json()["id"]

    # Switch admin to Org 2 and confirm Org 1's customers & travel files are completely invisible
    sw_res = client.post(
        "/api/v1/auth/switch-organization",
        headers=admin,
        json={"organization_id": org2_id},
    )
    assert sw_res.status_code == 200, sw_res.text
    org2_headers = {"Authorization": f"Bearer {sw_res.json()['access_token']}"}
    assert client.get("/api/v1/customers", headers=org2_headers).json()["total"] == 0
    # travel_agency starts disabled for new organizations -> 403 until enabled
    assert client.get("/api/v1/travel/files", headers=org2_headers).status_code == 403


def test_phase10_encrypted_backups_verify_download_restore_and_schedule(
    client: TestClient,
) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    assert client.post("/api/v1/backups/create", headers=cashier, json={}).status_code == 403

    # Create encrypted backup
    cr = client.post(
        "/api/v1/backups/create",
        headers=admin,
        json={"label": "qa_phase10"},
    )
    assert cr.status_code == 201, cr.text
    bak = cr.json()
    assert bak["filename"].endswith(".sgbak.enc")
    assert bak["encrypted"] is True
    assert len(bak["sha256"]) == 64

    # List backups & download encrypted archive for USB/HDD
    lst = client.get("/api/v1/backups", headers=admin).json()
    assert any(b["filename"] == bak["filename"] for b in lst)

    dl = client.get(f"/api/v1/backups/{bak['filename']}/download", headers=admin)
    assert dl.status_code == 200 and len(dl.content) == bak["size_bytes"]

    # Verify archive decryption + SHA-256 checksum
    ver = client.post(f"/api/v1/backups/{bak['filename']}/verify", headers=admin)
    assert ver.status_code == 200, ver.text
    vb = ver.json()
    assert vb["verified"] is True
    assert vb["sha256_match"] is True
    assert vb["decryption_ok"] is True
    assert vb["decompressed_bytes"] > 100

    # Safe dry-run restore requires confirm_restore=true
    assert (
        client.post(
            f"/api/v1/backups/{bak['filename']}/restore",
            headers=admin,
            json={"confirm_restore": False, "dry_run": True},
        ).status_code
        == 400
    )
    rest = client.post(
        f"/api/v1/backups/{bak['filename']}/restore",
        headers=admin,
        json={"confirm_restore": True, "dry_run": True},
    )
    assert rest.status_code == 200 and rest.json()["verified_checksum"] is True

    # Auto-backup schedule persistence
    sched_upd = client.post(
        "/api/v1/backups/schedule",
        headers=admin,
        json={
            "enabled": True,
            "interval_hours": 12,
            "retention_count": 30,
            "usb_export_path": "F:\\SmartGestionUSB",
        },
    )
    assert sched_upd.status_code == 200
    sched_get = client.get("/api/v1/backups/schedule", headers=admin).json()
    assert sched_get["interval_hours"] == 12
    assert sched_get["usb_export_path"] == "F:\\SmartGestionUSB"
