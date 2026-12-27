"""Phase 6 Customer Management router: Profiles, Credit Limits, Attachments, Receivable Settlements, Account Statements, Receipt Vouchers, and PDF/Excel Exports."""


from __future__ import annotations
from datetime import datetime
from decimal import Decimal
import os
from pathlib import Path
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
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
    Customer,
    Document,
    Organization,
    Payment,
    Sale,
    Supplier,
    TravelFile,
    User,
)
from app.schemas.finance import (
    CustomerAttachmentResponse,
    CustomerCreateRequest,
    CustomerPaymentRequest,
    CustomerPaymentResponse,
    CustomerResponse,
    CustomersSummaryStats,
    CustomerStatementEntry,
    CustomerStatementResponse,
    CustomerUpdateRequest,
    DocumentLanguageLiteral,
    PaginatedCustomersResponse,
)
from app.services.document_templates import load_template
from app.services.finance_exports import (
    render_customer_statement_pdf,
    render_customer_statement_xlsx,
    render_voucher_pdf,
)


router = APIRouter(tags=["Customers"])

ATTACHMENTS_DIR = Path(__file__).resolve().parents[3] / "uploads" / "customer_attachments"


def _quant2(val: Decimal | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ensure_branch_allowed(ctx: AuthContext, branch_id: str) -> None:
    if ctx.allowed_branch_ids is not None and branch_id not in ctx.allowed_branch_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to operate on this branch",
        )


def _next_customer_code(db: Session, org_id: str) -> str:
    if db.get_bind().dialect.name == "postgresql":
        db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    existing = db.scalars(
        select(Customer.code).where(
            Customer.organization_id == org_id,
            Customer.code.like("CUS-%"),
        )
    ).all()
    max_seq = 0
    for code in existing:
        tail = code[4:]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    return f"CUS-{max_seq + 1:03d}"


def serialize_customers_batch(
    db: Session, org_id: str, customers: list[Customer]
) -> list[CustomerResponse]:
    if not customers:
        return []
    cust_ids = [c.id for c in customers]

    sale_rows = db.execute(
        select(
            Sale.customer_id,
            func.count(Sale.id),
            func.coalesce(func.sum(Sale.total_amount), Decimal("0.00")),
        )
        .where(
            Sale.organization_id == org_id,
            Sale.customer_id.in_(cust_ids),
            Sale.status.in_(("completed", "partially_paid", "credit")),
        )
        .group_by(Sale.customer_id)
    ).all()
    sale_map = {cid: (int(cnt), _quant2(tot)) for cid, cnt, tot in sale_rows if cid}

    pay_rows = db.execute(
        select(
            Payment.customer_id,
            func.coalesce(func.sum(Payment.amount), Decimal("0.00")),
        )
        .where(
            Payment.organization_id == org_id,
            Payment.customer_id.in_(cust_ids),
            Payment.direction == "inbound",
        )
        .group_by(Payment.customer_id)
    ).all()
    pay_map = {cid: _quant2(tot) for cid, tot in pay_rows if cid}

    att_rows = db.execute(
        select(Document.reference_id, func.count(Document.id))
        .where(
            Document.organization_id == org_id,
            Document.document_type == "customer_attachment",
            Document.reference_id.in_(cust_ids),
        )
        .group_by(Document.reference_id)
    ).all()
    att_map = {cid: int(cnt) for cid, cnt in att_rows if cid}

    out: list[CustomerResponse] = []
    for c in customers:
        cnt, tot_s = sale_map.get(c.id, (0, Decimal("0.00")))
        tot_p = pay_map.get(c.id, Decimal("0.00"))
        out.append(
            CustomerResponse(
                id=c.id,
                organization_id=c.organization_id,
                code=c.code,
                full_name=c.full_name,
                phone=c.phone,
                email=c.email,
                address=c.address,
                national_id_number=c.national_id_number,
                category=c.category,
                opening_balance=_quant2(c.opening_balance),
                current_balance=_quant2(c.current_balance),
                credit_limit=_quant2(c.credit_limit),
                total_sales=tot_s,
                total_paid=tot_p,
                sales_count=cnt,
                attachments_count=att_map.get(c.id, 0),
                notes=c.notes,
                is_archived=c.is_archived,
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
        )
    return out


@router.get("/customers", response_model=PaginatedCustomersResponse)
def list_customers(
    search: str | None = Query(default=None),
    category: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    only_with_debt: bool = Query(default=False),
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> PaginatedCustomersResponse:
    """List customer profiles with receivable balances, credit limits, and summary KPIs."""
    org_id = ctx.active_organization_id
    all_custs = list(
        db.scalars(select(Customer).where(Customer.organization_id == org_id)).all()
    )
    summary = CustomersSummaryStats(
        total_customers=len(all_custs),
        active_customers=sum(1 for c in all_custs if not c.is_archived),
        customers_with_debt=sum(1 for c in all_custs if Decimal(str(c.current_balance)) > 0),
        over_limit_count=sum(
            1
            for c in all_custs
            if Decimal(str(c.credit_limit)) > 0
            and Decimal(str(c.current_balance)) > Decimal(str(c.credit_limit))
        ),
        total_receivable_debt=_quant2(
            sum((Decimal(str(c.current_balance)) for c in all_custs), Decimal("0.00"))
        ),
    )

    stmt = select(Customer).where(Customer.organization_id == org_id)
    if not include_archived:
        stmt = stmt.where(Customer.is_archived.is_(False))
    if category:
        stmt = stmt.where(Customer.category == category)
    if only_with_debt:
        stmt = stmt.where(Customer.current_balance > Decimal("0.00"))
    if search and search.strip():
        like_q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Customer.full_name.ilike(like_q),
                Customer.code.ilike(like_q),
                Customer.phone.ilike(like_q),
                Customer.email.ilike(like_q),
                Customer.national_id_number.ilike(like_q),
            )
        )

    rows = list(db.scalars(stmt.order_by(Customer.full_name.asc())).all())
    return PaginatedCustomersResponse(
        customers=serialize_customers_batch(db, org_id, rows),
        total=len(rows),
        summary=summary,
    )


@router.post("/customers", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> CustomerResponse:
    """Create a customer profile with opening receivable balance and credit limit."""
    org_id = ctx.active_organization_id
    clean_code = (
        payload.code.strip().upper()
        if payload.code and payload.code.strip()
        else _next_customer_code(db, org_id)
    )
    dup = db.scalar(
        select(Customer).where(Customer.organization_id == org_id, Customer.code == clean_code)
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Customer code '{clean_code}' already exists",
        )

    opening = _quant2(payload.opening_balance)
    limit = _quant2(payload.credit_limit)
    cust = Customer(
        organization_id=org_id,
        code=clean_code,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip() if payload.phone else None,
        email=payload.email.strip() if payload.email else None,
        address=payload.address.strip() if payload.address else None,
        national_id_number=(
            payload.national_id_number.strip() if payload.national_id_number else None
        ),
        category=payload.category.strip() or "regular",
        opening_balance=opening,
        current_balance=opening,
        credit_limit=limit,
        notes=payload.notes.strip() if payload.notes else None,
        is_archived=False,
    )
    db.add(cust)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="customers.created",
            entity_type="customer",
            entity_id=cust.id,
            after_json={
                "code": cust.code,
                "full_name": cust.full_name,
                "opening_balance": str(opening),
                "credit_limit": str(limit),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(cust)
    return serialize_customers_batch(db, org_id, [cust])[0]


@router.post("/customers/{customer_id}/update", response_model=CustomerResponse)
def update_customer(
    customer_id: str,
    payload: CustomerUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> CustomerResponse:
    """Update customer details, credit limit, category, notes, or archive flag."""
    org_id = ctx.active_organization_id
    cust = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.organization_id == org_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    before = {
        "full_name": cust.full_name,
        "credit_limit": str(_quant2(cust.credit_limit)),
        "is_archived": cust.is_archived,
    }
    cust.full_name = payload.full_name.strip()
    cust.phone = payload.phone.strip() if payload.phone else None
    cust.email = payload.email.strip() if payload.email else None
    cust.address = payload.address.strip() if payload.address else None
    cust.national_id_number = (
        payload.national_id_number.strip() if payload.national_id_number else None
    )
    cust.category = payload.category.strip() or "regular"
    cust.credit_limit = _quant2(payload.credit_limit)
    cust.notes = payload.notes.strip() if payload.notes else None
    cust.is_archived = payload.is_archived

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="customers.updated",
            entity_type="customer",
            entity_id=cust.id,
            before_json=before,
            after_json={
                "full_name": cust.full_name,
                "credit_limit": str(cust.credit_limit),
                "is_archived": cust.is_archived,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(cust)
    return serialize_customers_batch(db, org_id, [cust])[0]


@router.post("/customers/{customer_id}/payments", response_model=CustomerPaymentResponse)
def record_customer_payment(
    customer_id: str,
    payload: CustomerPaymentRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> CustomerPaymentResponse:
    """Record an inbound payment receipt from a customer, reducing customer debt and optionally settling a credit sale."""
    org_id = ctx.active_organization_id
    _ensure_branch_allowed(ctx, payload.branch_id)
    is_pg = db.get_bind().dialect.name == "postgresql"

    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    cust_q = select(Customer).where(Customer.id == customer_id, Customer.organization_id == org_id)
    if is_pg:
        cust_q = cust_q.with_for_update()
    cust = db.scalar(cust_q)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    amt = _quant2(payload.amount)
    linked_sale: Sale | None = None
    if payload.sale_id:
        sale_q = select(Sale).where(
            Sale.id == payload.sale_id,
            Sale.organization_id == org_id,
            Sale.customer_id == cust.id,
        )
        if is_pg:
            sale_q = sale_q.with_for_update()
        linked_sale = db.scalar(sale_q)
        if not linked_sale:
            raise HTTPException(status_code=404, detail="Linked sale invoice not found")
        if linked_sale.status not in ("partially_paid", "credit"):
            raise HTTPException(
                status_code=400,
                detail=f"Cannot collect debt payment on sale in status '{linked_sale.status}'",
            )
        cur_due = _quant2(linked_sale.due_amount)
        if amt > cur_due:
            raise HTTPException(
                status_code=400,
                detail=f"Payment amount ({amt}) exceeds remaining sale balance ({cur_due})",
            )
        linked_sale.paid_amount = _quant2(Decimal(str(linked_sale.paid_amount)) + amt)
        linked_sale.due_amount = _quant2(cur_due - amt)
        linked_sale.status = (
            "completed" if linked_sale.due_amount == Decimal("0.00") else "partially_paid"
        )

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
    prev_bal = _quant2(cust.current_balance)
    cust.current_balance = _quant2(prev_bal - amt)

    note = (
        payload.reference_note.strip()
        if payload.reference_note and payload.reference_note.strip()
        else (
            f"Customer receipt ({linked_sale.invoice_number})"
            if linked_sale
            else f"Customer account receipt ({cust.code})"
        )
    )
    pay = Payment(
        organization_id=org_id,
        branch_id=branch.id,
        direction="inbound",
        payment_method=payload.payment_method,
        amount=amt,
        currency_code=currency_code,
        customer_id=cust.id,
        sale_id=linked_sale.id if linked_sale else None,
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
                transaction_type="inflow",
                amount=amt,
                reference_type="customer_payment",
                reference_id=pay.id,
                description=note,
                created_by_id=ctx.user.id,
            )
        )
        target_session.expected_closing_balance = _quant2(
            Decimal(str(target_session.expected_closing_balance)) + amt
        )
        reg = db.get(CashRegister, target_session.cash_register_id)
        if reg:
            reg.current_balance = _quant2(Decimal(str(reg.current_balance)) + amt)

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="customers.payment_received",
            entity_type="customer",
            entity_id=cust.id,
            before_json={"current_balance": str(prev_bal)},
            after_json={
                "payment_id": pay.id,
                "amount": str(amt),
                "payment_method": payload.payment_method,
                "current_balance": str(cust.current_balance),
                "sale_id": linked_sale.id if linked_sale else None,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(pay)

    return CustomerPaymentResponse(
        payment_id=pay.id,
        customer_id=cust.id,
        sale_id=linked_sale.id if linked_sale else None,
        amount=amt,
        payment_method=pay.payment_method,
        customer_balance_after=_quant2(cust.current_balance),
        sale_due_after=_quant2(linked_sale.due_amount) if linked_sale else None,
        sale_status_after=linked_sale.status if linked_sale else None,
        paid_at=pay.paid_at,
    )


def _list_customer_attachments(
    db: Session, org_id: str, customer_id: str
) -> list[CustomerAttachmentResponse]:
    docs = db.scalars(
        select(Document)
        .where(
            Document.organization_id == org_id,
            Document.document_type == "customer_attachment",
            Document.reference_id == customer_id,
        )
        .order_by(Document.created_at.desc())
    ).all()
    out: list[CustomerAttachmentResponse] = []
    for d in docs:
        fname = os.path.basename(d.file_path or "attachment")
        # Strip leading uuid_ prefix for clean display
        display_name = fname.split("_", 1)[1] if "_" in fname else fname
        out.append(
            CustomerAttachmentResponse(
                id=d.id,
                file_name=display_name,
                file_url=f"/api/v1/customers/{customer_id}/attachments/{d.id}/download",
                created_at=d.created_at,
            )
        )
    return out


@router.post(
    "/customers/{customer_id}/attachments",
    response_model=CustomerAttachmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_customer_attachment(
    customer_id: str,
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> CustomerAttachmentResponse:
    """Attach a local offline file (ID scan, contract, PO) to a customer record."""
    org_id = ctx.active_organization_id
    cust = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.organization_id == org_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    raw_bytes = await file.read()
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Attachment exceeds 10 MB limit")

    safe_orig = "".join(
        ch for ch in (file.filename or "document.pdf") if ch.isalnum() or ch in (".", "-", "_")
    )[:80] or "document.bin"
    ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{uuid.uuid4().hex[:12]}_{safe_orig}"
    full_path = ATTACHMENTS_DIR / stored_name
    full_path.write_bytes(raw_bytes)

    doc = Document(
        organization_id=org_id,
        document_type="customer_attachment",
        language="ar",
        format_size="FILE",
        reference_type="customer",
        reference_id=cust.id,
        file_path=str(full_path),
        created_by_id=ctx.user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return CustomerAttachmentResponse(
        id=doc.id,
        file_name=safe_orig,
        file_url=f"/api/v1/customers/{cust.id}/attachments/{doc.id}/download",
        created_at=doc.created_at,
    )


@router.get("/customers/{customer_id}/attachments/{attachment_id}/download")
def download_customer_attachment(
    customer_id: str,
    attachment_id: str,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> Response:
    org_id = ctx.active_organization_id
    doc = db.scalar(
        select(Document).where(
            Document.id == attachment_id,
            Document.organization_id == org_id,
            Document.document_type == "customer_attachment",
            Document.reference_id == customer_id,
        )
    )
    if not doc or not doc.file_path or not Path(doc.file_path).is_file():
        raise HTTPException(status_code=404, detail="Attachment not found")
    p = Path(doc.file_path)
    display = p.name.split("_", 1)[1] if "_" in p.name else p.name
    return Response(
        content=p.read_bytes(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{display}"'},
    )


def build_customer_statement(
    db: Session, org_id: str, cust: Customer
) -> CustomerStatementResponse:
    cust_resp = serialize_customers_batch(db, org_id, [cust])[0]
    opening = _quant2(cust.opening_balance)
    raw_events: list[tuple[datetime, str, str, str, Decimal, Decimal]] = []

    sales = db.scalars(
        select(Sale)
        .where(
            Sale.organization_id == org_id,
            Sale.customer_id == cust.id,
            Sale.status.in_(("completed", "partially_paid", "credit", "returned")),
        )
        .order_by(Sale.sold_at.asc())
    ).all()
    for s in sales:
        tot = _quant2(s.total_amount)
        raw_events.append(
            (
                s.sold_at,
                "sale_invoice",
                s.invoice_number,
                f"Sales Invoice ({s.invoice_number})",
                tot,
                Decimal("0.00"),
            )
        )
        if s.status == "returned":
            ret_dt = s.updated_at or s.sold_at
            raw_events.append(
                (
                    ret_dt,
                    "sale_return",
                    f"RET-{s.invoice_number}",
                    f"Sales Return ({s.invoice_number})",
                    Decimal("0.00"),
                    tot,
                )
            )

    travel_files = db.scalars(
        select(TravelFile)
        .where(TravelFile.organization_id == org_id, TravelFile.customer_id == cust.id)
        .order_by(TravelFile.created_at.asc())
    ).all()
    for tf in travel_files:
        tf_total = _quant2(tf.total_amount)
        raw_events.append(
            (
                tf.created_at,
                "travel_file",
                tf.file_number,
                f"Travel file ({tf.file_number} - {tf.destination})",
                tf_total,
                Decimal("0.00"),
            )
        )
        if tf.reservation_status == "cancelled":
            raw_events.append(
                (
                    tf.updated_at or tf.created_at,
                    "travel_cancellation",
                    f"CXL-{tf.file_number}",
                    f"Travel file cancelled ({tf.file_number})",
                    Decimal("0.00"),
                    tf_total,
                )
            )

    payments = db.scalars(
        select(Payment)
        .where(
            Payment.organization_id == org_id,
            Payment.customer_id == cust.id,
        )
        .order_by(Payment.paid_at.asc())
    ).all()
    for pay in payments:
        # Exclude payments attached to cancelled sales so ledger matches active customer balance
        if pay.sale_id:
            parent_sale = db.get(Sale, pay.sale_id)
            if parent_sale and parent_sale.status == "cancelled":
                continue
        amt = _quant2(pay.amount)
        if pay.direction == "inbound":
            raw_events.append(
                (
                    pay.paid_at,
                    "payment",
                    f"RCP-{pay.id[:8].upper()}",
                    pay.reference_note or f"Payment ({pay.payment_method})",
                    Decimal("0.00"),
                    amt,
                )
            )
        else:
            raw_events.append(
                (
                    pay.paid_at,
                    "payment",
                    f"RFD-{pay.id[:8].upper()}",
                    pay.reference_note or "Customer refund",
                    amt,
                    Decimal("0.00"),
                )
            )

    raw_events.sort(key=lambda e: e[0])
    entries: list[CustomerStatementEntry] = []
    running = opening
    tot_deb = Decimal("0.00")
    tot_cred = Decimal("0.00")

    if opening > Decimal("0.00"):
        entries.append(
            CustomerStatementEntry(
                entry_date=cust.created_at,
                entry_type="opening_balance",
                reference="OPEN",
                description="Opening Receivable Balance",
                debit_amount=opening,
                credit_amount=Decimal("0.00"),
                running_balance=running,
            )
        )

    for dt, etype, ref, desc, deb, cred in raw_events:
        running = _quant2(running + deb - cred)
        tot_deb = _quant2(tot_deb + deb)
        tot_cred = _quant2(tot_cred + cred)
        entries.append(
            CustomerStatementEntry(
                entry_date=dt,
                entry_type=etype,  # type: ignore[arg-type]
                reference=ref,
                description=desc,
                debit_amount=deb,
                credit_amount=cred,
                running_balance=running,
            )
        )

    return CustomerStatementResponse(
        customer=cust_resp,
        attachments=_list_customer_attachments(db, org_id, cust.id),
        opening_balance=opening,
        total_debit=tot_deb,
        total_credit=tot_cred,
        closing_balance=_quant2(cust.current_balance),
        entries=entries,
    )


@router.get("/customers/{customer_id}/statement", response_model=CustomerStatementResponse)
def get_customer_statement(
    customer_id: str,
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> CustomerStatementResponse:
    """Return a customer's chronological account statement, attachments, and running receivable balance."""
    org_id = ctx.active_organization_id
    cust = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.organization_id == org_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    return build_customer_statement(db, org_id, cust)


@router.get("/customers/{customer_id}/statement/pdf")
def export_customer_statement_pdf(
    customer_id: str,
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> Response:
    org_id = ctx.active_organization_id
    cust = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.organization_id == org_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    stmt = build_customer_statement(db, org_id, cust)
    org = db.get(Organization, org_id)
    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    pdf_bytes = render_customer_statement_pdf(
        org_name=org_name,
        stmt=stmt,
        language=language,
        template=load_template(db, org_id, "statement"),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="customer-statement-{cust.code}-{language}.pdf"'
        },
    )


@router.get("/customers/{customer_id}/statement/xlsx")
def export_customer_statement_xlsx(
    customer_id: str,
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> Response:
    org_id = ctx.active_organization_id
    cust = db.scalar(
        select(Customer).where(Customer.id == customer_id, Customer.organization_id == org_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    stmt = build_customer_statement(db, org_id, cust)
    org = db.get(Organization, org_id)
    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    xlsx_bytes = render_customer_statement_xlsx(org_name=org_name, stmt=stmt, language=language)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="customer-statement-{cust.code}-{language}.xlsx"'
        },
    )


@router.get("/payments/{payment_id}/receipt/pdf")
def export_payment_receipt_pdf(
    payment_id: str,
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("partners.manage")),
    db: Session = Depends(get_db),
) -> Response:
    """Export an offline A4 Payment Receipt PDF (Customer Receipt or Supplier Payment Receipt)."""
    org_id = ctx.active_organization_id
    pay = db.scalar(
        select(Payment).where(Payment.id == payment_id, Payment.organization_id == org_id)
    )
    if not pay:
        raise HTTPException(status_code=404, detail="Payment record not found")
    org = db.get(Organization, org_id)
    branch = db.get(Branch, pay.branch_id)
    operator = db.get(User, pay.created_by_id)

    party = "—"
    if pay.customer_id:
        c = db.get(Customer, pay.customer_id)
        if c:
            party = f"{c.full_name} ({c.code})"
    elif pay.supplier_id:
        s = db.get(Supplier, pay.supplier_id)
        if s:
            party = f"{s.company_name} ({s.code})"

    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    br_name = (
        (
            branch.name_ar
            if language == "ar"
            else branch.name_fr
            if language == "fr"
            else branch.name_en
        )
        if branch
        else "—"
    )
    ref_code = f"RCP-{pay.id[:8].upper()}"
    pdf_bytes = render_voucher_pdf(
        org_name=org_name,
        voucher_kind="payment_receipt",
        reference_code=ref_code,
        branch_name=br_name,
        party_or_category=party,
        description=pay.reference_note or "Payment Receipt",
        payment_method=pay.payment_method,
        amount=_quant2(pay.amount),
        operator_name=operator.full_name if operator else "—",
        issued_at=pay.paid_at,
        notes=pay.reference_note,
        language=language,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{ref_code}-{language}.pdf"'},
    )
