"""Idempotent database seed bootstrapper for SMART GESTION Phase 1."""


from __future__ import annotations
from datetime import datetime, timedelta, timezone

UTC = timezone.utc
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import (
    Branch,
    BusinessActivity,
    CashRegister,
    CashSession,
    Currency,
    Customer,
    Expense,
    Inventory,
    Item,
    ItemBarcode,
    ItemCategory,
    Organization,
    OrganizationModule,
    Payment,
    Permission,
    Purchase,
    PurchaseItem,
    Role,
    RolePermission,
    Sale,
    SaleItem,
    StockMovement,
    Supplier,
    Unit,
    User,
    UserRole,
    Warehouse,
)


DEFAULT_ROLES = [
    ("super_admin", "مدير النظام الأعلى", "Super Administrateur", "Super Administrator"),
    ("admin", "مدير المؤسسة", "Administrateur", "Administrator"),
    ("manager", "مسير فرع", "Responsable", "Manager"),
    ("accountant", "محاسب", "Comptable", "Accountant"),
    ("cashier", "أمين صندوق", "Caissier", "Cashier"),
    ("sales_employee", "موظف مبيعات", "Agent Commercial", "Sales Employee"),
    ("inventory_manager", "مسؤول المخزون", "Gestionnaire de Stock", "Inventory Manager"),
    ("read_only", "مستخدم قراءة فقط", "Utilisateur Lecture Seule", "Read-only User"),
]

DEFAULT_ACTIVITIES = [
    ("retail", "تجارة التجزئة والسوبرماركت", "Commerce de Détail & Supermarché", "Retail & Supermarket"),
    ("wholesale", "تجارة الجملة والتوزيع", "Commerce de Gros & Distribution", "Wholesale & Distribution"),
    ("clothing", "الملابس والأحذية", "Prêt-à-porter & Chaussures", "Clothing & Footwear"),
    ("services", "تقديم الخدمات", "Prestation de Services", "Service Providers"),
    ("travel_agency", "وكالة سياحة وأسفار", "Agence de Voyages & Tourisme", "Travel Agency & Tourism"),
    ("administration", "تسيير إداري", "Organisation Administrative", "Administrative Organization"),
]

DEFAULT_MODULES = [
    ("pos", True),
    ("items", True),
    ("barcodes", True),
    ("inventory", True),
    ("purchases", True),
    ("customers", True),
    ("suppliers", True),
    ("cash_register", True),
    ("accounting", True),
    ("reports", True),
    ("travel_agency", False),
    ("backups", True),
]


def seed_database(db: Session) -> Organization:
    """Seed currencies, roles, business activities, demo organization, and baseline ledger rows."""
    # 1. Currencies
    currencies_data = [
        ("DZD", "دينار جزائري", "Dinar Algérien", "Algerian Dinar", "دج", 2, Decimal("1.000000"), True),
        ("EUR", "يورو", "Euro", "Euro", "€", 2, Decimal("148.500000"), False),
        ("USD", "دولار أمريكي", "Dollar Américain", "US Dollar", "$", 2, Decimal("135.200000"), False),
    ]
    for code, ar, fr, en, symbol, dec, rate, is_def in currencies_data:
        if not db.get(Currency, code):
            db.add(
                Currency(
                    code=code,
                    name_ar=ar,
                    name_fr=fr,
                    name_en=en,
                    symbol=symbol,
                    decimal_places=dec,
                    exchange_rate_to_base=rate,
                    is_default=is_def,
                    is_active=True,
                )
            )
    db.flush()

    # 2. Business Activities
    activities_by_code: dict[str, BusinessActivity] = {}
    for code, ar, fr, en in DEFAULT_ACTIVITIES:
        act = db.scalar(select(BusinessActivity).where(BusinessActivity.code == code))
        if not act:
            act = BusinessActivity(code=code, name_ar=ar, name_fr=fr, name_en=en, is_system=True)
            db.add(act)
            db.flush()
        activities_by_code[code] = act

    # 3. Default Roles & Core Permissions
    roles_by_code: dict[str, Role] = {}
    for code, ar, fr, en in DEFAULT_ROLES:
        role = db.scalar(select(Role).where(Role.code == code, Role.organization_id.is_(None)))
        if not role:
            role = Role(
                organization_id=None,
                code=code,
                name_ar=ar,
                name_fr=fr,
                name_en=en,
                is_system=True,
            )
            db.add(role)
            db.flush()
        roles_by_code[code] = role

    core_perms = [
        ("dashboard.view", "dashboard", "View executive dashboard and KPIs"),
        ("settings.manage", "settings", "Modify organization settings and active modules"),
        ("organizations.manage", "organizations", "Create and manage isolated organizations"),
        ("branches.manage", "branches", "Create and configure organization branches and activities"),
        ("users.view", "users", "View employee accounts and role assignments"),
        ("users.manage", "users", "Create, edit, and deactivate employee accounts"),
        ("roles.manage", "users", "Configure roles and fine-grained permissions"),
        ("audit.view", "users", "Inspect login history and sensitive audit logs"),
        ("items.view", "items", "Browse products, services, categories, and units"),
        ("items.manage", "items", "Create, edit, and price products and services"),
        ("barcodes.manage", "barcodes", "Generate internal barcodes and print barcode labels"),
        ("pos.operate", "pos", "Execute POS sales and issue customer receipts"),
        ("pos.cancel_sale", "pos", "Authorize sales cancellation and refunds"),
        ("cash_register.operate", "cash_register", "Open, operate, and close cashier sessions"),
        ("inventory.view", "inventory", "View warehouse stock balances and movements"),
        ("inventory.adjust", "inventory", "Perform stock adjustments, counts, and transfers"),
        ("purchases.manage", "purchases", "Record purchase orders, supplier invoices, and receipts"),
        ("partners.manage", "customers", "Manage customer and supplier profiles and credit limits"),
        ("accounting.view", "accounting", "View financial summaries, statements, and reports"),
        ("accounting.manage", "accounting", "Record expenses, payments, and financial adjustments"),
        ("travel.manage", "travel_agency", "Manage travel agency bookings and restricted documents"),
        ("backups.manage", "backups", "Create, verify, and restore local database backups"),
    ]
    role_perm_matrix: dict[str, set[str]] = {
        "super_admin": {p[0] for p in core_perms},
        "admin": {p[0] for p in core_perms if p[0] != "organizations.manage"},
        "manager": {
            "dashboard.view", "users.view", "audit.view", "items.view", "items.manage",
            "barcodes.manage", "pos.operate", "pos.cancel_sale", "cash_register.operate",
            "inventory.view", "inventory.adjust", "purchases.manage", "partners.manage",
            "accounting.view", "travel.manage",
        },
        "accountant": {
            "dashboard.view", "items.view", "inventory.view", "purchases.manage",
            "partners.manage", "accounting.view", "accounting.manage", "audit.view",
        },
        "cashier": {
            "dashboard.view", "items.view", "pos.operate", "cash_register.operate",
        },
        "sales_employee": {
            "dashboard.view", "items.view", "pos.operate", "partners.manage", "travel.manage",
        },
        "inventory_manager": {
            "dashboard.view", "items.view", "items.manage", "barcodes.manage",
            "inventory.view", "inventory.adjust", "purchases.manage",
        },
        "read_only": {
            "dashboard.view", "items.view", "inventory.view", "accounting.view",
        },
    }

    for p_code, m_key, desc in core_perms:
        perm = db.scalar(select(Permission).where(Permission.code == p_code))
        if not perm:
            perm = Permission(code=p_code, module_key=m_key, description=desc)
            db.add(perm)
            db.flush()
        for r_code, allowed_codes in role_perm_matrix.items():
            if p_code in allowed_codes:
                exists = db.scalar(
                    select(RolePermission).where(
                        RolePermission.role_id == roles_by_code[r_code].id,
                        RolePermission.permission_id == perm.id,
                    )
                )
                if not exists:
                    db.add(RolePermission(role_id=roles_by_code[r_code].id, permission_id=perm.id))

    # 4. Organization
    org = db.scalar(select(Organization).where(Organization.code == "SMART-DZ-01"))
    if org:
        db.commit()
        return org

    org = Organization(
        code="SMART-DZ-01",
        name_ar="مؤسسة التسيير الذكي للتجارة والخدمات",
        name_fr="SMART GESTION Algérie SARL",
        name_en="SMART GESTION Enterprise Co.",
        tax_id="002616098451230",
        commercial_register="16/00-1048293B26",
        phone="+213 21 63 45 00",
        email="contact@smartgestion.local",
        address="شارع ديدوش مراد، الجزائر الوسطى — الجزائر",
        default_currency_code="DZD",
        default_language="ar",
        timezone="Africa/Algiers",
        date_format="DD/MM/YYYY",
        number_format="1 234,56",
        brand_color="#2563eb",
    )
    db.add(org)
    db.flush()

    for mod_key, enabled in DEFAULT_MODULES:
        db.add(
            OrganizationModule(
                organization_id=org.id,
                module_key=mod_key,
                is_enabled=enabled,
                config_json={"version": 1},
            )
        )

    # 5. Branches
    algiers_branch = Branch(
        organization_id=org.id,
        business_activity_id=activities_by_code["retail"].id,
        code="BR-ALG-01",
        name_ar="الفرع الرئيسي — الجزائر الوسطى",
        name_fr="Siège Central — Alger Centre",
        name_en="Main Branch — Algiers Central",
        address="شارع ديدوش مراد، الجزائر",
        phone="+213 21 63 45 01",
        is_main=True,
    )
    oran_branch = Branch(
        organization_id=org.id,
        business_activity_id=activities_by_code["wholesale"].id,
        code="BR-ORA-02",
        name_ar="فرع التوزيع — وهران",
        name_fr="Succursale Distribution — Oran",
        name_en="Distribution Branch — Oran",
        address="حي العقيد لطفي، وهران",
        phone="+213 41 29 80 12",
        is_main=False,
    )
    db.add_all([algiers_branch, oran_branch])
    db.flush()

    # 6. Users
    admin_user = User(
        organization_id=org.id,
        default_branch_id=algiers_branch.id,
        username="admin",
        email="admin@smartgestion.local",
        full_name="كريم بن علي (مدير النظام)",
        password_hash=hash_password("SmartGestion@2026"),
        preferred_language="ar",
        is_active=True,
        is_superuser=True,
    )
    cashier_user = User(
        organization_id=org.id,
        default_branch_id=algiers_branch.id,
        username="cashier",
        email="cashier@smartgestion.local",
        full_name="أمينة بوزيد (أمينة الصندوق)",
        password_hash=hash_password("Cashier@2026"),
        preferred_language="ar",
        is_active=True,
        is_superuser=False,
    )
    db.add_all([admin_user, cashier_user])
    db.flush()

    db.add(UserRole(user_id=admin_user.id, role_id=roles_by_code["super_admin"].id, branch_id=None))
    db.add(
        UserRole(
            user_id=cashier_user.id,
            role_id=roles_by_code["cashier"].id,
            branch_id=algiers_branch.id,
        )
    )

    # 7. Units, Categories, Partners, Warehouses & Baseline Catalog/Transactions
    unit_pcs = Unit(
        organization_id=org.id,
        code="PCS",
        name_ar="قطعة",
        name_fr="Pièce",
        name_en="Piece",
        allow_decimals=False,
    )
    unit_srv = Unit(
        organization_id=org.id,
        code="SRV",
        name_ar="خدمة",
        name_fr="Prestation",
        name_en="Service",
        allow_decimals=False,
    )
    db.add_all([unit_pcs, unit_srv])

    cat_elec = ItemCategory(
        organization_id=org.id,
        name_ar="معدات الإعلام الآلي ونقاط البيع",
        name_fr="Matériel Informatique & POS",
        name_en="IT & POS Equipment",
    )
    cat_services = ItemCategory(
        organization_id=org.id,
        name_ar="خدمات التركيب والصيانة",
        name_fr="Services d'Installation & Maintenance",
        name_en="Installation & Maintenance Services",
    )
    db.add_all([cat_elec, cat_services])
    db.flush()

    sup_1 = Supplier(
        organization_id=org.id,
        code="SUP-001",
        company_name="شركة الأطلس لتجهيزات الإعلام الآلي",
        contact_name="ياسين منصوري",
        phone="+213 550 12 34 56",
        opening_balance=Decimal("0.00"),
        current_balance=Decimal("85000.00"),
    )
    sup_2 = Supplier(
        organization_id=org.id,
        code="SUP-002",
        company_name="مؤسسة المتوسط للتوريد الصناعي",
        contact_name="سمير قاسمي",
        phone="+213 561 98 76 54",
        opening_balance=Decimal("0.00"),
        current_balance=Decimal("42000.00"),
    )
    db.add_all([sup_1, sup_2])

    cust_1 = Customer(
        organization_id=org.id,
        code="CUS-001",
        full_name="سوبرماركت الهضاب",
        phone="+213 661 44 55 66",
        category="wholesale",
        opening_balance=Decimal("0.00"),
        current_balance=Decimal("64500.00"),
        credit_limit=Decimal("250000.00"),
    )
    cust_2 = Customer(
        organization_id=org.id,
        code="CUS-002",
        full_name="محلات الأناقة للملابس",
        phone="+213 770 22 33 44",
        category="retail",
        opening_balance=Decimal("0.00"),
        current_balance=Decimal("28000.00"),
        credit_limit=Decimal("100000.00"),
    )
    cust_3 = Customer(
        organization_id=org.id,
        code="CUS-003",
        full_name="وكالة السفير للسياحة والأسفار",
        phone="+213 552 10 20 30",
        category="corporate",
        opening_balance=Decimal("0.00"),
        current_balance=Decimal("0.00"),
        credit_limit=Decimal("150000.00"),
    )
    db.add_all([cust_1, cust_2, cust_3])
    db.flush()

    wh_alg = Warehouse(
        organization_id=org.id,
        branch_id=algiers_branch.id,
        code="WH-ALG-MAIN",
        name_ar="المخزن الرئيسي — الجزائر",
        name_fr="Entrepôt Principal — Alger",
        name_en="Main Warehouse — Algiers",
        is_default=True,
    )
    wh_ora = Warehouse(
        organization_id=org.id,
        branch_id=oran_branch.id,
        code="WH-ORA-01",
        name_ar="مخزن وهران الجهوي",
        name_fr="Entrepôt Régional — Oran",
        name_en="Regional Warehouse — Oran",
        is_default=False,
    )
    db.add_all([wh_alg, wh_ora])
    db.flush()

    item_scanner = Item(
        organization_id=org.id,
        category_id=cat_elec.id,
        unit_id=unit_pcs.id,
        default_supplier_id=sup_1.id,
        business_activity_id=activities_by_code["retail"].id,
        item_type="physical",
        sku="POS-SCN-2D",
        primary_barcode="2000000000107",
        name_ar="قارئ باركود لاسلكي ثنائي الأبعاد USB/Bluetooth",
        name_fr="Lecteur Code-Barres 2D Sans Fil USB/Bluetooth",
        name_en="Wireless 2D USB/Bluetooth Barcode Scanner",
        purchase_price=Decimal("8500.00"),
        selling_price=Decimal("12500.00"),
        wholesale_price=Decimal("10800.00"),
        tax_rate=Decimal("19.00"),
        track_inventory=True,
        min_stock_level=Decimal("10.0000"),
    )
    item_printer = Item(
        organization_id=org.id,
        category_id=cat_elec.id,
        unit_id=unit_pcs.id,
        default_supplier_id=sup_1.id,
        business_activity_id=activities_by_code["retail"].id,
        item_type="physical",
        sku="POS-PRN-80",
        primary_barcode="2000000000206",
        name_ar="طابعة إيصالات حرارية 80 ملم عالية السرعة",
        name_fr="Imprimante Thermique Tickets 80mm Haute Vitesse",
        name_en="80mm High-Speed Thermal Receipt Printer",
        purchase_price=Decimal("16000.00"),
        selling_price=Decimal("23500.00"),
        wholesale_price=Decimal("21000.00"),
        tax_rate=Decimal("19.00"),
        track_inventory=True,
        min_stock_level=Decimal("8.0000"),
    )
    item_rolls = Item(
        organization_id=org.id,
        category_id=cat_elec.id,
        unit_id=unit_pcs.id,
        default_supplier_id=sup_2.id,
        business_activity_id=activities_by_code["wholesale"].id,
        item_type="physical",
        sku="POS-PPR-80",
        primary_barcode="2000000000305",
        name_ar="علبة لفائف ورق حراري 80 ملم (50 لفة)",
        name_fr="Carton Rouleaux Thermiques 80mm (50 Rouleaux)",
        name_en="80mm Thermal Paper Rolls Box (50 Rolls)",
        purchase_price=Decimal("6200.00"),
        selling_price=Decimal("8900.00"),
        wholesale_price=Decimal("7800.00"),
        tax_rate=Decimal("19.00"),
        track_inventory=True,
        min_stock_level=Decimal("15.0000"),
    )
    item_setup_srv = Item(
        organization_id=org.id,
        category_id=cat_services.id,
        unit_id=unit_srv.id,
        business_activity_id=activities_by_code["services"].id,
        item_type="service",
        sku="SRV-LAN-SETUP",
        primary_barcode=None,
        name_ar="خدمة إعداد الشبكة المحلية وتكوين نقاط البيع",
        name_fr="Configuration Réseau Local LAN & Terminaux POS",
        name_en="Local LAN & POS Terminal Setup Service",
        purchase_price=Decimal("0.00"),
        selling_price=Decimal("15000.00"),
        wholesale_price=Decimal("15000.00"),
        tax_rate=Decimal("9.00"),
        track_inventory=False,
        min_stock_level=Decimal("0.0000"),
    )
    db.add_all([item_scanner, item_printer, item_rolls, item_setup_srv])
    db.flush()

    for itm in (item_scanner, item_printer, item_rolls):
        if itm.primary_barcode:
            db.add(
                ItemBarcode(
                    organization_id=org.id,
                    item_id=itm.id,
                    barcode_value=itm.primary_barcode,
                    barcode_standard="EAN13",
                    is_internal_generated=True,
                    is_primary=True,
                )
            )

    # Inventory (including two low-stock items for real alerts!)
    inv_rows = [
        (wh_alg, item_scanner, Decimal("24.0000"), Decimal("8500.0000")),
        (wh_alg, item_printer, Decimal("5.0000"), Decimal("16000.0000")),  # below min 8
        (wh_alg, item_rolls, Decimal("9.0000"), Decimal("6200.0000")),    # below min 15
        (wh_ora, item_rolls, Decimal("30.0000"), Decimal("6200.0000")),
    ]
    for wh, itm, qty, cost in inv_rows:
        db.add(
            Inventory(
                organization_id=org.id,
                warehouse_id=wh.id,
                item_id=itm.id,
                quantity_on_hand=qty,
                reserved_quantity=Decimal("0.0000"),
                average_cost=cost,
            )
        )
        db.add(
            StockMovement(
                organization_id=org.id,
                warehouse_id=wh.id,
                item_id=itm.id,
                movement_type="entry",
                quantity_delta=qty,
                balance_after=qty,
                unit_cost=cost,
                reference_type="opening_stock",
                notes="Initial opening stock ledger entry",
                created_by_id=admin_user.id,
            )
        )

    # Cash register & active session
    reg_main = CashRegister(
        organization_id=org.id,
        branch_id=algiers_branch.id,
        code="REG-ALG-01",
        name="الصندوق الرئيسي 01 — الجزائر",
        current_balance=Decimal("246800.00"),
        is_active=True,
    )
    reg_oran = CashRegister(
        organization_id=org.id,
        branch_id=oran_branch.id,
        code="REG-ORA-01",
        name="صندوق فرع وهران 01",
        current_balance=Decimal("98500.00"),
        is_active=True,
    )
    db.add_all([reg_main, reg_oran])
    db.flush()

    session_1 = CashSession(
        organization_id=org.id,
        cash_register_id=reg_main.id,
        user_id=cashier_user.id,
        status="open",
        opening_balance=Decimal("50000.00"),
        expected_closing_balance=Decimal("246800.00"),
    )
    db.add(session_1)
    db.flush()

    now = datetime.now(UTC)

    # Purchases
    purchase_1 = Purchase(
        organization_id=org.id,
        branch_id=algiers_branch.id,
        warehouse_id=wh_alg.id,
        supplier_id=sup_1.id,
        reference_number="PUR-2026-0001",
        status="partially_paid",
        subtotal_amount=Decimal("284000.00"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("284000.00"),
        paid_amount=Decimal("199000.00"),
        due_amount=Decimal("85000.00"),
        created_by_id=admin_user.id,
        purchased_at=now - timedelta(days=4),
    )
    purchase_2 = Purchase(
        organization_id=org.id,
        branch_id=oran_branch.id,
        warehouse_id=wh_ora.id,
        supplier_id=sup_2.id,
        reference_number="PUR-2026-0002",
        status="partially_paid",
        subtotal_amount=Decimal("186000.00"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("186000.00"),
        paid_amount=Decimal("144000.00"),
        due_amount=Decimal("42000.00"),
        created_by_id=admin_user.id,
        purchased_at=now - timedelta(days=2),
    )
    db.add_all([purchase_1, purchase_2])
    db.flush()

    db.add(
        PurchaseItem(
            purchase_id=purchase_1.id,
            item_id=item_scanner.id,
            quantity=Decimal("20.0000"),
            unit_cost=Decimal("8500.00"),
            tax_amount=Decimal("0.00"),
            line_total=Decimal("170000.00"),
        )
    )
    db.add(
        PurchaseItem(
            purchase_id=purchase_2.id,
            item_id=item_rolls.id,
            quantity=Decimal("30.0000"),
            unit_cost=Decimal("6200.00"),
            tax_amount=Decimal("0.00"),
            line_total=Decimal("186000.00"),
        )
    )

    # Sales across recent days + today
    sales_seed = [
        (
            "INV-2026-0001",
            algiers_branch,
            activities_by_code["retail"],
            cust_1,
            cashier_user,
            now - timedelta(days=5),
            [(item_scanner, Decimal("4"), Decimal("12500.00"), Decimal("8500.00")),
             (item_printer, Decimal("2"), Decimal("23500.00"), Decimal("16000.00"))],
            Decimal("64500.00"),
            "partially_paid",
        ),
        (
            "INV-2026-0002",
            oran_branch,
            activities_by_code["wholesale"],
            cust_2,
            admin_user,
            now - timedelta(days=3),
            [(item_rolls, Decimal("12"), Decimal("7800.00"), Decimal("6200.00"))],
            Decimal("28000.00"),
            "partially_paid",
        ),
        (
            "INV-2026-0003",
            algiers_branch,
            activities_by_code["services"],
            cust_3,
            admin_user,
            now - timedelta(days=1),
            [(item_setup_srv, Decimal("3"), Decimal("15000.00"), Decimal("0.00")),
             (item_scanner, Decimal("2"), Decimal("12500.00"), Decimal("8500.00"))],
            Decimal("0.00"),
            "completed",
        ),
        (
            "INV-2026-0004",
            algiers_branch,
            activities_by_code["retail"],
            None,
            cashier_user,
            now - timedelta(hours=2),
            [(item_printer, Decimal("3"), Decimal("23500.00"), Decimal("16000.00")),
             (item_rolls, Decimal("4"), Decimal("8900.00"), Decimal("6200.00")),
             (item_setup_srv, Decimal("1"), Decimal("15000.00"), Decimal("0.00"))],
            Decimal("0.00"),
            "completed",
        ),
    ]

    for inv_no, br, act, cust, usr, sold_dt, lines, due_amt, st in sales_seed:
        subtotal = sum((qty * price for _, qty, price, _ in lines), Decimal("0.00"))
        paid_amt = subtotal - due_amt
        sale = Sale(
            organization_id=org.id,
            branch_id=br.id,
            warehouse_id=wh_alg.id if br.id == algiers_branch.id else wh_ora.id,
            cash_session_id=session_1.id if br.id == algiers_branch.id else None,
            customer_id=cust.id if cust else None,
            business_activity_id=act.id,
            invoice_number=inv_no,
            status=st,
            subtotal_amount=subtotal,
            discount_amount=Decimal("0.00"),
            tax_amount=Decimal("0.00"),
            total_amount=subtotal,
            paid_amount=paid_amt,
            due_amount=due_amt,
            currency_code="DZD",
            created_by_id=usr.id,
            sold_at=sold_dt,
        )
        db.add(sale)
        db.flush()
        for itm, qty, price, cost in lines:
            db.add(
                SaleItem(
                    sale_id=sale.id,
                    item_id=itm.id,
                    item_name_snapshot=itm.name_ar,
                    quantity=qty,
                    unit_price=price,
                    cost_price=cost,
                    discount_amount=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    line_total=qty * price,
                )
            )
        if paid_amt > Decimal("0.00"):
            db.add(
                Payment(
                    organization_id=org.id,
                    branch_id=br.id,
                    direction="inbound",
                    payment_method="cash",
                    amount=paid_amt,
                    currency_code="DZD",
                    customer_id=cust.id if cust else None,
                    sale_id=sale.id,
                    cash_session_id=session_1.id if br.id == algiers_branch.id else None,
                    reference_note=f"Payment for {inv_no}",
                    created_by_id=usr.id,
                    paid_at=sold_dt,
                )
            )

    # Expenses
    db.add_all(
        [
            Expense(
                organization_id=org.id,
                branch_id=algiers_branch.id,
                cash_session_id=session_1.id,
                category="utilities",
                title="اشتراك الكهرباء والأنترنت للمقر الرئيسي",
                amount=Decimal("18500.00"),
                currency_code="DZD",
                payment_method="cash",
                created_by_id=admin_user.id,
                incurred_at=now - timedelta(days=2),
            ),
            Expense(
                organization_id=org.id,
                branch_id=oran_branch.id,
                category="logistics",
                title="نقل وتوزيع البضائع بين المستودعات",
                amount=Decimal("24000.00"),
                currency_code="DZD",
                payment_method="bank_transfer",
                created_by_id=admin_user.id,
                incurred_at=now - timedelta(days=1),
            ),
        ]
    )

    db.commit()
    return org


def seed_minimal_structure(
    db: Session,
    *,
    full_name: str,
    username: str,
    email: str,
    password_hash: str,
) -> tuple[Organization, User]:
    """Seed only essential reference data (currencies, roles, permissions, activities, org, main branch, empty warehouse & cash register) and the first Super Admin with zero demo records."""
    # 1. Currencies
    currencies_data = [
        ("DZD", "دينار جزائري", "Dinar Algérien", "Algerian Dinar", "دج", 2, Decimal("1.000000"), True),
        ("EUR", "يورو", "Euro", "Euro", "€", 2, Decimal("148.500000"), False),
        ("USD", "دولار أمريكي", "Dollar Américain", "US Dollar", "$", 2, Decimal("135.200000"), False),
    ]
    for code, ar, fr, en, symbol, dec, rate, is_def in currencies_data:
        if not db.get(Currency, code):
            db.add(
                Currency(
                    code=code,
                    name_ar=ar,
                    name_fr=fr,
                    name_en=en,
                    symbol=symbol,
                    decimal_places=dec,
                    exchange_rate_to_base=rate,
                    is_default=is_def,
                    is_active=True,
                )
            )
    db.flush()

    # 2. Business Activities
    activities_by_code: dict[str, BusinessActivity] = {}
    for code, ar, fr, en in DEFAULT_ACTIVITIES:
        act = db.scalar(select(BusinessActivity).where(BusinessActivity.code == code))
        if not act:
            act = BusinessActivity(code=code, name_ar=ar, name_fr=fr, name_en=en, is_system=True)
            db.add(act)
            db.flush()
        activities_by_code[code] = act

    # 3. Default Roles & Permissions
    roles_by_code: dict[str, Role] = {}
    for code, ar, fr, en in DEFAULT_ROLES:
        role = db.scalar(select(Role).where(Role.code == code, Role.organization_id.is_(None)))
        if not role:
            role = Role(
                organization_id=None,
                code=code,
                name_ar=ar,
                name_fr=fr,
                name_en=en,
                is_system=True,
            )
            db.add(role)
            db.flush()
        roles_by_code[code] = role

    permissions_data = [
        ("dashboard.view", "dashboard", "View executive dashboard and KPIs"),
        ("pos.operate", "pos", "Create POS invoices and collect payments"),
        ("pos.cancel_sale", "pos", "Cancel or refund POS invoices"),
        ("items.view", "items", "View items and categories"),
        ("items.manage", "items", "Create, edit, and price items"),
        ("barcodes.manage", "barcodes", "Generate and print barcodes"),
        ("inventory.view", "inventory", "Inspect warehouse stock"),
        ("inventory.adjust", "inventory", "Adjust stock and transfer between warehouses"),
        ("purchases.manage", "purchases", "Create purchase orders and receive stock"),
        ("partners.manage", "partners", "Manage customers and suppliers"),
        ("cash_register.operate", "cash_register", "Open, operate, and close cashier sessions"),
        ("accounting.view", "accounting", "View accounting ledger and reports"),
        ("travel.manage", "travel_agency", "Manage travel agency dossiers and bookings"),
        ("users.manage", "users", "Manage employees, roles, and branch scopes"),
        ("organizations.manage", "organizations", "Manage organizations and branches"),
        ("settings.manage", "settings", "Update branding, modules, and preferences"),
        ("backups.manage", "backups", "Create and restore database backups"),
    ]
    perms_by_code: dict[str, Permission] = {}
    for code, mod, desc in permissions_data:
        perm = db.scalar(select(Permission).where(Permission.code == code))
        if not perm:
            perm = Permission(code=code, module_key=mod, description=desc)
            db.add(perm)
            db.flush()
        perms_by_code[code] = perm

    for role_code, role in roles_by_code.items():
        if role_code in ("super_admin", "admin"):
            for perm in perms_by_code.values():
                exists = db.scalar(
                    select(RolePermission).where(
                        RolePermission.role_id == role.id,
                        RolePermission.permission_id == perm.id,
                    )
                )
                if not exists:
                    db.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db.flush()

    # 4. Clean Organization + Modules
    org = db.scalar(select(Organization).where(Organization.code == "SMART-DZ-01"))
    if not org:
        org = Organization(
            code="SMART-DZ-01",
            name_ar="مؤسستي — SMART GESTION",
            name_fr="Mon Entreprise — SMART GESTION",
            name_en="My Business — SMART GESTION",
            default_currency_code="DZD",
            default_language="ar",
            timezone="Africa/Algiers",
            date_format="DD/MM/YYYY",
            number_format="1 234,56",
            brand_color="#2563eb",
        )
        db.add(org)
        db.flush()

        for mod_key, enabled in DEFAULT_MODULES:
            db.add(
                OrganizationModule(
                    organization_id=org.id,
                    module_key=mod_key,
                    is_enabled=enabled,
                    config_json={"version": 1},
                )
            )

    # 5. Main Branch
    main_branch = db.scalar(select(Branch).where(Branch.organization_id == org.id, Branch.is_main.is_(True)))
    if not main_branch:
        main_branch = Branch(
            organization_id=org.id,
            business_activity_id=activities_by_code["retail"].id,
            code="BR-MAIN-01",
            name_ar="الفرع الرئيسي",
            name_fr="Siège Principal",
            name_en="Main Branch",
            is_main=True,
        )
        db.add(main_branch)
        db.flush()

    # 6. Empty Main Warehouse & Empty Main Cash Register
    wh_main = db.scalar(select(Warehouse).where(Warehouse.organization_id == org.id, Warehouse.is_default.is_(True)))
    if not wh_main:
        db.add(
            Warehouse(
                organization_id=org.id,
                branch_id=main_branch.id,
                code="WH-MAIN-01",
                name_ar="المخزن الرئيسي",
                name_fr="Entrepôt Principal",
                name_en="Main Warehouse",
                is_default=True,
            )
        )

    reg_main = db.scalar(select(CashRegister).where(CashRegister.organization_id == org.id))
    if not reg_main:
        db.add(
            CashRegister(
                organization_id=org.id,
                branch_id=main_branch.id,
                code="REG-MAIN-01",
                name="الصندوق الرئيسي",
                current_balance=Decimal("0.00"),
                is_active=True,
            )
        )

    # 7. Default Units
    if not db.scalar(select(Unit).where(Unit.organization_id == org.id, Unit.code == "PCS")):
        db.add_all(
            [
                Unit(organization_id=org.id, code="PCS", name_ar="قطعة", name_fr="Pièce", name_en="Piece", allow_decimals=False),
                Unit(organization_id=org.id, code="SRV", name_ar="خدمة", name_fr="Prestation", name_en="Service", allow_decimals=False),
            ]
        )

    # 8. First Super Admin User (zero demo accounts)
    admin_user = User(
        organization_id=org.id,
        default_branch_id=main_branch.id,
        username=username,
        email=email,
        full_name=full_name,
        password_hash=password_hash,
        preferred_language="ar",
        is_active=True,
        is_superuser=True,
    )
    db.add(admin_user)
    db.flush()
    db.add(UserRole(user_id=admin_user.id, role_id=roles_by_code["super_admin"].id, branch_id=None))
    db.commit()
    db.refresh(admin_user)
    return org, admin_user


def main() -> None:
    """CLI entrypoint: python -m app.db.seed"""
    with SessionLocal() as session:
        org = seed_database(session)
        print(f"Seeded SMART GESTION organization: {org.code} ({org.name_en})")


if __name__ == "__main__":
    main()
