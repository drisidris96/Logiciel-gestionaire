"""Automated Phase 3 backend tests: Unified Items (Products & Services), Categories, Units, Custom Fields, EAN-13/Code128 Barcodes, Multi-Barcode Uniqueness, Lookup, PDF Labels, RBAC, and Audit Logs."""

from decimal import Decimal
from fastapi.testclient import TestClient

from app.services.barcode_engine import compute_ean13_check_digit, is_valid_ean13


def _auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username_or_email": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_items_crud_service_stock_rule_and_price_change_audit(client: TestClient) -> None:
    """Verify catalog search/filter, physical & service item creation, service non-stock enforcement, and price-change auditing."""
    admin = _auth_headers(client, "admin", "SmartGestion@2026")

    # 1. List seeded items and search by valid EAN-13 barcode
    list_res = client.get("/api/v1/items", headers=admin)
    assert list_res.status_code == 200, list_res.text
    payload = list_res.json()
    assert payload["total"] == 4
    assert payload["summary"]["physical_count"] == 3
    assert payload["summary"]["service_count"] == 1
    assert payload["summary"]["without_barcode_count"] == 1

    bc_search = client.get("/api/v1/items?search=2000000000107", headers=admin).json()
    assert bc_search["total"] == 1
    assert bc_search["items"][0]["sku"] == "POS-SCN-2D"

    cats = client.get("/api/v1/categories", headers=admin).json()
    units = client.get("/api/v1/units", headers=admin).json()
    sups = client.get("/api/v1/catalog/suppliers-lookup", headers=admin).json()
    assert len(cats) >= 2 and len(units) >= 2 and len(sups) >= 2

    # 2. Create physical item with auto-generated internal EAN-13 barcode and custom attributes
    create_phys = client.post(
        "/api/v1/items",
        headers=admin,
        json={
            "item_type": "physical",
            "sku": "clth-jkt-001",
            "name_ar": "سترة شتوية مقاومة للماء",
            "name_fr": "Veste Hiver Imperméable",
            "name_en": "Waterproof Winter Jacket",
            "category_id": cats[0]["id"],
            "unit_id": units[0]["id"],
            "default_supplier_id": sups[0]["id"],
            "purchase_price": "4200.50",
            "selling_price": "6800.00",
            "wholesale_price": "5900.00",
            "tax_rate": "19.00",
            "track_inventory": True,
            "min_stock_level": "5.0000",
            "custom_attributes_json": {"size": "XL", "color": "Navy"},
            "auto_generate_barcode": True,
            "initial_barcode_standard": "EAN13",
        },
    )
    assert create_phys.status_code == 201, create_phys.text
    phys = create_phys.json()
    assert phys["sku"] == "CLTH-JKT-001"
    assert phys["track_inventory"] is True
    assert phys["primary_barcode"] is not None
    assert phys["primary_barcode"].startswith("200")
    assert is_valid_ean13(phys["primary_barcode"])
    assert phys["barcodes"][0]["is_internal_generated"] is True
    assert Decimal(phys["purchase_price"]) == Decimal("4200.50")

    # Duplicate SKU must return 409 Conflict
    dup_sku = client.post(
        "/api/v1/items",
        headers=admin,
        json={
            "item_type": "physical",
            "sku": "CLTH-JKT-001",
            "name_ar": "مكرر",
            "name_fr": "Doublon",
            "name_en": "Duplicate",
        },
    )
    assert dup_sku.status_code == 409

    # 3. Create service item passing track_inventory=True -> backend MUST force track_inventory=False
    create_srv = client.post(
        "/api/v1/items",
        headers=admin,
        json={
            "item_type": "service",
            "sku": "SRV-MAINT-ANNUAL",
            "name_ar": "عقد صيانة سنوي للأنظمة",
            "name_fr": "Contrat Maintenance Annuel",
            "name_en": "Annual System Maintenance Contract",
            "purchase_price": "0.00",
            "selling_price": "35000.00",
            "wholesale_price": "32000.00",
            "tax_rate": "9.00",
            "track_inventory": True,
            "min_stock_level": "10.0000",
        },
    )
    assert create_srv.status_code == 201, create_srv.text
    srv = create_srv.json()
    assert srv["track_inventory"] is False
    assert Decimal(srv["min_stock_level"]) == Decimal("0.0000")

    # 4. Update price via POST alias and verify dedicated `items.price_changed` audit log
    upd_res = client.post(
        f"/api/v1/items/{phys['id']}",
        headers=admin,
        json={
            "item_type": "physical",
            "sku": "CLTH-JKT-001",
            "name_ar": "سترة شتوية مقاومة للماء",
            "name_fr": "Veste Hiver Imperméable",
            "name_en": "Waterproof Winter Jacket",
            "category_id": cats[0]["id"],
            "unit_id": units[0]["id"],
            "default_supplier_id": sups[0]["id"],
            "purchase_price": "4200.50",
            "selling_price": "7450.00",
            "wholesale_price": "6300.00",
            "tax_rate": "19.00",
            "track_inventory": True,
            "min_stock_level": "5.0000",
            "custom_attributes_json": {"size": "XL", "color": "Navy"},
            "is_active": True,
        },
    )
    assert upd_res.status_code == 200, upd_res.text
    assert Decimal(upd_res.json()["selling_price"]) == Decimal("7450.00")
    assert upd_res.json()["version_number"] == 2

    price_audits = client.get(
        "/api/v1/audit-logs?action_prefix=items.price_changed", headers=admin
    ).json()
    assert len(price_audits) >= 1
    assert price_audits[0]["before_json"]["selling_price"] == "6800.00"
    assert price_audits[0]["after_json"]["selling_price"] == "7450.00"

    # 5. Toggle active status (archive & restore)
    tog_res = client.post(f"/api/v1/items/{phys['id']}/toggle-status", headers=admin)
    assert tog_res.status_code == 200
    assert tog_res.json()["is_active"] is False


def test_categories_units_and_activity_custom_fields(client: TestClient) -> None:
    """Verify hierarchical categories, decimal units, and activity-scoped custom fields."""
    admin = _auth_headers(client, "admin", "SmartGestion@2026")

    parent_cat = client.post(
        "/api/v1/categories",
        headers=admin,
        json={
            "name_ar": "ملابس وأحذية",
            "name_fr": "Vêtements & Chaussures",
            "name_en": "Clothing & Footwear",
            "is_active": True,
        },
    )
    assert parent_cat.status_code == 201
    pid = parent_cat.json()["id"]

    child_cat = client.post(
        "/api/v1/categories",
        headers=admin,
        json={
            "parent_id": pid,
            "name_ar": "أحذية رياضية",
            "name_fr": "Chaussures de Sport",
            "name_en": "Sports Footwear",
            "is_active": True,
        },
    )
    assert child_cat.status_code == 201
    assert child_cat.json()["parent_name_en"] == "Clothing & Footwear"

    # Self-parenting cycle rejected
    self_cycle = client.post(
        f"/api/v1/categories/{pid}",
        headers=admin,
        json={
            "parent_id": pid,
            "name_ar": "ملابس وأحذية",
            "name_fr": "Vêtements & Chaussures",
            "name_en": "Clothing & Footwear",
            "is_active": True,
        },
    )
    assert self_cycle.status_code == 400

    # Create unit KG with decimals enabled
    kg_res = client.post(
        "/api/v1/units",
        headers=admin,
        json={
            "code": "kg",
            "name_ar": "كيلوغرام",
            "name_fr": "Kilogramme",
            "name_en": "Kilogram",
            "allow_decimals": True,
        },
    )
    assert kg_res.status_code == 201
    assert kg_res.json()["code"] == "KG"
    assert kg_res.json()["allow_decimals"] is True

    # Duplicate unit code rejected
    dup_unit = client.post(
        "/api/v1/units",
        headers=admin,
        json={
            "code": "KG",
            "name_ar": "كغ",
            "name_fr": "Kg",
            "name_en": "Kg",
            "allow_decimals": True,
        },
    )
    assert dup_unit.status_code == 409

    # Create custom field definition for items
    cf_res = client.post(
        "/api/v1/catalog/custom-fields",
        headers=admin,
        json={
            "field_key": "shoe_size",
            "label_ar": "المقاس",
            "label_fr": "Pointure",
            "label_en": "Shoe Size",
            "field_type": "select",
            "options_json": ["40", "41", "42", "43", "44"],
            "is_required": False,
        },
    )
    assert cf_res.status_code == 201
    assert cf_res.json()["field_key"] == "shoe_size"


def test_barcode_generation_multi_barcode_duplicates_lookup_and_pdf_export(
    client: TestClient,
) -> None:
    """Verify 7-step internal barcode generation, multi-barcode assignment, duplicate conflict, lookup, bulk generation, and PDF label export."""
    admin = _auth_headers(client, "admin", "SmartGestion@2026")

    items = client.get("/api/v1/items?missing_barcode_only=true", headers=admin).json()["items"]
    assert len(items) == 1
    srv_item = items[0]
    assert srv_item["sku"] == "SRV-LAN-SETUP"

    # 1. Generate internal 200-prefix EAN-13 barcode for item missing barcode
    gen_res = client.post(
        f"/api/v1/barcodes/generate/{srv_item['id']}",
        headers=admin,
        json={"barcode_standard": "EAN13", "make_primary": True},
    )
    assert gen_res.status_code == 201, gen_res.text
    gen_data = gen_res.json()
    code_1 = gen_data["barcode"]["barcode_value"]
    assert code_1.startswith("200")
    assert is_valid_ean13(code_1)
    assert gen_data["barcode"]["is_internal_generated"] is True
    assert gen_data["svg"].startswith("<svg")

    # 2. Assign a second commercial EAN-13 barcode to the SAME product (multi-barcode support)
    comm_prefix = "613000123456"  # 613 = Algeria GS1 country prefix for commercial products
    comm_code = comm_prefix + compute_ean13_check_digit(comm_prefix)
    assign_res = client.post(
        f"/api/v1/items/{srv_item['id']}/barcodes",
        headers=admin,
        json={
            "barcode_value": comm_code,
            "barcode_standard": "EAN13",
            "is_primary": False,
        },
    )
    assert assign_res.status_code == 201, assign_res.text
    second_bc = assign_res.json()
    assert second_bc["is_internal_generated"] is False
    assert second_bc["is_primary"] is False

    # 3. Reject invalid EAN-13 check digit
    bad_ean = comm_prefix + str((int(comm_code[-1]) + 1) % 10)
    bad_res = client.post(
        f"/api/v1/items/{srv_item['id']}/barcodes",
        headers=admin,
        json={"barcode_value": bad_ean, "barcode_standard": "EAN13", "is_primary": False},
    )
    assert bad_res.status_code == 400

    # 4. Prevent duplicate barcode assignment on another product (409 Conflict)
    all_items = client.get("/api/v1/items", headers=admin).json()["items"]
    other_item = next(i for i in all_items if i["id"] != srv_item["id"])
    dup_bc = client.post(
        f"/api/v1/items/{other_item['id']}/barcodes",
        headers=admin,
        json={"barcode_value": comm_code, "barcode_standard": "EAN13", "is_primary": False},
    )
    assert dup_bc.status_code == 409

    # 5. Instant barcode scanner lookup works for BOTH barcodes of the product
    for code in (code_1, comm_code):
        lk = client.get(f"/api/v1/barcodes/lookup/{code}", headers=admin)
        assert lk.status_code == 200
        assert lk.json()["item"]["id"] == srv_item["id"]
        assert len(lk.json()["item"]["barcodes"]) == 2

    # 6. Promote secondary barcode to primary, then delete it and verify automatic fallback to code_1
    prom = client.post(f"/api/v1/barcodes/{second_bc['id']}/set-primary", headers=admin)
    assert prom.status_code == 200
    assert prom.json()["is_primary"] is True

    del_res = client.post(f"/api/v1/barcodes/{second_bc['id']}/delete", headers=admin)
    assert del_res.status_code == 200
    assert del_res.json()["primary_barcode"] == code_1

    # 7. Bulk barcode generation for two newly created unbarcoded products
    for idx in (1, 2):
        r = client.post(
            "/api/v1/items",
            headers=admin,
            json={
                "item_type": "physical",
                "sku": f"BULK-NO-BC-{idx}",
                "name_ar": f"منتج بدون باركود {idx}",
                "name_fr": f"Produit Sans Code {idx}",
                "name_en": f"Unbarcoded Product {idx}",
                "selling_price": "1500.00",
            },
        )
        assert r.status_code == 201

    bulk_res = client.post(
        "/api/v1/barcodes/bulk-generate",
        headers=admin,
        json={"barcode_standard": "EAN13"},
    )
    assert bulk_res.status_code == 200
    assert bulk_res.json()["generated_count"] == 2

    # 8. Export printable vector PDF barcode labels (50x30 thermal in Arabic & A4_3x8 sheet in French)
    for preset, lang in (("50x30", "ar"), ("A4_3x8", "fr")):
        pdf_res = client.post(
            "/api/v1/barcodes/labels/pdf",
            headers=admin,
            json={
                "items": [
                    {"item_id": srv_item["id"], "copies": 2},
                    {"item_id": other_item["id"], "copies": 3},
                ],
                "label_size": preset,
                "language": lang,
                "show_price": True,
                "show_sku": True,
                "show_org_name": True,
            },
        )
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content.startswith(b"%PDF-")
        assert len(pdf_res.content) > 1200


def test_catalog_and_barcode_rbac_and_tenant_isolation(client: TestClient) -> None:
    """Verify cashiers can view/lookup items for POS but cannot mutate catalog/barcodes, and tenants are isolated."""
    cashier = _auth_headers(client, "cashier", "Cashier@2026")
    admin = _auth_headers(client, "admin", "SmartGestion@2026")

    # Cashier can list items and lookup barcode
    view_res = client.get("/api/v1/items", headers=cashier)
    assert view_res.status_code == 200
    first_item = view_res.json()["items"][0]

    lk_res = client.get("/api/v1/barcodes/lookup/2000000000107", headers=cashier)
    assert lk_res.status_code == 200

    # Cashier cannot create items or generate barcodes
    forbid_create = client.post(
        "/api/v1/items",
        headers=cashier,
        json={
            "item_type": "physical",
            "sku": "CASHIER-HACK",
            "name_ar": "رفض",
            "name_fr": "Refusé",
            "name_en": "Denied",
        },
    )
    assert forbid_create.status_code == 403

    forbid_bc = client.post(
        f"/api/v1/barcodes/generate/{first_item['id']}",
        headers=cashier,
        json={"barcode_standard": "EAN13", "make_primary": True},
    )
    assert forbid_bc.status_code == 403

    # Tenant isolation check: create second org and switch active tenant
    org2 = client.post(
        "/api/v1/organizations",
        headers=admin,
        json={
            "code": "ORG-P3-ISO",
            "name_ar": "مؤسسة معزولة",
            "name_fr": "Organisation Isolée",
            "name_en": "Isolated Organization",
            "default_language": "ar",
            "brand_color": "#0f766e",
        },
    )
    assert org2.status_code == 201
    sw = client.post(
        "/api/v1/auth/switch-organization",
        headers=admin,
        json={"organization_id": org2.json()["id"]},
    )
    assert sw.status_code == 200
    org2_headers = {"Authorization": f"Bearer {sw.json()['access_token']}"}

    isolated_items = client.get("/api/v1/items", headers=org2_headers).json()
    assert isolated_items["total"] == 0
