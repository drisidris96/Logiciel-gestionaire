"""Main Dashboard analytics endpoint querying real Decimal ledgers with multi-dimensional filters."""


from __future__ import annotations
from datetime import date, datetime, time, timedelta, timezone

UTC = timezone.utc
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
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
    Organization,
    Purchase,
    Sale,
    SaleItem,
    Supplier,
    User,
    Warehouse,
)
from app.schemas.dashboard import (
    DailySalesPoint,
    DashboardSummaryResponse,
    FilterOption,
    LowStockAlertItem,
    PerformanceIndicators,
    RecentTransactionItem,
    UserFilterOption,
)

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

ZERO = Decimal("0.00")


def _q2(val: Decimal | None) -> Decimal:
    if val is None:
        return ZERO
    return Decimal(val).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@router.get("/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    business_activity_id: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("dashboard.view")),
    db: Session = Depends(get_db),
) -> DashboardSummaryResponse:
    """Compute all 15 Main Dashboard metrics scoped to the active organization and user's branch permissions."""
    org_id = ctx.active_organization_id
    allowed_branches = ctx.allowed_branch_ids
    if branch_id and allowed_branches is not None and branch_id not in allowed_branches:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access to the requested branch is restricted for your account",
        )

    org = db.get(Organization, org_id)
    currency_code = org.default_currency_code if org else "DZD"
    currency = db.get(Currency, currency_code)
    currency_symbol = currency.symbol if currency else "دج"

    now_utc = datetime.now(UTC)
    today_start = datetime.combine(now_utc.date(), time.min, tzinfo=UTC)
    month_start = datetime.combine(now_utc.date().replace(day=1), time.min, tzinfo=UTC)

    dt_from = datetime.combine(date_from, time.min, tzinfo=UTC) if date_from else None
    dt_to = datetime.combine(date_to, time.max, tzinfo=UTC) if date_to else None

    # Base Sales Filter
    sale_filters = [Sale.organization_id == org_id, Sale.status != "cancelled"]
    if branch_id:
        sale_filters.append(Sale.branch_id == branch_id)
    elif allowed_branches is not None:
        sale_filters.append(Sale.branch_id.in_(allowed_branches))
    if business_activity_id:
        sale_filters.append(Sale.business_activity_id == business_activity_id)
    if user_id:
        sale_filters.append(Sale.created_by_id == user_id)
    if dt_from:
        sale_filters.append(Sale.sold_at >= dt_from)
    if dt_to:
        sale_filters.append(Sale.sold_at <= dt_to)

    total_sales = _q2(db.scalar(select(func.coalesce(func.sum(Sale.total_amount), ZERO)).where(*sale_filters)))
    total_paid_sales = _q2(db.scalar(select(func.coalesce(func.sum(Sale.paid_amount), ZERO)).where(*sale_filters)))
    sales_count = db.scalar(select(func.count(Sale.id)).where(*sale_filters)) or 0

    daily_filters = [
        Sale.organization_id == org_id,
        Sale.status != "cancelled",
        Sale.sold_at >= today_start,
    ]
    monthly_filters = [
        Sale.organization_id == org_id,
        Sale.status != "cancelled",
        Sale.sold_at >= month_start,
    ]
    if branch_id:
        daily_filters.append(Sale.branch_id == branch_id)
        monthly_filters.append(Sale.branch_id == branch_id)
    elif allowed_branches is not None:
        daily_filters.append(Sale.branch_id.in_(allowed_branches))
        monthly_filters.append(Sale.branch_id.in_(allowed_branches))
    if business_activity_id:
        daily_filters.append(Sale.business_activity_id == business_activity_id)
        monthly_filters.append(Sale.business_activity_id == business_activity_id)
    if user_id:
        daily_filters.append(Sale.created_by_id == user_id)
        monthly_filters.append(Sale.created_by_id == user_id)

    daily_revenue = _q2(db.scalar(select(func.coalesce(func.sum(Sale.total_amount), ZERO)).where(*daily_filters)))
    monthly_revenue = _q2(db.scalar(select(func.coalesce(func.sum(Sale.total_amount), ZERO)).where(*monthly_filters)))

    # Cost of Goods Sold for matching sales -> Net Profit = Total Sales - COGS - Expenses
    cogs_total = _q2(
        db.scalar(
            select(
                func.coalesce(func.sum(SaleItem.quantity * SaleItem.cost_price), ZERO)
            )
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(*sale_filters)
        )
    )

    # Purchases
    purchase_filters = [Purchase.organization_id == org_id, Purchase.status != "returned"]
    if branch_id:
        purchase_filters.append(Purchase.branch_id == branch_id)
    elif allowed_branches is not None:
        purchase_filters.append(Purchase.branch_id.in_(allowed_branches))
    if user_id:
        purchase_filters.append(Purchase.created_by_id == user_id)
    if dt_from:
        purchase_filters.append(Purchase.purchased_at >= dt_from)
    if dt_to:
        purchase_filters.append(Purchase.purchased_at <= dt_to)

    total_purchases = _q2(
        db.scalar(select(func.coalesce(func.sum(Purchase.total_amount), ZERO)).where(*purchase_filters))
    )

    # Expenses
    expense_filters = [Expense.organization_id == org_id]
    if branch_id:
        expense_filters.append(Expense.branch_id == branch_id)
    elif allowed_branches is not None:
        expense_filters.append(Expense.branch_id.in_(allowed_branches))
    if user_id:
        expense_filters.append(Expense.created_by_id == user_id)
    if dt_from:
        expense_filters.append(Expense.incurred_at >= dt_from)
    if dt_to:
        expense_filters.append(Expense.incurred_at <= dt_to)

    total_expenses = _q2(
        db.scalar(select(func.coalesce(func.sum(Expense.amount), ZERO)).where(*expense_filters))
    )

    net_profit = _q2(total_sales - cogs_total - total_expenses)

    # Debts & Partner Counts
    outstanding_customer_debts = _q2(
        db.scalar(
            select(func.coalesce(func.sum(Customer.current_balance), ZERO)).where(
                Customer.organization_id == org_id,
                Customer.is_archived.is_(False),
            )
        )
    )
    outstanding_supplier_debts = _q2(
        db.scalar(
            select(func.coalesce(func.sum(Supplier.current_balance), ZERO)).where(
                Supplier.organization_id == org_id,
                Supplier.is_archived.is_(False),
            )
        )
    )
    customer_count = (
        db.scalar(
            select(func.count(Customer.id)).where(
                Customer.organization_id == org_id, Customer.is_archived.is_(False)
            )
        )
        or 0
    )
    supplier_count = (
        db.scalar(
            select(func.count(Supplier.id)).where(
                Supplier.organization_id == org_id, Supplier.is_archived.is_(False)
            )
        )
        or 0
    )

    # Inventory Valuation & Low-Stock Alerts
    inv_filters = [Inventory.organization_id == org_id]
    if branch_id:
        inv_filters.append(Warehouse.branch_id == branch_id)
    elif allowed_branches is not None:
        inv_filters.append(Warehouse.branch_id.in_(allowed_branches))

    inventory_value = _q2(
        db.scalar(
            select(
                func.coalesce(func.sum(Inventory.quantity_on_hand * Inventory.average_cost), ZERO)
            )
            .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
            .where(*inv_filters)
        )
    )

    low_stock_rows = db.execute(
        select(Item, Warehouse, Inventory)
        .join(Inventory, Inventory.item_id == Item.id)
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .where(
            *inv_filters,
            Item.track_inventory.is_(True),
            Item.is_active.is_(True),
            Inventory.quantity_on_hand <= Item.min_stock_level,
        )
        .order_by(Inventory.quantity_on_hand.asc())
        .limit(10)
    ).all()

    low_stock_alerts = [
        LowStockAlertItem(
            item_id=itm.id,
            sku=itm.sku,
            name_ar=itm.name_ar,
            name_fr=itm.name_fr,
            name_en=itm.name_en,
            warehouse_name_ar=wh.name_ar,
            warehouse_name_fr=wh.name_fr,
            warehouse_name_en=wh.name_en,
            quantity_on_hand=_q2(inv.quantity_on_hand),
            min_stock_level=_q2(itm.min_stock_level),
        )
        for itm, wh, inv in low_stock_rows
    ]

    # Cash Register Balance
    reg_filters = [CashRegister.organization_id == org_id, CashRegister.is_active.is_(True)]
    if branch_id:
        reg_filters.append(CashRegister.branch_id == branch_id)
    elif allowed_branches is not None:
        reg_filters.append(CashRegister.branch_id.in_(allowed_branches))
    cash_register_balance = _q2(
        db.scalar(select(func.coalesce(func.sum(CashRegister.current_balance), ZERO)).where(*reg_filters))
    )

    active_sessions_count = (
        db.scalar(
            select(func.count(CashSession.id)).where(
                CashSession.organization_id == org_id, CashSession.status == "open"
            )
        )
        or 0
    )

    # Recent Transactions (Sales + Purchases + Expenses merged & sorted chronologically)
    branch_query = select(Branch).where(Branch.organization_id == org_id)
    if allowed_branches is not None:
        branch_query = branch_query.where(Branch.id.in_(allowed_branches))
    branches_map = {
        b.id: b
        for b in db.scalars(branch_query).all()
    }
    customers_map = {
        c.id: c.full_name
        for c in db.scalars(select(Customer).where(Customer.organization_id == org_id)).all()
    }
    suppliers_map = {
        s.id: s.company_name
        for s in db.scalars(select(Supplier).where(Supplier.organization_id == org_id)).all()
    }

    recent_items: list[RecentTransactionItem] = []
    for s in db.scalars(select(Sale).where(*sale_filters).order_by(Sale.sold_at.desc()).limit(8)).all():
        br = branches_map.get(s.branch_id)
        recent_items.append(
            RecentTransactionItem(
                id=s.id,
                reference_number=s.invoice_number,
                transaction_type="sale",
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                partner_name=customers_map.get(s.customer_id) if s.customer_id else None,
                amount=_q2(s.total_amount),
                status=s.status,
                occurred_at=s.sold_at,
            )
        )

    for p in db.scalars(
        select(Purchase).where(*purchase_filters).order_by(Purchase.purchased_at.desc()).limit(5)
    ).all():
        br = branches_map.get(p.branch_id)
        recent_items.append(
            RecentTransactionItem(
                id=p.id,
                reference_number=p.reference_number,
                transaction_type="purchase",
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                partner_name=suppliers_map.get(p.supplier_id),
                amount=_q2(p.total_amount),
                status=p.status,
                occurred_at=p.purchased_at,
            )
        )

    for e in db.scalars(
        select(Expense).where(*expense_filters).order_by(Expense.incurred_at.desc()).limit(5)
    ).all():
        br = branches_map.get(e.branch_id)
        recent_items.append(
            RecentTransactionItem(
                id=e.id,
                reference_number=f"EXP-{e.id[:6].upper()}",
                transaction_type="expense",
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                partner_name=e.title,
                amount=_q2(e.amount),
                status="recorded",
                occurred_at=e.incurred_at,
            )
        )

    recent_items.sort(key=lambda x: x.occurred_at, reverse=True)
    recent_transactions = recent_items[:10]

    # 7-Day Chart Series
    sales_chart: list[DailySalesPoint] = []
    for offset in range(6, -1, -1):
        day_date = (now_utc - timedelta(days=offset)).date()
        d_start = datetime.combine(day_date, time.min, tzinfo=UTC)
        d_end = datetime.combine(day_date, time.max, tzinfo=UTC)

        day_s_filters = [*sale_filters, Sale.sold_at >= d_start, Sale.sold_at <= d_end]
        day_p_filters = [*purchase_filters, Purchase.purchased_at >= d_start, Purchase.purchased_at <= d_end]

        day_sales = _q2(db.scalar(select(func.coalesce(func.sum(Sale.total_amount), ZERO)).where(*day_s_filters)))
        day_cogs = _q2(
            db.scalar(
                select(func.coalesce(func.sum(SaleItem.quantity * SaleItem.cost_price), ZERO))
                .join(Sale, Sale.id == SaleItem.sale_id)
                .where(*day_s_filters)
            )
        )
        day_purchases = _q2(
            db.scalar(select(func.coalesce(func.sum(Purchase.total_amount), ZERO)).where(*day_p_filters))
        )
        sales_chart.append(
            DailySalesPoint(
                date_label=day_date.strftime("%m-%d"),
                sales_total=day_sales,
                purchases_total=day_purchases,
                profit_estimate=_q2(day_sales - day_cogs),
            )
        )

    gross_margin_pct = (
        _q2(((total_sales - cogs_total) / total_sales) * Decimal("100"))
        if total_sales > ZERO
        else ZERO
    )
    collection_pct = (
        _q2((total_paid_sales / total_sales) * Decimal("100"))
        if total_sales > ZERO
        else Decimal("100.00")
    )
    avg_basket = _q2(total_sales / Decimal(sales_count)) if sales_count > 0 else ZERO

    activities = db.scalars(
        select(BusinessActivity).where(BusinessActivity.is_active.is_(True)).order_by(BusinessActivity.code)
    ).all()
    org_users = db.scalars(
        select(User).where(User.organization_id == org_id, User.is_active.is_(True))
    ).all()

    return DashboardSummaryResponse(
        currency_code=currency_code,
        currency_symbol=currency_symbol,
        total_sales=total_sales,
        total_purchases=total_purchases,
        daily_revenue=daily_revenue,
        monthly_revenue=monthly_revenue,
        total_expenses=total_expenses,
        net_profit=net_profit,
        outstanding_customer_debts=outstanding_customer_debts,
        outstanding_supplier_debts=outstanding_supplier_debts,
        customer_count=customer_count,
        supplier_count=supplier_count,
        inventory_value=inventory_value,
        cash_register_balance=cash_register_balance,
        low_stock_alerts=low_stock_alerts,
        recent_transactions=recent_transactions,
        sales_chart=sales_chart,
        performance_indicators=PerformanceIndicators(
            gross_margin_percent=gross_margin_pct,
            collection_rate_percent=collection_pct,
            average_basket_dzd=avg_basket,
            active_sessions_count=active_sessions_count,
        ),
        branches=[
            FilterOption(
                id=b.id,
                code=b.code,
                name_ar=b.name_ar,
                name_fr=b.name_fr,
                name_en=b.name_en,
            )
            for b in branches_map.values()
        ],
        business_activities=[
            FilterOption(
                id=a.id,
                code=a.code,
                name_ar=a.name_ar,
                name_fr=a.name_fr,
                name_en=a.name_en,
            )
            for a in activities
        ],
        users=[
            UserFilterOption(id=u.id, full_name=u.full_name, username=u.username)
            for u in org_users
        ],
    )
