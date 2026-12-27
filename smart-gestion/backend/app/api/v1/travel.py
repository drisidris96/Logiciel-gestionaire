"""Phase 7 Travel Agency & Tourism Module + Custom Multilingual Document Templates router."""


from __future__ import annotations
from datetime import datetime
from decimal import Decimal
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    CashRegister,
    CashSession,
    Customer,
    Organization,
    OrganizationModule,
    Payment,
    Setting,
    TravelFile,
    User,
)
from app.schemas.operations import (
    DocumentLanguageLiteral,
    DocumentTemplateConfig,
    DocumentTemplatesResponse,
    DocumentTemplatesUpdateRequest,
    PaginatedTravelFilesResponse,
    TravelFileCreateRequest,
    TravelFileResponse,
    TravelFileUpdateRequest,
    TravelPaymentRequest,
    TravelSummaryStats,
)
from app.services.travel_pdf import render_travel_voucher_pdf

router = APIRouter(tags=["Travel Agency & Document Templates"])
ALGIERS_TZ = ZoneInfo("Africa/Algiers")
TEMPLATES_SETTING_KEY = "document_templates_config"

DEFAULT_TEMPLATES: list[dict[str, object]] = [
    {
        "template_key": "invoice",
        "paper_size": "a4",
        "accent_color": "#2563eb",
        "show_logo": True,
        "show_tax_id": True,
        "show_qr_code": False,
        "header_ar": "فاتورة بيع تجارية",
        "header_fr": "Facture de Vente Commerciale",
        "header_en": "Commercial Sales Invoice",
        "footer_ar": "شكراً لثقتكم — نظام التسيير الذكي SMART GESTION",
        "footer_fr": "Merci pour votre confiance — SMART GESTION",
        "footer_en": "Thank you for your business — SMART GESTION",
    },
    {
        "template_key": "receipt",
        "paper_size": "80mm",
        "accent_color": "#2563eb",
        "show_logo": True,
        "show_tax_id": False,
        "show_qr_code": False,
        "header_ar": "وصل بيع — نقطة البيع",
        "header_fr": "Ticket de Caisse",
        "header_en": "POS Sales Receipt",
        "footer_ar": "البضاعة المباعة لا ترد إلا بالوصل خلال 7 أيام",
        "footer_fr": "Échange sous 7 jours sur présentation du ticket",
        "footer_en": "Returns accepted within 7 days with receipt",
    },
    {
        "template_key": "travel_voucher",
        "paper_size": "a4",
        "accent_color": "#2563eb",
        "show_logo": True,
        "show_tax_id": True,
        "show_qr_code": True,
        "header_ar": "وصل حجز وملف سياحي / عمرة وحج",
        "header_fr": "Bon de Réservation & Dossier Voyage / Omra",
        "header_en": "Travel Reservation & Umrah/Hajj Voucher",
        "footer_ar": "يرجى مراجعة الوكالة قبل 48 ساعة من موعد الرحلة لتأكيد جواز السفر والتأشيرة",
        "footer_fr": "Veuillez confirmer votre passeport et visa 48h avant le départ",
        "footer_en": "Please confirm passport and visa documents 48h prior to departure",
    },
    {
        "template_key": "expense_voucher",
        "paper_size": "a4",
        "accent_color": "#b91c1c",
        "show_logo": True,
        "show_tax_id": True,
        "show_qr_code": False,
        "header_ar": "سند صرف مصاريف تشغيلية",
        "header_fr": "Bon de Dépense d'Exploitation",
        "header_en": "Operating Expense Voucher",
        "footer_ar": "يُحفظ هذا السند ضمن الأرشيف المحاسبي للمؤسسة",
        "footer_fr": "Document à conserver dans les archives comptables",
        "footer_en": "Retain this voucher for accounting records",
    },
    {
        "template_key": "statement",
        "paper_size": "a4",
        "accent_color": "#1e3a8a",
        "show_logo": True,
        "show_tax_id": True,
        "show_qr_code": False,
        "header_ar": "كشف حساب تفصيلي للزبون / المورد",
        "header_fr": "Relevé de Compte Détaillé",
        "header_en": "Detailed Account Statement",
        "footer_ar": "كشف حساب صادر محلياً بالدينار الجزائري (DZD)",
        "footer_fr": "Relevé généré localement en Dinars Algériens (DZD)",
        "footer_en": "Locally generated statement in Algerian Dinars (DZD)",
    },
]


def _quant2(val: Decimal | int | str) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("0.01"))


def _open_cash_session_id(
    db: Session, org_id: str, branch_id: str, user_id: str, method: str
) -> str | None:
    """Link cash receipts to the user's open cash session of the branch, if any."""
    if method != "cash":
        return None
    sess = db.scalar(
        select(CashSession)
        .join(CashRegister, CashRegister.id == CashSession.cash_register_id)
        .where(
            CashSession.organization_id == org_id,
            CashRegister.branch_id == branch_id,
            CashSession.user_id == user_id,
            CashSession.status == "open",
        )
        .limit(1)
    )
    return sess.id if sess else None


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ensure_branch_allowed(ctx: AuthContext, branch_id: str) -> None:
    if ctx.allowed_branch_ids is not None and branch_id not in ctx.allowed_branch_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this branch",
        )


def _ensure_travel_module_enabled(db: Session, org_id: str) -> None:
    mod = db.scalar(
        select(OrganizationModule).where(
            OrganizationModule.organization_id == org_id,
            OrganizationModule.module_key == "travel_agency",
        )
    )
    if mod and not mod.is_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Travel Agency module is disabled for this organization",
        )


def _can_view_sensitive_passport(ctx: AuthContext) -> bool:
    return (
        ctx.user.is_superuser
        or "super_admin" in ctx.role_codes
        or "travel.manage" in ctx.permissions
    )


def _mask_passport(passport: str | None) -> str | None:
    if not passport:
        return None
    clean = passport.strip()
    if len(clean) <= 4:
        return "****"
    return f"{clean[:2]}{'*' * (len(clean) - 4)}{clean[-2:]}"


def _next_travel_file_number(db: Session, org_id: str) -> str:
    if db.get_bind().dialect.name == "postgresql":
        db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    year = datetime.now(ALGIERS_TZ).year
    prefix = f"TRV-{year}-"
    existing = db.scalars(
        select(TravelFile.file_number).where(
            TravelFile.organization_id == org_id,
            TravelFile.file_number.like(f"{prefix}%"),
        )
    ).all()
    max_seq = 0
    for fn in existing:
        tail = fn[len(prefix) :]
        if tail.isdigit():
            max_seq = max(max_seq, int(tail))
    return f"{prefix}{max_seq + 1:05d}"


def _serialize_travel_files(
    db: Session,
    org_id: str,
    rows: list[TravelFile],
    *,
    reveal_passport: bool,
) -> list[TravelFileResponse]:
    if not rows:
        return []
    branches = {
        b.id: b for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    cust_ids = {r.customer_id for r in rows}
    custs = {
        c.id: c
        for c in db.scalars(select(Customer).where(Customer.id.in_(cust_ids))).all()
    }
    usr_ids = {r.created_by_id for r in rows}
    users = {
        u.id: u.full_name
        for u in db.scalars(select(User).where(User.id.in_(usr_ids))).all()
    }

    out: list[TravelFileResponse] = []
    for r in rows:
        br = branches.get(r.branch_id)
        cu = custs.get(r.customer_id)
        tot = _quant2(r.total_amount)
        paid = _quant2(r.paid_amount)
        due = _quant2(max(Decimal("0.00"), tot - paid))
        out.append(
            TravelFileResponse(
                id=r.id,
                organization_id=r.organization_id,
                branch_id=r.branch_id,
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                customer_id=r.customer_id,
                customer_code=cu.code if cu else "—",
                customer_name=cu.full_name if cu else "—",
                file_number=r.file_number,
                package_type=r.package_type,
                destination=r.destination,
                passport_number=(
                    r.passport_number if reveal_passport else _mask_passport(r.passport_number)
                ),
                passport_masked=not reveal_passport and bool(r.passport_number),
                visa_status=r.visa_status,
                departure_date=r.departure_date,
                return_date=r.return_date,
                ticket_price=_quant2(r.ticket_price),
                service_charge=_quant2(r.service_charge),
                total_amount=tot,
                paid_amount=paid,
                due_amount=due,
                reservation_status=r.reservation_status,
                restricted_notes=r.restricted_notes if reveal_passport else None,
                created_by_name=users.get(r.created_by_id, "—"),
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
        )
    return out


def _load_templates(db: Session, org_id: str) -> list[DocumentTemplateConfig]:
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == TEMPLATES_SETTING_KEY,
        )
    )
    if not st:
        st = Setting(
            organization_id=org_id,
            branch_id=None,
            setting_key=TEMPLATES_SETTING_KEY,
            setting_value_json={"templates": DEFAULT_TEMPLATES},
        )
        db.add(st)
        db.commit()
        db.refresh(st)
    raw = (st.setting_value_json or {}).get("templates", DEFAULT_TEMPLATES)
    return [DocumentTemplateConfig(**t) for t in raw]


@router.get("/travel/files", response_model=PaginatedTravelFilesResponse)
def list_travel_files(
    search: str | None = Query(default=None),
    package_type: str | None = Query(default=None),
    reservation_status: str | None = Query(default=None),
    reveal_sensitive: bool = Query(default=False),
    ctx: AuthContext = Depends(require_permission("travel.manage")),
    db: Session = Depends(get_db),
) -> PaginatedTravelFilesResponse:
    """List Travel Agency files (Flights, Hotels, Visas, Umrah, Hajj, Custom Tours) with optional restricted passport reveal."""
    org_id = ctx.active_organization_id
    _ensure_travel_module_enabled(db, org_id)

    all_stmt = select(TravelFile).where(TravelFile.organization_id == org_id)
    if ctx.allowed_branch_ids is not None:
        all_stmt = all_stmt.where(TravelFile.branch_id.in_(ctx.allowed_branch_ids))
    all_rows = list(db.scalars(all_stmt).all())

    active_rows = [r for r in all_rows if r.reservation_status != "cancelled"]
    tot_rev = _quant2(sum((Decimal(str(r.total_amount)) for r in active_rows), Decimal("0.00")))
    tot_paid = _quant2(sum((Decimal(str(r.paid_amount)) for r in active_rows), Decimal("0.00")))
    summary = TravelSummaryStats(
        total_files=len(all_rows),
        active_files=len(active_rows),
        umrah_hajj_count=sum(1 for r in active_rows if r.package_type in ("umrah", "hajj")),
        total_revenue=tot_rev,
        total_collected=tot_paid,
        total_due=_quant2(max(Decimal("0.00"), tot_rev - tot_paid)),
    )

    stmt = all_stmt
    if package_type:
        stmt = stmt.where(TravelFile.package_type == package_type)
    if reservation_status:
        stmt = stmt.where(TravelFile.reservation_status == reservation_status)
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                TravelFile.file_number.ilike(q),
                TravelFile.destination.ilike(q),
                TravelFile.passport_number.ilike(q),
            )
        )

    rows = list(db.scalars(stmt.order_by(TravelFile.created_at.desc()).limit(200)).all())
    allow_reveal = bool(reveal_sensitive and _can_view_sensitive_passport(ctx))
    return PaginatedTravelFilesResponse(
        files=_serialize_travel_files(db, org_id, rows, reveal_passport=allow_reveal),
        total=len(rows),
        summary=summary,
    )


@router.post(
    "/travel/files",
    response_model=TravelFileResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_travel_file(
    payload: TravelFileCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("travel.manage")),
    db: Session = Depends(get_db),
) -> TravelFileResponse:
    """Create a Travel Agency dossier (Flight, Hotel, Visa, Umrah, Hajj, or Custom Tour)."""
    org_id = ctx.active_organization_id
    _ensure_travel_module_enabled(db, org_id)
    _ensure_branch_allowed(ctx, payload.branch_id)

    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")
    cust = db.scalar(
        select(Customer).where(Customer.id == payload.customer_id, Customer.organization_id == org_id)
    )
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")

    ticket = _quant2(payload.ticket_price)
    service = _quant2(payload.service_charge)
    total = _quant2(ticket + service)
    init_pay = _quant2(payload.initial_payment)
    if init_pay > total:
        raise HTTPException(status_code=400, detail="Initial payment cannot exceed total amount")

    file_no = _next_travel_file_number(db, org_id)
    tf = TravelFile(
        organization_id=org_id,
        branch_id=branch.id,
        customer_id=cust.id,
        file_number=file_no,
        package_type=payload.package_type,
        destination=payload.destination.strip(),
        passport_number=payload.passport_number.strip() if payload.passport_number else None,
        visa_status=payload.visa_status,
        departure_date=payload.departure_date,
        return_date=payload.return_date,
        ticket_price=ticket,
        service_charge=service,
        total_amount=total,
        paid_amount=init_pay,
        reservation_status=payload.reservation_status,
        restricted_notes=payload.restricted_notes.strip() if payload.restricted_notes else None,
        created_by_id=ctx.user.id,
    )
    db.add(tf)
    db.flush()

    due = _quant2(total - init_pay)
    if due > Decimal("0.00"):
        cust.current_balance = _quant2(Decimal(str(cust.current_balance)) + due)

    if init_pay > Decimal("0.00"):
        org = db.get(Organization, org_id)
        db.add(
            Payment(
                organization_id=org_id,
                branch_id=branch.id,
                direction="inbound",
                payment_method=payload.payment_method,
                cash_session_id=_open_cash_session_id(
                    db, org_id, branch.id, ctx.user.id, payload.payment_method
                ),
                amount=init_pay,
                currency_code=org.default_currency_code if org else "DZD",
                customer_id=cust.id,
                reference_note=f"Travel file deposit ({file_no})",
                created_by_id=ctx.user.id,
            )
        )

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="travel.file_created",
            entity_type="travel_file",
            entity_id=tf.id,
            after_json={
                "file_number": file_no,
                "package_type": tf.package_type,
                "destination": tf.destination,
                "total_amount": str(total),
                "paid_amount": str(init_pay),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(tf)
    return _serialize_travel_files(db, org_id, [tf], reveal_passport=True)[0]


@router.post("/travel/files/{file_id}/update", response_model=TravelFileResponse)
def update_travel_file(
    file_id: str,
    payload: TravelFileUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("travel.manage")),
    db: Session = Depends(get_db),
) -> TravelFileResponse:
    """Update travel dossier itinerary, visa/reservation status, pricing, or restricted notes."""
    org_id = ctx.active_organization_id
    _ensure_travel_module_enabled(db, org_id)
    tf = db.scalar(
        select(TravelFile).where(TravelFile.id == file_id, TravelFile.organization_id == org_id)
    )
    if not tf:
        raise HTTPException(status_code=404, detail="Travel file not found")
    _ensure_branch_allowed(ctx, tf.branch_id)
    if tf.reservation_status == "cancelled":
        raise HTTPException(status_code=400, detail="Cancelled travel file cannot be modified")

    new_total = _quant2(payload.ticket_price + payload.service_charge)
    prev_total = _quant2(tf.total_amount)
    diff = _quant2(new_total - prev_total)

    tf.package_type = payload.package_type
    tf.destination = payload.destination.strip()
    tf.passport_number = payload.passport_number.strip() if payload.passport_number else None
    tf.visa_status = payload.visa_status
    tf.departure_date = payload.departure_date
    tf.return_date = payload.return_date
    tf.ticket_price = _quant2(payload.ticket_price)
    tf.service_charge = _quant2(payload.service_charge)
    tf.total_amount = new_total
    tf.reservation_status = payload.reservation_status
    tf.restricted_notes = payload.restricted_notes.strip() if payload.restricted_notes else None

    if diff != Decimal("0.00"):
        cust = db.get(Customer, tf.customer_id)
        if cust:
            cust.current_balance = _quant2(Decimal(str(cust.current_balance)) + diff)

    if payload.reservation_status == "cancelled":
        # Reverse the whole receivable; amounts already paid remain as customer credit.
        cust = db.get(Customer, tf.customer_id)
        if cust:
            cust.current_balance = _quant2(Decimal(str(cust.current_balance)) - new_total)

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=tf.branch_id,
            user_id=ctx.user.id,
            action="travel.file_cancelled"
            if payload.reservation_status == "cancelled"
            else "travel.file_updated",
            entity_type="travel_file",
            entity_id=tf.id,
            after_json={
                "file_number": tf.file_number,
                "visa_status": tf.visa_status,
                "reservation_status": tf.reservation_status,
                "total_amount": str(new_total),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(tf)
    return _serialize_travel_files(db, org_id, [tf], reveal_passport=True)[0]


@router.post("/travel/files/{file_id}/payments", response_model=TravelFileResponse)
def record_travel_payment(
    file_id: str,
    payload: TravelPaymentRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("travel.manage")),
    db: Session = Depends(get_db),
) -> TravelFileResponse:
    """Collect an installment or final payment on a Travel Agency dossier."""
    org_id = ctx.active_organization_id
    _ensure_travel_module_enabled(db, org_id)
    tf = db.scalar(
        select(TravelFile).where(TravelFile.id == file_id, TravelFile.organization_id == org_id)
    )
    if not tf:
        raise HTTPException(status_code=404, detail="Travel file not found")
    _ensure_branch_allowed(ctx, tf.branch_id)
    if tf.reservation_status == "cancelled":
        raise HTTPException(status_code=400, detail="Cannot collect payment on a cancelled file")

    due = _quant2(Decimal(str(tf.total_amount)) - Decimal(str(tf.paid_amount)))
    amt = _quant2(payload.amount)
    if amt > due:
        raise HTTPException(
            status_code=400,
            detail=f"Payment amount ({amt}) exceeds remaining balance ({due})",
        )

    tf.paid_amount = _quant2(Decimal(str(tf.paid_amount)) + amt)
    cust = db.get(Customer, tf.customer_id)
    if cust:
        cust.current_balance = _quant2(Decimal(str(cust.current_balance)) - amt)

    org = db.get(Organization, org_id)
    db.add(
        Payment(
            organization_id=org_id,
            branch_id=tf.branch_id,
            direction="inbound",
            payment_method=payload.payment_method,
            cash_session_id=_open_cash_session_id(
                db, org_id, tf.branch_id, ctx.user.id, payload.payment_method
            ),
            amount=amt,
            currency_code=org.default_currency_code if org else "DZD",
            customer_id=tf.customer_id,
            reference_note=(
                payload.reference_note.strip()
                if payload.reference_note and payload.reference_note.strip()
                else f"Travel payment ({tf.file_number})"
            ),
            created_by_id=ctx.user.id,
        )
    )
    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=tf.branch_id,
            user_id=ctx.user.id,
            action="travel.payment_received",
            entity_type="travel_file",
            entity_id=tf.id,
            after_json={
                "file_number": tf.file_number,
                "amount": str(amt),
                "paid_amount": str(tf.paid_amount),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(tf)
    return _serialize_travel_files(db, org_id, [tf], reveal_passport=True)[0]


@router.get("/travel/files/{file_id}/pdf")
def export_travel_file_pdf(
    file_id: str,
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("travel.manage")),
    db: Session = Depends(get_db),
) -> Response:
    """Export an offline A4 Travel Dossier / Umrah-Hajj Voucher PDF in ar, fr, or en."""
    org_id = ctx.active_organization_id
    _ensure_travel_module_enabled(db, org_id)
    tf = db.scalar(
        select(TravelFile).where(TravelFile.id == file_id, TravelFile.organization_id == org_id)
    )
    if not tf:
        raise HTTPException(status_code=404, detail="Travel file not found")
    _ensure_branch_allowed(ctx, tf.branch_id)

    org = db.get(Organization, org_id)
    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    templates = _load_templates(db, org_id)
    tpl = next((t for t in templates if t.template_key == "travel_voucher"), None)
    serialized = _serialize_travel_files(db, org_id, [tf], reveal_passport=True)[0]

    pdf_bytes = render_travel_voucher_pdf(
        org_name=org_name,
        org_tax_id=org.tax_id if org else None,
        travel_file=serialized,
        template=tpl,
        language=language,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{tf.file_number}-{language}.pdf"'
        },
    )


@router.get("/document-templates", response_model=DocumentTemplatesResponse)
def get_document_templates(
    ctx: AuthContext = Depends(require_permission("settings.manage")),
    db: Session = Depends(get_db),
) -> DocumentTemplatesResponse:
    """Fetch customizable multilingual document templates (Invoices, Receipts, Travel Vouchers, Expenses, Statements)."""
    return DocumentTemplatesResponse(templates=_load_templates(db, ctx.active_organization_id))


@router.post("/document-templates", response_model=DocumentTemplatesResponse)
def update_document_templates(
    payload: DocumentTemplatesUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("settings.manage")),
    db: Session = Depends(get_db),
) -> DocumentTemplatesResponse:
    """Save customized multilingual document templates for offline PDF printing."""
    org_id = ctx.active_organization_id
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == TEMPLATES_SETTING_KEY,
        )
    )
    raw_list = [t.model_dump() for t in payload.templates]
    if not st:
        st = Setting(
            organization_id=org_id,
            branch_id=None,
            setting_key=TEMPLATES_SETTING_KEY,
            setting_value_json={"templates": raw_list},
        )
        db.add(st)
    else:
        st.setting_value_json = {"templates": raw_list}

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="documents.templates_updated",
            entity_type="setting",
            entity_id=st.id if st.id else "document_templates",
            after_json={"templates_count": len(raw_list)},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return DocumentTemplatesResponse(templates=payload.templates)
