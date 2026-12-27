"""Phase 3 Unified Items (Products & Services), Hierarchical Categories, Units, and Activity Custom Fields router."""


from __future__ import annotations

from typing import List
from decimal import Decimal
import math

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.models import (
    AuditLog,
    BusinessActivity,
    CustomField,
    Inventory,
    Item,
    ItemBarcode,
    ItemCategory,
    Supplier,
    Unit,
    Warehouse,
)
from app.schemas.catalog import (
    CatalogSummaryStats,
    CategoryResponse,
    CreateCategoryRequest,
    CreateCustomFieldRequest,
    CreateItemRequest,
    CreateUnitRequest,
    CustomFieldDefinitionResponse,
    ItemBarcodeResponse,
    ItemResponse,
    PaginatedItemsResponse,
    SupplierLookupResponse,
    UnitResponse,
    UpdateCategoryRequest,
    UpdateItemRequest,
    UpdateUnitRequest,
)
from app.services.barcode_engine import (
    generate_internal_code128,
    generate_internal_ean13,
    is_valid_code128,
    is_valid_ean13,
)

router = APIRouter(tags=["Catalog — Items, Categories & Units"])


NON_STOCK_TYPES = {"service", "non_stock"}


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _validate_org_references(
    db: Session,
    org_id: str,
    *,
    category_id: str | None,
    unit_id: str | None,
    default_supplier_id: str | None,
    business_activity_id: str | None,
) -> None:
    """Ensure all foreign-key references belong to the active organization (or global business_activities)."""
    if category_id:
        cat = db.scalar(
            select(ItemCategory).where(
                ItemCategory.id == category_id,
                ItemCategory.organization_id == org_id,
            )
        )
        if not cat:
            raise HTTPException(status_code=400, detail="Selected category does not belong to this organization")

    if unit_id:
        unit = db.scalar(
            select(Unit).where(
                Unit.id == unit_id,
                Unit.organization_id == org_id,
            )
        )
        if not unit:
            raise HTTPException(status_code=400, detail="Selected unit does not belong to this organization")

    if default_supplier_id:
        sup = db.scalar(
            select(Supplier).where(
                Supplier.id == default_supplier_id,
                Supplier.organization_id == org_id,
            )
        )
        if not sup:
            raise HTTPException(status_code=400, detail="Selected supplier does not belong to this organization")

    if business_activity_id:
        act = db.scalar(select(BusinessActivity).where(BusinessActivity.id == business_activity_id))
        if not act:
            raise HTTPException(status_code=400, detail="Selected business activity does not exist")


def serialize_items_batch(
    db: Session,
    org_id: str,
    items: list[Item],
    allowed_branch_ids: list[str] | None = None,
) -> list[ItemResponse]:
    """Hydrate ItemResponse objects in batch without N+1 database queries."""
    if not items:
        return []

    item_ids = [i.id for i in items]

    cats = {
        c.id: c
        for c in db.scalars(
            select(ItemCategory).where(ItemCategory.organization_id == org_id)
        ).all()
    }
    units = {
        u.id: u
        for u in db.scalars(select(Unit).where(Unit.organization_id == org_id)).all()
    }
    suppliers = {
        s.id: s
        for s in db.scalars(select(Supplier).where(Supplier.organization_id == org_id)).all()
    }
    activities = {a.id: a for a in db.scalars(select(BusinessActivity)).all()}

    # Batch load barcodes ordered primary-first
    barcode_rows = db.scalars(
        select(ItemBarcode)
        .where(
            ItemBarcode.organization_id == org_id,
            ItemBarcode.item_id.in_(item_ids),
        )
        .order_by(ItemBarcode.is_primary.desc(), ItemBarcode.created_at.asc())
    ).all()
    barcodes_by_item: dict[str, list[ItemBarcodeResponse]] = {iid: [] for iid in item_ids}
    for bc in barcode_rows:
        barcodes_by_item[bc.item_id].append(
            ItemBarcodeResponse(
                id=bc.id,
                organization_id=bc.organization_id,
                item_id=bc.item_id,
                barcode_value=bc.barcode_value,
                barcode_standard=bc.barcode_standard,  # type: ignore[arg-type]
                is_internal_generated=bc.is_internal_generated,
                is_primary=bc.is_primary,
                created_at=bc.created_at,
            )
        )

    # Batch aggregate on-hand inventory quantities scoped to allowed branches
    inv_stmt = (
        select(Inventory.item_id, func.coalesce(func.sum(Inventory.quantity_on_hand), 0))
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .where(
            Inventory.organization_id == org_id,
            Inventory.item_id.in_(item_ids),
        )
    )
    if allowed_branch_ids is not None:
        if len(allowed_branch_ids) == 0:
            inv_stmt = inv_stmt.where(False)
        else:
            inv_stmt = inv_stmt.where(Warehouse.branch_id.in_(allowed_branch_ids))
    inv_stmt = inv_stmt.group_by(Inventory.item_id)

    stock_by_item: dict[str, Decimal] = {}
    for row_item_id, qty_sum in db.execute(inv_stmt).all():
        stock_by_item[row_item_id] = Decimal(str(qty_sum)).quantize(Decimal("0.0001"))

    results: list[ItemResponse] = []
    for itm in items:
        cat = cats.get(itm.category_id) if itm.category_id else None
        unit = units.get(itm.unit_id) if itm.unit_id else None
        sup = suppliers.get(itm.default_supplier_id) if itm.default_supplier_id else None
        act = activities.get(itm.business_activity_id) if itm.business_activity_id else None
        on_hand = stock_by_item.get(itm.id, Decimal("0.0000")) if itm.track_inventory else Decimal("0.0000")
        is_low = bool(itm.track_inventory and itm.is_active and on_hand <= itm.min_stock_level)

        results.append(
            ItemResponse(
                id=itm.id,
                organization_id=itm.organization_id,
                category_id=itm.category_id,
                category_name_ar=cat.name_ar if cat else None,
                category_name_fr=cat.name_fr if cat else None,
                category_name_en=cat.name_en if cat else None,
                unit_id=itm.unit_id,
                unit_code=unit.code if unit else None,
                unit_name_ar=unit.name_ar if unit else None,
                unit_name_fr=unit.name_fr if unit else None,
                unit_name_en=unit.name_en if unit else None,
                default_supplier_id=itm.default_supplier_id,
                supplier_name=sup.company_name if sup else None,
                business_activity_id=itm.business_activity_id,
                activity_name_ar=act.name_ar if act else None,
                activity_name_fr=act.name_fr if act else None,
                activity_name_en=act.name_en if act else None,
                item_type=itm.item_type,  # type: ignore[arg-type]
                sku=itm.sku,
                primary_barcode=itm.primary_barcode,
                name_ar=itm.name_ar,
                name_fr=itm.name_fr,
                name_en=itm.name_en,
                description=itm.description,
                purchase_price=Decimal(str(itm.purchase_price)).quantize(Decimal("0.01")),
                selling_price=Decimal(str(itm.selling_price)).quantize(Decimal("0.01")),
                wholesale_price=Decimal(str(itm.wholesale_price)).quantize(Decimal("0.01")),
                tax_rate=Decimal(str(itm.tax_rate)).quantize(Decimal("0.01")),
                track_inventory=itm.track_inventory,
                min_stock_level=Decimal(str(itm.min_stock_level)).quantize(Decimal("0.0001")),
                stock_on_hand=on_hand,
                is_low_stock=is_low,
                image_url=itm.image_url,
                custom_attributes_json=itm.custom_attributes_json,
                is_active=itm.is_active,
                version_number=itm.version_number,
                barcodes=barcodes_by_item.get(itm.id, []),
                created_at=itm.created_at,
                updated_at=itm.updated_at,
            )
        )
    return results


def _compute_catalog_summary(
    db: Session, org_id: str, allowed_branch_ids: list[str] | None
) -> CatalogSummaryStats:
    all_items = db.scalars(select(Item).where(Item.organization_id == org_id)).all()
    if not all_items:
        return CatalogSummaryStats(
            total_items=0,
            active_items=0,
            physical_count=0,
            service_count=0,
            low_stock_count=0,
            without_barcode_count=0,
        )

    item_ids = [i.id for i in all_items]
    bc_item_ids = set(
        db.scalars(
            select(ItemBarcode.item_id)
            .where(ItemBarcode.organization_id == org_id, ItemBarcode.item_id.in_(item_ids))
            .distinct()
        ).all()
    )

    inv_stmt = (
        select(Inventory.item_id, func.coalesce(func.sum(Inventory.quantity_on_hand), 0))
        .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
        .where(Inventory.organization_id == org_id, Inventory.item_id.in_(item_ids))
    )
    if allowed_branch_ids is not None:
        if len(allowed_branch_ids) == 0:
            inv_stmt = inv_stmt.where(False)
        else:
            inv_stmt = inv_stmt.where(Warehouse.branch_id.in_(allowed_branch_ids))
    inv_stmt = inv_stmt.group_by(Inventory.item_id)
    stock_map = {iid: Decimal(str(q)) for iid, q in db.execute(inv_stmt).all()}

    active_count = 0
    physical_count = 0
    service_count = 0
    low_stock_count = 0
    without_bc_count = 0

    for itm in all_items:
        if itm.is_active:
            active_count += 1
        if itm.item_type == "physical":
            physical_count += 1
        elif itm.item_type == "service":
            service_count += 1
        if itm.is_active and not itm.primary_barcode and itm.id not in bc_item_ids:
            without_bc_count += 1
        if itm.is_active and itm.track_inventory:
            qty = stock_map.get(itm.id, Decimal("0"))
            if qty <= itm.min_stock_level:
                low_stock_count += 1

    return CatalogSummaryStats(
        total_items=len(all_items),
        active_items=active_count,
        physical_count=physical_count,
        service_count=service_count,
        low_stock_count=low_stock_count,
        without_barcode_count=without_bc_count,
    )


# ---------------------------------------------------------------------------
# Unified Items Endpoints
# ---------------------------------------------------------------------------


@router.get("/items", response_model=PaginatedItemsResponse)
def list_items(
    search: str | None = Query(default=None),
    category_id: str | None = Query(default=None),
    item_type: str | None = Query(default=None),
    business_activity_id: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    missing_barcode_only: bool = Query(default=False),
    low_stock_only: bool = Query(default=False),
    sort_by: str = Query(default="updated_at"),
    sort_dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    ctx: AuthContext = Depends(require_permission("items.view")),
    db: Session = Depends(get_db),
) -> PaginatedItemsResponse:
    """Search, filter, sort, and paginate unified catalog items for the active organization."""
    org_id = ctx.active_organization_id
    stmt = select(Item).where(Item.organization_id == org_id)

    if search and search.strip():
        term = f"%{search.strip()}%"
        barcode_subq = select(ItemBarcode.item_id).where(
            ItemBarcode.organization_id == org_id,
            ItemBarcode.barcode_value.ilike(term),
        )
        stmt = stmt.where(
            or_(
                Item.name_ar.ilike(term),
                Item.name_fr.ilike(term),
                Item.name_en.ilike(term),
                Item.sku.ilike(term),
                Item.primary_barcode.ilike(term),
                Item.id.in_(barcode_subq),
            )
        )

    if category_id:
        stmt = stmt.where(Item.category_id == category_id)
    if item_type:
        stmt = stmt.where(Item.item_type == item_type)
    if business_activity_id:
        stmt = stmt.where(Item.business_activity_id == business_activity_id)
    if is_active is not None:
        stmt = stmt.where(Item.is_active == is_active)

    if missing_barcode_only:
        has_bc_subq = select(ItemBarcode.item_id).where(ItemBarcode.organization_id == org_id)
        stmt = stmt.where(
            or_(Item.primary_barcode.is_(None), Item.primary_barcode == ""),
            ~Item.id.in_(has_bc_subq),
        )

    if low_stock_only:
        stmt = stmt.where(Item.track_inventory.is_(True))
        inv_sub_stmt = (
            select(
                Inventory.item_id.label("iid"),
                func.coalesce(func.sum(Inventory.quantity_on_hand), 0).label("qty"),
            )
            .join(Warehouse, Warehouse.id == Inventory.warehouse_id)
            .where(Inventory.organization_id == org_id)
        )
        if ctx.allowed_branch_ids is not None:
            if len(ctx.allowed_branch_ids) == 0:
                inv_sub_stmt = inv_sub_stmt.where(False)
            else:
                inv_sub_stmt = inv_sub_stmt.where(Warehouse.branch_id.in_(ctx.allowed_branch_ids))
        inv_sub = inv_sub_stmt.group_by(Inventory.item_id).subquery()
        stmt = stmt.outerjoin(inv_sub, inv_sub.c.iid == Item.id).where(
            func.coalesce(inv_sub.c.qty, 0) <= Item.min_stock_level
        )

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    sort_columns = {
        "name": Item.name_ar,
        "name_ar": Item.name_ar,
        "name_fr": Item.name_fr,
        "name_en": Item.name_en,
        "sku": Item.sku,
        "selling_price": Item.selling_price,
        "purchase_price": Item.purchase_price,
        "created_at": Item.created_at,
        "updated_at": Item.updated_at,
    }
    sort_col = sort_columns.get(sort_by, Item.updated_at)
    order_expr = sort_col.asc() if sort_dir.lower() == "asc" else sort_col.desc()

    offset = (page - 1) * page_size
    rows = list(db.scalars(stmt.order_by(order_expr, Item.sku.asc()).offset(offset).limit(page_size)).all())
    hydrated = serialize_items_batch(db, org_id, rows, ctx.allowed_branch_ids)
    summary = _compute_catalog_summary(db, org_id, ctx.allowed_branch_ids)
    total_pages = max(1, math.ceil(total / page_size))

    return PaginatedItemsResponse(
        items=hydrated,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        summary=summary,
    )


@router.get("/items/{item_id}", response_model=ItemResponse)
def get_item(
    item_id: str,
    ctx: AuthContext = Depends(require_permission("items.view")),
    db: Session = Depends(get_db),
) -> ItemResponse:
    """Retrieve a single catalog item with all barcodes and on-hand stock."""
    itm = db.scalar(
        select(Item).where(
            Item.id == item_id,
            Item.organization_id == ctx.active_organization_id,
        )
    )
    if not itm:
        raise HTTPException(status_code=404, detail="Item not found")
    return serialize_items_batch(db, ctx.active_organization_id, [itm], ctx.allowed_branch_ids)[0]


@router.post("/items", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: CreateItemRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> ItemResponse:
    """Create a physical product, service, non-stock item, package, or custom item."""
    org_id = ctx.active_organization_id
    clean_sku = payload.sku.strip().upper()

    existing_sku = db.scalar(
        select(Item).where(Item.organization_id == org_id, func.upper(Item.sku) == clean_sku)
    )
    if existing_sku:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"SKU '{clean_sku}' already exists in this organization",
        )

    _validate_org_references(
        db,
        org_id,
        category_id=payload.category_id,
        unit_id=payload.unit_id,
        default_supplier_id=payload.default_supplier_id,
        business_activity_id=payload.business_activity_id,
    )

    # Services and non-stock items must never track stock or generate inventory movements
    effective_track = False if payload.item_type in NON_STOCK_TYPES else payload.track_inventory
    effective_min_stock = Decimal("0.0000") if not effective_track else payload.min_stock_level

    resolved_barcode: str | None = None
    resolved_std = payload.initial_barcode_standard
    is_internal_bc = False

    if payload.initial_barcode and payload.initial_barcode.strip():
        candidate = payload.initial_barcode.strip()
        if resolved_std == "EAN13" and not is_valid_ean13(candidate):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid EAN-13 barcode: must be 13 digits with a valid modulo-10 check digit",
            )
        if resolved_std == "CODE128" and not is_valid_code128(candidate):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Code 128 barcode: must contain 1..64 printable ASCII characters",
            )
        conflict = db.scalar(
            select(ItemBarcode).where(
                ItemBarcode.organization_id == org_id,
                ItemBarcode.barcode_value == candidate,
            )
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Barcode '{candidate}' is already assigned to another item",
            )
        resolved_barcode = candidate
        is_internal_bc = resolved_std == "EAN13" and candidate.startswith("200")
    elif payload.auto_generate_barcode:
        existing_codes = set(
            db.scalars(
                select(ItemBarcode.barcode_value).where(ItemBarcode.organization_id == org_id)
            ).all()
        )
        if resolved_std == "EAN13":
            resolved_barcode = generate_internal_ean13(existing_codes, len(existing_codes) + 1)
        else:
            resolved_barcode = generate_internal_code128(
                clean_sku, existing_codes, len(existing_codes) + 1
            )
        is_internal_bc = True

    itm = Item(
        organization_id=org_id,
        category_id=payload.category_id or None,
        unit_id=payload.unit_id or None,
        default_supplier_id=payload.default_supplier_id or None,
        business_activity_id=payload.business_activity_id or None,
        item_type=payload.item_type,
        sku=clean_sku,
        primary_barcode=resolved_barcode,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        description=payload.description.strip() if payload.description else None,
        purchase_price=payload.purchase_price.quantize(Decimal("0.01")),
        selling_price=payload.selling_price.quantize(Decimal("0.01")),
        wholesale_price=payload.wholesale_price.quantize(Decimal("0.01")),
        tax_rate=payload.tax_rate.quantize(Decimal("0.01")),
        track_inventory=effective_track,
        min_stock_level=effective_min_stock.quantize(Decimal("0.0001")),
        image_url=payload.image_url,
        custom_attributes_json=payload.custom_attributes_json,
        is_active=payload.is_active,
        version_number=1,
    )
    db.add(itm)
    db.flush()

    if resolved_barcode:
        db.add(
            ItemBarcode(
                organization_id=org_id,
                item_id=itm.id,
                barcode_value=resolved_barcode,
                barcode_standard=resolved_std,
                is_internal_generated=is_internal_bc,
                is_primary=True,
            )
        )

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=ctx.user.default_branch_id,
            user_id=ctx.user.id,
            action="items.created",
            entity_type="item",
            entity_id=itm.id,
            after_json={
                "sku": itm.sku,
                "item_type": itm.item_type,
                "name_ar": itm.name_ar,
                "selling_price": str(itm.selling_price),
                "track_inventory": itm.track_inventory,
                "primary_barcode": itm.primary_barcode,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(itm)
    return serialize_items_batch(db, org_id, [itm], ctx.allowed_branch_ids)[0]


def _apply_item_update(
    item_id: str,
    payload: UpdateItemRequest,
    request: Request,
    ctx: AuthContext,
    db: Session,
) -> ItemResponse:
    org_id = ctx.active_organization_id
    itm = db.scalar(select(Item).where(Item.id == item_id, Item.organization_id == org_id))
    if not itm:
        raise HTTPException(status_code=404, detail="Item not found")

    clean_sku = payload.sku.strip().upper()
    if clean_sku != itm.sku.upper():
        conflict = db.scalar(
            select(Item).where(
                Item.organization_id == org_id,
                func.upper(Item.sku) == clean_sku,
                Item.id != itm.id,
            )
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"SKU '{clean_sku}' already exists in this organization",
            )

    _validate_org_references(
        db,
        org_id,
        category_id=payload.category_id,
        unit_id=payload.unit_id,
        default_supplier_id=payload.default_supplier_id,
        business_activity_id=payload.business_activity_id,
    )

    old_prices = {
        "purchase_price": str(Decimal(str(itm.purchase_price)).quantize(Decimal("0.01"))),
        "selling_price": str(Decimal(str(itm.selling_price)).quantize(Decimal("0.01"))),
        "wholesale_price": str(Decimal(str(itm.wholesale_price)).quantize(Decimal("0.01"))),
    }
    new_purchase = payload.purchase_price.quantize(Decimal("0.01"))
    new_selling = payload.selling_price.quantize(Decimal("0.01"))
    new_wholesale = payload.wholesale_price.quantize(Decimal("0.01"))
    new_prices = {
        "purchase_price": str(new_purchase),
        "selling_price": str(new_selling),
        "wholesale_price": str(new_wholesale),
    }

    before_snapshot = {
        "sku": itm.sku,
        "item_type": itm.item_type,
        "name_ar": itm.name_ar,
        "is_active": itm.is_active,
        **old_prices,
    }

    effective_track = False if payload.item_type in NON_STOCK_TYPES else payload.track_inventory
    effective_min_stock = Decimal("0.0000") if not effective_track else payload.min_stock_level

    itm.item_type = payload.item_type
    itm.sku = clean_sku
    itm.name_ar = payload.name_ar.strip()
    itm.name_fr = payload.name_fr.strip()
    itm.name_en = payload.name_en.strip()
    itm.description = payload.description.strip() if payload.description else None
    itm.category_id = payload.category_id or None
    itm.unit_id = payload.unit_id or None
    itm.default_supplier_id = payload.default_supplier_id or None
    itm.business_activity_id = payload.business_activity_id or None
    itm.purchase_price = new_purchase
    itm.selling_price = new_selling
    itm.wholesale_price = new_wholesale
    itm.tax_rate = payload.tax_rate.quantize(Decimal("0.01"))
    itm.track_inventory = effective_track
    itm.min_stock_level = effective_min_stock.quantize(Decimal("0.0001"))
    itm.image_url = payload.image_url
    itm.custom_attributes_json = payload.custom_attributes_json
    itm.is_active = payload.is_active
    itm.version_number = (itm.version_number or 1) + 1

    # Record dedicated sensitive price-change audit event if any price changed (Section 24)
    if old_prices != new_prices:
        db.add(
            AuditLog(
                organization_id=org_id,
                branch_id=ctx.user.default_branch_id,
                user_id=ctx.user.id,
                action="items.price_changed",
                entity_type="item",
                entity_id=itm.id,
                before_json={"sku": itm.sku, **old_prices},
                after_json={"sku": itm.sku, **new_prices},
                ip_address=_client_ip(request),
            )
        )

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=ctx.user.default_branch_id,
            user_id=ctx.user.id,
            action="items.updated",
            entity_type="item",
            entity_id=itm.id,
            before_json=before_snapshot,
            after_json={
                "sku": itm.sku,
                "item_type": itm.item_type,
                "name_ar": itm.name_ar,
                "is_active": itm.is_active,
                "track_inventory": itm.track_inventory,
                **new_prices,
            },
            ip_address=_client_ip(request),
        )
    )

    db.commit()
    db.refresh(itm)
    return serialize_items_batch(db, org_id, [itm], ctx.allowed_branch_ids)[0]


@router.put("/items/{item_id}", response_model=ItemResponse)
def update_item_put(
    item_id: str,
    payload: UpdateItemRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> ItemResponse:
    return _apply_item_update(item_id, payload, request, ctx, db)


@router.post("/items/{item_id}", response_model=ItemResponse)
def update_item_post(
    item_id: str,
    payload: UpdateItemRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> ItemResponse:
    return _apply_item_update(item_id, payload, request, ctx, db)


@router.post("/items/{item_id}/toggle-status", response_model=ItemResponse)
def toggle_item_status(
    item_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> ItemResponse:
    """Activate or deactivate (archive) an item without deleting historical records."""
    org_id = ctx.active_organization_id
    itm = db.scalar(select(Item).where(Item.id == item_id, Item.organization_id == org_id))
    if not itm:
        raise HTTPException(status_code=404, detail="Item not found")

    prev = itm.is_active
    itm.is_active = not prev
    itm.version_number = (itm.version_number or 1) + 1

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=ctx.user.default_branch_id,
            user_id=ctx.user.id,
            action="items.status_changed",
            entity_type="item",
            entity_id=itm.id,
            before_json={"sku": itm.sku, "is_active": prev},
            after_json={"sku": itm.sku, "is_active": itm.is_active},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(itm)
    return serialize_items_batch(db, org_id, [itm], ctx.allowed_branch_ids)[0]


# ---------------------------------------------------------------------------
# Item Categories Endpoints
# ---------------------------------------------------------------------------


def _serialize_categories(db: Session, org_id: str) -> list[CategoryResponse]:
    cats = db.scalars(
        select(ItemCategory)
        .where(ItemCategory.organization_id == org_id)
        .order_by(ItemCategory.created_at.asc())
    ).all()
    by_id = {c.id: c for c in cats}
    counts = dict(
        db.execute(
            select(Item.category_id, func.count(Item.id))
            .where(Item.organization_id == org_id, Item.category_id.is_not(None))
            .group_by(Item.category_id)
        ).all()
    )
    return [
        CategoryResponse(
            id=c.id,
            organization_id=c.organization_id,
            parent_id=c.parent_id,
            parent_name_ar=by_id[c.parent_id].name_ar if c.parent_id and c.parent_id in by_id else None,
            parent_name_fr=by_id[c.parent_id].name_fr if c.parent_id and c.parent_id in by_id else None,
            parent_name_en=by_id[c.parent_id].name_en if c.parent_id and c.parent_id in by_id else None,
            name_ar=c.name_ar,
            name_fr=c.name_fr,
            name_en=c.name_en,
            is_active=c.is_active,
            item_count=int(counts.get(c.id, 0)),
            created_at=c.created_at,
        )
        for c in cats
    ]


@router.get("/categories", response_model=List[CategoryResponse])
def list_categories(
    ctx: AuthContext = Depends(require_permission("items.view")),
    db: Session = Depends(get_db),
) -> list[CategoryResponse]:
    return _serialize_categories(db, ctx.active_organization_id)


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CreateCategoryRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    org_id = ctx.active_organization_id
    if payload.parent_id:
        parent = db.scalar(
            select(ItemCategory).where(
                ItemCategory.id == payload.parent_id,
                ItemCategory.organization_id == org_id,
            )
        )
        if not parent:
            raise HTTPException(status_code=400, detail="Parent category not found in this organization")

    cat = ItemCategory(
        organization_id=org_id,
        parent_id=payload.parent_id or None,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        is_active=payload.is_active,
    )
    db.add(cat)
    db.flush()
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="categories.created",
            entity_type="item_category",
            entity_id=cat.id,
            after_json={"name_ar": cat.name_ar, "name_fr": cat.name_fr, "name_en": cat.name_en},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    all_cats = _serialize_categories(db, org_id)
    return next(c for c in all_cats if c.id == cat.id)


def _apply_category_update(
    category_id: str,
    payload: UpdateCategoryRequest,
    request: Request,
    ctx: AuthContext,
    db: Session,
) -> CategoryResponse:
    org_id = ctx.active_organization_id
    cat = db.scalar(
        select(ItemCategory).where(
            ItemCategory.id == category_id,
            ItemCategory.organization_id == org_id,
        )
    )
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")

    if payload.parent_id:
        if payload.parent_id == cat.id:
            raise HTTPException(status_code=400, detail="A category cannot be its own parent")
        parent = db.scalar(
            select(ItemCategory).where(
                ItemCategory.id == payload.parent_id,
                ItemCategory.organization_id == org_id,
            )
        )
        if not parent:
            raise HTTPException(status_code=400, detail="Parent category not found in this organization")

    cat.parent_id = payload.parent_id or None
    cat.name_ar = payload.name_ar.strip()
    cat.name_fr = payload.name_fr.strip()
    cat.name_en = payload.name_en.strip()
    cat.is_active = payload.is_active

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="categories.updated",
            entity_type="item_category",
            entity_id=cat.id,
            after_json={"name_ar": cat.name_ar, "is_active": cat.is_active},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    all_cats = _serialize_categories(db, org_id)
    return next(c for c in all_cats if c.id == cat.id)


@router.put("/categories/{category_id}", response_model=CategoryResponse)
def update_category_put(
    category_id: str,
    payload: UpdateCategoryRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    return _apply_category_update(category_id, payload, request, ctx, db)


@router.post("/categories/{category_id}", response_model=CategoryResponse)
def update_category_post(
    category_id: str,
    payload: UpdateCategoryRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> CategoryResponse:
    return _apply_category_update(category_id, payload, request, ctx, db)


# ---------------------------------------------------------------------------
# Units of Measurement Endpoints
# ---------------------------------------------------------------------------


def _serialize_units(db: Session, org_id: str) -> list[UnitResponse]:
    units = db.scalars(
        select(Unit).where(Unit.organization_id == org_id).order_by(Unit.created_at.asc())
    ).all()
    counts = dict(
        db.execute(
            select(Item.unit_id, func.count(Item.id))
            .where(Item.organization_id == org_id, Item.unit_id.is_not(None))
            .group_by(Item.unit_id)
        ).all()
    )
    return [
        UnitResponse(
            id=u.id,
            organization_id=u.organization_id,
            code=u.code,
            name_ar=u.name_ar,
            name_fr=u.name_fr,
            name_en=u.name_en,
            allow_decimals=u.allow_decimals,
            item_count=int(counts.get(u.id, 0)),
            created_at=u.created_at,
        )
        for u in units
    ]


@router.get("/units", response_model=List[UnitResponse])
def list_units(
    ctx: AuthContext = Depends(require_permission("items.view")),
    db: Session = Depends(get_db),
) -> list[UnitResponse]:
    return _serialize_units(db, ctx.active_organization_id)


@router.post("/units", response_model=UnitResponse, status_code=status.HTTP_201_CREATED)
def create_unit(
    payload: CreateUnitRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> UnitResponse:
    org_id = ctx.active_organization_id
    clean_code = payload.code.strip().upper()
    dup = db.scalar(
        select(Unit).where(Unit.organization_id == org_id, func.upper(Unit.code) == clean_code)
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Unit code '{clean_code}' already exists in this organization",
        )

    unit = Unit(
        organization_id=org_id,
        code=clean_code,
        name_ar=payload.name_ar.strip(),
        name_fr=payload.name_fr.strip(),
        name_en=payload.name_en.strip(),
        allow_decimals=payload.allow_decimals,
    )
    db.add(unit)
    db.flush()
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="units.created",
            entity_type="unit",
            entity_id=unit.id,
            after_json={"code": unit.code, "name_ar": unit.name_ar, "allow_decimals": unit.allow_decimals},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return next(u for u in _serialize_units(db, org_id) if u.id == unit.id)


def _apply_unit_update(
    unit_id: str,
    payload: UpdateUnitRequest,
    request: Request,
    ctx: AuthContext,
    db: Session,
) -> UnitResponse:
    org_id = ctx.active_organization_id
    unit = db.scalar(select(Unit).where(Unit.id == unit_id, Unit.organization_id == org_id))
    if not unit:
        raise HTTPException(status_code=404, detail="Unit not found")

    clean_code = payload.code.strip().upper()
    dup = db.scalar(
        select(Unit).where(
            Unit.organization_id == org_id,
            func.upper(Unit.code) == clean_code,
            Unit.id != unit.id,
        )
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Unit code '{clean_code}' already exists in this organization",
        )

    unit.code = clean_code
    unit.name_ar = payload.name_ar.strip()
    unit.name_fr = payload.name_fr.strip()
    unit.name_en = payload.name_en.strip()
    unit.allow_decimals = payload.allow_decimals

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="units.updated",
            entity_type="unit",
            entity_id=unit.id,
            after_json={"code": unit.code, "name_ar": unit.name_ar, "allow_decimals": unit.allow_decimals},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return next(u for u in _serialize_units(db, org_id) if u.id == unit.id)


@router.put("/units/{unit_id}", response_model=UnitResponse)
def update_unit_put(
    unit_id: str,
    payload: UpdateUnitRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> UnitResponse:
    return _apply_unit_update(unit_id, payload, request, ctx, db)


@router.post("/units/{unit_id}", response_model=UnitResponse)
def update_unit_post(
    unit_id: str,
    payload: UpdateUnitRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> UnitResponse:
    return _apply_unit_update(unit_id, payload, request, ctx, db)


# ---------------------------------------------------------------------------
# Suppliers Lookup & Activity-Scoped Item Custom Fields
# ---------------------------------------------------------------------------


@router.get("/catalog/suppliers-lookup", response_model=List[SupplierLookupResponse])
def list_suppliers_for_catalog(
    ctx: AuthContext = Depends(require_permission("items.view")),
    db: Session = Depends(get_db),
) -> list[SupplierLookupResponse]:
    """Return active suppliers of the active organization for item supplier assignment."""
    rows = db.scalars(
        select(Supplier)
        .where(
            Supplier.organization_id == ctx.active_organization_id,
            Supplier.is_archived.is_(False),
        )
        .order_by(Supplier.company_name.asc())
    ).all()
    return [SupplierLookupResponse(id=s.id, code=s.code, company_name=s.company_name) for s in rows]


@router.get("/catalog/custom-fields", response_model=List[CustomFieldDefinitionResponse])
def list_item_custom_fields(
    ctx: AuthContext = Depends(require_permission("items.view")),
    db: Session = Depends(get_db),
) -> list[CustomFieldDefinitionResponse]:
    """List configurable custom fields defined for items (optionally scoped by business activity)."""
    org_id = ctx.active_organization_id
    activities = {a.id: a for a in db.scalars(select(BusinessActivity)).all()}
    fields = db.scalars(
        select(CustomField)
        .where(
            CustomField.organization_id == org_id,
            CustomField.entity_type == "item",
        )
        .order_by(CustomField.created_at.asc())
    ).all()
    return [
        CustomFieldDefinitionResponse(
            id=f.id,
            organization_id=f.organization_id,
            business_activity_id=f.business_activity_id,
            activity_name_ar=activities[f.business_activity_id].name_ar if f.business_activity_id in activities else None,
            activity_name_fr=activities[f.business_activity_id].name_fr if f.business_activity_id in activities else None,
            activity_name_en=activities[f.business_activity_id].name_en if f.business_activity_id in activities else None,
            entity_type=f.entity_type,
            field_key=f.field_key,
            label_ar=f.label_ar,
            label_fr=f.label_fr,
            label_en=f.label_en,
            field_type=f.field_type,
            options_json=f.options_json,
            is_required=f.is_required,
            is_active=f.is_active,
        )
        for f in fields
    ]


@router.post(
    "/catalog/custom-fields",
    response_model=CustomFieldDefinitionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_item_custom_field(
    payload: CreateCustomFieldRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> CustomFieldDefinitionResponse:
    org_id = ctx.active_organization_id
    clean_key = payload.field_key.strip().lower()
    dup = db.scalar(
        select(CustomField).where(
            CustomField.organization_id == org_id,
            CustomField.entity_type == "item",
            CustomField.field_key == clean_key,
        )
    )
    if dup:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Custom field '{clean_key}' already exists for items",
        )

    if payload.business_activity_id:
        act = db.scalar(
            select(BusinessActivity).where(BusinessActivity.id == payload.business_activity_id)
        )
        if not act:
            raise HTTPException(status_code=400, detail="Business activity not found")

    cf = CustomField(
        organization_id=org_id,
        business_activity_id=payload.business_activity_id or None,
        entity_type="item",
        field_key=clean_key,
        label_ar=payload.label_ar.strip(),
        label_fr=payload.label_fr.strip(),
        label_en=payload.label_en.strip(),
        field_type=payload.field_type,
        options_json=payload.options_json,
        is_required=payload.is_required,
        is_active=True,
    )
    db.add(cf)
    db.flush()
    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="custom_fields.created",
            entity_type="custom_field",
            entity_id=cf.id,
            after_json={"field_key": cf.field_key, "field_type": cf.field_type},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    all_fields = list_item_custom_fields(ctx=ctx, db=db)
    return next(f for f in all_fields if f.id == cf.id)


@router.post("/catalog/custom-fields/{field_id}/toggle", response_model=CustomFieldDefinitionResponse)
def toggle_item_custom_field(
    field_id: str,
    ctx: AuthContext = Depends(require_permission("items.manage")),
    db: Session = Depends(get_db),
) -> CustomFieldDefinitionResponse:
    cf = db.scalar(
        select(CustomField).where(
            CustomField.id == field_id,
            CustomField.organization_id == ctx.active_organization_id,
            CustomField.entity_type == "item",
        )
    )
    if not cf:
        raise HTTPException(status_code=404, detail="Custom field not found")
    cf.is_active = not cf.is_active
    db.commit()
    all_fields = list_item_custom_fields(ctx=ctx, db=db)
    return next(f for f in all_fields if f.id == cf.id)
