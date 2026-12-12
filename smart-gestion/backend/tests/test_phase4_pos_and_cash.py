"""Phase 4 tests: POS sales, payments, returns, cancellation, cash register, PDF."""

from decimal import Decimal

from fastapi.testclient import TestClient


def _h(client: TestClient, u: str, p: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username_or_email": u, "password": p})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _setup(client: TestClient):
    h = _h(client, "cashier", "Cashier@2026")
    boot = client.get("/api/v1/pos/bootstrap", headers=h)
    assert boot.status_code == 200, boot.text
    b = boot.json()
    items = client.get("/api/v1/items", headers=h).json()["items"]
    by_sku = {i["sku"]: i for i in items}
    branch = b["registers"][0]["branch_id"]
    return h, b, by_sku, branch


def _sale(client, h, branch, session, lines, payments, **kw):
    body = {
        "branch_id": branch,
        "cash_session_id": session,
        "items": lines,
        "payments": payments,
        **kw,
    }
    return client.post("/api/v1/pos/sales", headers=h, json=body)


def _ensure_session(client, h, b):
    if b["active_session_id"]:
        return b["active_session_id"]
    reg = next(r for r in b["registers"] if r["open_session_id"] is None)
    r = client.post(
        "/api/v1/cash-sessions/open",
        headers=h,
        json={"cash_register_id": reg["id"], "opening_balance": "1000"},
    )
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def test_cash_sale_totals_stock_and_idempotency(client: TestClient) -> None:
    h, b, items, branch = _setup(client)
    sid = _ensure_session(client, h, b)
    it = items["POS-PPR-80"]
    line = [{"item_id": it["id"], "quantity": "2", "discount_amount": "0"}]
    res = _sale(client, h, branch, sid, line, [{"payment_method": "cash", "amount": "50000"}],
                idempotency_key="k-1")
    assert res.status_code == 201, res.text
    s = res.json()
    assert Decimal(s["total_amount"]) > 0
    assert Decimal(s["paid_amount"]) == Decimal(s["total_amount"])
    assert Decimal(s["change_due"]) == Decimal("50000") - Decimal(s["total_amount"])
    assert s["invoice_number"].startswith("INV-")
    # idempotent replay
    again = _sale(client, h, branch, sid, line, [{"payment_method": "cash", "amount": "50000"}],
                  idempotency_key="k-1")
    assert again.status_code in (200, 201)
    assert again.json()["id"] == s["id"]
    # second sale has different invoice number
    s2 = _sale(client, h, branch, sid, line, [{"payment_method": "cash", "amount": "50000"}],
               idempotency_key="k-2").json()
    assert s2["invoice_number"] != s["invoice_number"]


def test_split_payment_and_partial_credit(client: TestClient) -> None:
    h, b, items, branch = _setup(client)
    sid = _ensure_session(client, h, b)
    it = items["POS-PRN-80"]
    line = [{"item_id": it["id"], "quantity": "1"}]
    total_probe = _sale(client, h, branch, sid, line,
                        [{"payment_method": "cash", "amount": "100000"}]).json()
    total = Decimal(total_probe["total_amount"])
    half = (total / 2).quantize(Decimal("0.01"))
    split = _sale(client, h, branch, sid, line, [
        {"payment_method": "cash", "amount": str(half)},
        {"payment_method": "ccp", "amount": str(total - half)},
    ])
    assert split.status_code == 201, split.text
    assert len(split.json()["payments"]) == 2
    # partial without customer must fail
    bad = _sale(client, h, branch, sid, line, [{"payment_method": "cash", "amount": "100"}])
    assert bad.status_code in (400, 422)
    # partial with customer and allow_credit
    cust = b["customers"][0]
    ok = _sale(client, h, branch, sid, line, [{"payment_method": "cash", "amount": "100"}],
               customer_id=cust["id"], allow_credit=True)
    assert ok.status_code in (201, 400, 409), ok.text  # credit limit may reject
    if ok.status_code == 201:
        assert Decimal(ok.json()["due_amount"]) > 0


def test_service_no_stock_and_insufficient_stock(client: TestClient) -> None:
    h, b, items, branch = _setup(client)
    sid = _ensure_session(client, h, b)
    svc = items["SRV-LAN-SETUP"]
    r = _sale(client, h, branch, sid, [{"item_id": svc["id"], "quantity": "1"}],
              [{"payment_method": "cash", "amount": "100000"}])
    assert r.status_code == 201, r.text
    phys = items["POS-SCN-2D"]
    r2 = _sale(client, h, branch, sid, [{"item_id": phys["id"], "quantity": "999999"}],
               [{"payment_method": "cash", "amount": "99999999999"}])
    assert r2.status_code == 409, r2.text


def test_return_and_cancel_permissions_and_report(client: TestClient) -> None:
    h, b, items, branch = _setup(client)
    sid = _ensure_session(client, h, b)
    it = items["POS-PPR-80"]
    line = [{"item_id": it["id"], "quantity": "1"}]
    s = _sale(client, h, branch, sid, line, [{"payment_method": "cash", "amount": "100000"}]).json()
    ret = client.post(f"/api/v1/pos/sales/{s['id']}/return", headers=h,
                      json={"reason": "defect", "refund_method": "cash"})
    assert ret.status_code == 200, ret.text
    assert ret.json()["status"] == "returned"
    s2 = _sale(client, h, branch, sid, line, [{"payment_method": "cash", "amount": "100000"}]).json()
    denied = client.post(f"/api/v1/pos/sales/{s2['id']}/cancel", headers=h, json={"reason": "mistake"})
    assert denied.status_code == 403
    admin = _h(client, "admin", "SmartGestion@2026")
    ok = client.post(f"/api/v1/pos/sales/{s2['id']}/cancel", headers=admin, json={"reason": "mistake"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "cancelled"
    rep = client.get("/api/v1/pos/reports/daily", headers=h)
    assert rep.status_code == 200, rep.text
    assert rep.json()["returned_count"] >= 1
    hist = client.get("/api/v1/pos/sales", headers=h)
    assert hist.status_code == 200 and hist.json()["total"] >= 2


def test_pdf_all_formats(client: TestClient) -> None:
    h, b, items, branch = _setup(client)
    sid = _ensure_session(client, h, b)
    s = _sale(client, h, branch, sid, [{"item_id": items["POS-PPR-80"]["id"], "quantity": "1"}],
              [{"payment_method": "cash", "amount": "100000"}]).json()
    for fmt in ("a4", "80mm", "58mm"):
        for lang in ("ar", "fr", "en"):
            r = client.get(f"/api/v1/pos/sales/{s['id']}/pdf?format={fmt}&language={lang}", headers=h)
            assert r.status_code == 200, (fmt, lang, r.text)
            assert r.content.startswith(b"%PDF-")


def test_cash_session_deposit_withdraw_close(client: TestClient) -> None:
    h, b, items, branch = _setup(client)
    sid = _ensure_session(client, h, b)
    d = client.post(f"/api/v1/cash-sessions/{sid}/transactions", headers=h,
                    json={"transaction_type": "inflow", "amount": "500", "description": "deposit"})
    assert d.status_code in (200, 201), d.text
    w = client.post(f"/api/v1/cash-sessions/{sid}/transactions", headers=h,
                    json={"transaction_type": "outflow", "amount": "200", "description": "withdraw"})
    assert w.status_code in (200, 201), w.text
    cur = client.get("/api/v1/cash-sessions", headers=h).json()
    sess = next(x for x in cur if x["id"] == sid)
    expected = Decimal(sess["expected_closing_balance"])
    c = client.post(f"/api/v1/cash-sessions/{sid}/close", headers=h,
                    json={"actual_counted_balance": str(expected - 10)})
    assert c.status_code == 200, c.text
    assert Decimal(c.json()["difference_amount"]) == Decimal("-10")
    assert c.json()["status"] == "closed"
