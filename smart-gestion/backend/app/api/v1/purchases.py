"""Phase 5 Purchase Management router: Purchase Orders, Supplier Invoices & Receipts, Automatic Stock & Weighted Cost Updates, Supplier Debt Updates, Partial Payments, Purchase Returns, and A4 PDF Export."""


from __future__ import annotations
from datetime import datetime
from decimal import Decimal
import math
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import AuthContext, require_permission
from app.api.v1.inventory import serialize_warehouses
from app.api.v1.suppliers import serialize_suppliers_batch
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    CashRegister,
    CashSession,
    CashTransaction,
    Inventory,
    Item,
    Organization,
    Payment,
    Purchase,
    PurchaseItem,
    StockMovement,
    Supplier,
    User,
    Warehouse,
)
from app.schemas.supply_chain import (
    CreatePurchaseRequest,
    DocumentLanguageLiteral,
    PaginatedPurchasesResponse,
    PaymentMethodLiteral,
    PurchaseItemResponse,
    PurchasePaymentInput,
    PurchasePaymentRecordResponse,
    PurchaseResponse,
    PurchaseReturnRequest,
    PurchasesBootstrapResponse,
    PurchasesSummaryStats,
    ReceivePurchaseOrderRequest,
)
from app.services.supply_chain_pdf import PurchasePdfData, PurchasePdfLine, render_purchase_document_pdf


router = APIRouter(prefix="/purchases", tags=["Purchases"])
ALGIERS_TZ = ZoneInfo("Africa/Algiers")
PAYMENT_METHODS: list[PaymentMethodLiteral] = [
    "cash",
    "card",
    "ccp",
    "bank_transfer",
    "check",
]


def _quant2(val: Decimal | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _quant4(val: Decimal | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.0001"))


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ensure_branch_allowed(ctx: AuthContext, branch_id: str) -> None:
    if ctx.allowed_branch_ids is not None and branch_id not in ctx.allowed_branch_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to manage purchases for this branch",
        )


def _next_purchase_reference(db: Session, org_id: str, *, is_order: bool) -> str:
    if db.get_bind().dialect.name == "postgresql":
        db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    year = datetime.now(ALGIERS_TZ).year
    prefix = f"{'PO' if is_order else 'PUR'}-{year}-"
    existing = db.scalars(
        select(Purchase.reference_number).where(
            Purchase.organization_id == org_id,
            Purchase.reference_number.like(f"{prefix}%"),
        )
    ).all()
    max_seq = 0
    for ref in existing:
        tail = ref[len(prefix) :]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    return f"{prefix}{max_seq + 1:05d}"


def _receive_purchase_lines_into_stock(
    db: Session,
    *,
    org_id: str,
    warehouse: Warehouse,
    reference_number: str,
    purchase_id: str,
    actor_user_id: str,
    lines_with_items: list[tuple[Item, Decimal, Decimal, object | None]],
) -> None:
    """Increment warehouse inventory & weighted average cost ONLY for stock-tracked physical items."""
    is_pg = db.get_bind().dialect.name == "postgresql"
    # Sort by item_id for deadlock-free lock ordering
    tracked_lines = [
        (itm, qty, ucost, exp_dt)
        for itm, qty, ucost, exp_dt in lines_with_items
        if itm.track_inventory and itm.item_type not in ("service", "non_stock")
    ]
    tracked_lines.sort(key=lambda t: t[0].id)

    for itm, qty, ucost, exp_dt in tracked_lines:
        q = select(Inventory).where(
            Inventory.organization_id == org_id,
            Inventory.warehouse_id == warehouse.id,
            Inventory.item_id == itm.id,
        )
        if is_pg:
            q = q.with_for_update()
        inv = db.scalar(q)
        if not inv:
            inv = Inventory(
                organization_id=org_id,
                warehouse_id=warehouse.id,
                item_id=itm.id,
                quantity_on_hand=Decimal("0.0000"),
                reserved_quantity=Decimal("0.0000"),
                average_cost=_quant4(ucost),
            )
            db.add(inv)
            db.flush()

        cur_qty = _quant4(inv.quantity_on_hand)
        cur_avg = (
            _quant4(inv.average_cost)
            if Decimal(str(inv.average_cost)) > 0
            else _quant4(itm.purchase_price)
        )
        add_qty = _quant4(qty)
        new_qty = _quant4(cur_qty + add_qty)
        if new_qty > Decimal("0"):
            weighted_val = max(cur_qty, Decimal("0")) * cur_avg + add_qty * _quant4(ucost)
            inv.average_cost = _quant4(weighted_val / new_qty)
        inv.quantity_on_hand = new_qty

        # Keep catalog latest purchase_price updated when positive cost received
        if ucost > Decimal("0"):
            itm.purchase_price = _quant2(ucost)

        db.add(
            StockMovement(
                organization_id=org_id,
                warehouse_id=warehouse.id,
                item_id=itm.id,
                movement_type="purchase",
                quantity_delta=add_qty,
                balance_after=new_qty,
                unit_cost=_quant4(ucost),
                reference_type="purchase",
                reference_id=purchase_id,
                expiry_date=exp_dt,  # type: ignore[arg-type]
                notes=f"Purchase receipt {reference_number}",
                created_by_id=actor_user_id,
            )
        )


def _record_purchase_outbound_payment(
    db: Session,
    *,
    org_id: str,
    branch_id: str,
    supplier_id: str,
    purchase: Purchase,
    amount: Decimal,
    payment_method: str,
    cash_session_id: str | None,
    reference_note: str | None,
    actor_user_id: str,
) -> None:
    if amount <= Decimal("0.00"):
        return
    target_session: CashSession | None = None
    if cash_session_id:
        target_session = db.scalar(
            select(CashSession).where(
                CashSession.id == cash_session_id,
                CashSession.organization_id == org_id,
                CashSession.status == "open",
            )
        )
        if not target_session:
            raise HTTPException(status_code=400, detail="Selected cash session is not open")

    note = (
        reference_note.strip()
        if reference_note and reference_note.strip()
        else f"Purchase payment {purchase.reference_number}"
    )
    pay = Payment(
        organization_id=org_id,
        branch_id=branch_id,
        direction="outbound",
        payment_method=payment_method,
        amount=_quant2(amount),
        currency_code=purchase.currency_code,
        supplier_id=supplier_id,
        purchase_id=purchase.id,
        cash_session_id=target_session.id if target_session else None,
        reference_note=note,
        created_by_id=actor_user_id,
    )
    db.add(pay)
    db.flush()

    if target_session and payment_method == "cash":
        db.add(
            CashTransaction(
                organization_id=org_id,
                cash_session_id=target_session.id,
                transaction_type="outflow",
                amount=_quant2(amount),
                reference_type="purchase_payment",
                reference_id=purchase.id,
                description=note,
                created_by_id=actor_user_id,
            )
        )
        target_session.expected_closing_balance = _quant2(
            Decimal(str(target_session.expected_closing_balance)) - _quant2(amount)
        )
        reg = db.get(CashRegister, target_session.cash_register_id)
        if reg:
            reg.current_balance = _quant2(Decimal(str(reg.current_balance)) - _quant2(amount))


def _serialize_purchases(
    db: Session, org_id: str, purchases: list[Purchase]
) -> list[PurchaseResponse]:
    if not purchases:
        return []
    pur_ids = [p.id for p in purchases]
    branches = {
        b.id: b for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    warehouses = {
        w.id: w
        for w in db.scalars(select(Warehouse).where(Warehouse.organization_id == org_id)).all()
    }
    sup_ids = {p.supplier_id for p in purchases}
    suppliers = {
        s.id: s for s in db.scalars(select(Supplier).where(Supplier.id.in_(sup_ids))).all()
    }
    usr_ids = {p.created_by_id for p in purchases}
    users = {
        u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(usr_ids))).all()
    }

    item_ids = {ln.item_id for p in purchases for ln in p.items}
    items_map = (
        {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()}
        if item_ids
        else {}
    )

    payments_by_pur: dict[str, list[Payment]] = {pid: [] for pid in pur_ids}
    for pay in db.scalars(
        select(Payment)
        .where(Payment.organization_id == org_id, Payment.purchase_id.in_(pur_ids))
        .order_by(Payment.paid_at.asc())
    ).all():
        if pay.purchase_id:
            payments_by_pur[pay.purchase_id].append(pay)

    out: list[PurchaseResponse] = []
    for p in purchases:
        br = branches.get(p.branch_id)
        wh = warehouses.get(p.warehouse_id) if p.warehouse_id else None
        sup = suppliers.get(p.supplier_id)
        out.append(
            PurchaseResponse(
                id=p.id,
                organization_id=p.organization_id,
                branch_id=p.branch_id,
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                warehouse_id=p.warehouse_id,
                warehouse_code=wh.code if wh else None,
                warehouse_name_ar=wh.name_ar if wh else None,
                warehouse_name_fr=wh.name_fr if wh else None,
                warehouse_name_en=wh.name_en if wh else None,
                supplier_id=p.supplier_id,
                supplier_code=sup.code if sup else "",
                supplier_name=sup.company_name if sup else "",
                supplier_balance_after=_quant2(sup.current_balance) if sup else Decimal("0.00"),
                reference_number=p.reference_number,
                status=p.status,
                subtotal_amount=_quant2(p.subtotal_amount),
                tax_amount=_quant2(p.tax_amount),
                total_amount=_quant2(p.total_amount),
                paid_amount=_quant2(p.paid_amount),
                due_amount=_quant2(p.due_amount),
                currency_code=p.currency_code,
                created_by_id=p.created_by_id,
                created_by_name=users.get(p.created_by_id, "—"),
                purchased_at=p.purchased_at,
                items=[
                    PurchaseItemResponse(
                        id=ln.id,
                        item_id=ln.item_id,
                        sku=items_map[ln.item_id].sku if ln.item_id in items_map else "",
                        item_name_ar=items_map[ln.item_id].name_ar if ln.item_id in items_map else "",
                        item_name_fr=items_map[ln.item_id].name_fr if ln.item_id in items_map else "",
                        item_name_en=items_map[ln.item_id].name_en if ln.item_id in items_map else "",
                        track_inventory=(
                            items_map[ln.item_id].track_inventory
                            if ln.item_id in items_map
                            else True
                        ),
                        quantity=_quant4(ln.quantity),
                        unit_cost=_quant2(ln.unit_cost),
                        tax_amount=_quant2(ln.tax_amount),
                        line_total=_quant2(ln.line_total),
                    )
                    for ln in p.items
                ],
                payments=[
                    PurchasePaymentRecordResponse(
                        id=py.id,
                        direction=py.direction,
                        payment_method=py.payment_method,
                        amount=_quant2(py.amount),
                        reference_note=py.reference_note,
                        paid_at=py.paid_at,
                    )
                    for py in payments_by_pur.get(p.id, [])
                ],
            )
        )
    return out


@router.get("/bootstrap", response_model=PurchasesBootstrapResponse)
def get_purchases_bootstrap(
    ctx: AuthContext = Depends(require_permission("purchases.manage")),
    db: Session = Depends(get_db),
) -> PurchasesBootstrapResponse:
    """Load active suppliers, branch-allowed warehouses, and open cash session for Purchase Management."""
    org_id = ctx.active_organization_id
    sups = list(
        db.scalars(
            select(Supplier)
            .where(Supplier.organization_id == org_id, Supplier.is_archived.is_(False))
            .order_by(Supplier.company_name.asc())
        ).all()
    )
    wh_stmt = select(Warehouse).where(
        Warehouse.organization_id == org_id, Warehouse.is_active.is_(True)
    )
    if ctx.allowed_branch_ids is not None:
        wh_stmt = wh_stmt.where(Warehouse.branch_id.in_(ctx.allowed_branch_ids))
    whs = list(db.scalars(wh_stmt.order_by(Warehouse.is_default.desc(), Warehouse.code.asc())).all())

    open_sess = db.scalar(
        select(CashSession)
        .where(
            CashSession.organization_id == org_id,
            CashSession.user_id == ctx.user.id,
            CashSession.status == "open",
        )
        .order_by(CashSession.opened_at.desc())
    )
    if not open_sess:
        open_sess = db.scalar(
            select(CashSession)
            .where(CashSession.organization_id == org_id, CashSession.status == "open")
            .order_by(CashSession.opened_at.desc())
        )

    return PurchasesBootstrapResponse(
        suppliers=serialize_suppliers_batch(db, org_id, sups),
        warehouses=serialize_warehouses(db, org_id, whs),
        active_session_id=open_sess.id if open_sess else None,
        payment_methods=PAYMENT_METHODS,
    )


@router.get("", response_model=PaginatedPurchasesResponse)
def list_purchases(
    supplier_id: str | None = Query(default=None),
    warehouse_id: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("purchases.manage")),
    db: Session = Depends(get_db),
) -> PaginatedPurchasesResponse:
    """List purchase orders and supplier invoices with pagination and financial summary KPIs."""
    org_id = ctx.active_organization_id

    base_q = select(Purchase).where(Purchase.organization_id == org_id)
    if ctx.allowed_branch_ids is not None:
        base_q = base_q.where(Purchase.branch_id.in_(ctx.allowed_branch_ids))

    all_purs = list(db.scalars(base_q).all())
    received_purs = [p for p in all_purs if p.status in ("received", "partially_paid", "paid")]
    summary = PurchasesSummaryStats(
        total_purchases_count=len(all_purs),
        pending_orders_count=sum(1 for p in all_purs if p.status in ("draft", "ordered")),
        received_total_amount=_quant2(
            sum((Decimal(str(p.total_amount)) for p in received_purs), Decimal("0.00"))
        ),
        total_paid_amount=_quant2(
            sum((Decimal(str(p.paid_amount)) for p in received_purs), Decimal("0.00"))
        ),
        total_due_amount=_quant2(
            sum((Decimal(str(p.due_amount)) for p in received_purs), Decimal("0.00"))
        ),
    )

    stmt = (
        select(Purchase)
        .join(Supplier, Supplier.id == Purchase.supplier_id)
        .where(Purchase.organization_id == org_id)
    )
    if ctx.allowed_branch_ids is not None:
        stmt = stmt.where(Purchase.branch_id.in_(ctx.allowed_branch_ids))
    if supplier_id:
        stmt = stmt.where(Purchase.supplier_id == supplier_id)
    if warehouse_id:
        stmt = stmt.where(Purchase.warehouse_id == warehouse_id)
    if status_filter:
        stmt = stmt.where(Purchase.status == status_filter)
    if search and search.strip():
        like_q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Purchase.reference_number.ilike(like_q),
                Supplier.company_name.ilike(like_q),
                Supplier.code.ilike(like_q),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    total_pages = max(1, math.ceil(total / page_size))
    rows = list(
        db.scalars(
            stmt.options(selectinload(Purchase.items))
            .order_by(Purchase.purchased_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedPurchasesResponse(
        purchases=_serialize_purchases(db, org_id, rows),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        summary=summary,
    )


@router.post("", response_model=PurchaseResponse, status_code=status.HTTP_201_CREATED)
def create_purchase(
    payload: CreatePurchaseRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("purchases.manage")),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    """Create either a Purchase Order (`mode='order'`) or a received Supplier Invoice (`mode='receipt'`)."""
    org_id = ctx.active_organization_id
    _ensure_branch_allowed(ctx, payload.branch_id)

    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    warehouse = db.scalar(
        select(Warehouse).where(
            Warehouse.id == payload.warehouse_id, Warehouse.organization_id == org_id
        )
    )
    if not warehouse:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    sup_q = select(Supplier).where(
        Supplier.id == payload.supplier_id, Supplier.organization_id == org_id
    )
    if db.get_bind().dialect.name == "postgresql":
        sup_q = sup_q.with_for_update()
    supplier = db.scalar(sup_q)
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    req_item_ids = {ln.item_id for ln in payload.items}
    items_by_id = {
        i.id: i
        for i in db.scalars(
            select(Item).where(Item.organization_id == org_id, Item.id.in_(req_item_ids))
        ).all()
    }
    if len(items_by_id) != len(req_item_ids):
        raise HTTPException(status_code=404, detail="One or more purchased items were not found")

    prepared_lines: list[tuple[Item, Decimal, Decimal, Decimal, Decimal, object | None]] = []
    subtotal = Decimal("0.00")
    total_tax = Decimal("0.00")

    for ln in payload.items:
        itm = items_by_id[ln.item_id]
        qty = _quant4(ln.quantity)
        ucost = _quant2(ln.unit_cost)
        line_net = _quant2(qty * ucost)
        tax_rate = _quant2(ln.tax_rate) if ln.tax_rate is not None else _quant2(itm.tax_rate)
        tax_amt = _quant2(line_net * tax_rate / Decimal("100"))
        line_tot = _quant2(line_net + tax_amt)
        subtotal = _quant2(subtotal + line_net)
        total_tax = _quant2(total_tax + tax_amt)
        prepared_lines.append((itm, qty, ucost, tax_amt, line_tot, ln.expiry_date))

    grand_total = _quant2(subtotal + total_tax)
    is_order = payload.mode == "order"

    if is_order:
        paid_amt = Decimal("0.00")
        due_amt = grand_total
        pur_status = "ordered"
    else:
        paid_amt = _quant2(payload.paid_amount)
        if paid_amt > grand_total:
            raise HTTPException(
                status_code=400,
                detail=f"Paid amount ({paid_amt}) cannot exceed purchase total ({grand_total})",
            )
        due_amt = _quant2(grand_total - paid_amt)
        if due_amt == Decimal("0.00"):
            pur_status = "paid"
        elif paid_amt > Decimal("0.00"):
            pur_status = "partially_paid"
        else:
            pur_status = "received"

    org = db.get(Organization, org_id)
    currency_code = org.default_currency_code if org else "DZD"
    ref_no = _next_purchase_reference(db, org_id, is_order=is_order)

    purchase = Purchase(
        organization_id=org_id,
        branch_id=branch.id,
        warehouse_id=warehouse.id,
        supplier_id=supplier.id,
        reference_number=ref_no,
        status=pur_status,
        subtotal_amount=subtotal,
        tax_amount=total_tax,
        total_amount=grand_total,
        paid_amount=paid_amt,
        due_amount=due_amt,
        currency_code=currency_code,
        created_by_id=ctx.user.id,
    )
    db.add(purchase)
    db.flush()

    for itm, qty, ucost, tax_amt, line_tot, _exp in prepared_lines:
        db.add(
            PurchaseItem(
                purchase_id=purchase.id,
                item_id=itm.id,
                quantity=qty,
                unit_cost=ucost,
                tax_amount=tax_amt,
                line_total=line_tot,
            )
        )

    if not is_order:
        _receive_purchase_lines_into_stock(
            db,
            org_id=org_id,
            warehouse=warehouse,
            reference_number=ref_no,
            purchase_id=purchase.id,
            actor_user_id=ctx.user.id,
            lines_with_items=[(itm, qty, ucost, exp) for itm, qty, ucost, _tx, _lt, exp in prepared_lines],
        )
        if paid_amt > Decimal("0.00"):
            _record_purchase_outbound_payment(
                db,
                org_id=org_id,
                branch_id=branch.id,
                supplier_id=supplier.id,
                purchase=purchase,
                amount=paid_amt,
                payment_method=payload.payment_method,
                cash_session_id=payload.cash_session_id,
                reference_note=payload.reference_note,
                actor_user_id=ctx.user.id,
            )
        if due_amt > Decimal("0.00"):
            supplier.current_balance = _quant2(Decimal(str(supplier.current_balance)) + due_amt)

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="purchases.ordered" if is_order else "purchases.received",
            entity_type="purchase",
            entity_id=purchase.id,
            after_json={
                "reference_number": ref_no,
                "status": pur_status,
                "supplier": supplier.code,
                "warehouse": warehouse.code,
                "total_amount": str(grand_total),
                "paid_amount": str(paid_amt),
                "due_amount": str(due_amt),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()

    hydrated = db.scalar(
        select(Purchase).options(selectinload(Purchase.items)).where(Purchase.id == purchase.id)
    )
    assert hydrated is not None
    return _serialize_purchases(db, org_id, [hydrated])[0]


@router.post("/{purchase_id}/receive", response_model=PurchaseResponse)
def receive_purchase_order(
    purchase_id: str,
    payload: ReceivePurchaseOrderRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("purchases.manage")),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    """Convert a pending Purchase Order (`ordered`/`draft`) into a received Supplier Invoice, incrementing stock & supplier debt."""
    org_id = ctx.active_organization_id
    purchase = db.scalar(
        select(Purchase)
        .options(selectinload(Purchase.items))
        .where(Purchase.id == purchase_id, Purchase.organization_id == org_id)
    )
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    _ensure_branch_allowed(ctx, purchase.branch_id)

    if purchase.status not in ("draft", "ordered"):
        raise HTTPException(
            status_code=400,
            detail=f"Purchase '{purchase.reference_number}' is already '{purchase.status}'",
        )

    wh_id = payload.warehouse_id or purchase.warehouse_id
    if not wh_id:
        raise HTTPException(status_code=400, detail="A target warehouse is required to receive goods")
    warehouse = db.scalar(
        select(Warehouse).where(Warehouse.id == wh_id, Warehouse.organization_id == org_id)
    )
    if not warehouse:
        raise HTTPException(status_code=404, detail="Warehouse not found")

    sup_q = select(Supplier).where(
        Supplier.id == purchase.supplier_id, Supplier.organization_id == org_id
    )
    if db.get_bind().dialect.name == "postgresql":
        sup_q = sup_q.with_for_update()
    supplier = db.scalar(sup_q)
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    grand_total = _quant2(purchase.total_amount)
    paid_amt = _quant2(payload.paid_amount)
    if paid_amt > grand_total:
        raise HTTPException(status_code=400, detail="Paid amount cannot exceed purchase total")
    due_amt = _quant2(grand_total - paid_amt)

    item_ids = {ln.item_id for ln in purchase.items}
    items_map = {
        i.id: i
        for i in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()
    }
    _receive_purchase_lines_into_stock(
        db,
        org_id=org_id,
        warehouse=warehouse,
        reference_number=purchase.reference_number,
        purchase_id=purchase.id,
        actor_user_id=ctx.user.id,
        lines_with_items=[
            (items_map[ln.item_id], _quant4(ln.quantity), _quant2(ln.unit_cost), None)
            for ln in purchase.items
            if ln.item_id in items_map
        ],
    )

    purchase.warehouse_id = warehouse.id
    purchase.paid_amount = paid_amt
    purchase.due_amount = due_amt
    purchase.status = (
        "paid"
        if due_amt == Decimal("0.00")
        else "partially_paid"
        if paid_amt > Decimal("0.00")
        else "received"
    )

    if paid_amt > Decimal("0.00"):
        _record_purchase_outbound_payment(
            db,
            org_id=org_id,
            branch_id=purchase.branch_id,
            supplier_id=supplier.id,
            purchase=purchase,
            amount=paid_amt,
            payment_method=payload.payment_method,
            cash_session_id=payload.cash_session_id,
            reference_note=payload.reference_note,
            actor_user_id=ctx.user.id,
        )
    if due_amt > Decimal("0.00"):
        supplier.current_balance = _quant2(Decimal(str(supplier.current_balance)) + due_amt)

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=purchase.branch_id,
            user_id=ctx.user.id,
            action="purchases.order_received",
            entity_type="purchase",
            entity_id=purchase.id,
            after_json={
                "reference_number": purchase.reference_number,
                "status": purchase.status,
                "warehouse": warehouse.code,
                "paid_amount": str(paid_amt),
                "due_amount": str(due_amt),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(purchase)
    return _serialize_purchases(db, org_id, [purchase])[0]


@router.post("/{purchase_id}/payments", response_model=PurchaseResponse)
def add_purchase_payment(
    purchase_id: str,
    payload: PurchasePaymentInput,
    request: Request,
    ctx: AuthContext = Depends(require_permission("purchases.manage")),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    """Record a partial or full payment against a received Supplier Invoice, reducing supplier payable debt."""
    org_id = ctx.active_organization_id
    is_pg = db.get_bind().dialect.name == "postgresql"
    pur_q = (
        select(Purchase)
        .options(selectinload(Purchase.items))
        .where(Purchase.id == purchase_id, Purchase.organization_id == org_id)
    )
    if is_pg:
        pur_q = pur_q.with_for_update()
    purchase = db.scalar(pur_q)
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    _ensure_branch_allowed(ctx, purchase.branch_id)

    if purchase.status not in ("received", "partially_paid"):
        raise HTTPException(
            status_code=400,
            detail=f"Purchase in status '{purchase.status}' does not accept payments",
        )

    amt = _quant2(payload.amount)
    cur_due = _quant2(purchase.due_amount)
    if amt > cur_due:
        raise HTTPException(
            status_code=400,
            detail=f"Payment amount ({amt}) exceeds remaining purchase balance ({cur_due})",
        )

    sup_q = select(Supplier).where(
        Supplier.id == purchase.supplier_id, Supplier.organization_id == org_id
    )
    if is_pg:
        sup_q = sup_q.with_for_update()
    supplier = db.scalar(sup_q)
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    purchase.paid_amount = _quant2(Decimal(str(purchase.paid_amount)) + amt)
    purchase.due_amount = _quant2(cur_due - amt)
    purchase.status = "paid" if purchase.due_amount == Decimal("0.00") else "partially_paid"
    supplier.current_balance = _quant2(Decimal(str(supplier.current_balance)) - amt)

    _record_purchase_outbound_payment(
        db,
        org_id=org_id,
        branch_id=purchase.branch_id,
        supplier_id=supplier.id,
        purchase=purchase,
        amount=amt,
        payment_method=payload.payment_method,
        cash_session_id=payload.cash_session_id,
        reference_note=payload.reference_note,
        actor_user_id=ctx.user.id,
    )

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=purchase.branch_id,
            user_id=ctx.user.id,
            action="purchases.payment_recorded",
            entity_type="purchase",
            entity_id=purchase.id,
            after_json={
                "reference_number": purchase.reference_number,
                "amount": str(amt),
                "due_after": str(purchase.due_amount),
                "status": purchase.status,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(purchase)
    return _serialize_purchases(db, org_id, [purchase])[0]


@router.post("/{purchase_id}/return", response_model=PurchaseResponse)
def return_purchase(
    purchase_id: str,
    payload: PurchaseReturnRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("purchases.manage")),
    db: Session = Depends(get_db),
) -> PurchaseResponse:
    """Return a received purchase to the supplier: deduct warehouse stock, reverse unpaid supplier debt, and record supplier refund."""
    org_id = ctx.active_organization_id
    is_pg = db.get_bind().dialect.name == "postgresql"
    pur_q = (
        select(Purchase)
        .options(selectinload(Purchase.items))
        .where(Purchase.id == purchase_id, Purchase.organization_id == org_id)
    )
    if is_pg:
        pur_q = pur_q.with_for_update()
    purchase = db.scalar(pur_q)
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    _ensure_branch_allowed(ctx, purchase.branch_id)

    if purchase.status not in ("received", "partially_paid", "paid"):
        raise HTTPException(
            status_code=400,
            detail=f"Only received/paid purchases can be returned (current status: '{purchase.status}')",
        )
    if not purchase.warehouse_id:
        raise HTTPException(status_code=400, detail="Purchase has no receiving warehouse")

    sup_q = select(Supplier).where(
        Supplier.id == purchase.supplier_id, Supplier.organization_id == org_id
    )
    if is_pg:
        sup_q = sup_q.with_for_update()
    supplier = db.scalar(sup_q)
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    item_ids = {ln.item_id for ln in purchase.items}
    items_map = {
        i.id: i for i in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()
    }

    # Aggregate tracked physical quantities by item_id in sorted order
    qty_by_item: dict[str, tuple[Decimal, Decimal]] = {}
    for ln in purchase.items:
        itm = items_map.get(ln.item_id)
        if itm and itm.track_inventory and itm.item_type not in ("service", "non_stock"):
            prev_q, _ = qty_by_item.get(itm.id, (Decimal("0.0000"), _quant4(ln.unit_cost)))
            qty_by_item[itm.id] = (_quant4(prev_q + _quant4(ln.quantity)), _quant4(ln.unit_cost))

    for iid in sorted(qty_by_item.keys()):
        ret_qty, ucost = qty_by_item[iid]
        inv_q = select(Inventory).where(
            Inventory.organization_id == org_id,
            Inventory.warehouse_id == purchase.warehouse_id,
            Inventory.item_id == iid,
        )
        if is_pg:
            inv_q = inv_q.with_for_update()
        inv = db.scalar(inv_q)
        avail = _quant4(inv.quantity_on_hand) if inv else Decimal("0.0000")
        if not inv or avail < ret_qty:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot return '{items_map[iid].sku}': warehouse stock ({avail}) is less than return quantity ({ret_qty})",
            )
        new_qty = _quant4(avail - ret_qty)
        inv.quantity_on_hand = new_qty
        db.add(
            StockMovement(
                organization_id=org_id,
                warehouse_id=purchase.warehouse_id,
                item_id=iid,
                movement_type="return",
                quantity_delta=_quant4(-ret_qty),
                balance_after=new_qty,
                unit_cost=ucost,
                reference_type="purchase_return",
                reference_id=purchase.id,
                notes=f"Purchase return {purchase.reference_number}: {payload.reason.strip()}",
                created_by_id=ctx.user.id,
            )
        )

    prev_due = _quant2(purchase.due_amount)
    prev_paid = _quant2(purchase.paid_amount)
    prev_status = purchase.status

    # Reverse unpaid payable debt on supplier
    if prev_due > Decimal("0.00"):
        supplier.current_balance = _quant2(Decimal(str(supplier.current_balance)) - prev_due)

    # Record inbound refund from supplier if any portion had already been paid
    if prev_paid > Decimal("0.00"):
        target_session: CashSession | None = None
        if payload.cash_session_id:
            target_session = db.scalar(
                select(CashSession).where(
                    CashSession.id == payload.cash_session_id,
                    CashSession.organization_id == org_id,
                    CashSession.status == "open",
                )
            )
        r_note = f"Supplier refund for {purchase.reference_number}: {payload.reason.strip()}"
        db.add(
            Payment(
                organization_id=org_id,
                branch_id=purchase.branch_id,
                direction="inbound",
                payment_method=payload.refund_method,
                amount=prev_paid,
                currency_code=purchase.currency_code,
                supplier_id=supplier.id,
                purchase_id=purchase.id,
                cash_session_id=target_session.id if target_session else None,
                reference_note=r_note,
                created_by_id=ctx.user.id,
            )
        )
        if target_session and payload.refund_method == "cash":
            db.add(
                CashTransaction(
                    organization_id=org_id,
                    cash_session_id=target_session.id,
                    transaction_type="inflow",
                    amount=prev_paid,
                    reference_type="purchase_refund",
                    reference_id=purchase.id,
                    description=r_note,
                    created_by_id=ctx.user.id,
                )
            )
            target_session.expected_closing_balance = _quant2(
                Decimal(str(target_session.expected_closing_balance)) + prev_paid
            )
            reg = db.get(CashRegister, target_session.cash_register_id)
            if reg:
                reg.current_balance = _quant2(Decimal(str(reg.current_balance)) + prev_paid)

    purchase.status = "returned"
    purchase.due_amount = Decimal("0.00")

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=purchase.branch_id,
            user_id=ctx.user.id,
            action="purchases.returned",
            entity_type="purchase",
            entity_id=purchase.id,
            before_json={"status": prev_status, "due_amount": str(prev_due)},
            after_json={
                "reference_number": purchase.reference_number,
                "status": "returned",
                "reason": payload.reason.strip(),
                "refunded_paid": str(prev_paid),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(purchase)
    return _serialize_purchases(db, org_id, [purchase])[0]


@router.get("/{purchase_id}/pdf")
def export_purchase_pdf(
    purchase_id: str,
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("purchases.manage")),
    db: Session = Depends(get_db),
) -> Response:
    """Export an offline A4 Purchase Order / Supplier Invoice / Purchase Return PDF in Arabic (RTL), French, or English."""
    org_id = ctx.active_organization_id
    purchase = db.scalar(
        select(Purchase)
        .options(selectinload(Purchase.items))
        .where(Purchase.id == purchase_id, Purchase.organization_id == org_id)
    )
    if not purchase:
        raise HTTPException(status_code=404, detail="Purchase not found")
    _ensure_branch_allowed(ctx, purchase.branch_id)

    org = db.get(Organization, org_id)
    branch = db.get(Branch, purchase.branch_id)
    warehouse = db.get(Warehouse, purchase.warehouse_id) if purchase.warehouse_id else None
    supplier = db.get(Supplier, purchase.supplier_id)
    operator = db.get(User, purchase.created_by_id)

    item_ids = {ln.item_id for ln in purchase.items}
    items_map = {
        i.id: i for i in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()
    }

    def _loc(obj: object | None, fallback: str = "—") -> str:
        if not obj:
            return fallback
        return getattr(obj, f"name_{language}", fallback)

    pdf_bytes = render_purchase_document_pdf(
        PurchasePdfData(
            org_name=_loc(org, "SMART GESTION"),
            org_tax_id=org.tax_id if org else None,
            branch_name=_loc(branch),
            warehouse_name=f"{_loc(warehouse)} ({warehouse.code})" if warehouse else "—",
            supplier_name=supplier.company_name if supplier else "—",
            supplier_code=supplier.code if supplier else "",
            reference_number=purchase.reference_number,
            status=purchase.status,
            purchased_at=purchase.purchased_at,
            operator_name=operator.full_name if operator else "—",
            currency_symbol="دج" if language == "ar" else "DZD",
            subtotal_amount=_quant2(purchase.subtotal_amount),
            tax_amount=_quant2(purchase.tax_amount),
            total_amount=_quant2(purchase.total_amount),
            paid_amount=_quant2(purchase.paid_amount),
            due_amount=_quant2(purchase.due_amount),
            lines=[
                PurchasePdfLine(
                    name=_loc(items_map.get(ln.item_id), "Item"),
                    sku=items_map[ln.item_id].sku if ln.item_id in items_map else "",
                    quantity=_quant4(ln.quantity),
                    unit_cost=_quant2(ln.unit_cost),
                    tax_amount=_quant2(ln.tax_amount),
                    line_total=_quant2(ln.line_total),
                )
                for ln in purchase.items
            ],
        ),
        language=language,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{purchase.reference_number}-{language}.pdf"'
        },
    )
