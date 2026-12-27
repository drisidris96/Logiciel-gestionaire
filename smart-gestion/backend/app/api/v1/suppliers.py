"""Phase 5 Supplier Management router: Profiles, Balances, Purchase/Payment History, Debt Settlements, Account Statements, and Statement PDF export."""


from __future__ import annotations
from datetime import datetime
from decimal import Decimal
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    CashRegister,
    CashSession,
    CashTransaction,
    Organization,
    Payment,
    Purchase,
    Supplier,
)
from app.schemas.supply_chain import (
    DocumentLanguageLiteral,
    PaginatedSuppliersResponse,
    SupplierCreateRequest,
    SupplierPaymentRequest,
    SupplierPaymentResponse,
    SupplierResponse,
    SuppliersSummaryStats,
    SupplierStatementEntry,
    SupplierStatementResponse,
    SupplierUpdateRequest,
)
from app.services.document_templates import load_template
from app.services.supply_chain_pdf import StatementPdfRow, render_supplier_statement_pdf


router = APIRouter(tags=["Suppliers"])
ALGIERS_TZ = ZoneInfo("Africa/Algiers")


def _quant2(val: Decimal | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ensure_branch_allowed(ctx: AuthContext, branch_id: str) -> None:
    if ctx.allowed_branch_ids is not None and branch_id not in ctx.allowed_branch_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this branch",
        )


def _next_supplier_code(db: Session, org_id: str) -> str:
    if db.get_bind().dialect.name == "postgresql":
        db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    existing = db.scalars(
        select(Supplier.code).where(
            Supplier.organization_id == org_id,
            Supplier.code.like("SUP-%"),
        )
    ).all()
    max_seq = 0
    for code in existing:
        tail = code[4:]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    return f"SUP-{max_seq + 1:03d}"


def serialize_suppliers_batch(db: Session, org_id: str, suppliers: list[Supplier]) -> list[SupplierResponse]:
    if not suppliers:
        return []
    sup_ids = [s.id for s in suppliers]

    # Aggregate active received/paid/partially_paid purchases per supplier
    pur_rows = db.execute(
        select(
            Purchase.supplier_id,
            func.count(Purchase.id),
            func.coalesce(func.sum(Purchase.total_amount), Decimal("0.00")),
        )
        .where(
            Purchase.organization_id == org_id,
            Purchase.supplier_id.in_(sup_ids),
            Purchase.status.in_(("received", "partially_paid", "paid")),
        )
        .group_by(Purchase.supplier_id)
    ).all()
    pur_map = {sid: (int(cnt), _quant2(tot)) for sid, cnt, tot in pur_rows}

    pay_rows = db.execute(
        select(
            Payment.supplier_id,
            func.coalesce(func.sum(Payment.amount), Decimal("0.00")),
        )
        .where(
            Payment.organization_id == org_id,
            Payment.supplier_id.in_(sup_ids),
            Payment.direction == "outbound",
        )
        .group_by(Payment.supplier_id)
    ).all()
    pay_map = {sid: _quant2(tot) for sid, tot in pay_rows}

    out: list[SupplierResponse] = []
    for s in suppliers:
        cnt, tot_pur = pur_map.get(s.id, (0, Decimal("0.00")))
        tot_paid = pay_map.get(s.id, Decimal("0.00"))
        out.append(
            SupplierResponse(
                id=s.id,
                organization_id=s.organization_id,
                code=s.code,
                company_name=s.company_name,
                contact_name=s.contact_name,
                phone=s.phone,
                email=s.email,
                address=s.address,
                tax_id=s.tax_id,
                opening_balance=_quant2(s.opening_balance),
                current_balance=_quant2(s.current_balance),
                total_purchased=tot_pur,
                total_paid=tot_paid,
                purchase_count=cnt,
                notes=s.notes,
                is_archived=s.is_archived,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
        )
    return out


@router.get("/suppliers", response_model=PaginatedSuppliersResponse)
def list_suppliers(
    search: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    only_with_debt: bool = Query(default=False),
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> PaginatedSuppliersResponse:
    """List suppliers with payable balances, purchase totals, and summary debt statistics."""
    org_id = ctx.active_organization_id

    all_sups = db.scalars(select(Supplier).where(Supplier.organization_id == org_id)).all()
    summary = SuppliersSummaryStats(
        total_suppliers=len(all_sups),
        active_suppliers=sum(1 for s in all_sups if not s.is_archived),
        suppliers_with_debt=sum(1 for s in all_sups if Decimal(str(s.current_balance)) > 0),
        total_payable_debt=_quant2(
            sum((Decimal(str(s.current_balance)) for s in all_sups), Decimal("0.00"))
        ),
    )

    stmt = select(Supplier).where(Supplier.organization_id == org_id)
    if not include_archived:
        stmt = stmt.where(Supplier.is_archived.is_(False))
    if only_with_debt:
        stmt = stmt.where(Supplier.current_balance > Decimal("0.00"))
    if search and search.strip():
        like_q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Supplier.company_name.ilike(like_q),
                Supplier.code.ilike(like_q),
                Supplier.contact_name.ilike(like_q),
                Supplier.phone.ilike(like_q),
            )
        )

    rows = list(db.scalars(stmt.order_by(Supplier.company_name.asc())).all())
    return PaginatedSuppliersResponse(
        suppliers=serialize_suppliers_batch(db, org_id, rows),
        total=len(rows),
        summary=summary,
    )


@router.post("/suppliers", response_model=SupplierResponse, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> SupplierResponse:
    """Create a new supplier profile with optional opening payable balance."""
    org_id = ctx.active_organization_id
    clean_code = (
        payload.code.strip().upper()
        if payload.code and payload.code.strip()
        else _next_supplier_code(db, org_id)
    )
    dup = db.scalar(
        select(Supplier).where(Supplier.organization_id == org_id, Supplier.code == clean_code)
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Supplier code '{clean_code}' already exists in this organization",
        )

    opening = _quant2(payload.opening_balance)
    sup = Supplier(
        organization_id=org_id,
        code=clean_code,
        company_name=payload.company_name.strip(),
        contact_name=payload.contact_name.strip() if payload.contact_name else None,
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        address=payload.address.strip() if payload.address else None,
        tax_id=payload.tax_id.strip() if payload.tax_id else None,
        opening_balance=opening,
        current_balance=opening,
        notes=payload.notes.strip() if payload.notes else None,
        is_archived=False,
    )
    db.add(sup)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="suppliers.created",
            entity_type="supplier",
            entity_id=sup.id,
            after_json={
                "code": sup.code,
                "company_name": sup.company_name,
                "opening_balance": str(opening),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(sup)
    return serialize_suppliers_batch(db, org_id, [sup])[0]


@router.post("/suppliers/{supplier_id}/update", response_model=SupplierResponse)
def update_supplier(
    supplier_id: str,
    payload: SupplierUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> SupplierResponse:
    """Update supplier contact details, tax ID, notes, or archive status."""
    org_id = ctx.active_organization_id
    sup = db.scalar(
        select(Supplier).where(Supplier.id == supplier_id, Supplier.organization_id == org_id)
    )
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")

    before = {"company_name": sup.company_name, "is_archived": sup.is_archived}
    sup.company_name = payload.company_name.strip()
    sup.contact_name = payload.contact_name.strip() if payload.contact_name else None
    sup.phone = payload.phone.strip() if payload.phone else None
    sup.email = payload.email.strip() if payload.email else None
    sup.address = payload.address.strip() if payload.address else None
    sup.tax_id = payload.tax_id.strip() if payload.tax_id else None
    sup.notes = payload.notes.strip() if payload.notes else None
    sup.is_archived = payload.is_archived

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="suppliers.updated",
            entity_type="supplier",
            entity_id=sup.id,
            before_json=before,
            after_json={"company_name": sup.company_name, "is_archived": sup.is_archived},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(sup)
    return serialize_suppliers_batch(db, org_id, [sup])[0]


@router.post("/suppliers/{supplier_id}/payments", response_model=SupplierPaymentResponse)
def record_supplier_payment(
    supplier_id: str,
    payload: SupplierPaymentRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> SupplierPaymentResponse:
    """Record an outbound payment to a supplier (general account settlement or linked purchase settlement)."""
    org_id = ctx.active_organization_id
    _ensure_branch_allowed(ctx, payload.branch_id)

    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    sup_q = select(Supplier).where(Supplier.id == supplier_id, Supplier.organization_id == org_id)
    if db.get_bind().dialect.name == "postgresql":
        sup_q = sup_q.with_for_update()
    sup = db.scalar(sup_q)
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")

    amt = _quant2(payload.amount)
    linked_purchase: Purchase | None = None
    if payload.purchase_id:
        pur_q = select(Purchase).where(
            Purchase.id == payload.purchase_id,
            Purchase.organization_id == org_id,
            Purchase.supplier_id == sup.id,
        )
        if db.get_bind().dialect.name == "postgresql":
            pur_q = pur_q.with_for_update()
        linked_purchase = db.scalar(pur_q)
        if not linked_purchase:
            raise HTTPException(status_code=404, detail="Linked purchase invoice not found")
        if linked_purchase.status not in ("received", "partially_paid"):
            raise HTTPException(
                status_code=400,
                detail=f"Cannot pay purchase in status '{linked_purchase.status}'",
            )
        cur_due = _quant2(linked_purchase.due_amount)
        if amt > cur_due:
            raise HTTPException(
                status_code=400,
                detail=f"Payment amount ({amt}) exceeds remaining purchase due ({cur_due})",
            )
        linked_purchase.paid_amount = _quant2(Decimal(str(linked_purchase.paid_amount)) + amt)
        linked_purchase.due_amount = _quant2(cur_due - amt)
        linked_purchase.status = "paid" if linked_purchase.due_amount == Decimal("0.00") else "partially_paid"

    target_session: CashSession | None = None
    if payload.cash_session_id:
        target_session = db.scalar(
            select(CashSession).where(
                CashSession.id == payload.cash_session_id,
                CashSession.organization_id == org_id,
                CashSession.status == "open",
            )
        )
        if not target_session:
            raise HTTPException(status_code=400, detail="Selected cash session is not open")

    org = db.get(Organization, org_id)
    currency_code = org.default_currency_code if org else "DZD"
    prev_bal = _quant2(sup.current_balance)
    sup.current_balance = _quant2(prev_bal - amt)

    note = (
        payload.reference_note.strip()
        if payload.reference_note and payload.reference_note.strip()
        else (
            f"Supplier payment ({linked_purchase.reference_number})"
            if linked_purchase
            else f"Supplier account payment ({sup.code})"
        )
    )
    pay = Payment(
        organization_id=org_id,
        branch_id=branch.id,
        direction="outbound",
        payment_method=payload.payment_method,
        amount=amt,
        currency_code=currency_code,
        supplier_id=sup.id,
        purchase_id=linked_purchase.id if linked_purchase else None,
        cash_session_id=target_session.id if target_session else None,
        reference_note=note,
        created_by_id=ctx.user.id,
    )
    db.add(pay)
    db.flush()

    if target_session and payload.payment_method == "cash":
        db.add(
            CashTransaction(
                organization_id=org_id,
                cash_session_id=target_session.id,
                transaction_type="outflow",
                amount=amt,
                reference_type="supplier_payment",
                reference_id=pay.id,
                description=note,
                created_by_id=ctx.user.id,
            )
        )
        target_session.expected_closing_balance = _quant2(
            Decimal(str(target_session.expected_closing_balance)) - amt
        )
        reg = db.get(CashRegister, target_session.cash_register_id)
        if reg:
            reg.current_balance = _quant2(Decimal(str(reg.current_balance)) - amt)

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="suppliers.payment_recorded",
            entity_type="supplier",
            entity_id=sup.id,
            before_json={"current_balance": str(prev_bal)},
            after_json={
                "payment_id": pay.id,
                "amount": str(amt),
                "payment_method": payload.payment_method,
                "current_balance": str(sup.current_balance),
                "purchase_id": linked_purchase.id if linked_purchase else None,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(pay)

    return SupplierPaymentResponse(
        payment_id=pay.id,
        supplier_id=sup.id,
        purchase_id=linked_purchase.id if linked_purchase else None,
        amount=amt,
        payment_method=pay.payment_method,
        supplier_balance_after=_quant2(sup.current_balance),
        purchase_due_after=_quant2(linked_purchase.due_amount) if linked_purchase else None,
        purchase_status_after=linked_purchase.status if linked_purchase else None,
        paid_at=pay.paid_at,
    )


def _build_supplier_statement(
    db: Session, org_id: str, sup: Supplier
) -> SupplierStatementResponse:
    sup_resp = serialize_suppliers_batch(db, org_id, [sup])[0]
    opening = _quant2(sup.opening_balance)

    raw_events: list[tuple[datetime, str, str, str, Decimal, Decimal]] = []

    purchases = db.scalars(
        select(Purchase)
        .where(
            Purchase.organization_id == org_id,
            Purchase.supplier_id == sup.id,
            Purchase.status.in_(("received", "partially_paid", "paid", "returned")),
        )
        .order_by(Purchase.purchased_at.asc())
    ).all()
    for p in purchases:
        tot = _quant2(p.total_amount)
        raw_events.append(
            (
                p.purchased_at,
                "purchase_invoice",
                p.reference_number,
                f"Supplier Invoice ({p.reference_number})",
                tot,
                Decimal("0.00"),
            )
        )
        if p.status == "returned":
            ret_dt = p.updated_at or p.purchased_at
            raw_events.append(
                (
                    ret_dt,
                    "purchase_return",
                    f"RET-{p.reference_number}",
                    f"Purchase Return ({p.reference_number})",
                    Decimal("0.00"),
                    tot,
                )
            )

    payments = db.scalars(
        select(Payment)
        .where(
            Payment.organization_id == org_id,
            Payment.supplier_id == sup.id,
        )
        .order_by(Payment.paid_at.asc())
    ).all()
    for pay in payments:
        amt = _quant2(pay.amount)
        if pay.direction == "outbound":
            raw_events.append(
                (
                    pay.paid_at,
                    "payment",
                    f"PAY-{pay.id[:8].upper()}",
                    pay.reference_note or f"Payment ({pay.payment_method})",
                    Decimal("0.00"),
                    amt,
                )
            )
        else:
            # Inbound supplier refund after return reduces our credit (increases payable back toward 0)
            raw_events.append(
                (
                    pay.paid_at,
                    "payment",
                    f"RFD-{pay.id[:8].upper()}",
                    pay.reference_note or "Supplier refund received",
                    amt,
                    Decimal("0.00"),
                )
            )

    raw_events.sort(key=lambda e: e[0])

    entries: list[SupplierStatementEntry] = []
    running = opening
    tot_debit = Decimal("0.00")
    tot_credit = Decimal("0.00")

    if opening > Decimal("0.00"):
        entries.append(
            SupplierStatementEntry(
                entry_date=sup.created_at,
                entry_type="opening_balance",
                reference="OPEN",
                description="Opening Payable Balance",
                debit_amount=opening,
                credit_amount=Decimal("0.00"),
                running_balance=running,
            )
        )

    for dt, etype, ref, desc, deb, cred in raw_events:
        running = _quant2(running + deb - cred)
        tot_debit = _quant2(tot_debit + deb)
        tot_credit = _quant2(tot_credit + cred)
        entries.append(
            SupplierStatementEntry(
                entry_date=dt,
                entry_type=etype,  # type: ignore[arg-type]
                reference=ref,
                description=desc,
                debit_amount=deb,
                credit_amount=cred,
                running_balance=running,
            )
        )

    return SupplierStatementResponse(
        supplier=sup_resp,
        opening_balance=opening,
        total_debit=tot_debit,
        total_credit=tot_credit,
        closing_balance=_quant2(sup.current_balance),
        entries=entries,
    )


@router.get("/suppliers/{supplier_id}/statement", response_model=SupplierStatementResponse)
def get_supplier_statement(
    supplier_id: str,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> SupplierStatementResponse:
    """Return a chronological Supplier Account Statement with running payable balance."""
    org_id = ctx.active_organization_id
    sup = db.scalar(
        select(Supplier).where(Supplier.id == supplier_id, Supplier.organization_id == org_id)
    )
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")
    return _build_supplier_statement(db, org_id, sup)


@router.get("/suppliers/{supplier_id}/statement/pdf")
def export_supplier_statement_pdf(
    supplier_id: str,
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> Response:
    """Generate an offline A4 Supplier Account Statement PDF in Arabic (RTL), French, or English."""
    org_id = ctx.active_organization_id
    sup = db.scalar(
        select(Supplier).where(Supplier.id == supplier_id, Supplier.organization_id == org_id)
    )
    if not sup:
        raise HTTPException(status_code=404, detail="Supplier not found")

    stmt = _build_supplier_statement(db, org_id, sup)
    org = db.get(Organization, org_id)
    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    pdf_bytes = render_supplier_statement_pdf(
        template=load_template(db, org_id, "statement"),
        org_name=org_name,
        supplier_name=sup.company_name,
        supplier_code=sup.code,
        currency_symbol="دج" if language == "ar" else "DZD",
        opening_balance=stmt.opening_balance,
        total_debit=stmt.total_debit,
        total_credit=stmt.total_credit,
        closing_balance=stmt.closing_balance,
        rows=[
            StatementPdfRow(
                entry_date=e.entry_date,
                reference=e.reference,
                description=e.description,
                debit_amount=e.debit_amount,
                credit_amount=e.credit_amount,
                running_balance=e.running_balance,
            )
            for e in stmt.entries
        ],
        language=language,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="statement-{sup.code}-{language}.pdf"'
        },
    )
