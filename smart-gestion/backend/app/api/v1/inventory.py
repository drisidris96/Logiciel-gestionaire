"""Phase 5 Multi-Warehouse Inventory Management router: Warehouses, Stock Valuation, Entry/Exit/Adjustment/Damaged/Expired Operations, Atomic Transfers, Physical Inventory Counts, Immutable Stock Movements Ledger, and PDF Valuation Report."""


from __future__ import annotations

from typing import List
from decimal import Decimal
import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.models import (
    AuditLog,
    Branch,
    Inventory,
    Item,
    Organization,
    StockMovement,
    Unit,
    User,
    Warehouse,
)
from app.schemas.supply_chain import (
    DocumentLanguageLiteral,
    InventoryLevelResponse,
    InventoryOverviewResponse,
    InventorySummaryStats,
    PaginatedStockMovementsResponse,
    PhysicalCountCommitRequest,
    PhysicalCountCommitResponse,
    PhysicalCountVarianceItem,
    StockMovementResponse,
    StockOperationRequest,
    StockTransferRequest,
    WarehouseCreateRequest,
    WarehouseResponse,
    WarehouseUpdateRequest,
)
from app.services.supply_chain_pdf import InventoryPdfRow, render_inventory_valuation_pdf


router = APIRouter(tags=["Inventory & Warehouses"])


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
            detail="You are not authorized to access this branch warehouse",
        )


def _next_warehouse_code(db: Session, org_id: str) -> str:
    if db.get_bind().dialect.name == "postgresql":
        db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    existing = db.scalars(
        select(Warehouse.code).where(
            Warehouse.organization_id == org_id,
            Warehouse.code.like("WH-%"),
        )
    ).all()
    return f"WH-{len(existing) + 1:03d}"


def _require_stock_tracked_item(db: Session, org_id: str, item_id: str) -> Item:
    itm = db.scalar(select(Item).where(Item.id == item_id, Item.organization_id == org_id))
    if not itm:
        raise HTTPException(status_code=404, detail="Item not found")
    if not itm.track_inventory or itm.item_type in ("service", "non_stock"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Item '{itm.sku}' is a service/non-stock item and cannot generate inventory movements",
        )
    return itm


def _get_or_lock_inventory_row(
    db: Session, org_id: str, warehouse_id: str, item: Item
) -> Inventory:
    is_pg = db.get_bind().dialect.name == "postgresql"
    q = select(Inventory).where(
        Inventory.organization_id == org_id,
        Inventory.warehouse_id == warehouse_id,
        Inventory.item_id == item.id,
    )
    if is_pg:
        q = q.with_for_update()
    inv = db.scalar(q)
    if not inv:
        inv = Inventory(
            organization_id=org_id,
            warehouse_id=warehouse_id,
            item_id=item.id,
            quantity_on_hand=Decimal("0.0000"),
            reserved_quantity=Decimal("0.0000"),
            average_cost=_quant4(item.purchase_price),
        )
        db.add(inv)
        db.flush()
    return inv


def serialize_warehouses(db: Session, org_id: str, warehouses: list[Warehouse]) -> list[WarehouseResponse]:
    if not warehouses:
        return []
    wh_ids = [w.id for w in warehouses]
    branches = {
        b.id: b
        for b in db.scalars(select(Branch).where(Branch.organization_id == org_id)).all()
    }
    inv_rows = db.execute(
        select(
            Inventory.warehouse_id,
            Inventory.quantity_on_hand,
            Inventory.average_cost,
            Item.purchase_price,
        )
        .join(Item, Item.id == Inventory.item_id)
        .where(
            Inventory.organization_id == org_id,
            Inventory.warehouse_id.in_(wh_ids),
            Item.track_inventory.is_(True),
        )
    ).all()
    stats: dict[str, tuple[int, Decimal, Decimal]] = {}
    for wid, qoh, avg_c, pur_p in inv_rows:
        qty = _quant4(qoh)
        if qty <= Decimal("0"):
            continue
        cnt, tot_u, tot_v = stats.get(wid, (0, Decimal("0.0000"), Decimal("0.00")))
        eff_cost = Decimal(str(avg_c)) if Decimal(str(avg_c)) > 0 else Decimal(str(pur_p))
        stats[wid] = (
            cnt + 1,
            _quant4(tot_u + qty),
            _quant2(tot_v + _quant2(qty * eff_cost)),
        )

    out: list[WarehouseResponse] = []
    for w in warehouses:
        br = branches.get(w.branch_id)
        cnt, tot_u, tot_v = stats.get(w.id, (0, Decimal("0.0000"), Decimal("0.00")))
        out.append(
            WarehouseResponse(
                id=w.id,
                organization_id=w.organization_id,
                branch_id=w.branch_id,
                branch_name_ar=br.name_ar if br else "",
                branch_name_fr=br.name_fr if br else "",
                branch_name_en=br.name_en if br else "",
                code=w.code,
                name_ar=w.name_ar,
                name_fr=w.name_fr,
                name_en=w.name_en,
                is_default=w.is_default,
                is_active=w.is_active,
                distinct_items_count=cnt,
                total_units=tot_u,
                total_cost_value=tot_v,
            )
        )
    return out


@router.get("/warehouses", response_model=List[WarehouseResponse])
def list_warehouses(
    include_inactive: bool = Query(default=True),
    ctx: AuthContext = Depends(require_permission("inventory.view")),
    db: Session = Depends(get_db),
) -> list[WarehouseResponse]:
    """List branch-scoped warehouses with distinct SKU count, total units, and cost valuation."""
    org_id = ctx.active_organization_id
    stmt = select(Warehouse).where(Warehouse.organization_id == org_id)
    if not include_inactive:
        stmt = stmt.where(Warehouse.is_active.is_(True))
    if ctx.allowed_branch_ids is not None:
        stmt = stmt.where(Warehouse.branch_id.in_(ctx.allowed_branch_ids))
    rows = list(db.scalars(stmt.order_by(Warehouse.is_default.desc(), Warehouse.code.asc())).all())
    return serialize_warehouses(db, org_id, rows)


@router.post("/warehouses", response_model=WarehouseResponse, status_code=status.HTTP_201_CREATED)
def create_warehouse(
    payload: WarehouseCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("inventory.adjust")),
    db: Session = Depends(get_db),
) -> WarehouseResponse:
    """Create a new storage warehouse tied to an allowed branch."""
    org_id = ctx.active_organization_id
    _ensure_branch_allowed(ctx, payload.branch_id)
    branch = db.scalar(
        select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == org_id)
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Branch not found")

    clean_code = (
        payload.code.strip().upper()
        if payload.code and payload.code.strip()
        else _next_warehouse_code(db, org_id)
    )
    dup = db.scalar(
        select(Warehouse).where(Warehouse.organization_id == org_id, Warehouse.code == clean_code)
    )
    if dup:
        raise HTTPException(status_code=409, detail=f"Warehouse code '{clean_code}' already exists")

    if payload.is_default:
        for other in db.scalars(
            select(Warehouse).where(
                Warehouse.organization_id == org_id,
                Warehouse.branch_id == branch.id,
                Warehouse.is_default.is_(True),
            )
        ).all():
            other.is_default = False

    wh = Warehouse(
        organization_id=org_id,
        branch_id=branch.id,
        code=clean_code,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        is_default=payload.is_default,
        is_active=payload.is_active,
    )
    db.add(wh)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=branch.id,
            user_id=ctx.user.id,
            action="warehouses.created",
            entity_type="warehouse",
            entity_id=wh.id,
            after_json={"code": wh.code, "name_en": wh.name_en, "branch_id": branch.id},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(wh)
    return serialize_warehouses(db, org_id, [wh])[0]


@router.post("/warehouses/{warehouse_id}/update", response_model=WarehouseResponse)
def update_warehouse(
    warehouse_id: str,
    payload: WarehouseUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("inventory.adjust")),
    db: Session = Depends(get_db),
) -> WarehouseResponse:
    """Update warehouse names, default flag, or active status."""
    org_id = ctx.active_organization_id
    wh = db.scalar(
        select(Warehouse).where(Warehouse.id == warehouse_id, Warehouse.organization_id == org_id)
    )
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    _ensure_branch_allowed(ctx, wh.branch_id)

    if payload.is_default:
        for other in db.scalars(
            select(Warehouse).where(
                Warehouse.organization_id == org_id,
                Warehouse.branch_id == wh.branch_id,
                Warehouse.id != wh.id,
                Warehouse.is_default.is_(True),
            )
        ).all():
            other.is_default = False

    wh.name_ar = payload.name_ar.strip()
    wh.name_fr = payload.name_fr.strip()
    wh.name_en = payload.name_en.strip()
    wh.is_default = payload.is_default
    wh.is_active = payload.is_active

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=wh.branch_id,
            user_id=ctx.user.id,
            action="warehouses.updated",
            entity_type="warehouse",
            entity_id=wh.id,
            after_json={"code": wh.code, "is_default": wh.is_default, "is_active": wh.is_active},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(wh)
    return serialize_warehouses(db, org_id, [wh])[0]


def _query_inventory_levels(
    db: Session,
    ctx: AuthContext,
    *,
    warehouse_id: str | None = None,
    search: str | None = None,
    low_stock_only: bool = False,
) -> tuple[list[InventoryLevelResponse], InventorySummaryStats]:
    org_id = ctx.active_organization_id
    wh_stmt = select(Warehouse).where(
        Warehouse.organization_id == org_id, Warehouse.is_active.is_(True)
    )
    if ctx.allowed_branch_ids is not None:
        wh_stmt = wh_stmt.where(Warehouse.branch_id.in_(ctx.allowed_branch_ids))
    allowed_warehouses = list(
        db.scalars(wh_stmt.order_by(Warehouse.is_default.desc(), Warehouse.code.asc())).all()
    )
    wh_map = {w.id: w for w in allowed_warehouses}

    if warehouse_id:
        if warehouse_id not in wh_map:
            raise HTTPException(status_code=404, detail="Warehouse not found or unauthorized")
        target_warehouses = [wh_map[warehouse_id]]
    else:
        target_warehouses = allowed_warehouses

    tracked_items = list(
        db.scalars(
            select(Item)
            .where(
                Item.organization_id == org_id,
                Item.is_active.is_(True),
                Item.track_inventory.is_(True),
                Item.item_type.notin_(("service", "non_stock")),
            )
            .order_by(Item.sku.asc())
        ).all()
    )
    units = {
        u.id: u.code
        for u in db.scalars(select(Unit).where(Unit.organization_id == org_id)).all()
    }

    target_wh_ids = [w.id for w in target_warehouses]
    inv_map: dict[tuple[str, str], Inventory] = {}
    if target_wh_ids:
        for inv in db.scalars(
            select(Inventory).where(
                Inventory.organization_id == org_id,
                Inventory.warehouse_id.in_(target_wh_ids),
            )
        ).all():
            inv_map[(inv.warehouse_id, inv.item_id)] = inv

    dmg_exp_count = int(
        db.scalar(
            select(func.count(StockMovement.id)).where(
                StockMovement.organization_id == org_id,
                StockMovement.movement_type.in_(("damaged", "expired")),
            )
        )
        or 0
    )

    levels: list[InventoryLevelResponse] = []
    tot_cost_val = Decimal("0.00")
    tot_retail_val = Decimal("0.00")
    low_count = 0
    q_lower = search.strip().lower() if search and search.strip() else None

    for w in target_warehouses:
        for itm in tracked_items:
            inv = inv_map.get((w.id, itm.id))
            # If viewing ALL warehouses without filter, skip 0-qty rows in secondary non-default warehouses unless an Inventory row exists
            if not warehouse_id and inv is None and not w.is_default:
                continue
            qoh = _quant4(inv.quantity_on_hand) if inv else Decimal("0.0000")
            res_q = _quant4(inv.reserved_quantity) if inv else Decimal("0.0000")
            raw_avg = _quant4(inv.average_cost) if inv else Decimal("0.0000")
            pur_p = _quant2(itm.purchase_price)
            sell_p = _quant2(itm.selling_price)
            eff_cost = _quant2(raw_avg) if raw_avg > Decimal("0") else pur_p
            min_lvl = _quant4(itm.min_stock_level)
            is_low = qoh <= min_lvl

            cost_val = _quant2(max(qoh, Decimal("0")) * eff_cost)
            retail_val = _quant2(max(qoh, Decimal("0")) * sell_p)
            tot_cost_val = _quant2(tot_cost_val + cost_val)
            tot_retail_val = _quant2(tot_retail_val + retail_val)
            if is_low:
                low_count += 1

            if low_stock_only and not is_low:
                continue
            if q_lower and not (
                q_lower in itm.sku.lower()
                or q_lower in itm.name_ar.lower()
                or q_lower in itm.name_fr.lower()
                or q_lower in itm.name_en.lower()
                or (itm.primary_barcode and q_lower in itm.primary_barcode.lower())
            ):
                continue

            levels.append(
                InventoryLevelResponse(
                    warehouse_id=w.id,
                    warehouse_code=w.code,
                    warehouse_name_ar=w.name_ar,
                    warehouse_name_fr=w.name_fr,
                    warehouse_name_en=w.name_en,
                    item_id=itm.id,
                    sku=itm.sku,
                    primary_barcode=itm.primary_barcode,
                    name_ar=itm.name_ar,
                    name_fr=itm.name_fr,
                    name_en=itm.name_en,
                    unit_code=units.get(itm.unit_id) if itm.unit_id else None,
                    quantity_on_hand=qoh,
                    reserved_quantity=res_q,
                    min_stock_level=min_lvl,
                    is_low_stock=is_low,
                    average_cost=eff_cost,
                    purchase_price=pur_p,
                    selling_price=sell_p,
                    cost_valuation=cost_val,
                    retail_valuation=retail_val,
                )
            )

    summary = InventorySummaryStats(
        warehouse_count=len(allowed_warehouses),
        tracked_items_count=len(tracked_items),
        low_stock_count=low_count,
        damaged_expired_movements_count=dmg_exp_count,
        total_cost_valuation=tot_cost_val,
        total_retail_valuation=tot_retail_val,
    )
    return levels, summary


@router.get("/inventory", response_model=InventoryOverviewResponse)
def get_inventory_overview(
    warehouse_id: str | None = Query(default=None),
    search: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    ctx: AuthContext = Depends(require_permission("inventory.view")),
    db: Session = Depends(get_db),
) -> InventoryOverviewResponse:
    """Return per-warehouse inventory balances, low-stock flags, and cost/retail valuation KPIs."""
    levels, summary = _query_inventory_levels(
        db,
        ctx,
        warehouse_id=warehouse_id,
        search=search,
        low_stock_only=low_stock_only,
    )
    return InventoryOverviewResponse(levels=levels, summary=summary)


@router.post("/inventory/operations", response_model=StockMovementResponse)
def execute_stock_operation(
    payload: StockOperationRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("inventory.adjust")),
    db: Session = Depends(get_db),
) -> StockMovementResponse:
    """Record a stock entry, exit, direct quantity adjustment, damaged write-off, or expired write-off."""
    org_id = ctx.active_organization_id
    wh = db.scalar(
        select(Warehouse).where(
            Warehouse.id == payload.warehouse_id, Warehouse.organization_id == org_id
        )
    )
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    _ensure_branch_allowed(ctx, wh.branch_id)

    item = _require_stock_tracked_item(db, org_id, payload.item_id)
    inv = _get_or_lock_inventory_row(db, org_id, wh.id, item)

    cur_qty = _quant4(inv.quantity_on_hand)
    req_qty = _quant4(payload.quantity)
    cur_avg = _quant4(inv.average_cost) if Decimal(str(inv.average_cost)) > 0 else _quant4(item.purchase_price)
    unit_cost = _quant4(payload.unit_cost) if payload.unit_cost is not None else cur_avg

    op = payload.operation_type
    if op == "entry":
        if req_qty <= Decimal("0"):
            raise HTTPException(status_code=400, detail="Stock entry quantity must be greater than zero")
        delta = req_qty
        new_qty = _quant4(cur_qty + delta)
        if new_qty > Decimal("0"):
            base_val = max(cur_qty, Decimal("0")) * cur_avg + delta * unit_cost
            inv.average_cost = _quant4(base_val / new_qty)
        mv_type = "entry"
    elif op in ("exit", "damaged", "expired"):
        if req_qty <= Decimal("0"):
            raise HTTPException(status_code=400, detail="Stock write-off/exit quantity must be greater than zero")
        if cur_qty < req_qty:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Insufficient stock in '{wh.code}' for '{item.sku}': available {cur_qty}, requested {req_qty}",
            )
        delta = _quant4(-req_qty)
        new_qty = _quant4(cur_qty + delta)
        mv_type = "adjustment" if op == "exit" else op
    elif op == "adjustment":
        # Direct target quantity adjustment (`quantity` = new target quantity on hand)
        delta = _quant4(req_qty - cur_qty)
        if delta == Decimal("0"):
            raise HTTPException(status_code=400, detail="Target adjustment quantity matches current stock")
        new_qty = req_qty
        mv_type = "adjustment"
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported operation '{op}'")

    inv.quantity_on_hand = new_qty
    mv = StockMovement(
        organization_id=org_id,
        warehouse_id=wh.id,
        item_id=item.id,
        movement_type=mv_type,
        quantity_delta=delta,
        balance_after=new_qty,
        unit_cost=unit_cost,
        reference_type=f"manual_{op}",
        expiry_date=payload.expiry_date,
        notes=payload.notes.strip(),
        created_by_id=ctx.user.id,
    )
    db.add(mv)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=wh.branch_id,
            user_id=ctx.user.id,
            action=f"inventory.{op}",
            entity_type="inventory",
            entity_id=inv.id,
            before_json={"warehouse": wh.code, "sku": item.sku, "quantity_on_hand": str(cur_qty)},
            after_json={
                "warehouse": wh.code,
                "sku": item.sku,
                "delta": str(delta),
                "quantity_on_hand": str(new_qty),
                "notes": payload.notes.strip(),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(mv)
    return _serialize_movements(db, org_id, [mv])[0]


@router.post("/inventory/transfers")
def transfer_stock_between_warehouses(
    payload: StockTransferRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("inventory.adjust")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Atomically transfer physical stock from source warehouse to target warehouse with dual ledger entries."""
    org_id = ctx.active_organization_id
    if payload.source_warehouse_id == payload.target_warehouse_id:
        raise HTTPException(status_code=400, detail="Source and target warehouses must be different")

    src_wh = db.scalar(
        select(Warehouse).where(
            Warehouse.id == payload.source_warehouse_id, Warehouse.organization_id == org_id
        )
    )
    dst_wh = db.scalar(
        select(Warehouse).where(
            Warehouse.id == payload.target_warehouse_id, Warehouse.organization_id == org_id
        )
    )
    if not src_wh or not dst_wh:
        raise HTTPException(status_code=404, detail="Source or target warehouse not found")
    _ensure_branch_allowed(ctx, src_wh.branch_id)

    item = _require_stock_tracked_item(db, org_id, payload.item_id)
    qty = _quant4(payload.quantity)

    # Acquire locks in deterministic warehouse_id order to prevent AB/BA deadlocks
    ordered_ids = sorted([src_wh.id, dst_wh.id])
    locked_by_wh: dict[str, Inventory] = {}
    for wid in ordered_ids:
        locked_by_wh[wid] = _get_or_lock_inventory_row(db, org_id, wid, item)

    src_inv = locked_by_wh[src_wh.id]
    dst_inv = locked_by_wh[dst_wh.id]
    src_before = _quant4(src_inv.quantity_on_hand)
    dst_before = _quant4(dst_inv.quantity_on_hand)

    if src_before < qty:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Insufficient stock in '{src_wh.code}' for '{item.sku}': available {src_before}, requested {qty}",
        )

    src_cost = (
        _quant4(src_inv.average_cost)
        if Decimal(str(src_inv.average_cost)) > 0
        else _quant4(item.purchase_price)
    )
    dst_cost = (
        _quant4(dst_inv.average_cost)
        if Decimal(str(dst_inv.average_cost)) > 0
        else src_cost
    )

    src_after = _quant4(src_before - qty)
    dst_after = _quant4(dst_before + qty)
    if dst_after > Decimal("0"):
        dst_inv.average_cost = _quant4(
            (max(dst_before, Decimal("0")) * dst_cost + qty * src_cost) / dst_after
        )
    src_inv.quantity_on_hand = src_after
    dst_inv.quantity_on_hand = dst_after

    note_txt = (
        payload.notes.strip()
        if payload.notes and payload.notes.strip()
        else f"Transfer {src_wh.code} -> {dst_wh.code}"
    )
    mv_out = StockMovement(
        organization_id=org_id,
        warehouse_id=src_wh.id,
        item_id=item.id,
        movement_type="transfer_out",
        quantity_delta=_quant4(-qty),
        balance_after=src_after,
        unit_cost=src_cost,
        reference_type="warehouse_transfer",
        reference_id=dst_wh.id,
        notes=note_txt,
        created_by_id=ctx.user.id,
    )
    mv_in = StockMovement(
        organization_id=org_id,
        warehouse_id=dst_wh.id,
        item_id=item.id,
        movement_type="transfer_in",
        quantity_delta=qty,
        balance_after=dst_after,
        unit_cost=src_cost,
        reference_type="warehouse_transfer",
        reference_id=src_wh.id,
        notes=note_txt,
        created_by_id=ctx.user.id,
    )
    db.add_all([mv_out, mv_in])
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=src_wh.branch_id,
            user_id=ctx.user.id,
            action="inventory.transferred",
            entity_type="inventory",
            entity_id=item.id,
            before_json={src_wh.code: str(src_before), dst_wh.code: str(dst_before)},
            after_json={
                "sku": item.sku,
                "quantity": str(qty),
                src_wh.code: str(src_after),
                dst_wh.code: str(dst_after),
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return {
        "status": "transferred",
        "sku": item.sku,
        "quantity": str(qty),
        "source_balance_after": str(src_after),
        "target_balance_after": str(dst_after),
    }


@router.post("/inventory/physical-count", response_model=PhysicalCountCommitResponse)
def commit_physical_inventory_count(
    payload: PhysicalCountCommitRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("inventory.adjust")),
    db: Session = Depends(get_db),
) -> PhysicalCountCommitResponse:
    """Reconcile physical inventory count sheet against warehouse system balances, logging variance movements."""
    org_id = ctx.active_organization_id
    wh = db.scalar(
        select(Warehouse).where(
            Warehouse.id == payload.warehouse_id, Warehouse.organization_id == org_id
        )
    )
    if not wh:
        raise HTTPException(status_code=404, detail="Warehouse not found")
    _ensure_branch_allowed(ctx, wh.branch_id)

    counted_by_item = {ln.item_id: _quant4(ln.counted_quantity) for ln in payload.lines}
    variances: list[PhysicalCountVarianceItem] = []
    unchanged = 0
    note = (
        f"Physical inventory count: {payload.notes.strip()}"
        if payload.notes and payload.notes.strip()
        else f"Physical inventory count ({wh.code})"
    )

    for iid in sorted(counted_by_item.keys()):
        item = _require_stock_tracked_item(db, org_id, iid)
        inv = _get_or_lock_inventory_row(db, org_id, wh.id, item)
        sys_qty = _quant4(inv.quantity_on_hand)
        cnt_qty = counted_by_item[iid]
        delta = _quant4(cnt_qty - sys_qty)
        if delta == Decimal("0"):
            unchanged += 1
            continue

        unit_cost = (
            _quant4(inv.average_cost)
            if Decimal(str(inv.average_cost)) > 0
            else _quant4(item.purchase_price)
        )
        inv.quantity_on_hand = cnt_qty
        db.add(
            StockMovement(
                organization_id=org_id,
                warehouse_id=wh.id,
                item_id=item.id,
                movement_type="adjustment",
                quantity_delta=delta,
                balance_after=cnt_qty,
                unit_cost=unit_cost,
                reference_type="physical_count",
                notes=note,
                created_by_id=ctx.user.id,
            )
        )
        variances.append(
            PhysicalCountVarianceItem(
                item_id=item.id,
                sku=item.sku,
                system_quantity=sys_qty,
                counted_quantity=cnt_qty,
                variance_delta=delta,
            )
        )

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=wh.branch_id,
            user_id=ctx.user.id,
            action="inventory.physical_count",
            entity_type="warehouse",
            entity_id=wh.id,
            after_json={
                "warehouse": wh.code,
                "adjusted_items_count": len(variances),
                "unchanged_items_count": unchanged,
                "variances": [
                    {
                        "sku": v.sku,
                        "system": str(v.system_quantity),
                        "counted": str(v.counted_quantity),
                        "delta": str(v.variance_delta),
                    }
                    for v in variances
                ],
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return PhysicalCountCommitResponse(
        warehouse_id=wh.id,
        adjusted_items_count=len(variances),
        unchanged_items_count=unchanged,
        variances=variances,
    )


def _serialize_movements(
    db: Session, org_id: str, movements: list[StockMovement]
) -> list[StockMovementResponse]:
    if not movements:
        return []
    wh_ids = {m.warehouse_id for m in movements}
    itm_ids = {m.item_id for m in movements}
    usr_ids = {m.created_by_id for m in movements if m.created_by_id}

    whs = {w.id: w for w in db.scalars(select(Warehouse).where(Warehouse.id.in_(wh_ids))).all()}
    itms = {i.id: i for i in db.scalars(select(Item).where(Item.id.in_(itm_ids))).all()}
    usrs = (
        {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_(usr_ids))).all()}
        if usr_ids
        else {}
    )

    out: list[StockMovementResponse] = []
    for m in movements:
        w = whs.get(m.warehouse_id)
        it = itms.get(m.item_id)
        out.append(
            StockMovementResponse(
                id=m.id,
                warehouse_id=m.warehouse_id,
                warehouse_code=w.code if w else "",
                warehouse_name_ar=w.name_ar if w else "",
                warehouse_name_fr=w.name_fr if w else "",
                warehouse_name_en=w.name_en if w else "",
                item_id=m.item_id,
                sku=it.sku if it else "",
                item_name_ar=it.name_ar if it else "",
                item_name_fr=it.name_fr if it else "",
                item_name_en=it.name_en if it else "",
                movement_type=m.movement_type,
                quantity_delta=_quant4(m.quantity_delta),
                balance_after=_quant4(m.balance_after),
                unit_cost=_quant2(m.unit_cost),
                reference_type=m.reference_type,
                reference_id=m.reference_id,
                expiry_date=m.expiry_date,
                notes=m.notes,
                created_by_name=usrs.get(m.created_by_id) if m.created_by_id else None,
                created_at=m.created_at,
            )
        )
    return out


@router.get("/inventory/movements", response_model=PaginatedStockMovementsResponse)
def list_stock_movements(
    warehouse_id: str | None = Query(default=None),
    item_id: str | None = Query(default=None),
    movement_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: AuthContext = Depends(require_permission("inventory.view")),
    db: Session = Depends(get_db),
) -> PaginatedStockMovementsResponse:
    """List immutable stock movement ledger records with warehouse, item, and movement type filters."""
    org_id = ctx.active_organization_id
    stmt = (
        select(StockMovement)
        .join(Warehouse, Warehouse.id == StockMovement.warehouse_id)
        .join(Item, Item.id == StockMovement.item_id)
        .where(StockMovement.organization_id == org_id)
    )
    if ctx.allowed_branch_ids is not None:
        stmt = stmt.where(Warehouse.branch_id.in_(ctx.allowed_branch_ids))
    if warehouse_id:
        stmt = stmt.where(StockMovement.warehouse_id == warehouse_id)
    if item_id:
        stmt = stmt.where(StockMovement.item_id == item_id)
    if movement_type:
        stmt = stmt.where(StockMovement.movement_type == movement_type)
    if search and search.strip():
        like_q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Item.sku.ilike(like_q),
                Item.name_ar.ilike(like_q),
                Item.name_fr.ilike(like_q),
                Item.name_en.ilike(like_q),
                StockMovement.notes.ilike(like_q),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    total_pages = max(1, math.ceil(total / page_size))
    rows = list(
        db.scalars(
            stmt.order_by(StockMovement.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedStockMovementsResponse(
        movements=_serialize_movements(db, org_id, rows),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/inventory/report/pdf")
def export_inventory_valuation_pdf(
    warehouse_id: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    language: DocumentLanguageLiteral = Query(default="ar"),
    ctx: AuthContext = Depends(require_permission("inventory.view")),
    db: Session = Depends(get_db),
) -> Response:
    """Export an offline A4 Inventory Stock & Valuation Report PDF in Arabic (RTL), French, or English."""
    org_id = ctx.active_organization_id
    levels, summary = _query_inventory_levels(
        db, ctx, warehouse_id=warehouse_id, low_stock_only=low_stock_only
    )
    org = db.get(Organization, org_id)
    org_name = (
        (org.name_ar if language == "ar" else org.name_fr if language == "fr" else org.name_en)
        if org
        else "SMART GESTION"
    )
    wh_title: str | None = None
    if warehouse_id and levels:
        lv0 = levels[0]
        wh_title = (
            f"{lv0.warehouse_name_ar if language == 'ar' else lv0.warehouse_name_fr if language == 'fr' else lv0.warehouse_name_en} ({lv0.warehouse_code})"
        )

    pdf_bytes = render_inventory_valuation_pdf(
        org_name=org_name,
        warehouse_title=wh_title,
        currency_symbol="دج" if language == "ar" else "DZD",
        total_cost_valuation=summary.total_cost_valuation,
        total_retail_valuation=summary.total_retail_valuation,
        rows=[
            InventoryPdfRow(
                sku=lv.sku,
                item_name=lv.name_ar if language == "ar" else lv.name_fr if language == "fr" else lv.name_en,
                warehouse_name=lv.warehouse_code,
                quantity_on_hand=lv.quantity_on_hand,
                average_cost=lv.average_cost,
                cost_valuation=lv.cost_valuation,
            )
            for lv in levels
        ],
        language=language,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="inventory-valuation-{language}.pdf"'
        },
    )
