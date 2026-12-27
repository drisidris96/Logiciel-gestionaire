"""Phase 8 Offline Edge Queue, LAN Sync & Conflict Inspector router."""


from __future__ import annotations

from typing import List
from datetime import datetime, timezone

UTC = timezone.utc
import hashlib
import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, require_permission
from app.api.v1.accounting import create_expense
from app.api.v1.customers import record_customer_payment
from app.api.v1.pos import create_pos_sale
from app.core.database import get_db
from app.models import (
    AuditLog,
    BusinessActivity,
    Customer,
    Item,
    SyncOperation,
    Warehouse,
)
from app.schemas.finance import CustomerPaymentRequest, ExpenseCreateRequest
from app.schemas.operations import (
    OfflineSnapshotResponse,
    SyncBatchItemResult,
    SyncBatchRequest,
    SyncBatchResponse,
    SyncOperationRecordResponse,
)
from app.schemas.pos import CreateSaleRequest

router = APIRouter(prefix="/sync", tags=["Offline Sync & Edge Queue"])


def _canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(raw).hexdigest()


@router.get("/snapshot", response_model=OfflineSnapshotResponse)
def get_offline_snapshot(
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> OfflineSnapshotResponse:
    """Export a compact offline mirror snapshot of catalog items, customers, warehouses, and activities for IndexedDB hydration."""
    org_id = ctx.active_organization_id

    items = list(
        db.scalars(
            select(Item)
            .where(Item.organization_id == org_id, Item.is_active.is_(True))
            .order_by(Item.sku.asc())
        ).all()
    )
    customers = list(
        db.scalars(
            select(Customer)
            .where(Customer.organization_id == org_id, Customer.is_archived.is_(False))
            .order_by(Customer.code.asc())
        ).all()
    )
    wh_q = select(Warehouse).where(
        Warehouse.organization_id == org_id, Warehouse.is_active.is_(True)
    )
    if ctx.allowed_branch_ids is not None:
        wh_q = wh_q.where(Warehouse.branch_id.in_(ctx.allowed_branch_ids))
    warehouses = list(db.scalars(wh_q.order_by(Warehouse.code.asc())).all())
    activities = list(
        db.scalars(
            select(BusinessActivity)
            .where(BusinessActivity.is_active.is_(True))
            .order_by(BusinessActivity.code.asc())
        ).all()
    )

    return OfflineSnapshotResponse(
        organization_id=org_id,
        generated_at=datetime.now(UTC),
        items_count=len(items),
        customers_count=len(customers),
        warehouses_count=len(warehouses),
        items=[
            {
                "id": i.id,
                "sku": i.sku,
                "name_ar": i.name_ar,
                "name_fr": i.name_fr,
                "name_en": i.name_en,
                "item_type": i.item_type,
                "track_inventory": i.track_inventory,
                "selling_price": str(i.selling_price),
                "tax_rate": str(i.tax_rate),
            }
            for i in items
        ],
        customers=[
            {
                "id": c.id,
                "code": c.code,
                "full_name": c.full_name,
                "phone": c.phone,
                "current_balance": str(c.current_balance),
                "credit_limit": str(c.credit_limit),
            }
            for c in customers
        ],
        warehouses=[
            {
                "id": w.id,
                "branch_id": w.branch_id,
                "code": w.code,
                "name_ar": w.name_ar,
                "name_fr": w.name_fr,
                "name_en": w.name_en,
                "is_default": w.is_default,
            }
            for w in warehouses
        ],
        business_activities=[
            {
                "id": a.id,
                "code": a.code,
                "name_ar": a.name_ar,
                "name_fr": a.name_fr,
                "name_en": a.name_en,
            }
            for a in activities
        ],
    )


@router.post("/batch", response_model=SyncBatchResponse)
def process_sync_batch(
    payload: SyncBatchRequest,
    request: Request,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> SyncBatchResponse:
    """Reconcile a batch of offline-queued edge mutations with strict SHA-256 idempotency and conflict detection."""
    org_id = ctx.active_organization_id
    results: list[SyncBatchItemResult] = []
    applied = 0
    duplicates = 0
    conflicts = 0

    for op in payload.operations:
        phash = _canonical_hash(op.payload)
        existing = db.scalar(
            select(SyncOperation).where(
                SyncOperation.organization_id == org_id,
                SyncOperation.idempotency_key == op.idempotency_key,
            )
        )
        if existing:
            if existing.payload_hash == phash and existing.status == "conflict":
                # Never report a rejected operation as "duplicate": the client would drop it
                # from its queue although nothing was applied.
                conflicts += 1
                results.append(
                    SyncBatchItemResult(
                        idempotency_key=op.idempotency_key,
                        operation_type=op.operation_type,
                        status="conflict",
                        message="Operation is in conflict and awaits administrator review",
                        response_json=existing.response_json,
                    )
                )
            elif existing.payload_hash == phash:
                duplicates += 1
                results.append(
                    SyncBatchItemResult(
                        idempotency_key=op.idempotency_key,
                        operation_type=op.operation_type,
                        status="duplicate",
                        message="Already applied with identical payload; returning cached result",
                        response_json=existing.response_json,
                    )
                )
            else:
                conflicts += 1
                existing.status = "conflict"
                existing.response_json = {
                    **(existing.response_json or {}),
                    "conflict_detected_at": datetime.now(UTC).isoformat(),
                    "conflicting_device_id": payload.device_id,
                    "conflicting_payload_hash": phash,
                }
                db.commit()
                results.append(
                    SyncBatchItemResult(
                        idempotency_key=op.idempotency_key,
                        operation_type=op.operation_type,
                        status="conflict",
                        message="Idempotency key reused with divergent payload hash",
                        response_json=existing.response_json,
                    )
                )
            continue

        try:
            resp_dict: dict[str, Any]
            if op.operation_type == "pos_sale":
                if not (
                    ctx.user.is_superuser
                    or "super_admin" in ctx.role_codes
                    or "pos.operate" in ctx.permissions
                ):
                    raise HTTPException(status_code=403, detail="Missing pos.operate permission")
                sale_in = CreateSaleRequest(
                    **{**op.payload, "idempotency_key": op.idempotency_key}
                )
                sale_out = create_pos_sale(payload=sale_in, request=request, ctx=ctx, db=db)
                resp_dict = sale_out.model_dump(mode="json")

            elif op.operation_type == "customer_payment":
                if not (
                    ctx.user.is_superuser
                    or "super_admin" in ctx.role_codes
                    or "partners.manage" in ctx.permissions
                ):
                    raise HTTPException(
                        status_code=403, detail="Missing partners.manage permission"
                    )
                cust_id = str(op.payload.get("customer_id", ""))
                pay_body = {k: v for k, v in op.payload.items() if k != "customer_id"}
                pay_in = CustomerPaymentRequest(**pay_body)
                pay_out = record_customer_payment(
                    customer_id=cust_id, payload=pay_in, request=request, ctx=ctx, db=db
                )
                resp_dict = pay_out.model_dump(mode="json")

            else:  # expense
                if not (
                    ctx.user.is_superuser
                    or "super_admin" in ctx.role_codes
                    or "accounting.manage" in ctx.permissions
                ):
                    raise HTTPException(
                        status_code=403, detail="Missing accounting.manage permission"
                    )
                exp_in = ExpenseCreateRequest(**op.payload)
                exp_out = create_expense(payload=exp_in, request=request, ctx=ctx, db=db)
                resp_dict = exp_out.model_dump(mode="json")

            db.add(
                SyncOperation(
                    organization_id=org_id,
                    device_id=payload.device_id,
                    idempotency_key=op.idempotency_key,
                    operation_type=op.operation_type,
                    status="applied",
                    payload_hash=phash,
                    response_json=resp_dict,
                )
            )
            db.commit()
            applied += 1
            results.append(
                SyncBatchItemResult(
                    idempotency_key=op.idempotency_key,
                    operation_type=op.operation_type,
                    status="applied",
                    message="Applied successfully",
                    response_json=resp_dict,
                )
            )
        except HTTPException as exc:
            db.rollback()
            conflicts += 1
            err_payload = {"status_code": exc.status_code, "detail": str(exc.detail)}
            db.add(
                SyncOperation(
                    organization_id=org_id,
                    device_id=payload.device_id,
                    idempotency_key=op.idempotency_key,
                    operation_type=op.operation_type,
                    status="conflict",
                    payload_hash=phash,
                    response_json=err_payload,
                )
            )
            db.commit()
            results.append(
                SyncBatchItemResult(
                    idempotency_key=op.idempotency_key,
                    operation_type=op.operation_type,
                    status="conflict",
                    message=str(exc.detail),
                    response_json=err_payload,
                )
            )
        except Exception as exc:
            db.rollback()
            results.append(
                SyncBatchItemResult(
                    idempotency_key=op.idempotency_key,
                    operation_type=op.operation_type,
                    status="error",
                    message=str(exc),
                )
            )

    return SyncBatchResponse(
        device_id=payload.device_id,
        processed_count=len(results),
        applied_count=applied,
        duplicate_count=duplicates,
        conflict_count=conflicts,
        results=results,
    )


@router.get("/operations", response_model=List[SyncOperationRecordResponse])
def list_sync_operations(
    status_filter: str | None = Query(default=None),
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> list[SyncOperationRecordResponse]:
    """Inspect server-side SyncOperation idempotency & conflict ledger."""
    org_id = ctx.active_organization_id
    stmt = select(SyncOperation).where(SyncOperation.organization_id == org_id)
    if status_filter:
        stmt = stmt.where(SyncOperation.status == status_filter)
    rows = list(db.scalars(stmt.order_by(SyncOperation.processed_at.desc()).limit(150)).all())
    return [
        SyncOperationRecordResponse(
            id=r.id,
            device_id=r.device_id,
            idempotency_key=r.idempotency_key,
            operation_type=r.operation_type,
            status=r.status,
            payload_hash=r.payload_hash,
            response_json=r.response_json,
            processed_at=r.processed_at,
        )
        for r in rows
    ]


@router.post("/operations/{op_id}/resolve", response_model=SyncOperationRecordResponse)
def resolve_sync_conflict(
    op_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> SyncOperationRecordResponse:
    """Acknowledge and mark a synchronization conflict as resolved by an administrator."""
    org_id = ctx.active_organization_id
    op = db.scalar(
        select(SyncOperation).where(
            SyncOperation.id == op_id, SyncOperation.organization_id == org_id
        )
    )
    if not op:
        raise HTTPException(status_code=404, detail="Sync operation not found")
    op.status = "resolved"
    op.response_json = {
        **(op.response_json or {}),
        "resolved_by": ctx.user.username,
        "resolved_at": datetime.now(UTC).isoformat(),
    }
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="sync.conflict_resolved",
            entity_type="sync_operation",
            entity_id=op.id,
            after_json={"idempotency_key": op.idempotency_key, "status": "resolved"},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    db.refresh(op)
    return SyncOperationRecordResponse(
        id=op.id,
        device_id=op.device_id,
        idempotency_key=op.idempotency_key,
        operation_type=op.operation_type,
        status=op.status,
        payload_hash=op.payload_hash,
        response_json=op.response_json,
        processed_at=op.processed_at,
    )


@router.post("/operations/{op_id}/retry")
def retry_sync_conflict(
    op_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Clear a rejected (never applied) operation so the device's queued copy is re-evaluated."""
    org_id = ctx.active_organization_id
    op = db.scalar(
        select(SyncOperation).where(
            SyncOperation.id == op_id, SyncOperation.organization_id == org_id
        )
    )
    if not op:
        raise HTTPException(status_code=404, detail="Sync operation not found")
    rejected = (
        op.status == "conflict"
        and isinstance(op.response_json, dict)
        and "status_code" in op.response_json
    )
    if not rejected:
        # Applied operations must never be replayed: it would duplicate accounting entries.
        raise HTTPException(
            status_code=409, detail="Only rejected (non-applied) conflicts can be retried"
        )
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="sync.conflict_retry",
            entity_type="sync_operation",
            entity_id=op.id,
            after_json={"idempotency_key": op.idempotency_key},
            ip_address=request.client.host if request.client else None,
        )
    )
    key = op.idempotency_key
    db.delete(op)
    db.commit()
    return {"idempotency_key": key, "status": "ready_for_retry"}
