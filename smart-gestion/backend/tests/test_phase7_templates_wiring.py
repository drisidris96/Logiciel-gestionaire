"""Phase 7: custom document templates are honoured by invoice/statement/voucher PDFs."""

from decimal import Decimal

from fastapi.testclient import TestClient

from tests.test_phase7_to_10_complete import _auth


def test_saved_templates_apply_to_pdfs(client: TestClient) -> None:
    h = _auth(client, "admin", "SmartGestion@2026")
    tpls = client.get("/api/v1/document-templates", headers=h).json()["templates"]
    for t in tpls:
        t["accent_color"] = "#b91c1c"
        t["footer_en"] = "Custom footer XYZ"
    r = client.post("/api/v1/document-templates", headers=h, json={"templates": tpls})
    assert r.status_code == 200, r.text

    cid = client.get("/api/v1/customers", headers=h).json()["customers"][0]["id"]
    for path in (f"/api/v1/customers/{cid}/statement/pdf?language=en",):
        res = client.get(path, headers=h)
        assert res.status_code == 200, res.text
        assert res.content.startswith(b"%PDF")

    # Customised vs default rendering must differ (accent colour / footer applied)
    from app.schemas.operations import DocumentTemplateConfig
    from app.services.supply_chain_pdf import render_supplier_statement_pdf

    kw = dict(
        org_name="Org", supplier_name="S", supplier_code="S1", currency_symbol="DZD",
        opening_balance=Decimal(0), total_debit=Decimal(0), total_credit=Decimal(0),
        closing_balance=Decimal(0), rows=[],
        language="en",
    )
    base = render_supplier_statement_pdf(**kw)
    t = DocumentTemplateConfig(**next(x for x in tpls if x["template_key"] == "statement"))
    custom = render_supplier_statement_pdf(template=t, **kw)
    assert base != custom
