"""Phase 4 Point of Sale (POS) router: Atomic checkout, row-locked inventory deduction, split/partial/credit payments, returns, authorized cancellations, daily reports, and vector PDF receipts/invoices."""


from __future__ import annotations
from datetime import date, datetime, time, timezone

UTC = timezone.utc
from decimal import Decimal
import math
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    CashRegister,
    CashSession,
    CashTransaction,
    Currency,
    Customer,
    Inventory,
    Item,
    Organization,
    Payment,
    Sale,
    SaleItem,
    StockMovement,
    User,
    Warehouse,
)
from app.schemas.pos import (
    CancelSaleRequest,
    CreateSaleRequest,
    DailySalesReportResponse,
    DocumentLanguageLiteral,
    PaginatedSalesResponse,
    PaymentMethodBreakdown,
    PaymentMethodLiteral,
    PosBootstrapResponse,
    PosCustomerLookup,
    PosRegisterSummary,
    PosWarehouseLookup,
    ReceiptFormatLiteral,
    ReturnSaleRequest,
    SaleItemResponse,
    SalePaymentResponse,
    SaleResponse,
)
from app.services.document_templates import load_template
from app.services.invoice_pdf import (
    InvoiceDocumentData,
    InvoiceLinePdf,
    InvoicePaymentPdf,
    render_sale_document_pdf,
)

router = APIRouter(prefix="/pos", tags=["Point of Sale (POS)"])

ALGIERS_TZ = ZoneInfo("Africa/Algiers")
PAYMENT_METHODS: list[PaymentMethodLiteral] = [
    "cash",
    "card",
    "ccp",
    "bank_transfer",
    "check",
]


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ensure_branch_allowed(ctx: AuthContext, branch_id: str) -> None:
    if ctx.allowed_branch_ids is not None and branch_id not in ctx.allowed_branch_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to operate POS on this branch",
        )


def _quant2(val: Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _quant4(val: Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.0001"))


def _next_invoice_number(db: Session, org_id: str) -> str:
    """Generate a unique sequential invoice number `INV-YYYY-NNNNN` for the organization (serialized on PostgreSQL)."""
    if db.get_bind().dialect.name == "postgresql":
        db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    year = datetime.now(ALGIERS_TZ).year
    prefix = f"INV-{year}-"
    existing = db.scalars(
        select(Sale.invoice_number).where(
            Sale.organization_id == org_id,
            Sale.invoice_number.like(f"{prefix}%"),
        )
    ).all()
    max_seq = 0
    for inv in existing:
        tail = inv[len(prefix) :]
        if tail.isdigit():
            val = int(tail)
            if val > max_seq:
                max_seq = val
    return f"{prefix}{max_seq + 1:05d}"


def _serialize_sales_batch(
    db: Session, org_id: str, sales: list[Sale], change_map: dict[str, Decimal] | None = None
) -> list[SaleResponse]:
    if not sales:
        return []

    sale_ids = [s.id for s in sales]
    branches = {
        b.id: b
        for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    cust_ids = {s.customer_id for s in sales if s.customer_id}
    customers = (
        {
            c.id: c
            for c in db.scalars(select(Customer).where(Customer.id.in_(cust_ids))).all()
        }
        if cust_ids
        else {}
    )
    user_ids = {s.created_by_id for s in sales}
    users = (
        {
            u.id: u.full_name
            for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )

    all_item_ids = {si.item_id for s in sales for si in s.items}
    catalog_items = (
        {
            i.id: i
            for i in db.scalars(select(Item).where(Item.id.in_(all_item_ids))).all()
        }
        if all_item_ids
        else {}
    )

    payments_rows = db.scalars(
        select(Payment)
        .where(Payment.organization_id == org_id, Payment.sale_id.in_(sale_ids))
        .order_by(Payment.paid_at.asc())
    ).all()
    payments_by_sale: dict[str, list[SalePaymentResponse]] = {sid: [] for sid in sale_ids}
    for p in payments_rows:
        if p.sale_id in payments_by_sale:
            payments_by_sale[p.sale_id].append(
                SalePaymentResponse(
                    id=p.id,
                    direction=p.direction,
                    payment_method=p.payment_method,
                    amount=_quant2(p.amount),
                    reference_note=p.reference_note,
                    paid_at=p.paid_at,
                )
            )

    results: list[SaleResponse] = []
    for s in sales:
        br = branches.get(s.branch_id)
        cust = customers.get(s.customer_id) if s.customer_id else None
        line_dtos: list[SaleItemResponse] = []
        for si in s.items:
            cat_itm = catalog_items.get(si.item_id)
            line_dtos.append(
                SaleItemResponse(
                    id=si.id,
                    item_id=si.item_id,
                    sku=cat_itm.sku if cat_itm else None,
                    item_type=cat_itm.item_type if cat_itm else "physical",
                    track_inventory=cat_itm.track_inventory if cat_itm else True,
                    item_name_snapshot=si.item_name_snapshot,
                    quantity=_quant4(si.quantity),
                    unit_price=_quant2(si.unit_price),
                    discount_amount=_quant2(si.discount_amount),
                    tax_amount=_quant2(si.tax_amount),
                    line_total=_quant2(si.line_total),
                )
            )

        results.append(
            SaleResponse(
                id=s.id,
                organization_id=s.organization_id,
                branch_id=s.branch_id,
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                warehouse_id=s.warehouse_id,
                cash_session_id=s.cash_session_id,
                customer_id=s.customer_id,
                customer_name=cust.full_name if cust else None,
                customer_balance_after=_quant2(cust.current_balance) if cust else None,
                invoice_number=s.invoice_number,
                status=s.status,
                subtotal_amount=_quant2(s.subtotal_amount),
                discount_amount=_quant2(s.discount_amount),
                tax_amount=_quant2(s.tax_amount),
                total_amount=_quant2(s.total_amount),
                paid_amount=_quant2(s.paid_amount),
                due_amount=_quant2(s.due_amount),
                change_due=_quant2(change_map.get(s.id, Decimal("0.00")))
                if change_map
                else Decimal("0.00"),
                currency_code=s.currency_code,
                idempotency_key=s.idempotency_key,
                cancel_reason=s.cancel_reason,
                created_by_id=s.created_by_id,
                cashier_name=users.get(s.created_by_id, "Cashier"),
                sold_at=s.sold_at,
                items=line_dtos,
                payments=payments_by_sale.get(s.id, []),
            )
        )
    return results


@router.get("/bootstrap", response_model=PosBootstrapResponse)
def get_pos_bootstrap(
    ctx: AuthContext = Depends(require_permission("pos.operate")),
    db: Session = Depends(get_db),
) -> PosBootstrapResponse:
    """Load POS reference data: active customers with balances/credit limits, warehouses, registers, and active cash session."""
    org_id = ctx.active_organization_id

    customers = list(
        db.scalars(
            select(Customer)
            .where(Customer.organization_id == org_id, Customer.is_archived.is_(False))
            .order_by(Customer.full_name.asc())
        ).all()
    )

    wh_stmt = select(Warehouse).where(
        Warehouse.organization_id == org_id, Warehouse.is_active.is_(True)
    )
    reg_stmt = select(CashRegister).where(
        CashRegister.organization_id == org_id, CashRegister.is_active.is_(True)
    )
    if ctx.allowed_branch_ids is not None:
        if ctx.allowed_branch_ids:
            wh_stmt = wh_stmt.where(Warehouse.branch_id.in_(ctx.allowed_branch_ids))
            reg_stmt = reg_stmt.where(CashRegister.branch_id.in_(ctx.allowed_branch_ids))
        else:
            wh_stmt = wh_stmt.where(False)
            reg_stmt = reg_stmt.where(False)

    warehouses = list(db.scalars(wh_stmt.order_by(Warehouse.is_default.desc(), Warehouse.code.asc())).all())
    registers = list(db.scalars(reg_stmt.order_by(CashRegister.code.asc())).all())
    branches = {
        b.id: b
        for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    open_sessions = {
        s.cash_register_id: s
        for s in db.scalars(
            select(CashSession).where(
                CashSession.organization_id == org_id,
                CashSession.status == "open",
            )
        ).all()
    }
    user_ids = {s.user_id for s in open_sessions.values()}
    users = (
        {
            u.id: u.full_name
            for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )

    reg_summaries: list[PosRegisterSummary] = []
    active_session_id: str | None = None
    for reg in registers:
        br = branches.get(reg.branch_id)
        osess = open_sessions.get(reg.id)
        if osess and (active_session_id is None or osess.user_id == ctx.user.id):
            active_session_id = osess.id
        reg_summaries.append(
            PosRegisterSummary(
                id=reg.id,
                branch_id=reg.branch_id,
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                code=reg.code,
                name=reg.name,
                current_balance=_quant2(reg.current_balance),
                is_active=reg.is_active,
                open_session_id=osess.id if osess else None,
                open_session_user_name=users.get(osess.user_id) if osess else None,
                open_session_opened_at=osess.opened_at if osess else None,
            )
        )

    return PosBootstrapResponse(
        customers=[
            PosCustomerLookup(
                id=c.id,
                code=c.code,
                full_name=c.full_name,
                phone=c.phone,
                category=c.category,
                current_balance=_quant2(c.current_balance),
                credit_limit=_quant2(c.credit_limit),
            )
            for c in customers
        ],
        warehouses=[
            PosWarehouseLookup(
                id=w.id,
                branch_id=w.branch_id,
                code=w.code,
                name_ar=w.name_ar,
                name_fr=w.name_fr,
                name_en=w.name_en,
                is_default=w.is_default,
            )
            for w in warehouses
        ],
        registers=reg_summaries,
        active_session_id=active_session_id,
        payment_methods=PAYMENT_METHODS,
    )


@router.post("/sales", response_model=SaleResponse, status_code=status.HTTP_201_CREATED)
def create_pos_sale(
    payload: CreateSaleRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("pos.operate")),
    db: Session = Depends(get_db),
) -> SaleResponse:
    """Atomically finalize a POS sale with row-locked inventory deduction, split/partial/credit payments, cash drawer ledger, and idempotency."""
    org_id = ctx.active_organization_id

    # 1. Idempotency deduplication (prevents duplicate sales on offline sync retries or double-clicks)
    if payload.idempotency_key and payload.idempotency_key.strip():
        clean_key = payload.idempotency_key.strip()
        existing_sale = db.scalar(
            select(Sale)
            .options(selectinload(Sale.items))
            .where(Sale.organization_id == org_id, Sale.idempotency_key == clean_key)
        )
        if existing_sale:
            return _serialize_sales_batch(db, org_id, [existing_sale])[0]
    else:
        clean_key = None

    # 2. Validate branch & warehouse
    branch = db.scalar(
        select(Branch).where(
            Branch.id == payload.branch_id,
            Branch.organization_id == org_id,
            Branch.is_active.is_(True),
        )
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    _ensure_branch_allowed(ctx, branch.id)

    warehouse: Warehouse | None = None
    if payload.warehouse_id:
        warehouse = db.scalar(
            select(Warehouse).where(
                Warehouse.id == payload.warehouse_id,
                Warehouse.organization_id == org_id,
                Warehouse.is_active.is_(True),
            )
        )
        if not warehouse:
            raise HTTPException(status_code=404, detail="Warehouse not found")
    else:
        warehouse = db.scalar(
            select(Warehouse)
            .where(
                Warehouse.organization_id == org_id,
                Warehouse.branch_id == branch.id,
                Warehouse.is_active.is_(True),
            )
            .order_by(Warehouse.is_default.desc(), Warehouse.created_at.asc())
        )

    # 3. Resolve optional open cash session
    cash_session: CashSession | None = None
    cash_register: CashRegister | None = None
    if payload.cash_session_id:
        cash_session = db.scalar(
            select(CashSession).where(
                CashSession.id == payload.cash_session_id,
                CashSession.organization_id == org_id,
                CashSession.status == "open",
            )
        )
        if not cash_session:
            raise HTTPException(status_code=400, detail="Specified cash session is not open")
        cash_register = db.get(CashRegister, cash_session.cash_register_id)
    else:
        # Automatically attach to an open cash session on this branch if one exists
        cash_session = db.scalar(
            select(CashSession)
            .join(CashRegister, CashRegister.id == CashSession.cash_register_id)
            .where(
                CashSession.organization_id == org_id,
                CashRegister.branch_id == branch.id,
                CashSession.status == "open",
            )
            .order_by(CashSession.opened_at.desc())
        )
        if cash_session:
            cash_register = db.get(CashRegister, cash_session.cash_register_id)

    # 4. Validate optional customer
    customer: Customer | None = None
    if payload.customer_id:
        customer = db.scalar(
            select(Customer).where(
                Customer.id == payload.customer_id,
                Customer.organization_id == org_id,
                Customer.is_archived.is_(False),
            )
        )
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")

    # 5. Load catalog items and calculate exact Decimal line totals
    requested_item_ids = list({ln.item_id for ln in payload.items})
    items_by_id = {
        i.id: i
        for i in db.scalars(
            select(Item).where(
                Item.organization_id == org_id,
                Item.id.in_(requested_item_ids),
                Item.is_active.is_(True),
            )
        ).all()
    }
    if len(items_by_id) != len(requested_item_ids):
        raise HTTPException(status_code=400, detail="One or more items are invalid or inactive")

    subtotal_gross = Decimal("0.00")
    line_discounts_total = Decimal("0.00")
    prepared_lines: list[tuple[Item, Decimal, Decimal, Decimal, Decimal, Decimal]] = []

    for ln in payload.items:
        itm = items_by_id[ln.item_id]
        qty = _quant4(ln.quantity)
        unit_price = _quant2(ln.unit_price if ln.unit_price is not None else itm.selling_price)
        gross_line = _quant2(qty * unit_price)
        disc = min(_quant2(ln.discount_amount), gross_line)
        net_before_tax = _quant2(gross_line - disc)
        tax_rate = Decimal(str(itm.tax_rate))
        tax_amt = _quant2(net_before_tax * tax_rate / Decimal("100"))
        line_total = _quant2(net_before_tax + tax_amt)

        subtotal_gross += gross_line
        line_discounts_total += disc
        prepared_lines.append((itm, qty, unit_price, disc, tax_amt, line_total))

    # Apply order-level discount proportionally before finalizing grand total
    raw_lines_total = sum((p[5] for p in prepared_lines), Decimal("0.00"))
    order_discount = min(_quant2(payload.order_discount_amount), raw_lines_total)
    total_discount = _quant2(line_discounts_total + order_discount)
    total_tax = sum((p[4] for p in prepared_lines), Decimal("0.00"))
    grand_total = _quant2(raw_lines_total - order_discount)
    if grand_total < Decimal("0.00"):
        grand_total = Decimal("0.00")

    # 6. Validate payments & credit / partial rules
    tendered_total = sum((_quant2(p.amount) for p in payload.payments), Decimal("0.00"))
    if tendered_total >= grand_total:
        paid_amount = grand_total
        due_amount = Decimal("0.00")
        change_due = _quant2(tendered_total - grand_total)
        sale_status = "completed"
    else:
        paid_amount = tendered_total
        due_amount = _quant2(grand_total - paid_amount)
        change_due = Decimal("0.00")
        if not payload.allow_credit:
            raise HTTPException(
                status_code=400,
                detail="Payment total is less than invoice total. Enable credit/partial sale with a registered customer.",
            )
        if not customer:
            raise HTTPException(
                status_code=400,
                detail="A registered customer must be selected for partial or credit sales.",
            )
        credit_limit = _quant2(customer.credit_limit)
        projected_balance = _quant2(Decimal(str(customer.current_balance)) + due_amount)
        if credit_limit > Decimal("0.00") and projected_balance > credit_limit:
            raise HTTPException(
                status_code=400,
                detail=f"Customer credit limit exceeded ({projected_balance} > {credit_limit} DZD)",
            )
        sale_status = "partially_paid" if paid_amount > Decimal("0.00") else "credit"

    # 7. Row-lock & deduct inventory ONLY for stock-tracked items (services never touch stock!)
    # Aggregate quantities per tracked item_id to handle duplicate cart lines cleanly
    tracked_qty_by_item: dict[str, Decimal] = {}
    for itm, qty, *_ in prepared_lines:
        if itm.track_inventory and itm.item_type not in ("service", "non_stock"):
            tracked_qty_by_item[itm.id] = tracked_qty_by_item.get(itm.id, Decimal("0")) + qty

    locked_inventory: dict[str, Inventory] = {}
    if tracked_qty_by_item:
        if not warehouse:
            raise HTTPException(
                status_code=400,
                detail="No active warehouse configured for this branch to deduct physical inventory",
            )
        is_pg = db.get_bind().dialect.name == "postgresql"
        for iid in sorted(tracked_qty_by_item.keys()):
            inv_q = select(Inventory).where(
                Inventory.organization_id == org_id,
                Inventory.warehouse_id == warehouse.id,
                Inventory.item_id == iid,
            )
            if is_pg:
                inv_q = inv_q.with_for_update()
            inv_row = db.scalar(inv_q)
            required_qty = _quant4(tracked_qty_by_item[iid])
            if not inv_row or Decimal(str(inv_row.quantity_on_hand)) < required_qty:
                avail = Decimal(str(inv_row.quantity_on_hand)) if inv_row else Decimal("0")
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Insufficient stock for item '{items_by_id[iid].sku}': available {avail}, requested {required_qty}",
                )
            locked_inventory[iid] = inv_row

    # 8. Persist Sale header, SaleItems, Inventory deductions & immutable StockMovements
    org = db.get(Organization, org_id)
    currency_code = org.default_currency_code if org else "DZD"
    invoice_number = _next_invoice_number(db, org_id)

    sale = Sale(
        organization_id=org_id,
        branch_id=branch.id,
        warehouse_id=warehouse.id if warehouse else None,
        cash_session_id=cash_session.id if cash_session else None,
        customer_id=customer.id if customer else None,
        business_activity_id=payload.business_activity_id or branch.business_activity_id,
        invoice_number=invoice_number,
        status=sale_status,
        subtotal_amount=_quant2(subtotal_gross),
        discount_amount=total_discount,
        tax_amount=_quant2(total_tax),
        total_amount=grand_total,
        paid_amount=paid_amount,
        due_amount=due_amount,
        currency_code=currency_code,
        idempotency_key=clean_key,
        created_by_id=ctx.user.id,
    )
    db.add(sale)
    db.flush()

    for itm, qty, unit_price, disc, tax_amt, line_total in prepared_lines:
        db.add(
            SaleItem(
                sale_id=sale.id,
                item_id=itm.id,
                item_name_snapshot=itm.name_ar,
                quantity=qty,
                unit_price=unit_price,
                cost_price=_quant2(itm.purchase_price),
                discount_amount=disc,
                tax_amount=tax_amt,
                line_total=line_total,
            )
        )

    for iid, deduct_qty in tracked_qty_by_item.items():
        inv_row = locked_inventory[iid]
        new_bal = _quant4(Decimal(str(inv_row.quantity_on_hand)) - deduct_qty)
        inv_row.quantity_on_hand = new_bal
        db.add(
            StockMovement(
                organization_id=org_id,
                warehouse_id=inv_row.warehouse_id,
                item_id=iid,
                movement_type="sale",
                quantity_delta=-deduct_qty,
                balance_after=new_bal,
                unit_cost=_quant4(items_by_id[iid].purchase_price),
                reference_type="sale",
                reference_id=sale.id,
                notes=f"POS Sale {invoice_number}",
                created_by_id=ctx.user.id,
            )
        )

    # 9. Record split/partial payments & cash drawer inflows (net of cash change given back)
    remaining_to_apply = paid_amount
    cash_net_inflow = Decimal("0.00")
    for p_in in payload.payments:
        if remaining_to_apply <= Decimal("0.00"):
            break
        leg_amt = min(_quant2(p_in.amount), remaining_to_apply)
        remaining_to_apply = _quant2(remaining_to_apply - leg_amt)
        db.add(
            Payment(
                organization_id=org_id,
                branch_id=branch.id,
                direction="inbound",
                payment_method=p_in.payment_method,
                amount=leg_amt,
                currency_code=currency_code,
                customer_id=customer.id if customer else None,
                sale_id=sale.id,
                cash_session_id=cash_session.id if cash_session else None,
                reference_note=p_in.reference_note,
                created_by_id=ctx.user.id,
            )
        )
        if p_in.payment_method == "cash":
            cash_net_inflow += leg_amt

    if cash_session and cash_net_inflow > Decimal("0.00"):
        db.add(
            CashTransaction(
                organization_id=org_id,
                cash_session_id=cash_session.id,
                transaction_type="sale_payment",
                amount=_quant2(cash_net_inflow),
                reference_type="sale",
                reference_id=sale.id,
                description=f"POS Sale {invoice_number}",
                created_by_id=ctx.user.id,
            )
        )
        new_expected = _quant2(
            Decimal(str(cash_session.expected_closing_balance)) + cash_net_inflow
        )
        cash_session.expected_closing_balance = new_expected
        if cash_register:
            cash_register.current_balance = new_expected

    # 10. Update customer balance for credit / partial sales
    if customer and due_amount > Decimal("0.00"):
        customer.current_balance = _quant2(Decimal(str(customer.current_balance)) + due_amount)

    # 11. Audit log
    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="pos.sale_completed",
            entity_type="sale",
            entity_id=sale.id,
            after_json={
                "invoice_number": invoice_number,
                "status": sale_status,
                "total_amount": str(grand_total),
                "paid_amount": str(paid_amount),
                "due_amount": str(due_amount),
                "line_count": len(prepared_lines),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()

    hydrated = db.scalar(
        select(Sale).options(selectinload(Sale.items)).where(Sale.id == sale.id)
    )
    assert hydrated is not None
    return _serialize_sales_batch(db, org_id, [hydrated], change_map={sale.id: change_due})[0]


@router.get("/sales", response_model=PaginatedSalesResponse)
def list_pos_sales(
    search: str | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("pos.operate")),
    db: Session = Depends(get_db),
) -> PaginatedSalesResponse:
    """List sales history scoped by organization and allowed branches."""
    org_id = ctx.active_organization_id
    stmt = select(Sale).options(selectinload(Sale.items)).where(Sale.organization_id == org_id)

    if branch_id:
        _ensure_branch_allowed(ctx, branch_id)
        stmt = stmt.where(Sale.branch_id == branch_id)
    elif ctx.allowed_branch_ids is not None:
        if not ctx.allowed_branch_ids:
            return PaginatedSalesResponse(
                sales=[], total=0, page=page, page_size=page_size, total_pages=1
            )
        stmt = stmt.where(Sale.branch_id.in_(ctx.allowed_branch_ids))

    if status_filter:
        stmt = stmt.where(Sale.status == status_filter)
    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(Sale.invoice_number.ilike(term))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = db.scalar(count_stmt) or 0
    rows = list(
        db.scalars(
            stmt.order_by(Sale.sold_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedSalesResponse(
        sales=_serialize_sales_batch(db, org_id, rows),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=max(1, math.ceil(total / page_size)),
    )


@router.get("/sales/{sale_id}", response_model=SaleResponse)
def get_pos_sale(
    sale_id: str,
    ctx: AuthContext = Depends(require_permission("pos.operate")),
    db: Session = Depends(get_db),
) -> SaleResponse:
    org_id = ctx.active_organization_id
    sale = db.scalar(
        select(Sale)
        .options(selectinload(Sale.items))
        .where(Sale.id == sale_id, Sale.organization_id == org_id)
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    _ensure_branch_allowed(ctx, sale.branch_id)
    return _serialize_sales_batch(db, org_id, [sale])[0]


def _restore_sale_stock_and_balances(
    db: Session,
    org_id: str,
    sale: Sale,
    *,
    movement_type: str,
    note_prefix: str,
    actor_user_id: str,
    refund_method: str,
    cash_session_id: str | None,
) -> None:
    """Restore tracked inventory, reverse unpaid customer debt, and record refund outflow without deleting history."""
    item_ids = [si.item_id for si in sale.items]
    items_by_id = {
        i.id: i
        for i in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()
    }

    if sale.warehouse_id:
        is_pg = db.get_bind().dialect.name == "postgresql"
        for si in sale.items:
            itm = items_by_id.get(si.item_id)
            if not itm or not itm.track_inventory or itm.item_type in ("service", "non_stock"):
                continue
            inv_q = select(Inventory).where(
                Inventory.organization_id == org_id,
                Inventory.warehouse_id == sale.warehouse_id,
                Inventory.item_id == si.item_id,
            )
            if is_pg:
                inv_q = inv_q.with_for_update()
            inv_row = db.scalar(inv_q)
            restore_qty = _quant4(si.quantity)
            if inv_row:
                new_bal = _quant4(Decimal(str(inv_row.quantity_on_hand)) + restore_qty)
                inv_row.quantity_on_hand = new_bal
            else:
                new_bal = restore_qty
                inv_row = Inventory(
                    organization_id=org_id,
                    warehouse_id=sale.warehouse_id,
                    item_id=si.item_id,
                    quantity_on_hand=new_bal,
                    average_cost=_quant4(si.cost_price),
                )
                db.add(inv_row)
            db.add(
                StockMovement(
                    organization_id=org_id,
                    warehouse_id=sale.warehouse_id,
                    item_id=si.item_id,
                    movement_type=movement_type,
                    quantity_delta=restore_qty,
                    balance_after=new_bal,
                    unit_cost=_quant4(si.cost_price),
                    reference_type="sale",
                    reference_id=sale.id,
                    notes=f"{note_prefix} {sale.invoice_number}",
                    created_by_id=actor_user_id,
                )
            )

    # Reverse customer unpaid debt if any
    due_amt = _quant2(sale.due_amount)
    if sale.customer_id and due_amt > Decimal("0.00"):
        cust = db.get(Customer, sale.customer_id)
        if cust:
            cust.current_balance = _quant2(Decimal(str(cust.current_balance)) - due_amt)

    # Record outbound refund payment for already-paid amount
    paid_amt = _quant2(sale.paid_amount)
    if paid_amt > Decimal("0.00"):
        target_session: CashSession | None = None
        if cash_session_id:
            target_session = db.scalar(
                select(CashSession).where(
                    CashSession.id == cash_session_id,
                    CashSession.organization_id == org_id,
                    CashSession.status == "open",
                )
            )
        elif sale.cash_session_id:
            target_session = db.scalar(
                select(CashSession).where(
                    CashSession.id == sale.cash_session_id,
                    CashSession.status == "open",
                )
            )

        db.add(
            Payment(
                organization_id=org_id,
                branch_id=sale.branch_id,
                direction="outbound",
                payment_method=refund_method,
                amount=paid_amt,
                currency_code=sale.currency_code,
                customer_id=sale.customer_id,
                sale_id=sale.id,
                cash_session_id=target_session.id if target_session else None,
                reference_note=f"{note_prefix} {sale.invoice_number}",
                created_by_id=actor_user_id,
            )
        )

        if target_session and refund_method == "cash":
            db.add(
                CashTransaction(
                    organization_id=org_id,
                    cash_session_id=target_session.id,
                    transaction_type="outflow",
                    amount=paid_amt,
                    reference_type="sale_refund",
                    reference_id=sale.id,
                    description=f"{note_prefix} {sale.invoice_number}",
                    created_by_id=actor_user_id,
                )
            )
            new_expected = _quant2(
                Decimal(str(target_session.expected_closing_balance)) - paid_amt
            )
            target_session.expected_closing_balance = new_expected
            reg = db.get(CashRegister, target_session.cash_register_id)
            if reg:
                reg.current_balance = new_expected


@router.post("/sales/{sale_id}/return", response_model=SaleResponse)
def return_pos_sale(
    sale_id: str,
    payload: ReturnSaleRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("pos.operate")),
    db: Session = Depends(get_db),
) -> SaleResponse:
    """Process a customer return and refund, restoring tracked stock and preserving full audit history."""
    org_id = ctx.active_organization_id
    sale = db.scalar(
        select(Sale)
        .options(selectinload(Sale.items))
        .where(Sale.id == sale_id, Sale.organization_id == org_id)
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    _ensure_branch_allowed(ctx, sale.branch_id)

    if sale.status in ("returned", "cancelled"):
        raise HTTPException(
            status_code=400, detail=f"Sale is already {sale.status} and cannot be returned again"
        )

    prev_status = sale.status
    _restore_sale_stock_and_balances(
        db,
        org_id,
        sale,
        movement_type="return",
        note_prefix="POS Return",
        actor_user_id=ctx.user.id,
        refund_method=payload.refund_method,
        cash_session_id=payload.cash_session_id,
    )

    sale.status = "returned"
    sale.cancel_reason = payload.reason.strip()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=sale.branch_id,
            user_id=ctx.user.id,
            action="pos.sale_returned",
            entity_type="sale",
            entity_id=sale.id,
            before_json={"invoice_number": sale.invoice_number, "status": prev_status},
            after_json={
                "invoice_number": sale.invoice_number,
                "status": "returned",
                "refund_method": payload.refund_method,
                "refunded_amount": str(_quant2(sale.paid_amount)),
                "reason": sale.cancel_reason,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(sale)
    return _serialize_sales_batch(db, org_id, [sale])[0]


@router.post("/sales/{sale_id}/cancel", response_model=SaleResponse)
def cancel_pos_sale(
    sale_id: str,
    payload: CancelSaleRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("pos.cancel_sale")),
    db: Session = Depends(get_db),
) -> SaleResponse:
    """Authorized sale cancellation (requires `pos.cancel_sale`), preserving finalized records and reversing stock/balances."""
    org_id = ctx.active_organization_id
    sale = db.scalar(
        select(Sale)
        .options(selectinload(Sale.items))
        .where(Sale.id == sale_id, Sale.organization_id == org_id)
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    _ensure_branch_allowed(ctx, sale.branch_id)

    if sale.status in ("returned", "cancelled"):
        raise HTTPException(
            status_code=400, detail=f"Sale is already {sale.status}"
        )

    prev_status = sale.status
    _restore_sale_stock_and_balances(
        db,
        org_id,
        sale,
        movement_type="return",
        note_prefix="POS Authorized Cancellation",
        actor_user_id=ctx.user.id,
        refund_method="cash",
        cash_session_id=sale.cash_session_id,
    )

    sale.status = "cancelled"
    sale.cancelled_by_id = ctx.user.id
    sale.cancel_reason = payload.reason.strip()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=sale.branch_id,
            user_id=ctx.user.id,
            action="pos.sale_cancelled",
            entity_type="sale",
            entity_id=sale.id,
            before_json={"invoice_number": sale.invoice_number, "status": prev_status},
            after_json={
                "invoice_number": sale.invoice_number,
                "status": "cancelled",
                "cancelled_by": ctx.user.username,
                "reason": sale.cancel_reason,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(sale)
    return _serialize_sales_batch(db, org_id, [sale])[0]


@router.get("/reports/daily", response_model=DailySalesReportResponse)
def get_daily_sales_report(
    report_date: date | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("pos.operate")),
    db: Session = Depends(get_db),
) -> DailySalesReportResponse:
    """Compute daily sales totals, payment method breakdown (Cash/Card/CCP/Transfer/Check), and returns/cancellations."""
    org_id = ctx.active_organization_id
    target_day = report_date or datetime.now(ALGIERS_TZ).date()
    start_local = datetime.combine(target_day, time.min, tzinfo=ALGIERS_TZ)
    end_local = datetime.combine(target_day, time.max, tzinfo=ALGIERS_TZ)
    start_utc = start_local.astimezone(UTC)
    end_utc = end_local.astimezone(UTC)

    stmt = select(Sale).where(
        Sale.organization_id == org_id,
        Sale.sold_at >= start_utc,
        Sale.sold_at <= end_utc,
    )
    if branch_id:
        _ensure_branch_allowed(ctx, branch_id)
        stmt = stmt.where(Sale.branch_id == branch_id)
    elif ctx.allowed_branch_ids is not None:
        if not ctx.allowed_branch_ids:
            return DailySalesReportResponse(
                report_date=target_day.isoformat(),
                branch_id=branch_id,
                total_sales_count=0,
                completed_count=0,
                returned_count=0,
                cancelled_count=0,
                gross_sales_total=Decimal("0.00"),
                total_discounts=Decimal("0.00"),
                total_tax=Decimal("0.00"),
                total_collected=Decimal("0.00"),
                total_credit_due=Decimal("0.00"),
                payment_breakdown=[],
            )
        stmt = stmt.where(Sale.branch_id.in_(ctx.allowed_branch_ids))

    sales = list(db.scalars(stmt).all())
    completed_count = 0
    returned_count = 0
    cancelled_count = 0
    gross_total = Decimal("0.00")
    discounts_total = Decimal("0.00")
    tax_total = Decimal("0.00")
    collected_total = Decimal("0.00")
    credit_total = Decimal("0.00")
    active_sale_ids: list[str] = []

    for s in sales:
        if s.status == "returned":
            returned_count += 1
        elif s.status == "cancelled":
            cancelled_count += 1
        else:
            completed_count += 1
            active_sale_ids.append(s.id)
            gross_total += _quant2(s.total_amount)
            discounts_total += _quant2(s.discount_amount)
            tax_total += _quant2(s.tax_amount)
            collected_total += _quant2(s.paid_amount)
            credit_total += _quant2(s.due_amount)

    breakdown_map: dict[str, tuple[Decimal, int]] = {}
    if active_sale_ids:
        pays = db.scalars(
            select(Payment).where(
                Payment.organization_id == org_id,
                Payment.direction == "inbound",
                Payment.sale_id.in_(active_sale_ids),
            )
        ).all()
        for p in pays:
            prev_amt, prev_cnt = breakdown_map.get(p.payment_method, (Decimal("0.00"), 0))
            breakdown_map[p.payment_method] = (
                _quant2(prev_amt + _quant2(p.amount)),
                prev_cnt + 1,
            )

    breakdown = [
        PaymentMethodBreakdown(
            payment_method=m,
            total_amount=amt,
            transaction_count=cnt,
        )
        for m, (amt, cnt) in sorted(breakdown_map.items())
    ]

    return DailySalesReportResponse(
        report_date=target_day.isoformat(),
        branch_id=branch_id,
        total_sales_count=len(sales),
        completed_count=completed_count,
        returned_count=returned_count,
        cancelled_count=cancelled_count,
        gross_sales_total=_quant2(gross_total),
        total_discounts=_quant2(discounts_total),
        total_tax=_quant2(tax_total),
        total_collected=_quant2(collected_total),
        total_credit_due=_quant2(credit_total),
        payment_breakdown=breakdown,
    )


@router.get("/sales/{sale_id}/pdf")
def export_sale_pdf(
    sale_id: str,
    paper_format: ReceiptFormatLiteral = Query(default="a4", alias="format"),
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("pos.operate")),
    db: Session = Depends(get_db),
) -> Response:
    """Download a vector PDF Sales Invoice (A4) or Thermal Receipt (80mm / 58mm) in Arabic, French, or English."""
    org_id = ctx.active_organization_id
    sale = db.scalar(
        select(Sale)
        .options(selectinload(Sale.items))
        .where(Sale.id == sale_id, Sale.organization_id == org_id)
    )
    if not sale:
        raise HTTPException(status_code=404, detail="Sale not found")
    _ensure_branch_allowed(ctx, sale.branch_id)

    org = db.get(Organization, org_id)
    branch = db.get(Branch, sale.branch_id)
    cashier = db.get(User, sale.created_by_id)
    customer = db.get(Customer, sale.customer_id) if sale.customer_id else None
    currency = db.get(Currency, sale.currency_code)

    item_ids = [si.item_id for si in sale.items]
    items_by_id = {
        i.id: i for i in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()
    }
    inbound_payments = db.scalars(
        select(Payment)
        .where(
            Payment.organization_id == org_id,
            Payment.sale_id == sale.id,
            Payment.direction == "inbound",
        )
        .order_by(Payment.paid_at.asc())
    ).all()

    org_name = (
        org.name_ar
        if org and language == "ar"
        else (org.name_fr if org and language == "fr" else (org.name_en if org else "SMART GESTION"))
    )
    br_name = (
        branch.name_ar
        if branch and language == "ar"
        else (branch.name_fr if branch and language == "fr" else (branch.name_en if branch else ""))
    )

    lines_pdf: list[InvoiceLinePdf] = []
    for si in sale.items:
        itm = items_by_id.get(si.item_id)
        if itm:
            localized_name = (
                itm.name_ar if language == "ar" else (itm.name_fr if language == "fr" else itm.name_en)
            )
        else:
            localized_name = si.item_name_snapshot
        lines_pdf.append(
            InvoiceLinePdf(
                name=localized_name,
                quantity=_quant4(si.quantity),
                unit_price=_quant2(si.unit_price),
                discount_amount=_quant2(si.discount_amount),
                tax_amount=_quant2(si.tax_amount),
                line_total=_quant2(si.line_total),
            )
        )

    doc_data = InvoiceDocumentData(
        org_name=org_name,
        org_address=org.address if org else None,
        org_phone=org.phone if org else None,
        org_tax_id=org.tax_id if org else None,
        org_rc=org.commercial_register if org else None,
        branch_name=br_name,
        invoice_number=sale.invoice_number,
        status=sale.status,
        sold_at=sale.sold_at,
        cashier_name=cashier.full_name if cashier else "Cashier",
        customer_name=customer.full_name if customer else None,
        currency_symbol=currency.symbol if currency else "دج",
        subtotal_amount=_quant2(sale.subtotal_amount),
        discount_amount=_quant2(sale.discount_amount),
        tax_amount=_quant2(sale.tax_amount),
        total_amount=_quant2(sale.total_amount),
        paid_amount=_quant2(sale.paid_amount),
        due_amount=_quant2(sale.due_amount),
        lines=lines_pdf,
        payments=[
            InvoicePaymentPdf(payment_method=p.payment_method, amount=_quant2(p.amount))
            for p in inbound_payments
        ],
    )

    pdf_bytes = render_sale_document_pdf(
        doc_data,
        paper_format=paper_format,
        language=language,
        template=load_template(
            db, org_id, "invoice" if paper_format == "a4" else "receipt"
        ),
    )
    filename = f"{sale.invoice_number}-{paper_format}-{language}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
