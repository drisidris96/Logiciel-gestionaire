"""Phase 6 Unified Reports & Analytics Hub router: 12 Business & Financial Reports with Landscape A4 PDF and Excel (.xlsx) Export."""


from __future__ import annotations
from datetime import date, datetime, time, timezone

UTC = timezone.utc
from decimal import Decimal
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import AuthContext, require_permission
from app.api.v1.accounting import get_financial_summary
from app.api.v1.customers import serialize_customers_batch
from app.api.v1.inventory import _query_inventory_levels
from app.api.v1.suppliers import serialize_suppliers_batch
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    BusinessActivity,
    CashRegister,
    CashSession,
    Customer,
    Expense,
    Item,
    Organization,
    Purchase,
    Sale,
    Supplier,
    User,
)
from app.schemas.finance import (
    AnalyticsReportResponse,
    DocumentLanguageLiteral,
    ReportColumnDef,
    ReportKpiItem,
    ReportTypeLiteral,
)
from app.services.finance_exports import (
    render_analytics_report_pdf,
    render_analytics_report_xlsx,
)


router = APIRouter(prefix="/reports", tags=["Reports & Analytics"])
ALGIERS_TZ = ZoneInfo("Africa/Algiers")


def _quant2(val: Decimal | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _fmt_dt(dt: datetime | None) -> str:
    if not dt:
        return "—"
    loc = dt.astimezone(ALGIERS_TZ) if dt.tzinfo else dt
    return loc.strftime("%d/%m/%Y %H:%M")


def _date_bounds(
    date_from: date | None, date_to: date | None
) -> tuple[datetime | None, datetime | None]:
    dt_start = (
        datetime.combine(date_from, time.min, tzinfo=ALGIERS_TZ).astimezone(UTC)
        if date_from
        else None
    )
    dt_end = (
        datetime.combine(date_to, time.max, tzinfo=ALGIERS_TZ).astimezone(UTC)
        if date_to
        else None
    )
    return dt_start, dt_end


def _ensure_branch_allowed(ctx: AuthContext, branch_id: str) -> None:
    if ctx.allowed_branch_ids is not None and branch_id not in ctx.allowed_branch_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to view reports for this branch",
        )


def _col(
    key: str,
    ar: str,
    fr: str,
    en: str,
    *,
    align: str = "start",
    is_money: bool = False,
) -> ReportColumnDef:
    return ReportColumnDef(
        key=key,
        label_ar=ar,
        label_fr=fr,
        label_en=en,
        align=align,  # type: ignore[arg-type]
        is_money=is_money,
    )


def _kpi(key: str, ar: str, fr: str, en: str, val: str, *, is_money: bool = True) -> ReportKpiItem:
    return ReportKpiItem(
        key=key, label_ar=ar, label_fr=fr, label_en=en, value=val, is_money=is_money
    )


def _build_report_payload(
    db: Session,
    ctx: AuthContext,
    *,
    report_type: ReportTypeLiteral,
    date_from: date | None,
    date_to: date | None,
    branch_id: str | None,
    business_activity_id: str | None,
) -> AnalyticsReportResponse:
    org_id = ctx.active_organization_id
    if branch_id:
        _ensure_branch_allowed(ctx, branch_id)
    dt_start, dt_end = _date_bounds(date_from, date_to)

    branches = {
        b.id: b for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    users = {
        u.id: u.full_name
        for u in db.scalars(select(User).where(User.organization_id == org_id)).all()
    }
    df_str = date_from.isoformat() if date_from else None
    dt_str = date_to.isoformat() if date_to else None

    if report_type == "sales":
        sq = select(Sale).where(Sale.organization_id == org_id)
        if ctx.allowed_branch_ids is not None:
            sq = sq.where(Sale.branch_id.in_(ctx.allowed_branch_ids))
        if branch_id:
            sq = sq.where(Sale.branch_id == branch_id)
        if business_activity_id:
            sq = sq.where(Sale.business_activity_id == business_activity_id)
        if dt_start:
            sq = sq.where(Sale.sold_at >= dt_start)
        if dt_end:
            sq = sq.where(Sale.sold_at <= dt_end)
        sales = list(db.scalars(sq.order_by(Sale.sold_at.desc()).limit(250)).all())
        custs = {
            c.id: c.full_name
            for c in db.scalars(select(Customer).where(Customer.organization_id == org_id)).all()
        }
        active_s = [s for s in sales if s.status in ("completed", "partially_paid", "credit")]
        tot_rev = _quant2(sum((Decimal(str(s.total_amount)) for s in active_s), Decimal("0.00")))
        tot_paid = _quant2(sum((Decimal(str(s.paid_amount)) for s in active_s), Decimal("0.00")))
        tot_due = _quant2(sum((Decimal(str(s.due_amount)) for s in active_s), Decimal("0.00")))
        return AnalyticsReportResponse(
            report_type="sales",
            title_ar="تقرير المبيعات التفصيلي",
            title_fr="Rapport détaillé des ventes",
            title_en="Detailed Sales Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("count", "عدد الفواتير", "Factures", "Invoices", str(len(sales)), is_money=False),
                _kpi("revenue", "صافي المبيعات", "Ventes nettes", "Net Sales", str(tot_rev)),
                _kpi("collected", "المحصّل", "Encaissé", "Collected", str(tot_paid)),
                _kpi("due", "الديون الآجلة", "Reste dû", "Credit Due", str(tot_due)),
            ],
            columns=[
                _col("invoice", "الفاتورة", "Facture", "Invoice"),
                _col("date", "التاريخ", "Date", "Date"),
                _col("customer", "الزبون", "Client", "Customer"),
                _col("status", "الحالة", "Statut", "Status"),
                _col("total", "الإجمالي", "Total", "Total", align="end", is_money=True),
                _col("due", "المتبقي", "Dû", "Due", align="end", is_money=True),
            ],
            rows=[
                {
                    "invoice": s.invoice_number,
                    "date": _fmt_dt(s.sold_at),
                    "customer": custs.get(s.customer_id, "Walk-in") if s.customer_id else "Walk-in",
                    "status": s.status,
                    "total": str(_quant2(s.total_amount)),
                    "due": str(_quant2(s.due_amount)),
                }
                for s in sales
            ],
        )

    if report_type == "purchases":
        pq = select(Purchase).where(Purchase.organization_id == org_id)
        if ctx.allowed_branch_ids is not None:
            pq = pq.where(Purchase.branch_id.in_(ctx.allowed_branch_ids))
        if branch_id:
            pq = pq.where(Purchase.branch_id == branch_id)
        if dt_start:
            pq = pq.where(Purchase.purchased_at >= dt_start)
        if dt_end:
            pq = pq.where(Purchase.purchased_at <= dt_end)
        purs = list(db.scalars(pq.order_by(Purchase.purchased_at.desc()).limit(250)).all())
        sups = {
            s.id: s.company_name
            for s in db.scalars(select(Supplier).where(Supplier.organization_id == org_id)).all()
        }
        rec_p = [p for p in purs if p.status in ("received", "partially_paid", "paid")]
        tot_p = _quant2(sum((Decimal(str(p.total_amount)) for p in rec_p), Decimal("0.00")))
        paid_p = _quant2(sum((Decimal(str(p.paid_amount)) for p in rec_p), Decimal("0.00")))
        due_p = _quant2(sum((Decimal(str(p.due_amount)) for p in rec_p), Decimal("0.00")))
        return AnalyticsReportResponse(
            report_type="purchases",
            title_ar="تقرير المشتريات وفواتير الموردين",
            title_fr="Rapport des achats fournisseurs",
            title_en="Supplier Purchases Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("count", "عدد الوثائق", "Documents", "Documents", str(len(purs)), is_money=False),
                _kpi("total", "إجمالي المستلم", "Total reçu", "Received Total", str(tot_p)),
                _kpi("paid", "المدفوع", "Payé", "Paid", str(paid_p)),
                _kpi("due", "المستحق للموردين", "Dû fournisseurs", "Payable Due", str(due_p)),
            ],
            columns=[
                _col("ref", "المرجع", "Référence", "Reference"),
                _col("date", "التاريخ", "Date", "Date"),
                _col("supplier", "المورد", "Fournisseur", "Supplier"),
                _col("status", "الحالة", "Statut", "Status"),
                _col("total", "الإجمالي", "Total", "Total", align="end", is_money=True),
                _col("due", "المتبقي", "Dû", "Due", align="end", is_money=True),
            ],
            rows=[
                {
                    "ref": p.reference_number,
                    "date": _fmt_dt(p.purchased_at),
                    "supplier": sups.get(p.supplier_id, "—"),
                    "status": p.status,
                    "total": str(_quant2(p.total_amount)),
                    "due": str(_quant2(p.due_amount)),
                }
                for p in purs
            ],
        )

    if report_type == "profit":
        fin = get_financial_summary(
            date_from=date_from, date_to=date_to, branch_id=branch_id, ctx=ctx, db=db
        )
        pnl_lines = [
            ("Gross Sales (Subtotal)", str(fin.gross_sales_revenue)),
            ("Sales Discounts (-)", str(fin.sales_discounts)),
            ("Collected VAT / TVA (+)", str(fin.sales_tax_collected)),
            ("Net Sales Revenue", str(fin.net_sales_revenue)),
            ("Cost of Goods Sold (-)", str(fin.cost_of_goods_sold)),
            ("Gross Profit", str(fin.gross_profit)),
            ("Other Operating Income (+)", str(fin.other_income_total)),
            ("Operating Expenses (-)", str(fin.operating_expenses_total)),
            ("NET PROFIT", str(fin.net_profit)),
        ]
        return AnalyticsReportResponse(
            report_type="profit",
            title_ar="تقرير الأرباح والخسائر (P&L)",
            title_fr="Compte de résultat (P&L)",
            title_en="Profit & Loss (P&L) Statement",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("rev", "صافي المبيعات", "Ventes nettes", "Net Sales", str(fin.net_sales_revenue)),
                _kpi("cogs", "تكلفة البضاعة المباعة", "Coût des ventes", "COGS", str(fin.cost_of_goods_sold)),
                _kpi("exp", "المصاريف التشغيلية", "Charges", "Expenses", str(fin.operating_expenses_total)),
                _kpi("net", "صافي الربح", "Résultat net", "Net Profit", str(fin.net_profit)),
            ],
            columns=[
                _col("line", "بند قائمة الدخل", "Poste comptable", "P&L Line Item"),
                _col("amount", "المبلغ", "Montant", "Amount", align="end", is_money=True),
            ],
            rows=[{"line": k, "amount": v} for k, v in pnl_lines],
        )

    if report_type == "expenses":
        eq = select(Expense).where(Expense.organization_id == org_id)
        if ctx.allowed_branch_ids is not None:
            eq = eq.where(Expense.branch_id.in_(ctx.allowed_branch_ids))
        if branch_id:
            eq = eq.where(Expense.branch_id == branch_id)
        if dt_start:
            eq = eq.where(Expense.incurred_at >= dt_start)
        if dt_end:
            eq = eq.where(Expense.incurred_at <= dt_end)
        exps = list(db.scalars(eq.order_by(Expense.incurred_at.desc()).limit(250)).all())
        tot_e = _quant2(sum((Decimal(str(e.amount)) for e in exps), Decimal("0.00")))
        cats_cnt = len({e.category for e in exps})
        return AnalyticsReportResponse(
            report_type="expenses",
            title_ar="تقرير المصاريف والنفقات",
            title_fr="Rapport des dépenses",
            title_en="Operating Expenses Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("count", "عدد السندات", "Bons", "Vouchers", str(len(exps)), is_money=False),
                _kpi("cats", "التصنيفات", "Catégories", "Categories", str(cats_cnt), is_money=False),
                _kpi("total", "إجمالي المصاريف", "Total dépenses", "Total Expenses", str(tot_e)),
            ],
            columns=[
                _col("date", "التاريخ", "Date", "Date"),
                _col("category", "التصنيف", "Catégorie", "Category"),
                _col("title", "البيان", "Libellé", "Title"),
                _col("method", "طريقة الدفع", "Paiement", "Method"),
                _col("amount", "المبلغ", "Montant", "Amount", align="end", is_money=True),
            ],
            rows=[
                {
                    "date": _fmt_dt(e.incurred_at),
                    "category": e.category,
                    "title": e.title,
                    "method": e.payment_method,
                    "amount": str(_quant2(e.amount)),
                }
                for e in exps
            ],
        )

    if report_type == "inventory":
        levels, summary = _query_inventory_levels(db, ctx)
        return AnalyticsReportResponse(
            report_type="inventory",
            title_ar="تقرير المخزون والتقييم المالي",
            title_fr="Rapport des stocks & valorisation",
            title_en="Inventory & Valuation Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("wh", "المستودعات", "Entrepôts", "Warehouses", str(summary.warehouse_count), is_money=False),
                _kpi("low", "نقص المخزون", "Stock bas", "Low Stock", str(summary.low_stock_count), is_money=False),
                _kpi("cost", "قيمة التكلفة", "Valeur coût", "Cost Value", str(summary.total_cost_valuation)),
                _kpi("retail", "قيمة البيع", "Valeur vente", "Retail Value", str(summary.total_retail_valuation)),
            ],
            columns=[
                _col("sku", "SKU", "SKU", "SKU"),
                _col("item", "الصنف", "Article", "Item"),
                _col("warehouse", "المستودع", "Entrepôt", "Warehouse"),
                _col("qty", "الكمية", "Qté", "Qty", align="end"),
                _col("avg_cost", "متوسط التكلفة", "Coût moy.", "Avg Cost", align="end", is_money=True),
                _col("cost_val", "قيمة التكلفة", "Valeur coût", "Cost Value", align="end", is_money=True),
            ],
            rows=[
                {
                    "sku": lv.sku,
                    "item": lv.name_ar,
                    "warehouse": lv.warehouse_code,
                    "qty": str(lv.quantity_on_hand.normalize()),
                    "avg_cost": str(_quant2(lv.average_cost)),
                    "cost_val": str(_quant2(lv.cost_valuation)),
                }
                for lv in levels
            ],
        )

    if report_type == "customers":
        cust_rows = list(
            db.scalars(
                select(Customer)
                .where(Customer.organization_id == org_id)
                .order_by(Customer.current_balance.desc())
            ).all()
        )
        ser_c = serialize_customers_batch(db, org_id, cust_rows)
        tot_rec = _quant2(sum((c.current_balance for c in ser_c), Decimal("0.00")))
        tot_cs = _quant2(sum((c.total_sales for c in ser_c), Decimal("0.00")))
        return AnalyticsReportResponse(
            report_type="customers",
            title_ar="تقرير الزبائن والديون المستحقة",
            title_fr="Rapport clients & créances",
            title_en="Customers & Receivables Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("count", "عدد الزبائن", "Clients", "Customers", str(len(ser_c)), is_money=False),
                _kpi("sales", "إجمالي مبيعاتهم", "Total ventes", "Total Sales", str(tot_cs)),
                _kpi("debt", "إجمالي الديون", "Créances dues", "Total Receivables", str(tot_rec)),
            ],
            columns=[
                _col("code", "الرمز", "Code", "Code"),
                _col("name", "الزبون", "Client", "Customer"),
                _col("category", "الفئة", "Catégorie", "Category"),
                _col("sales", "المبيعات", "Ventes", "Sales", align="end", is_money=True),
                _col("limit", "سقف الدين", "Plafond", "Credit Limit", align="end", is_money=True),
                _col("balance", "الرصيد المستحق", "Solde dû", "Balance Due", align="end", is_money=True),
            ],
            rows=[
                {
                    "code": c.code,
                    "name": c.full_name,
                    "category": c.category,
                    "sales": str(c.total_sales),
                    "limit": str(c.credit_limit),
                    "balance": str(c.current_balance),
                }
                for c in ser_c
            ],
        )

    if report_type == "suppliers":
        sup_rows = list(
            db.scalars(
                select(Supplier)
                .where(Supplier.organization_id == org_id)
                .order_by(Supplier.current_balance.desc())
            ).all()
        )
        ser_s = serialize_suppliers_batch(db, org_id, sup_rows)
        tot_pay = _quant2(sum((s.current_balance for s in ser_s), Decimal("0.00")))
        tot_sp = _quant2(sum((s.total_purchased for s in ser_s), Decimal("0.00")))
        return AnalyticsReportResponse(
            report_type="suppliers",
            title_ar="تقرير الموردين والمستحقات",
            title_fr="Rapport fournisseurs & dettes",
            title_en="Suppliers & Payables Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("count", "عدد الموردين", "Fournisseurs", "Suppliers", str(len(ser_s)), is_money=False),
                _kpi("purchased", "إجمالي المشتريات", "Total achats", "Total Purchased", str(tot_sp)),
                _kpi("payable", "إجمالي المستحقات", "Dettes dues", "Total Payables", str(tot_pay)),
            ],
            columns=[
                _col("code", "الرمز", "Code", "Code"),
                _col("name", "المورد", "Fournisseur", "Supplier"),
                _col("phone", "الهاتف", "Téléphone", "Phone"),
                _col("purchased", "المشتريات", "Achats", "Purchased", align="end", is_money=True),
                _col("paid", "المدفوع", "Payé", "Paid", align="end", is_money=True),
                _col("balance", "الرصيد المستحق", "Solde dû", "Balance Due", align="end", is_money=True),
            ],
            rows=[
                {
                    "code": s.code,
                    "name": s.company_name,
                    "phone": s.phone or "—",
                    "purchased": str(s.total_purchased),
                    "paid": str(s.total_paid),
                    "balance": str(s.current_balance),
                }
                for s in ser_s
            ],
        )

    if report_type == "cashier":
        cq = (
            select(CashSession)
            .join(CashRegister, CashRegister.id == CashSession.cash_register_id)
            .where(CashSession.organization_id == org_id)
        )
        if ctx.allowed_branch_ids is not None:
            cq = cq.where(CashRegister.branch_id.in_(ctx.allowed_branch_ids))
        if branch_id:
            cq = cq.where(CashRegister.branch_id == branch_id)
        if dt_start:
            cq = cq.where(CashSession.opened_at >= dt_start)
        if dt_end:
            cq = cq.where(CashSession.opened_at <= dt_end)
        sessions = list(db.scalars(cq.order_by(CashSession.opened_at.desc()).limit(150)).all())
        regs = {
            r.id: r.code
            for r in db.scalars(
                select(CashRegister).where(CashRegister.organization_id == org_id)
            ).all()
        }
        tot_exp = _quant2(
            sum((Decimal(str(cs.expected_closing_balance)) for cs in sessions), Decimal("0.00"))
        )
        tot_diff = _quant2(
            sum(
                (
                    Decimal(str(cs.difference_amount))
                    for cs in sessions
                    if cs.difference_amount is not None
                ),
                Decimal("0.00"),
            )
        )
        return AnalyticsReportResponse(
            report_type="cashier",
            title_ar="تقرير جلسات الصندوق وأمناء الصناديق",
            title_fr="Rapport des sessions de caisse",
            title_en="Cashier & Register Sessions Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("count", "عدد الجلسات", "Sessions", "Sessions", str(len(sessions)), is_money=False),
                _kpi("expected", "إجمالي المتوقع", "Solde attendu", "Expected Total", str(tot_exp)),
                _kpi("diff", "صافي فروقات الجرد", "Écart net", "Net Variance", str(tot_diff)),
            ],
            columns=[
                _col("register", "الصندوق", "Caisse", "Register"),
                _col("cashier", "أمين الصندوق", "Caissier", "Cashier"),
                _col("opened", "الافتتاح", "Ouverture", "Opened"),
                _col("status", "الحالة", "Statut", "Status"),
                _col("expected", "المتوقع", "Attendu", "Expected", align="end", is_money=True),
                _col("diff", "الفرق", "Écart", "Variance", align="end", is_money=True),
            ],
            rows=[
                {
                    "register": regs.get(cs.cash_register_id, "—"),
                    "cashier": users.get(cs.user_id, "—"),
                    "opened": _fmt_dt(cs.opened_at),
                    "status": cs.status,
                    "expected": str(_quant2(cs.expected_closing_balance)),
                    "diff": (
                        str(_quant2(cs.difference_amount))
                        if cs.difference_amount is not None
                        else "0.00"
                    ),
                }
                for cs in sessions
            ],
        )

    if report_type == "user_activity":
        aq = select(AuditLog).where(AuditLog.organization_id == org_id)
        if branch_id:
            aq = aq.where(AuditLog.branch_id == branch_id)
        if dt_start:
            aq = aq.where(AuditLog.created_at >= dt_start)
        if dt_end:
            aq = aq.where(AuditLog.created_at <= dt_end)
        logs = list(db.scalars(aq.order_by(AuditLog.created_at.desc()).limit(200)).all())
        distinct_users = len({lg.user_id for lg in logs if lg.user_id})
        return AnalyticsReportResponse(
            report_type="user_activity",
            title_ar="تقرير نشاط المستخدمين وسجل المراجعة",
            title_fr="Rapport d'activité des utilisateurs",
            title_en="User Activity & Audit Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("events", "عدد العمليات", "Événements", "Events", str(len(logs)), is_money=False),
                _kpi("users", "المستخدمون النشطون", "Utilisateurs", "Active Users", str(distinct_users), is_money=False),
            ],
            columns=[
                _col("time", "التوقيت", "Date/Heure", "Timestamp"),
                _col("user", "المستخدم", "Utilisateur", "User"),
                _col("action", "العملية", "Action", "Action"),
                _col("entity", "الكيان", "Entité", "Entity"),
            ],
            rows=[
                {
                    "time": _fmt_dt(lg.created_at),
                    "user": users.get(lg.user_id, "System") if lg.user_id else "System",
                    "action": lg.action,
                    "entity": lg.entity_type,
                }
                for lg in logs
            ],
        )

    if report_type == "branches":
        fin = get_financial_summary(
            date_from=date_from, date_to=date_to, branch_id=branch_id, ctx=ctx, db=db
        )
        return AnalyticsReportResponse(
            report_type="branches",
            title_ar="التقرير المالي الموحد حسب الفروع",
            title_fr="Rapport financier consolidé par agence",
            title_en="Consolidated Branch Performance Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("branches", "عدد الفروع", "Agences", "Branches", str(len(fin.branch_breakdown)), is_money=False),
                _kpi("sales", "إجمالي المبيعات", "Total ventes", "Total Sales", str(fin.net_sales_revenue)),
                _kpi("profit", "صافي الربح الموحد", "Profit consolidé", "Consolidated Profit", str(fin.net_profit)),
            ],
            columns=[
                _col("code", "الرمز", "Code", "Code"),
                _col("branch", "الفرع", "Agence", "Branch"),
                _col("sales", "المبيعات", "Ventes", "Sales", align="end", is_money=True),
                _col("purchases", "المشتريات", "Achats", "Purchases", align="end", is_money=True),
                _col("expenses", "المصاريف", "Dépenses", "Expenses", align="end", is_money=True),
                _col("profit", "صافي الربح", "Profit net", "Net Profit", align="end", is_money=True),
            ],
            rows=[
                {
                    "code": br.branch_code,
                    "branch": br.branch_name_ar,
                    "sales": str(br.sales_revenue),
                    "purchases": str(br.purchases_total),
                    "expenses": str(br.expenses_total),
                    "profit": str(br.net_profit),
                }
                for br in fin.branch_breakdown
            ],
        )

    if report_type == "products":
        sq = (
            select(Sale)
            .options(selectinload(Sale.items))
            .where(
                Sale.organization_id == org_id,
                Sale.status.in_(("completed", "partially_paid", "credit")),
            )
        )
        if ctx.allowed_branch_ids is not None:
            sq = sq.where(Sale.branch_id.in_(ctx.allowed_branch_ids))
        if branch_id:
            sq = sq.where(Sale.branch_id == branch_id)
        if dt_start:
            sq = sq.where(Sale.sold_at >= dt_start)
        if dt_end:
            sq = sq.where(Sale.sold_at <= dt_end)
        sales = list(db.scalars(sq).all())
        items_map = {
            i.id: i
            for i in db.scalars(select(Item).where(Item.organization_id == org_id)).all()
        }
        agg: dict[str, list[Decimal]] = {}  # item_id -> [qty, revenue, cogs]
        for s in sales:
            for si in s.items:
                bkt = agg.setdefault(
                    si.item_id, [Decimal("0"), Decimal("0.00"), Decimal("0.00")]
                )
                qty = Decimal(str(si.quantity))
                rev = _quant2(si.line_total)
                itm = items_map.get(si.item_id)
                ucost = (
                    _quant2(si.cost_price)
                    if Decimal(str(si.cost_price)) > 0
                    else (_quant2(itm.purchase_price) if itm else Decimal("0.00"))
                )
                bkt[0] += qty
                bkt[1] = _quant2(bkt[1] + rev)
                bkt[2] = _quant2(bkt[2] + _quant2(qty * ucost))

        sorted_items = sorted(agg.items(), key=lambda x: x[1][1], reverse=True)
        tot_rev = _quant2(sum((v[1] for _, v in sorted_items), Decimal("0.00")))
        tot_margin = _quant2(sum((v[1] - v[2] for _, v in sorted_items), Decimal("0.00")))
        return AnalyticsReportResponse(
            report_type="products",
            title_ar="تقرير أداء المنتجات والخدمات",
            title_fr="Performance des produits & services",
            title_en="Product & Service Performance Report",
            date_from=df_str,
            date_to=dt_str,
            branch_id=branch_id,
            kpis=[
                _kpi("skus", "الأصناف المباعة", "Articles vendus", "Items Sold", str(len(sorted_items)), is_money=False),
                _kpi("rev", "إيرادات الأصناف", "Chiffre d'affaires", "Item Revenue", str(tot_rev)),
                _kpi("margin", "هامش الربح الإجمالي", "Marge brute", "Gross Margin", str(tot_margin)),
            ],
            columns=[
                _col("sku", "SKU", "SKU", "SKU"),
                _col("name", "المنتج / الخدمة", "Article / Service", "Product / Service"),
                _col("qty", "الكمية المباعة", "Qté vendue", "Units Sold", align="end"),
                _col("revenue", "الإيرادات", "Revenu", "Revenue", align="end", is_money=True),
                _col("cogs", "التكلفة", "Coût", "Cost", align="end", is_money=True),
                _col("margin", "هامش الربح", "Marge", "Margin", align="end", is_money=True),
            ],
            rows=[
                {
                    "sku": items_map[iid].sku if iid in items_map else "—",
                    "name": items_map[iid].name_ar if iid in items_map else "Item",
                    "qty": str(vals[0].normalize()),
                    "revenue": str(vals[1]),
                    "cogs": str(vals[2]),
                    "margin": str(_quant2(vals[1] - vals[2])),
                }
                for iid, vals in sorted_items
            ],
        )

    # report_type == "activities"
    acts = list(
        db.scalars(
            select(BusinessActivity)
            .where(BusinessActivity.is_active.is_(True))
            .order_by(BusinessActivity.is_system.desc(), BusinessActivity.code.asc())
        ).all()
    )
    sq = select(Sale).where(
        Sale.organization_id == org_id,
        Sale.status.in_(("completed", "partially_paid", "credit")),
    )
    if ctx.allowed_branch_ids is not None:
        sq = sq.where(Sale.branch_id.in_(ctx.allowed_branch_ids))
    if branch_id:
        sq = sq.where(Sale.branch_id == branch_id)
    if dt_start:
        sq = sq.where(Sale.sold_at >= dt_start)
    if dt_end:
        sq = sq.where(Sale.sold_at <= dt_end)
    sales = list(db.scalars(sq).all())
    act_sales: dict[str, tuple[int, Decimal]] = {}
    for s in sales:
        aid = s.business_activity_id or "UNASSIGNED"
        cnt, tot = act_sales.get(aid, (0, Decimal("0.00")))
        act_sales[aid] = (cnt + 1, _quant2(tot + _quant2(s.total_amount)))

    tot_act_rev = _quant2(sum((v[1] for v in act_sales.values()), Decimal("0.00")))
    return AnalyticsReportResponse(
        report_type="activities",
        title_ar="تقرير الأنشطة التجارية",
        title_fr="Rapport par activité commerciale",
        title_en="Business Activities Performance Report",
        date_from=df_str,
        date_to=dt_str,
        branch_id=branch_id,
        kpis=[
            _kpi("acts", "الأنشطة المسجلة", "Activités", "Activities", str(len(acts)), is_money=False),
            _kpi("rev", "إجمالي المبيعات", "Chiffre d'affaires", "Total Revenue", str(tot_act_rev)),
        ],
        columns=[
            _col("code", "الرمز", "Code", "Code"),
            _col("activity", "النشاط التجاري", "Activité", "Business Activity"),
            _col("invoices", "عدد الفواتير", "Factures", "Invoices", align="end"),
            _col("revenue", "الإيرادات", "Revenu", "Revenue", align="end", is_money=True),
        ],
        rows=[
            {
                "code": a.code,
                "activity": a.name_ar,
                "invoices": str(act_sales.get(a.id, (0, Decimal("0.00")))[0]),
                "revenue": str(act_sales.get(a.id, (0, Decimal("0.00")))[1]),
            }
            for a in acts
        ],
    )


@router.get("/analytics", response_model=AnalyticsReportResponse)
def get_analytics_report(
    report_type: ReportTypeLiteral = Query(default="sales"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    business_activity_id: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> AnalyticsReportResponse:
    """Generate structured KPIs, columns, and rows for any of the 12 Phase 6 Analytics Reports."""
    return _build_report_payload(
        db,
        ctx,
        report_type=report_type,
        date_from=date_from,
        date_to=date_to,
        branch_id=branch_id,
        business_activity_id=business_activity_id,
    )


@router.get("/export/pdf")
def export_analytics_pdf(
    report_type: ReportTypeLiteral = Query(default="sales"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    business_activity_id: str | None = Query(default=None),
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> Response:
    """Export any of the 12 Phase 6 Analytics Reports as an offline Landscape A4 PDF."""
    org_id = ctx.active_organization_id
    report = _build_report_payload(
        db,
        ctx,
        report_type=report_type,
        date_from=date_from,
        date_to=date_to,
        branch_id=branch_id,
        business_activity_id=business_activity_id,
    )
    org = db.get(Organization, org_id)
    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    pdf_bytes = render_analytics_report_pdf(
        org_name=org_name, report=report, language=language
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="smart-gestion-{report_type}-{language}.pdf"'
        },
    )


@router.get("/export/xlsx")
def export_analytics_xlsx(
    report_type: ReportTypeLiteral = Query(default="sales"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    business_activity_id: str | None = Query(default=None),
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> Response:
    """Export any of the 12 Phase 6 Analytics Reports as an offline Excel (.xlsx) workbook."""
    org_id = ctx.active_organization_id
    report = _build_report_payload(
        db,
        ctx,
        report_type=report_type,
        date_from=date_from,
        date_to=date_to,
        branch_id=branch_id,
        business_activity_id=business_activity_id,
    )
    org = db.get(Organization, org_id)
    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    xlsx_bytes = render_analytics_report_xlsx(
        org_name=org_name, report=report, language=language
    )
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="smart-gestion-{report_type}-{language}.xlsx"'
        },
    )
