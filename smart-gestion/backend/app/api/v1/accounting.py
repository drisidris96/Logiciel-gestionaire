"""Phase 6 Accounting & Financial Management router: Configurable Financial Categories & Bank/CCP/Treasury Accounts, Expenses & Expense Voucher PDFs, Other Income, Cash/Bank Transfers, Customer & Supplier Debts, and Profit & Loss / Daily / Monthly / Branch Financial Summaries."""


from __future__ import annotations

from typing import List
from datetime import date, datetime, time, timezone

UTC = timezone.utc
from decimal import Decimal
import uuid
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import AuthContext, require_permission
from app.api.v1.customers import serialize_customers_batch
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    CashRegister,
    CashSession,
    CashTransaction,
    Customer,
    Expense,
    Item,
    Organization,
    Payment,
    Purchase,
    Sale,
    Setting,
    Supplier,
    User,
)
from app.schemas.finance import (
    AccountingStructureResponse,
    AccountingStructureUpdateRequest,
    BranchFinancialRow,
    CashTransferCreateRequest,
    CashTransferRecordResponse,
    CategoryAmountBreakdown,
    DebtsOverviewResponse,
    DocumentLanguageLiteral,
    ExpenseCreateRequest,
    ExpenseResponse,
    FinancialCategoryConfig,
    FinancialSummaryResponse,
    IncomeCreateRequest,
    IncomeRecordResponse,
    PeriodFinancialPoint,
    TreasuryAccountConfig,
)
from app.services.document_templates import load_template
from app.services.finance_exports import render_voucher_pdf


router = APIRouter(prefix="/accounting", tags=["Accounting & Finance"])
ALGIERS_TZ = ZoneInfo("Africa/Algiers")

STRUCTURE_SETTING_KEY = "accounting_structure"
TRANSFERS_SETTING_KEY = "accounting_transfers"

DEFAULT_CATEGORIES: list[dict[str, str]] = [
    {"code": "RENT", "kind": "expense", "name_ar": "إيجار المحلات والمقرات", "name_fr": "Loyers & Locaux", "name_en": "Rent & Premises"},
    {"code": "UTILITIES", "kind": "expense", "name_ar": "كهرباء، ماء واتصالات", "name_fr": "Électricité, Eau & Télécom", "name_en": "Utilities & Telecom"},
    {"code": "SALARIES", "kind": "expense", "name_ar": "أجور ورواتب الموظفين", "name_fr": "Salaires & Charges", "name_en": "Salaries & Payroll"},
    {"code": "TRANSPORT", "kind": "expense", "name_ar": "نقل، شحن وتوزيع", "name_fr": "Transport & Logistique", "name_en": "Transport & Delivery"},
    {"code": "SUPPLIES", "kind": "expense", "name_ar": "مستلزمات وصيانة", "name_fr": "Fournitures & Maintenance", "name_en": "Supplies & Maintenance"},
    {"code": "TAX_FEES", "kind": "expense", "name_ar": "رسوم وضرائب", "name_fr": "Impôts & Taxes", "name_en": "Taxes & Fees"},
    {"code": "OTHER_INCOME", "kind": "income", "name_ar": "إيرادات تشغيلية أخرى", "name_fr": "Autres produits d'exploitation", "name_en": "Other Operating Income"},
    {"code": "COMMISSION", "kind": "income", "name_ar": "عمولات وخدمات إضافية", "name_fr": "Commissions & Services", "name_en": "Commissions & Fees"},
]

DEFAULT_ACCOUNTS: list[dict[str, object]] = [
    {
        "code": "SAFE-MAIN",
        "account_type": "treasury",
        "name_ar": "الخزينة المركزية للمؤسسة",
        "name_fr": "Coffre Central Entreprise",
        "name_en": "Central Company Safe",
        "account_number": "SAFE-DZ-01",
        "opening_balance": "150000.00",
        "is_active": True,
    },
    {
        "code": "BANK-BNA",
        "account_type": "bank",
        "name_ar": "البنك الوطني الجزائري (BNA)",
        "name_fr": "Banque Nationale d'Algérie (BNA)",
        "name_en": "National Bank of Algeria (BNA)",
        "account_number": "00100600031234567891",
        "opening_balance": "420000.00",
        "is_active": True,
    },
    {
        "code": "CCP-POSTE",
        "account_type": "ccp",
        "name_ar": "حساب بريد الجزائر (CCP)",
        "name_fr": "Compte Algérie Poste (CCP)",
        "name_en": "Algérie Poste CCP Account",
        "account_number": "0021456789 CLE 42",
        "opening_balance": "185000.00",
        "is_active": True,
    },
]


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


def _load_or_init_structure(db: Session, org_id: str) -> Setting:
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == STRUCTURE_SETTING_KEY,
        )
    )
    if not st:
        st = Setting(
            organization_id=org_id,
            branch_id=None,
            setting_key=STRUCTURE_SETTING_KEY,
            setting_value_json={
                "categories": DEFAULT_CATEGORIES,
                "accounts": DEFAULT_ACCOUNTS,
            },
        )
        db.add(st)
        db.commit()
        db.refresh(st)
    return st


def _load_transfers_list(db: Session, org_id: str) -> list[dict[str, str]]:
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == TRANSFERS_SETTING_KEY,
        )
    )
    if not st:
        return []
    raw = st.setting_value_json.get("transfers", [])
    return list(raw) if isinstance(raw, list) else []


def _compute_live_structure(db: Session, org_id: str) -> AccountingStructureResponse:
    st = _load_or_init_structure(db, org_id)
    val = st.setting_value_json or {}
    cats = [FinancialCategoryConfig(**c) for c in val.get("categories", DEFAULT_CATEGORIES)]
    raw_accs = val.get("accounts", DEFAULT_ACCOUNTS)

    # Compute live balances per treasury/bank/CCP account:
    # opening_balance + tagged incomes + non-cash inbound payments (ccp->CCP, card/bank_transfer/check->first bank)
    # - tagged expenses - non-cash outbound payments +/- internal transfers
    deltas: dict[str, Decimal] = {}
    bank_code: str | None = None
    ccp_code: str | None = None
    safe_code: str | None = None
    for a in raw_accs:
        code = str(a["code"])
        deltas[code] = Decimal("0.00")
        if a.get("account_type") == "bank" and not bank_code:
            bank_code = code
        elif a.get("account_type") == "ccp" and not ccp_code:
            ccp_code = code
        elif a.get("account_type") == "treasury" and not safe_code:
            safe_code = code

    # Payments (POS non-cash, customer/supplier non-cash, and tagged miscellaneous income)
    for pay in db.scalars(select(Payment).where(Payment.organization_id == org_id)).all():
        note = pay.reference_note or ""
        amt = _quant2(pay.amount)
        tagged_acc: str | None = None
        if note.startswith("[INC:") and "]" in note:
            meta = note[5 : note.index("]")]
            if "|" in meta:
                tagged_acc = meta.split("|", 1)[1].strip() or None
        target = tagged_acc
        if not target or target not in deltas:
            if pay.payment_method == "ccp":
                target = ccp_code
            elif pay.payment_method in ("card", "bank_transfer", "check"):
                target = bank_code
            elif tagged_acc in deltas:
                target = tagged_acc
        if target and target in deltas:
            if pay.direction == "inbound":
                deltas[target] = _quant2(deltas[target] + amt)
            else:
                deltas[target] = _quant2(deltas[target] - amt)

    # Expenses tagged with [ACC:CODE] or non-cash method
    for exp in db.scalars(select(Expense).where(Expense.organization_id == org_id)).all():
        note = exp.notes or ""
        amt = _quant2(exp.amount)
        target = None
        if note.startswith("[ACC:") and "]" in note:
            cand = note[5 : note.index("]")].strip()
            if cand in deltas:
                target = cand
        if not target:
            if exp.payment_method == "ccp":
                target = ccp_code
            elif exp.payment_method in ("card", "bank_transfer", "check"):
                target = bank_code
        if target and target in deltas:
            deltas[target] = _quant2(deltas[target] - amt)

    # Internal Cash/Bank/CCP transfers
    for tr in _load_transfers_list(db, org_id):
        t_amt = _quant2(tr.get("amount", "0.00"))
        src = tr.get("from_account_code", "")
        dst = tr.get("to_account_code", "")
        if src in deltas:
            deltas[src] = _quant2(deltas[src] - t_amt)
        if dst in deltas:
            deltas[dst] = _quant2(deltas[dst] + t_amt)

    accounts: list[TreasuryAccountConfig] = []
    for a in raw_accs:
        code = str(a["code"])
        op_bal = _quant2(Decimal(str(a.get("opening_balance", "0.00"))))
        accounts.append(
            TreasuryAccountConfig(
                code=code,
                account_type=a["account_type"],
                name_ar=str(a["name_ar"]),
                name_fr=str(a["name_fr"]),
                name_en=str(a["name_en"]),
                account_number=str(a["account_number"]) if a.get("account_number") else None,
                opening_balance=op_bal,
                current_balance=_quant2(op_bal + deltas.get(code, Decimal("0.00"))),
                is_active=bool(a.get("is_active", True)),
            )
        )
    return AccountingStructureResponse(categories=cats, accounts=accounts)


@router.get("/structure", response_model=AccountingStructureResponse)
def get_accounting_structure(
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> AccountingStructureResponse:
    """Return configurable income/expense financial categories and Bank/CCP/Treasury accounts with live DZD balances."""
    return _compute_live_structure(db, ctx.active_organization_id)


@router.post("/structure", response_model=AccountingStructureResponse)
def update_accounting_structure(
    payload: AccountingStructureUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("accounting.manage")),
    db: Session = Depends(get_db),
) -> AccountingStructureResponse:
    """Update configurable financial categories and Bank/CCP/Treasury accounts."""
    org_id = ctx.active_organization_id
    st = _load_or_init_structure(db, org_id)
    st.setting_value_json = {
        "categories": [c.model_dump() for c in payload.categories],
        "accounts": [
            {
                **a.model_dump(exclude={"opening_balance", "current_balance"}),
                "opening_balance": str(_quant2(a.opening_balance)),
            }
            for a in payload.accounts
        ],
    }
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="accounting.structure_updated",
            entity_type="setting",
            entity_id=st.id,
            after_json={
                "categories_count": len(payload.categories),
                "accounts_count": len(payload.accounts),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return _compute_live_structure(db, org_id)


def _strip_acc_prefix(notes: str | None) -> str | None:
    if not notes:
        return None
    if notes.startswith("[ACC:") and "]" in notes:
        rest = notes[notes.index("]") + 1 :].strip()
        return rest or None
    return notes


@router.get("/expenses", response_model=List[ExpenseResponse])
def list_expenses(
    branch_id: str | None = Query(default=None),
    category: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> list[ExpenseResponse]:
    """List finalized operating expense vouchers with branch, category, and date filters."""
    org_id = ctx.active_organization_id
    dt_start, dt_end = _date_bounds(date_from, date_to)
    stmt = select(Expense).where(Expense.organization_id == org_id)
    if ctx.allowed_branch_ids is not None:
        stmt = stmt.where(Expense.branch_id.in_(ctx.allowed_branch_ids))
    if branch_id:
        _ensure_branch_allowed(ctx, branch_id)
        stmt = stmt.where(Expense.branch_id == branch_id)
    if category:
        stmt = stmt.where(Expense.category == category)
    if dt_start:
        stmt = stmt.where(Expense.incurred_at >= dt_start)
    if dt_end:
        stmt = stmt.where(Expense.incurred_at <= dt_end)

    rows = list(db.scalars(stmt.order_by(Expense.incurred_at.desc()).limit(200)).all())
    branches = {
        b.id: b for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    usr_ids = {r.created_by_id for r in rows}
    users = (
        {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(usr_ids))).all()}
        if usr_ids
        else {}
    )

    return [
        ExpenseResponse(
            id=r.id,
            organization_id=r.organization_id,
            branch_id=r.branch_id,
            branch_name_ar=branches[r.branch_id].name_ar if r.branch_id in branches else "",
            branch_name_fr=branches[r.branch_id].name_fr if r.branch_id in branches else "",
            branch_name_en=branches[r.branch_id].name_en if r.branch_id in branches else "",
            cash_session_id=r.cash_session_id,
            category=r.category,
            title=r.title,
            amount=_quant2(r.amount),
            currency_code=r.currency_code,
            payment_method=r.payment_method,
            notes=_strip_acc_prefix(r.notes),
            created_by_name=users.get(r.created_by_id, "—"),
            incurred_at=r.incurred_at,
        )
        for r in rows
    ]


@router.post("/expenses", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("accounting.manage")),
    db: Session = Depends(get_db),
) -> ExpenseResponse:
    """Create an immutable operating Expense voucher, optionally deducting an open cash register session."""
    org_id = ctx.active_organization_id
    _ensure_branch_allowed(ctx, payload.branch_id)
    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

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
    amt = _quant2(payload.amount)
    clean_note = payload.notes.strip() if payload.notes and payload.notes.strip() else ""
    stored_note = (
        f"[ACC:{payload.account_code.strip()}] {clean_note}".strip()
        if payload.account_code and payload.account_code.strip()
        else (clean_note or None)
    )

    exp = Expense(
        organization_id=org_id,
        branch_id=branch.id,
        cash_session_id=target_session.id if target_session else None,
        category=payload.category.strip(),
        title=payload.title.strip(),
        amount=amt,
        currency_code=currency_code,
        payment_method=payload.payment_method,
        notes=stored_note,
        created_by_id=ctx.user.id,
    )
    db.add(exp)
    db.flush()

    if target_session and payload.payment_method == "cash":
        db.add(
            CashTransaction(
                organization_id=org_id,
                cash_session_id=target_session.id,
                transaction_type="expense_payment",
                amount=amt,
                reference_type="expense",
                reference_id=exp.id,
                description=f"{exp.category}: {exp.title}",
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
            action="accounting.expense_created",
            entity_type="expense",
            entity_id=exp.id,
            after_json={
                "category": exp.category,
                "title": exp.title,
                "amount": str(amt),
                "payment_method": exp.payment_method,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(exp)

    return ExpenseResponse(
        id=exp.id,
        organization_id=exp.organization_id,
        branch_id=branch.id,
        branch_name_ar=branch.name_ar,
        branch_name_fr=branch.name_fr,
        branch_name_en=branch.name_en,
        cash_session_id=exp.cash_session_id,
        category=exp.category,
        title=exp.title,
        amount=amt,
        currency_code=exp.currency_code,
        payment_method=exp.payment_method,
        notes=_strip_acc_prefix(exp.notes),
        created_by_name=ctx.user.full_name,
        incurred_at=exp.incurred_at,
    )


@router.get("/expenses/{expense_id}/pdf")
def export_expense_voucher_pdf(
    expense_id: str,
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> Response:
    """Export an offline A4 Expense Voucher PDF in Arabic (RTL), French, or English."""
    org_id = ctx.active_organization_id
    exp = db.scalar(
        select(Expense).where(Expense.id == expense_id, Expense.organization_id == org_id)
    )
    if not exp:
        raise HTTPException(status_code=404, detail="Expense voucher not found")
    _ensure_branch_allowed(ctx, exp.branch_id)

    org = db.get(Organization, org_id)
    branch = db.get(Branch, exp.branch_id)
    operator = db.get(User, exp.created_by_id)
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
    ref_code = f"EXP-{exp.id[:8].upper()}"
    pdf_bytes = render_voucher_pdf(
        template=load_template(db, org_id, "expense_voucher"),
        org_name=org_name,
        voucher_kind="expense_voucher",
        reference_code=ref_code,
        branch_name=br_name,
        party_or_category=exp.category,
        description=exp.title,
        payment_method=exp.payment_method,
        amount=_quant2(exp.amount),
        operator_name=operator.full_name if operator else "—",
        issued_at=exp.incurred_at,
        notes=_strip_acc_prefix(exp.notes),
        language=language,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{ref_code}-{language}.pdf"'},
    )


def _parse_income_payment(pay: Payment, branches: dict[str, Branch]) -> IncomeRecordResponse:
    note = pay.reference_note or ""
    cat = "OTHER_INCOME"
    acc: str | None = None
    title = note
    if note.startswith("[INC:") and "]" in note:
        idx = note.index("]")
        meta = note[5:idx]
        title = note[idx + 1 :].strip()
        if "|" in meta:
            cat, acc_raw = meta.split("|", 1)
            acc = acc_raw or None
        else:
            cat = meta
    br = branches.get(pay.branch_id)
    return IncomeRecordResponse(
        id=pay.id,
        branch_id=pay.branch_id,
        branch_name_ar=br.name_ar if br else "",
        branch_name_fr=br.name_fr if br else "",
        branch_name_en=br.name_en if br else "",
        category=cat,
        title=title,
        amount=_quant2(pay.amount),
        payment_method=pay.payment_method,
        account_code=acc,
        paid_at=pay.paid_at,
    )


@router.get("/incomes", response_model=List[IncomeRecordResponse])
def list_other_incomes(
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> list[IncomeRecordResponse]:
    """List miscellaneous non-POS operating income records."""
    org_id = ctx.active_organization_id
    stmt = select(Payment).where(
        Payment.organization_id == org_id,
        Payment.direction == "inbound",
        Payment.sale_id.is_(None),
        Payment.customer_id.is_(None),
        Payment.purchase_id.is_(None),
        Payment.reference_note.like("[INC:%"),
    )
    if ctx.allowed_branch_ids is not None:
        stmt = stmt.where(Payment.branch_id.in_(ctx.allowed_branch_ids))
    rows = list(db.scalars(stmt.order_by(Payment.paid_at.desc()).limit(100)).all())
    branches = {
        b.id: b for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    return [_parse_income_payment(r, branches) for r in rows]


@router.post("/incomes", response_model=IncomeRecordResponse, status_code=status.HTTP_201_CREATED)
def create_other_income(
    payload: IncomeCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("accounting.manage")),
    db: Session = Depends(get_db),
) -> IncomeRecordResponse:
    """Record a miscellaneous operating income receipt."""
    org_id = ctx.active_organization_id
    _ensure_branch_allowed(ctx, payload.branch_id)
    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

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
    amt = _quant2(payload.amount)
    acc = payload.account_code.strip() if payload.account_code else ""
    extra = f" — {payload.notes.strip()}" if payload.notes and payload.notes.strip() else ""
    tagged_note = f"[INC:{payload.category.strip()}|{acc}] {payload.title.strip()}{extra}"

    pay = Payment(
        organization_id=org_id,
        branch_id=branch.id,
        direction="inbound",
        payment_method=payload.payment_method,
        amount=amt,
        currency_code=currency_code,
        cash_session_id=target_session.id if target_session else None,
        reference_note=tagged_note,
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
                reference_type="other_income",
                reference_id=pay.id,
                description=payload.title.strip(),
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
            action="accounting.income_recorded",
            entity_type="payment",
            entity_id=pay.id,
            after_json={
                "category": payload.category,
                "title": payload.title,
                "amount": str(amt),
                "account_code": acc or None,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(pay)
    return _parse_income_payment(pay, {branch.id: branch})


@router.get("/transfers", response_model=List[CashTransferRecordResponse])
def list_cash_transfers(
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> list[CashTransferRecordResponse]:
    """List internal transfers between Treasury, Bank, CCP, and Cash Registers."""
    raw = _load_transfers_list(db, ctx.active_organization_id)
    return [
        CashTransferRecordResponse(
            id=r["id"],
            branch_id=r["branch_id"],
            from_account_code=r["from_account_code"],
            to_account_code=r["to_account_code"],
            amount=_quant2(r["amount"]),
            notes=r["notes"],
            created_by_name=r.get("created_by_name", "—"),
            transferred_at=r["transferred_at"],
        )
        for r in reversed(raw)
    ]


@router.post(
    "/transfers",
    response_model=CashTransferRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_cash_transfer(
    payload: CashTransferCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("accounting.manage")),
    db: Session = Depends(get_db),
) -> CashTransferRecordResponse:
    """Record an internal fund transfer between Treasury/Safe, Bank, CCP, and optional Cash Register session."""
    org_id = ctx.active_organization_id
    if payload.from_account_code.strip() == payload.to_account_code.strip():
        raise HTTPException(status_code=400, detail="Source and destination accounts must differ")
    _ensure_branch_allowed(ctx, payload.branch_id)
    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    amt = _quant2(payload.amount)
    if payload.cash_session_id and payload.cash_session_direction in ("outflow", "inflow"):
        sess = db.scalar(
            select(CashSession).where(
                CashSession.id == payload.cash_session_id,
                CashSession.organization_id == org_id,
                CashSession.status == "open",
            )
        )
        if not sess:
            raise HTTPException(status_code=400, detail="Selected cash session is not open")
        tx_type = "transfer" if payload.cash_session_direction == "outflow" else "inflow"
        db.add(
            CashTransaction(
                organization_id=org_id,
                cash_session_id=sess.id,
                transaction_type=tx_type,
                amount=amt,
                reference_type="treasury_transfer",
                description=f"{payload.from_account_code} -> {payload.to_account_code}: {payload.notes}",
                created_by_id=ctx.user.id,
            )
        )
        delta = -amt if payload.cash_session_direction == "outflow" else amt
        sess.expected_closing_balance = _quant2(
            Decimal(str(sess.expected_closing_balance)) + delta
        )
        reg = db.get(CashRegister, sess.cash_register_id)
        if reg:
            reg.current_balance = _quant2(Decimal(str(reg.current_balance)) + delta)

    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == TRANSFERS_SETTING_KEY,
        )
    )
    record = {
        "id": str(uuid.uuid4()),
        "branch_id": branch.id,
        "from_account_code": payload.from_account_code.strip(),
        "to_account_code": payload.to_account_code.strip(),
        "amount": str(amt),
        "notes": payload.notes.strip(),
        "created_by_name": ctx.user.full_name,
        "transferred_at": datetime.now(ALGIERS_TZ).isoformat(),
    }
    if not st:
        st = Setting(
            organization_id=org_id,
            branch_id=None,
            setting_key=TRANSFERS_SETTING_KEY,
            setting_value_json={"transfers": [record]},
        )
        db.add(st)
    else:
        cur_list = list(st.setting_value_json.get("transfers", []))
        cur_list.append(record)
        st.setting_value_json = {"transfers": cur_list}

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="accounting.transfer_recorded",
            entity_type="transfer",
            entity_id=record["id"],
            after_json=record,
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return CashTransferRecordResponse(
        id=record["id"],
        branch_id=branch.id,
        from_account_code=record["from_account_code"],
        to_account_code=record["to_account_code"],
        amount=amt,
        notes=record["notes"],
        created_by_name=record["created_by_name"],
        transferred_at=record["transferred_at"],
    )


@router.get("/debts", response_model=DebtsOverviewResponse)
def get_debts_overview(
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> DebtsOverviewResponse:
    """Return consolidated Customer Receivables and Supplier Payables aging/debt summary."""
    org_id = ctx.active_organization_id
    cust_debtors = list(
        db.scalars(
            select(Customer)
            .where(
                Customer.organization_id == org_id,
                Customer.current_balance > Decimal("0.00"),
            )
            .order_by(Customer.current_balance.desc())
        ).all()
    )
    sup_creditors = list(
        db.scalars(
            select(Supplier)
            .where(
                Supplier.organization_id == org_id,
                Supplier.current_balance > Decimal("0.00"),
            )
            .order_by(Supplier.current_balance.desc())
        ).all()
    )
    tot_rec = _quant2(
        sum((Decimal(str(c.current_balance)) for c in cust_debtors), Decimal("0.00"))
    )
    tot_pay = _quant2(
        sum((Decimal(str(s.current_balance)) for s in sup_creditors), Decimal("0.00"))
    )
    return DebtsOverviewResponse(
        total_customer_receivables=tot_rec,
        total_supplier_payables=tot_pay,
        net_debt_position=_quant2(tot_rec - tot_pay),
        customer_debtors=serialize_customers_batch(db, org_id, cust_debtors),
        supplier_creditors=[
            {
                "id": s.id,
                "code": s.code,
                "company_name": s.company_name,
                "phone": s.phone,
                "current_balance": str(_quant2(s.current_balance)),
            }
            for s in sup_creditors
        ],
    )


@router.get("/summary", response_model=FinancialSummaryResponse)
def get_financial_summary(
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    branch_id: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("accounting.view")),
    db: Session = Depends(get_db),
) -> FinancialSummaryResponse:
    """Compute Profit & Loss (P&L), Daily & Monthly Financial Summaries, and Branch Financial Breakdown."""
    org_id = ctx.active_organization_id
    if branch_id:
        _ensure_branch_allowed(ctx, branch_id)
    dt_start, dt_end = _date_bounds(date_from, date_to)

    sales_q = (
        select(Sale)
        .options(selectinload(Sale.items))
        .where(
            Sale.organization_id == org_id,
            Sale.status.in_(("completed", "partially_paid", "credit")),
        )
    )
    exp_q = select(Expense).where(Expense.organization_id == org_id)
    pur_q = select(Purchase).where(
        Purchase.organization_id == org_id,
        Purchase.status.in_(("received", "partially_paid", "paid")),
    )
    inc_q = select(Payment).where(
        Payment.organization_id == org_id,
        Payment.direction == "inbound",
        Payment.sale_id.is_(None),
        Payment.customer_id.is_(None),
        Payment.purchase_id.is_(None),
        Payment.reference_note.like("[INC:%"),
    )

    if ctx.allowed_branch_ids is not None:
        sales_q = sales_q.where(Sale.branch_id.in_(ctx.allowed_branch_ids))
        exp_q = exp_q.where(Expense.branch_id.in_(ctx.allowed_branch_ids))
        pur_q = pur_q.where(Purchase.branch_id.in_(ctx.allowed_branch_ids))
        inc_q = inc_q.where(Payment.branch_id.in_(ctx.allowed_branch_ids))

    if branch_id:
        sales_q = sales_q.where(Sale.branch_id == branch_id)
        exp_q = exp_q.where(Expense.branch_id == branch_id)
        pur_q = pur_q.where(Purchase.branch_id == branch_id)
        inc_q = inc_q.where(Payment.branch_id == branch_id)

    if dt_start:
        sales_q = sales_q.where(Sale.sold_at >= dt_start)
        exp_q = exp_q.where(Expense.incurred_at >= dt_start)
        pur_q = pur_q.where(Purchase.purchased_at >= dt_start)
        inc_q = inc_q.where(Payment.paid_at >= dt_start)
    if dt_end:
        sales_q = sales_q.where(Sale.sold_at <= dt_end)
        exp_q = exp_q.where(Expense.incurred_at <= dt_end)
        pur_q = pur_q.where(Purchase.purchased_at <= dt_end)
        inc_q = inc_q.where(Payment.paid_at <= dt_end)

    sales = list(db.scalars(sales_q).all())
    expenses = list(db.scalars(exp_q).all())
    purchases = list(db.scalars(pur_q).all())
    incomes = list(db.scalars(inc_q).all())

    item_costs = {
        i.id: _quant2(i.purchase_price)
        for i in db.scalars(select(Item).where(Item.organization_id == org_id)).all()
    }

    gross_rev = Decimal("0.00")
    tot_disc = Decimal("0.00")
    tot_tax = Decimal("0.00")
    net_sales = Decimal("0.00")
    cogs = Decimal("0.00")

    daily_map: dict[str, list[Decimal]] = {}
    monthly_map: dict[str, list[Decimal]] = {}
    branch_map: dict[str, list[Decimal]] = {}

    def _bucket(d: dict[str, list[Decimal]], key: str) -> list[Decimal]:
        if key not in d:
            d[key] = [Decimal("0.00"), Decimal("0.00"), Decimal("0.00"), Decimal("0.00")]
        return d[key]  # [sales, purchases, expenses, cogs]

    for s in sales:
        s_tot = _quant2(s.total_amount)
        gross_rev = _quant2(gross_rev + _quant2(s.subtotal_amount))
        tot_disc = _quant2(tot_disc + _quant2(s.discount_amount))
        tot_tax = _quant2(tot_tax + _quant2(s.tax_amount))
        net_sales = _quant2(net_sales + s_tot)

        sale_cogs = Decimal("0.00")
        for si in s.items:
            unit_c = (
                _quant2(si.cost_price)
                if Decimal(str(si.cost_price)) > 0
                else item_costs.get(si.item_id, Decimal("0.00"))
            )
            sale_cogs = _quant2(sale_cogs + _quant2(Decimal(str(si.quantity)) * unit_c))
        cogs = _quant2(cogs + sale_cogs)

        loc_dt = s.sold_at.astimezone(ALGIERS_TZ) if s.sold_at.tzinfo else s.sold_at
        d_key = loc_dt.strftime("%Y-%m-%d")
        m_key = loc_dt.strftime("%Y-%m")
        for bkt in (_bucket(daily_map, d_key), _bucket(monthly_map, m_key), _bucket(branch_map, s.branch_id)):
            bkt[0] = _quant2(bkt[0] + s_tot)
            bkt[3] = _quant2(bkt[3] + sale_cogs)

    for p in purchases:
        p_tot = _quant2(p.total_amount)
        loc_dt = p.purchased_at.astimezone(ALGIERS_TZ) if p.purchased_at.tzinfo else p.purchased_at
        for bkt in (
            _bucket(daily_map, loc_dt.strftime("%Y-%m-%d")),
            _bucket(monthly_map, loc_dt.strftime("%Y-%m")),
            _bucket(branch_map, p.branch_id),
        ):
            bkt[1] = _quant2(bkt[1] + p_tot)

    cat_map: dict[str, tuple[Decimal, int]] = {}
    op_exp_tot = Decimal("0.00")
    for e in expenses:
        e_amt = _quant2(e.amount)
        op_exp_tot = _quant2(op_exp_tot + e_amt)
        prev_a, prev_c = cat_map.get(e.category, (Decimal("0.00"), 0))
        cat_map[e.category] = (_quant2(prev_a + e_amt), prev_c + 1)

        loc_dt = e.incurred_at.astimezone(ALGIERS_TZ) if e.incurred_at.tzinfo else e.incurred_at
        for bkt in (
            _bucket(daily_map, loc_dt.strftime("%Y-%m-%d")),
            _bucket(monthly_map, loc_dt.strftime("%Y-%m")),
            _bucket(branch_map, e.branch_id),
        ):
            bkt[2] = _quant2(bkt[2] + e_amt)

    other_inc = _quant2(sum((Decimal(str(i.amount)) for i in incomes), Decimal("0.00")))
    gross_profit = _quant2(net_sales - cogs)
    net_profit = _quant2(gross_profit + other_inc - op_exp_tot)

    tot_rec = _quant2(
        sum(
            (
                Decimal(str(c.current_balance))
                for c in db.scalars(select(Customer).where(Customer.organization_id == org_id)).all()
            ),
            Decimal("0.00"),
        )
    )
    tot_pay = _quant2(
        sum(
            (
                Decimal(str(s.current_balance))
                for s in db.scalars(select(Supplier).where(Supplier.organization_id == org_id)).all()
            ),
            Decimal("0.00"),
        )
    )
    regs_bal = _quant2(
        sum(
            (
                Decimal(str(r.current_balance))
                for r in db.scalars(
                    select(CashRegister).where(CashRegister.organization_id == org_id)
                ).all()
            ),
            Decimal("0.00"),
        )
    )
    struct = _compute_live_structure(db, org_id)
    treasury_bal = _quant2(
        sum((a.current_balance for a in struct.accounts if a.is_active), Decimal("0.00"))
    )

    branches = list(
        db.scalars(
            select(Branch).where(Branch.organization_id == org_id).order_by(Branch.code.asc())
        ).all()
    )
    if ctx.allowed_branch_ids is not None:
        branches = [b for b in branches if b.id in ctx.allowed_branch_ids]

    return FinancialSummaryResponse(
        date_from=date_from.isoformat() if date_from else None,
        date_to=date_to.isoformat() if date_to else None,
        branch_id=branch_id,
        gross_sales_revenue=gross_rev,
        sales_discounts=tot_disc,
        sales_tax_collected=tot_tax,
        net_sales_revenue=net_sales,
        cost_of_goods_sold=cogs,
        gross_profit=gross_profit,
        other_income_total=other_inc,
        operating_expenses_total=op_exp_tot,
        net_profit=net_profit,
        total_customer_receivables=tot_rec,
        total_supplier_payables=tot_pay,
        cash_registers_balance=regs_bal,
        treasury_accounts_balance=treasury_bal,
        expenses_by_category=[
            CategoryAmountBreakdown(category=k, total_amount=v[0], count=v[1])
            for k, v in sorted(cat_map.items(), key=lambda x: x[1][0], reverse=True)
        ],
        daily_series=[
            PeriodFinancialPoint(
                period=k,
                sales_revenue=v[0],
                purchases_total=v[1],
                expenses_total=v[2],
                net_profit=_quant2(v[0] - v[3] - v[2]),
            )
            for k, v in sorted(daily_map.items())[-14:]
        ],
        monthly_series=[
            PeriodFinancialPoint(
                period=k,
                sales_revenue=v[0],
                purchases_total=v[1],
                expenses_total=v[2],
                net_profit=_quant2(v[0] - v[3] - v[2]),
            )
            for k, v in sorted(monthly_map.items())[-12:]
        ],
        branch_breakdown=[
            BranchFinancialRow(
                branch_id=b.id,
                branch_code=b.code,
                branch_name_ar=b.name_ar,
                branch_name_fr=b.name_fr,
                branch_name_en=b.name_en,
                sales_revenue=branch_map.get(b.id, [Decimal("0.00")] * 4)[0],
                purchases_total=branch_map.get(b.id, [Decimal("0.00")] * 4)[1],
                expenses_total=branch_map.get(b.id, [Decimal("0.00")] * 4)[2],
                net_profit=_quant2(
                    branch_map.get(b.id, [Decimal("0.00")] * 4)[0]
                    - branch_map.get(b.id, [Decimal("0.00")] * 4)[3]
                    - branch_map.get(b.id, [Decimal("0.00")] * 4)[2]
                ),
            )
            for b in branches
        ],
    )
