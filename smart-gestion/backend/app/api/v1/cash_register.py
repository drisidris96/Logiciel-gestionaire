"""Phase 4 Cash Register & Cashier Shift Session Management router (open, deposits/withdrawals, close & reconciliation)."""


from __future__ import annotations

from typing import List
from datetime import datetime, timezone

UTC = timezone.utc
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    CashRegister,
    CashSession,
    CashTransaction,
    User,
)
from app.schemas.pos import (
    CashSessionResponse,
    CashTransactionResponse,
    CloseCashSessionRequest,
    CreateCashTransactionRequest,
    OpenCashSessionRequest,
    PosRegisterSummary,
)

router = APIRouter(tags=["Cash Register & Sessions"])

INFLOW_TYPES = {"inflow", "sale_payment"}
OUTFLOW_TYPES = {"outflow", "expense_payment", "transfer"}


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _ensure_branch_allowed(ctx: AuthContext, branch_id: str) -> None:
    if ctx.allowed_branch_ids is not None and branch_id not in ctx.allowed_branch_ids:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this branch's cash register",
        )


def serialize_cash_session(db: Session, session: CashSession) -> CashSessionResponse:
    """Hydrate a CashSession with its register, branch, cashier name, live expected balance, and transaction ledger."""
    reg = db.get(CashRegister, session.cash_register_id)
    branch = db.get(Branch, reg.branch_id) if reg else None
    cashier = db.get(User, session.user_id)

    txs = list(
        db.scalars(
            select(CashTransaction)
            .where(CashTransaction.cash_session_id == session.id)
            .order_by(CashTransaction.created_at.desc())
        ).all()
    )
    user_ids = {t.created_by_id for t in txs if t.created_by_id}
    users_by_id = (
        {
            u.id: u.full_name
            for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()
        }
        if user_ids
        else {}
    )

    total_sales_cash = Decimal("0.00")
    total_inflows = Decimal("0.00")
    total_outflows = Decimal("0.00")

    tx_dtos: list[CashTransactionResponse] = []
    for tx in txs:
        amt = Decimal(str(tx.amount)).quantize(Decimal("0.01"))
        if tx.transaction_type == "sale_payment":
            total_sales_cash += amt
        elif tx.transaction_type in INFLOW_TYPES:
            total_inflows += amt
        elif tx.transaction_type in OUTFLOW_TYPES:
            total_outflows += amt
        tx_dtos.append(
            CashTransactionResponse(
                id=tx.id,
                cash_session_id=tx.cash_session_id,
                transaction_type=tx.transaction_type,
                amount=amt,
                reference_type=tx.reference_type,
                reference_id=tx.reference_id,
                description=tx.description,
                created_by_name=users_by_id.get(tx.created_by_id) if tx.created_by_id else None,
                created_at=tx.created_at,
            )
        )

    opening = Decimal(str(session.opening_balance)).quantize(Decimal("0.01"))
    computed_expected = (opening + total_sales_cash + total_inflows - total_outflows).quantize(
        Decimal("0.01")
    )
    actual = (
        Decimal(str(session.actual_counted_balance)).quantize(Decimal("0.01"))
        if session.actual_counted_balance is not None
        else None
    )
    diff = (
        Decimal(str(session.difference_amount)).quantize(Decimal("0.01"))
        if session.difference_amount is not None
        else None
    )

    return CashSessionResponse(
        id=session.id,
        organization_id=session.organization_id,
        cash_register_id=session.cash_register_id,
        register_code=reg.code if reg else "REG",
        register_name=reg.name if reg else "Cash Register",
        branch_id=reg.branch_id if reg else "",
        branch_name_ar=branch.name_ar if branch else "",
        branch_name_fr=branch.name_fr if branch else "",
        branch_name_en=branch.name_en if branch else "",
        user_id=session.user_id,
        cashier_name=cashier.full_name if cashier else "Unknown",
        status=session.status,  # type: ignore[arg-type]
        opening_balance=opening,
        total_sales_cash=total_sales_cash.quantize(Decimal("0.01")),
        total_inflows=total_inflows.quantize(Decimal("0.01")),
        total_outflows=total_outflows.quantize(Decimal("0.01")),
        expected_closing_balance=computed_expected,
        actual_counted_balance=actual,
        difference_amount=diff,
        opened_at=session.opened_at,
        closed_at=session.closed_at,
        notes=session.notes,
        transactions=tx_dtos,
    )


@router.get("/cash-registers", response_model=List[PosRegisterSummary])
def list_cash_registers(
    branch_id: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("cash_register.operate")),
    db: Session = Depends(get_db),
) -> list[PosRegisterSummary]:
    """List branch-scoped cash registers with their currently open shift session if any."""
    org_id = ctx.active_organization_id
    stmt = select(CashRegister).where(
        CashRegister.organization_id == org_id,
        CashRegister.is_active.is_(True),
    )
    if branch_id:
        _ensure_branch_allowed(ctx, branch_id)
        stmt = stmt.where(CashRegister.branch_id == branch_id)
    elif ctx.allowed_branch_ids is not None:
        if not ctx.allowed_branch_ids:
            return []
        stmt = stmt.where(CashRegister.branch_id.in_(ctx.allowed_branch_ids))

    registers = list(db.scalars(stmt.order_by(CashRegister.code.asc())).all())
    if not registers:
        return []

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

    out: list[PosRegisterSummary] = []
    for reg in registers:
        br = branches.get(reg.branch_id)
        open_s = open_sessions.get(reg.id)
        out.append(
            PosRegisterSummary(
                id=reg.id,
                branch_id=reg.branch_id,
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                code=reg.code,
                name=reg.name,
                current_balance=Decimal(str(reg.current_balance)).quantize(Decimal("0.01")),
                is_active=reg.is_active,
                open_session_id=open_s.id if open_s else None,
                open_session_user_name=users.get(open_s.user_id) if open_s else None,
                open_session_opened_at=open_s.opened_at if open_s else None,
            )
        )
    return out


@router.get("/cash-sessions", response_model=List[CashSessionResponse])
def list_cash_sessions(
    status_filter: str | None = Query(default=None, alias="status"),
    cash_register_id: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("cash_register.operate")),
    db: Session = Depends(get_db),
) -> list[CashSessionResponse]:
    """List recent cashier sessions (open and closed) scoped by organization and allowed branches."""
    org_id = ctx.active_organization_id
    stmt = (
        select(CashSession)
        .join(CashRegister, CashRegister.id == CashSession.cash_register_id)
        .where(CashSession.organization_id == org_id)
    )
    if ctx.allowed_branch_ids is not None:
        if not ctx.allowed_branch_ids:
            return []
        stmt = stmt.where(CashRegister.branch_id.in_(ctx.allowed_branch_ids))
    if status_filter in ("open", "closed"):
        stmt = stmt.where(CashSession.status == status_filter)
    if cash_register_id:
        stmt = stmt.where(CashSession.cash_register_id == cash_register_id)

    rows = list(db.scalars(stmt.order_by(CashSession.opened_at.desc()).limit(limit)).all())
    return [serialize_cash_session(db, s) for s in rows]


@router.post(
    "/cash-sessions/open",
    response_model=CashSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def open_cash_session(
    payload: OpenCashSessionRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("cash_register.operate")),
    db: Session = Depends(get_db),
) -> CashSessionResponse:
    """Open an identifiable cashier shift session on a branch cash register."""
    org_id = ctx.active_organization_id
    reg = db.scalar(
        select(CashRegister).where(
            CashRegister.id == payload.cash_register_id,
            CashRegister.organization_id == org_id,
            CashRegister.is_active.is_(True),
        )
    )
    if not reg:
        raise HTTPException(status_code=404, detail="Cash register not found")
    _ensure_branch_allowed(ctx, reg.branch_id)

    existing_open = db.scalar(
        select(CashSession).where(
            CashSession.organization_id == org_id,
            CashSession.cash_register_id == reg.id,
            CashSession.status == "open",
        )
    )
    if existing_open:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This cash register already has an open session. Close it before opening a new one.",
        )

    opening = payload.opening_balance.quantize(Decimal("0.01"))
    session = CashSession(
        organization_id=org_id,
        cash_register_id=reg.id,
        user_id=ctx.user.id,
        status="open",
        opening_balance=opening,
        expected_closing_balance=opening,
        notes=payload.notes.strip() if payload.notes else None,
    )
    reg.current_balance = opening
    db.add(session)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=reg.branch_id,
            user_id=ctx.user.id,
            action="cash_session.opened",
            entity_type="cash_session",
            entity_id=session.id,
            after_json={
                "register_code": reg.code,
                "opening_balance": str(opening),
                "cashier": ctx.user.username,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(session)
    return serialize_cash_session(db, session)


@router.post(
    "/cash-sessions/{session_id}/transactions",
    response_model=CashSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_cash_session_transaction(
    session_id: str,
    payload: CreateCashTransactionRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("cash_register.operate")),
    db: Session = Depends(get_db),
) -> CashSessionResponse:
    """Record a manual cash deposit (inflow) or cash withdrawal / transfer (outflow) inside an open shift."""
    org_id = ctx.active_organization_id
    session = db.scalar(
        select(CashSession).where(
            CashSession.id == session_id,
            CashSession.organization_id == org_id,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="Cash session not found")
    if session.status != "open":
        raise HTTPException(
            status_code=400, detail="Cannot record transactions on a closed cash session"
        )

    reg = db.get(CashRegister, session.cash_register_id)
    if not reg:
        raise HTTPException(status_code=404, detail="Cash register not found")
    _ensure_branch_allowed(ctx, reg.branch_id)

    amt = payload.amount.quantize(Decimal("0.01"))
    current_expected = Decimal(str(session.expected_closing_balance)).quantize(Decimal("0.01"))

    if payload.transaction_type in OUTFLOW_TYPES:
        if amt > current_expected:
            raise HTTPException(
                status_code=400,
                detail="Withdrawal exceeds expected cash register balance",
            )
        new_expected = (current_expected - amt).quantize(Decimal("0.01"))
    else:
        new_expected = (current_expected + amt).quantize(Decimal("0.01"))

    tx = CashTransaction(
        organization_id=org_id,
        cash_session_id=session.id,
        transaction_type=payload.transaction_type,
        amount=amt,
        reference_type="manual_cash_movement",
        reference_id=None,
        description=payload.description.strip(),
        created_by_id=ctx.user.id,
    )
    session.expected_closing_balance = new_expected
    reg.current_balance = new_expected
    db.add(tx)
    db.flush()

    audit_action = (
        "cash_session.withdrawal"
        if payload.transaction_type in OUTFLOW_TYPES
        else "cash_session.deposit"
    )
    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=reg.branch_id,
            user_id=ctx.user.id,
            action=audit_action,
            entity_type="cash_transaction",
            entity_id=tx.id,
            after_json={
                "session_id": session.id,
                "transaction_type": tx.transaction_type,
                "amount": str(amt),
                "description": tx.description,
                "expected_after": str(new_expected),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(session)
    return serialize_cash_session(db, session)


@router.post("/cash-sessions/{session_id}/close", response_model=CashSessionResponse)
def close_cash_session(
    session_id: str,
    payload: CloseCashSessionRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("cash_register.operate")),
    db: Session = Depends(get_db),
) -> CashSessionResponse:
    """Close and reconcile an active cash session by comparing actual counted cash against expected balance."""
    org_id = ctx.active_organization_id
    session = db.scalar(
        select(CashSession).where(
            CashSession.id == session_id,
            CashSession.organization_id == org_id,
        )
    )
    if not session:
        raise HTTPException(status_code=404, detail="Cash session not found")
    if session.status != "open":
        raise HTTPException(status_code=400, detail="Cash session is already closed")

    reg = db.get(CashRegister, session.cash_register_id)
    if not reg:
        raise HTTPException(status_code=404, detail="Cash register not found")
    _ensure_branch_allowed(ctx, reg.branch_id)

    hydrated = serialize_cash_session(db, session)
    expected = hydrated.expected_closing_balance
    actual = payload.actual_counted_balance.quantize(Decimal("0.01"))
    diff = (actual - expected).quantize(Decimal("0.01"))

    session.expected_closing_balance = expected
    session.actual_counted_balance = actual
    session.difference_amount = diff
    session.status = "closed"
    session.closed_at = datetime.now(UTC)
    if payload.notes:
        session.notes = (
            f"{session.notes}\n{payload.notes.strip()}".strip()
            if session.notes
            else payload.notes.strip()
        )
    reg.current_balance = actual

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=reg.branch_id,
            user_id=ctx.user.id,
            action="cash_session.closed",
            entity_type="cash_session",
            entity_id=session.id,
            after_json={
                "register_code": reg.code,
                "expected_closing_balance": str(expected),
                "actual_counted_balance": str(actual),
                "difference_amount": str(diff),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(session)
    return serialize_cash_session(db, session)
