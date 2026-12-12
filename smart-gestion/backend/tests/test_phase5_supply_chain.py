"""Phase 5 automated backend tests: Suppliers, Multi-Warehouse Inventory, Stock Operations, Transfers, Physical Counts, Purchase Orders/Receipts/Payments/Returns, RBAC, and PDFs."""

from decimal import Decimal

from fastapi.testclient import TestClient


def _auth(client: TestClient, u: str, p: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username_or_email": u, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_suppliers_crud_payments_statement_and_rbac(client: TestClient) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    # Cashier lacks partners.manage
    denied = client.get("/api/v1/suppliers", headers=cashier)
    assert denied.status_code == 403

    # Create supplier with opening payable balance
    created = client.post(
        "/api/v1/suppliers",
        headers=admin,
        json={
            "company_name": "شركة الأطلس للتجهيزات الصناعية",
            "contact_name": "رشيد قاسمي",
            "phone": "+213550112233",
            "email": "contact@atlas-dz.local",
            "tax_id": "001916004455667",
            "opening_balance": "15000.00",
            "notes": "مورد معدات رئيسي",
        },
    )
    assert created.status_code == 201, created.text
    sup = created.json()
    assert sup["code"].startswith("SUP-")
    assert Decimal(sup["opening_balance"]) == Decimal("15000.00")
    assert Decimal(sup["current_balance"]) == Decimal("15000.00")

    # Update supplier profile
    upd = client.post(
        f"/api/v1/suppliers/{sup['id']}/update",
        headers=admin,
        json={
            "company_name": "شركة الأطلس للتجهيزات الصناعية ش.ذ.م.م",
            "contact_name": "رشيد قاسمي",
            "phone": "+213550112233",
            "email": "sales@atlas-dz.local",
            "tax_id": "001916004455667",
            "notes": "تم التحديث",
            "is_archived": False,
        },
    )
    assert upd.status_code == 200, upd.text
    assert "ش.ذ.م.م" in upd.json()["company_name"]

    # Record general supplier payment via bank transfer
    branches = client.get("/api/v1/branches", headers=admin).json()
    br_id = branches[0]["id"]
    pay = client.post(
        f"/api/v1/suppliers/{sup['id']}/payments",
        headers=admin,
        json={
            "branch_id": br_id,
            "amount": "5000.00",
            "payment_method": "bank_transfer",
            "reference_note": "تسديد دفعة على الحساب",
        },
    )
    assert pay.status_code == 200, pay.text
    assert Decimal(pay.json()["supplier_balance_after"]) == Decimal("10000.00")

    # Verify chronological supplier statement & PDF in all 3 languages
    stmt = client.get(f"/api/v1/suppliers/{sup['id']}/statement", headers=admin)
    assert stmt.status_code == 200, stmt.text
    st_body = stmt.json()
    assert Decimal(st_body["opening_balance"]) == Decimal("15000.00")
    assert Decimal(st_body["total_credit"]) == Decimal("5000.00")
    assert Decimal(st_body["closing_balance"]) == Decimal("10000.00")
    assert len(st_body["entries"]) == 2

    for lang in ("ar", "fr", "en"):
        pdf = client.get(
            f"/api/v1/suppliers/{sup['id']}/statement/pdf?language={lang}", headers=admin
        )
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")


def test_warehouses_stock_operations_transfers_physical_count_and_service_guard(
    client: TestClient,
) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    warehouses = client.get("/api/v1/warehouses", headers=admin).json()
    assert len(warehouses) >= 2
    wh_alg = warehouses[0]

    # Create secondary warehouse in Algiers branch
    new_wh_res = client.post(
        "/api/v1/warehouses",
        headers=admin,
        json={
            "branch_id": wh_alg["branch_id"],
            "code": "WH-ALG-RESERVE",
            "name_ar": "مستودع الاحتياط الجزائر",
            "name_fr": "Entrepôt Réserve Alger",
            "name_en": "Algiers Reserve Warehouse",
            "is_default": False,
            "is_active": True,
        },
    )
    assert new_wh_res.status_code == 201, new_wh_res.text
    wh_res = new_wh_res.json()

    # Cashier lacks inventory.adjust
    items = {
        i["sku"]: i
        for i in client.get("/api/v1/items", headers=admin).json()["items"]
    }
    ppr = items["POS-PPR-80"]
    svc = items["SRV-LAN-SETUP"]

    assert (
        client.post(
            "/api/v1/inventory/operations",
            headers=cashier,
            json={
                "warehouse_id": wh_alg["id"],
                "item_id": ppr["id"],
                "operation_type": "entry",
                "quantity": "5",
                "notes": "unauthorized",
            },
        ).status_code
        == 403
    )

    # Service item must be rejected from inventory movements
    svc_op = client.post(
        "/api/v1/inventory/operations",
        headers=admin,
        json={
            "warehouse_id": wh_alg["id"],
            "item_id": svc["id"],
            "operation_type": "entry",
            "quantity": "1",
            "notes": "services never touch stock",
        },
    )
    assert svc_op.status_code == 400

    # Stock entry with expiry date, then damaged and expired write-offs
    entry = client.post(
        "/api/v1/inventory/operations",
        headers=admin,
        json={
            "warehouse_id": wh_alg["id"],
            "item_id": ppr["id"],
            "operation_type": "entry",
            "quantity": "10",
            "unit_cost": "6200.00",
            "expiry_date": "2028-06-30",
            "notes": "توريد دفعة ورق حراري",
        },
    )
    assert entry.status_code == 200, entry.text
    bal_after_entry = Decimal(entry.json()["balance_after"])

    dmg = client.post(
        "/api/v1/inventory/operations",
        headers=admin,
        json={
            "warehouse_id": wh_alg["id"],
            "item_id": ppr["id"],
            "operation_type": "damaged",
            "quantity": "2",
            "notes": "تلف أثناء المناولة",
        },
    )
    assert dmg.status_code == 200
    assert Decimal(dmg.json()["balance_after"]) == bal_after_entry - Decimal("2")

    exp = client.post(
        "/api/v1/inventory/operations",
        headers=admin,
        json={
            "warehouse_id": wh_alg["id"],
            "item_id": ppr["id"],
            "operation_type": "expired",
            "quantity": "1",
            "expiry_date": "2025-01-01",
            "notes": "صلاحية منتهية",
        },
    )
    assert exp.status_code == 200
    assert Decimal(exp.json()["balance_after"]) == bal_after_entry - Decimal("3")

    # Atomic inter-warehouse stock transfer
    tr = client.post(
        "/api/v1/inventory/transfers",
        headers=admin,
        json={
            "source_warehouse_id": wh_alg["id"],
            "target_warehouse_id": wh_res["id"],
            "item_id": ppr["id"],
            "quantity": "4",
            "notes": "تحويل إلى مستودع الاحتياط",
        },
    )
    assert tr.status_code == 200, tr.text
    assert Decimal(tr.json()["target_balance_after"]) == Decimal("4")

    # Insufficient stock transfer must return 409
    bad_tr = client.post(
        "/api/v1/inventory/transfers",
        headers=admin,
        json={
            "source_warehouse_id": wh_res["id"],
            "target_warehouse_id": wh_alg["id"],
            "item_id": ppr["id"],
            "quantity": "999",
        },
    )
    assert bad_tr.status_code == 409

    # Physical inventory count reconciliation on reserve warehouse (4 -> 6, variance +2)
    pc = client.post(
        "/api/v1/inventory/physical-count",
        headers=admin,
        json={
            "warehouse_id": wh_res["id"],
            "notes": "جرد فعلي نهاية الشهر",
            "lines": [{"item_id": ppr["id"], "counted_quantity": "6"}],
        },
    )
    assert pc.status_code == 200, pc.text
    assert pc.json()["adjusted_items_count"] == 1
    assert Decimal(pc.json()["variances"][0]["variance_delta"]) == Decimal("2")

    # Verify movement ledger and valuation PDF
    mvs = client.get(
        f"/api/v1/inventory/movements?warehouse_id={wh_res['id']}", headers=admin
    ).json()
    assert mvs["total"] >= 2
    ov = client.get(f"/api/v1/inventory?warehouse_id={wh_res['id']}", headers=admin).json()
    assert Decimal(ov["summary"]["total_cost_valuation"]) > Decimal("0")

    for lang in ("ar", "fr", "en"):
        r_pdf = client.get(f"/api/v1/inventory/report/pdf?language={lang}", headers=admin)
        assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF-")


def test_purchase_order_receive_partial_payment_mixed_service_and_return(
    client: TestClient,
) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    boot = client.get("/api/v1/purchases/bootstrap", headers=admin)
    assert boot.status_code == 200, boot.text
    b = boot.json()
    sup = b["suppliers"][0]
    wh = b["warehouses"][0]
    init_sup_bal = Decimal(sup["current_balance"])

    items = {
        i["sku"]: i
        for i in client.get("/api/v1/items", headers=admin).json()["items"]
    }
    prn = items["POS-PRN-80"]
    svc = items["SRV-LAN-SETUP"]

    inv_before = client.get(f"/api/v1/inventory?warehouse_id={wh['id']}", headers=admin).json()
    prn_qty_before = Decimal(
        next(lv["quantity_on_hand"] for lv in inv_before["levels"] if lv["sku"] == "POS-PRN-80")
    )

    # 1. Create Purchase Order (`mode="order"`): must NOT change inventory or supplier debt yet
    po_res = client.post(
        "/api/v1/purchases",
        headers=admin,
        json={
            "branch_id": wh["branch_id"],
            "warehouse_id": wh["id"],
            "supplier_id": sup["id"],
            "mode": "order",
            "items": [
                {"item_id": prn["id"], "quantity": "4", "unit_cost": "15000.00", "tax_rate": "19"},
                {"item_id": svc["id"], "quantity": "1", "unit_cost": "5000.00", "tax_rate": "9"},
            ],
        },
    )
    assert po_res.status_code == 201, po_res.text
    po = po_res.json()
    assert po["reference_number"].startswith("PO-")
    assert po["status"] == "ordered"
    # 4 * 15000 = 60000 (+19% = 11400) + 5000 (+9% = 450) => subtotal 65000, tax 11850, total 76850
    assert Decimal(po["total_amount"]) == Decimal("76850.00")
    assert Decimal(po["supplier_balance_after"]) == init_sup_bal

    inv_mid = client.get(f"/api/v1/inventory?warehouse_id={wh['id']}", headers=admin).json()
    assert (
        Decimal(next(lv["quantity_on_hand"] for lv in inv_mid["levels"] if lv["sku"] == "POS-PRN-80"))
        == prn_qty_before
    )

    # 2. Receive Purchase Order with partial payment (20,000 DZD)
    rec_res = client.post(
        f"/api/v1/purchases/{po['id']}/receive",
        headers=admin,
        json={
            "paid_amount": "20000.00",
            "payment_method": "ccp",
            "reference_note": "دفعة أولى عند الاستلام",
        },
    )
    assert rec_res.status_code == 200, rec_res.text
    rec = rec_res.json()
    assert rec["status"] == "partially_paid"
    assert Decimal(rec["due_amount"]) == Decimal("56850.00")
    assert Decimal(rec["supplier_balance_after"]) == init_sup_bal + Decimal("56850.00")

    # Verify physical item stock increased by +4, while service item created zero stock movements
    inv_after = client.get(f"/api/v1/inventory?warehouse_id={wh['id']}", headers=admin).json()
    assert (
        Decimal(
            next(lv["quantity_on_hand"] for lv in inv_after["levels"] if lv["sku"] == "POS-PRN-80")
        )
        == prn_qty_before + Decimal("4")
    )
    svc_mvs = client.get(
        f"/api/v1/inventory/movements?item_id={svc['id']}", headers=admin
    ).json()
    assert svc_mvs["total"] == 0

    # 3. Settle remaining 56,850 DZD on the purchase -> status becomes 'paid' and supplier balance returns to init_sup_bal
    pay_res = client.post(
        f"/api/v1/purchases/{po['id']}/payments",
        headers=admin,
        json={
            "amount": "56850.00",
            "payment_method": "bank_transfer",
            "reference_note": "تسوية باقي الفاتورة",
        },
    )
    assert pay_res.status_code == 200, pay_res.text
    assert pay_res.json()["status"] == "paid"
    assert Decimal(pay_res.json()["due_amount"]) == Decimal("0.00")
    assert Decimal(pay_res.json()["supplier_balance_after"]) == init_sup_bal

    # 4. Direct credit purchase receipt (`mode="receipt"`, paid=0) followed by Purchase Return
    pur2 = client.post(
        "/api/v1/purchases",
        headers=admin,
        json={
            "branch_id": wh["branch_id"],
            "warehouse_id": wh["id"],
            "supplier_id": sup["id"],
            "mode": "receipt",
            "paid_amount": "0.00",
            "items": [{"item_id": prn["id"], "quantity": "2", "unit_cost": "15500.00", "tax_rate": "0"}],
        },
    ).json()
    assert pur2["reference_number"].startswith("PUR-")
    assert pur2["status"] == "received"
    assert Decimal(pur2["supplier_balance_after"]) == init_sup_bal + Decimal("31000.00")

    ret_res = client.post(
        f"/api/v1/purchases/{pur2['id']}/return",
        headers=admin,
        json={"reason": "عيب مصنعي في الطابعات", "refund_method": "bank_transfer"},
    )
    assert ret_res.status_code == 200, ret_res.text
    assert ret_res.json()["status"] == "returned"
    assert Decimal(ret_res.json()["supplier_balance_after"]) == init_sup_bal

    # 5. Purchase PDF export in ar, fr, en
    for lang in ("ar", "fr", "en"):
        pdf = client.get(f"/api/v1/purchases/{po['id']}/pdf?language={lang}", headers=admin)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
