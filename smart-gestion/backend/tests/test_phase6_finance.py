"""Phase 6 automated backend tests: Customers, Credit Limits, Attachments, Statements, Accounting & Treasury Structure, Expenses & Vouchers, Other Income, Cash/Bank Transfers, Debts, P&L Financial Summary, and 12 Analytics Reports (PDF & Excel)."""

from decimal import Decimal
import uuid

from fastapi.testclient import TestClient


def _auth(client: TestClient, u: str, p: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username_or_email": u, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_customers_crud_credit_settlement_attachments_statement_and_exports(
    client: TestClient,
) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    # RBAC: Cashier lacks partners.manage
    assert client.get("/api/v1/customers", headers=cashier).status_code == 403

    # Create customer with opening receivable debt and credit limit
    c_res = client.post(
        "/api/v1/customers",
        headers=admin,
        json={
            "full_name": "مؤسسة الأفق للتوزيع التجاري",
            "phone": "+213551223344",
            "email": "contact@horizon-dz.local",
            "address": "المنطقة الصناعية رويبة، الجزائر",
            "national_id_number": "1988160123456",
            "category": "wholesale",
            "opening_balance": "20000.00",
            "credit_limit": "80000.00",
            "notes": "زبون جملة معتمد",
        },
    )
    assert c_res.status_code == 201, c_res.text
    cust = c_res.json()
    assert cust["code"].startswith("CUS-")
    assert Decimal(cust["opening_balance"]) == Decimal("20000.00")
    assert Decimal(cust["current_balance"]) == Decimal("20000.00")
    assert Decimal(cust["credit_limit"]) == Decimal("80000.00")

    # Update customer profile
    u_res = client.post(
        f"/api/v1/customers/{cust['id']}/update",
        headers=admin,
        json={
            "full_name": "مؤسسة الأفق للتوزيع التجاري ش.ذ.م.م",
            "phone": "+213551223344",
            "email": "billing@horizon-dz.local",
            "address": "المنطقة الصناعية رويبة، الجزائر",
            "national_id_number": "1988160123456",
            "category": "vip",
            "credit_limit": "90000.00",
            "notes": "تم رفع سقف الائتمان",
            "is_archived": False,
        },
    )
    assert u_res.status_code == 200, u_res.text
    assert u_res.json()["category"] == "vip"
    assert Decimal(u_res.json()["credit_limit"]) == Decimal("90000.00")

    # Reuse seeded open cash register session (or open one on an idle register)
    regs = client.get("/api/v1/cash-registers", headers=admin).json()
    reg = regs[0]
    existing_sessions = client.get("/api/v1/cash-sessions", headers=admin).json()
    open_sess = next((s for s in existing_sessions if s["status"] == "open"), None)
    if open_sess:
        sess = open_sess
        reg = next((r for r in regs if r["id"] == sess["cash_register_id"]), reg)
    else:
        sess_res = client.post(
            "/api/v1/cash-sessions/open",
            headers=admin,
            json={
                "cash_register_id": reg["id"],
                "opening_balance": "10000.00",
                "opening_notes": "Phase 6 test session",
            },
        )
        assert sess_res.status_code == 201, sess_res.text
        sess = sess_res.json()

    boot = client.get(
        f"/api/v1/pos/bootstrap?branch_id={reg['branch_id']}", headers=admin
    ).json()
    catalog_items = client.get("/api/v1/items", headers=admin).json()["items"]
    phys_item = next(
        i for i in catalog_items if i["track_inventory"] and Decimal(str(i.get("total_stock", "10"))) >= 2
    )

    # Create a pure credit POS sale for this customer
    sale_res = client.post(
        "/api/v1/pos/sales",
        headers=admin,
        json={
            "branch_id": reg["branch_id"],
            "warehouse_id": boot["warehouses"][0]["id"],
            "cash_session_id": sess["id"],
            "customer_id": cust["id"],
            "items": [
                {
                    "item_id": phys_item["id"],
                    "quantity": "2",
                    "discount_amount": "0.00",
                }
            ],
            "order_discount_amount": "0.00",
            "payments": [],
            "allow_credit": True,
            "idempotency_key": f"p6-credit-{uuid.uuid4().hex[:8]}",
        },
    )
    assert sale_res.status_code == 201, sale_res.text
    credit_sale = sale_res.json()
    sale_due = Decimal(credit_sale["due_amount"])
    assert credit_sale["status"] == "credit"
    assert sale_due > Decimal("0.00")

    # Collect full credit sale debt via cash into the open cash session
    pay_sale_res = client.post(
        f"/api/v1/customers/{cust['id']}/payments",
        headers=admin,
        json={
            "branch_id": reg["branch_id"],
            "amount": str(sale_due),
            "payment_method": "cash",
            "sale_id": credit_sale["id"],
            "cash_session_id": sess["id"],
            "reference_note": "تسديد فاتورة الآجل نقداً",
        },
    )
    assert pay_sale_res.status_code == 200, pay_sale_res.text
    pay_sale = pay_sale_res.json()
    assert pay_sale["sale_status_after"] == "completed"
    assert Decimal(pay_sale["sale_due_after"]) == Decimal("0.00")
    assert Decimal(pay_sale["customer_balance_after"]) == Decimal("20000.00")

    # Collect partial settlement against opening balance via CCP
    pay_open_res = client.post(
        f"/api/v1/customers/{cust['id']}/payments",
        headers=admin,
        json={
            "branch_id": reg["branch_id"],
            "amount": "7500.00",
            "payment_method": "ccp",
            "reference_note": "تحويل بريدي على الحساب",
        },
    )
    assert pay_open_res.status_code == 200, pay_open_res.text
    pay_open = pay_open_res.json()
    assert Decimal(pay_open["customer_balance_after"]) == Decimal("12500.00")

    # Upload and download offline customer attachment
    sample_file = b"%PDF-1.4 Smart Gestion Customer Contract Sample"
    att_res = client.post(
        f"/api/v1/customers/{cust['id']}/attachments",
        headers=admin,
        files={"file": ("contract_2026.pdf", sample_file, "application/pdf")},
    )
    assert att_res.status_code == 201, att_res.text
    att = att_res.json()
    assert att["file_name"] == "contract_2026.pdf"

    dl_res = client.get(att["file_url"], headers=admin)
    assert dl_res.status_code == 200
    assert dl_res.content == sample_file

    # Verify customer statement ledger, running balance, and attachments list
    stmt_res = client.get(f"/api/v1/customers/{cust['id']}/statement", headers=admin)
    assert stmt_res.status_code == 200, stmt_res.text
    stmt = stmt_res.json()
    assert Decimal(stmt["opening_balance"]) == Decimal("20000.00")
    assert Decimal(stmt["closing_balance"]) == Decimal("12500.00")
    assert Decimal(stmt["entries"][-1]["running_balance"]) == Decimal("12500.00")
    assert len(stmt["attachments"]) == 1

    # Verify statement PDF, Excel (.xlsx), and payment receipt PDF across ar/fr/en
    for lang in ("ar", "fr", "en"):
        s_pdf = client.get(
            f"/api/v1/customers/{cust['id']}/statement/pdf?language={lang}", headers=admin
        )
        assert s_pdf.status_code == 200 and s_pdf.content.startswith(b"%PDF-")

        s_xlsx = client.get(
            f"/api/v1/customers/{cust['id']}/statement/xlsx?language={lang}", headers=admin
        )
        assert s_xlsx.status_code == 200 and s_xlsx.content.startswith(b"PK")

        r_pdf = client.get(
            f"/api/v1/payments/{pay_open['payment_id']}/receipt/pdf?language={lang}",
            headers=admin,
        )
        assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF-")


def test_accounting_structure_expenses_incomes_transfers_debts_and_pnl_summary(
    client: TestClient,
) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    # RBAC: Cashier lacks accounting.view / accounting.manage
    assert client.get("/api/v1/accounting/structure", headers=cashier).status_code == 403
    assert client.get("/api/v1/accounting/summary", headers=cashier).status_code == 403
    assert client.get("/api/v1/accounting/debts", headers=cashier).status_code == 403

    branches = client.get("/api/v1/branches", headers=admin).json()
    br_id = branches[0]["id"]

    # 1. Inspect and update configurable categories & treasury/bank/CCP accounts
    st_get = client.get("/api/v1/accounting/structure", headers=admin)
    assert st_get.status_code == 200, st_get.text
    struct = st_get.json()
    acc_codes = {a["code"] for a in struct["accounts"]}
    assert {"SAFE-MAIN", "BANK-BNA", "CCP-POSTE"}.issubset(acc_codes)

    new_cats = struct["categories"] + [
        {
            "code": "MARKETING",
            "kind": "expense",
            "name_ar": "تسويق وإعلانات",
            "name_fr": "Marketing & Publicité",
            "name_en": "Marketing & Ads",
        }
    ]
    st_upd = client.post(
        "/api/v1/accounting/structure",
        headers=admin,
        json={"categories": new_cats, "accounts": struct["accounts"]},
    )
    assert st_upd.status_code == 200, st_upd.text
    assert any(c["code"] == "MARKETING" for c in st_upd.json()["categories"])

    before_map = {
        a["code"]: Decimal(a["current_balance"]) for a in st_upd.json()["accounts"]
    }

    # 2. Create operating expense deducted from SAFE-MAIN + export Expense Voucher PDF
    exp_res = client.post(
        "/api/v1/accounting/expenses",
        headers=admin,
        json={
            "branch_id": br_id,
            "category": "MARKETING",
            "title": "حملة مطبوعات ولافتات للمتجر",
            "amount": "12000.00",
            "payment_method": "cash",
            "account_code": "SAFE-MAIN",
            "notes": "فاتورة المطبعة رقم 88",
        },
    )
    assert exp_res.status_code == 201, exp_res.text
    exp = exp_res.json()
    assert Decimal(exp["amount"]) == Decimal("12000.00")
    assert exp["notes"] == "فاتورة المطبعة رقم 88"

    exp_list = client.get("/api/v1/accounting/expenses?category=MARKETING", headers=admin)
    assert exp_list.status_code == 200
    assert any(e["id"] == exp["id"] for e in exp_list.json())

    for lang in ("ar", "fr", "en"):
        v_pdf = client.get(
            f"/api/v1/accounting/expenses/{exp['id']}/pdf?language={lang}", headers=admin
        )
        assert v_pdf.status_code == 200 and v_pdf.content.startswith(b"%PDF-")

    # 3. Record miscellaneous operating income into BANK-BNA
    inc_res = client.post(
        "/api/v1/accounting/incomes",
        headers=admin,
        json={
            "branch_id": br_id,
            "category": "COMMISSION",
            "title": "عمولة توزيع موسمية",
            "amount": "30000.00",
            "payment_method": "bank_transfer",
            "account_code": "BANK-BNA",
            "notes": "تحويل بنكي مباشر",
        },
    )
    assert inc_res.status_code == 201, inc_res.text
    assert Decimal(inc_res.json()["amount"]) == Decimal("30000.00")

    inc_list = client.get("/api/v1/accounting/incomes", headers=admin)
    assert inc_list.status_code == 200 and len(inc_list.json()) >= 1

    # 4. Internal transfer from BANK-BNA -> SAFE-MAIN (and reject same-account transfer)
    bad_tr = client.post(
        "/api/v1/accounting/transfers",
        headers=admin,
        json={
            "branch_id": br_id,
            "from_account_code": "SAFE-MAIN",
            "to_account_code": "SAFE-MAIN",
            "amount": "5000.00",
            "notes": "Invalid self transfer",
        },
    )
    assert bad_tr.status_code == 400

    tr_res = client.post(
        "/api/v1/accounting/transfers",
        headers=admin,
        json={
            "branch_id": br_id,
            "from_account_code": "BANK-BNA",
            "to_account_code": "SAFE-MAIN",
            "amount": "25000.00",
            "notes": "تغذية الخزينة المركزية من حساب BNA",
        },
    )
    assert tr_res.status_code == 201, tr_res.text

    after_struct = client.get("/api/v1/accounting/structure", headers=admin).json()
    after_map = {
        a["code"]: Decimal(a["current_balance"]) for a in after_struct["accounts"]
    }
    # SAFE-MAIN: -12000 expense + 25000 transfer = +13000
    assert after_map["SAFE-MAIN"] == before_map["SAFE-MAIN"] + Decimal("13000.00")
    # BANK-BNA: +30000 income - 25000 transfer = +5000
    assert after_map["BANK-BNA"] == before_map["BANK-BNA"] + Decimal("5000.00")

    # 5. Debts overview reconciliation
    debts_res = client.get("/api/v1/accounting/debts", headers=admin)
    assert debts_res.status_code == 200, debts_res.text
    debts = debts_res.json()
    assert (
        Decimal(debts["total_customer_receivables"])
        - Decimal(debts["total_supplier_payables"])
        == Decimal(debts["net_debt_position"])
    )

    # 6. Financial summary P&L arithmetic check
    sum_res = client.get("/api/v1/accounting/summary", headers=admin)
    assert sum_res.status_code == 200, sum_res.text
    fin = sum_res.json()
    net_sales = Decimal(fin["net_sales_revenue"])
    cogs = Decimal(fin["cost_of_goods_sold"])
    gross_profit = Decimal(fin["gross_profit"])
    other_inc = Decimal(fin["other_income_total"])
    op_exp = Decimal(fin["operating_expenses_total"])
    net_profit = Decimal(fin["net_profit"])

    assert gross_profit == net_sales - cogs
    assert net_profit == gross_profit + other_inc - op_exp
    assert other_inc >= Decimal("30000.00")
    assert op_exp >= Decimal("12000.00")
    assert len(fin["branch_breakdown"]) >= 1


def test_all_12_analytics_reports_and_pdf_excel_exports(client: TestClient) -> None:
    admin = _auth(client, "admin", "SmartGestion@2026")
    cashier = _auth(client, "cashier", "Cashier@2026")

    assert (
        client.get("/api/v1/reports/analytics?report_type=sales", headers=cashier).status_code
        == 403
    )

    report_types = [
        "sales",
        "purchases",
        "profit",
        "expenses",
        "inventory",
        "customers",
        "suppliers",
        "cashier",
        "user_activity",
        "branches",
        "products",
        "activities",
    ]
    for rt in report_types:
        rep = client.get(f"/api/v1/reports/analytics?report_type={rt}", headers=admin)
        assert rep.status_code == 200, f"{rt} failed: {rep.text}"
        body = rep.json()
        assert body["report_type"] == rt
        assert len(body["columns"]) >= 2
        assert len(body["kpis"]) >= 1

        pdf = client.get(
            f"/api/v1/reports/export/pdf?report_type={rt}&language=ar", headers=admin
        )
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-"), rt

        xlsx = client.get(
            f"/api/v1/reports/export/xlsx?report_type={rt}&language=fr", headers=admin
        )
        assert xlsx.status_code == 200 and xlsx.content.startswith(b"PK"), rt
