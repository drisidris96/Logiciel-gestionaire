"""Phase 3 Barcode Management router: EAN-13 & Code 128 generation, multi-barcode assignment, lookup, SVG preview, and PDF label export."""


from __future__ import annotations
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.api.v1.catalog import serialize_items_batch
from app.core.database import get_db
from app.models import AuditLog, Currency, Item, ItemBarcode, Organization
from app.schemas.catalog import (
    AssignBarcodeRequest,
    BarcodeLabelPdfRequest,
    BarcodeLookupResponse,
    BarcodeStandardLiteral,
    BulkGenerateBarcodesRequest,
    BulkGenerateBarcodesResponse,
    GenerateBarcodeRequest,
    GenerateBarcodeResponse,
    ItemBarcodeResponse,
)
from app.services.barcode_engine import (
    LabelPrintSpec,
    generate_internal_code128,
    generate_internal_ean13,
    is_valid_code128,
    is_valid_ean13,
    render_barcode_labels_pdf,
    render_barcode_svg,
)

router = APIRouter(tags=["Barcodes & Label Printing"])


def _client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _serialize_barcode(bc: ItemBarcode) -> ItemBarcodeResponse:
    return ItemBarcodeResponse(
        id=bc.id,
        organization_id=bc.organization_id,
        item_id=bc.item_id,
        barcode_value=bc.barcode_value,
        barcode_standard=bc.barcode_standard,  # type: ignore[arg-type]
        is_internal_generated=bc.is_internal_generated,
        is_primary=bc.is_primary,
        created_at=bc.created_at,
    )


def _infer_standard(code: str) -> BarcodeStandardLiteral:
    if is_valid_ean13(code):
        return "EAN13"
    return "CODE128"


@router.get("/barcodes/svg")
def preview_barcode_svg(
    value: str = Query(..., min_length=1, max_length=80),
    standard: BarcodeStandardLiteral = Query(default="EAN13"),
    _ctx: AuthContext = Depends(require_permission("items.view")),
) -> Response:
    """Render a standalone vector SVG barcode for instant preview."""
    cleaned = value.strip()
    try:
        svg = render_barcode_svg(cleaned, standard)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return Response(content=svg, media_type="image/svg+xml")


@router.get("/barcodes/lookup/{barcode_value}", response_model=BarcodeLookupResponse)
def lookup_item_by_barcode(
    barcode_value: str,
    ctx: AuthContext = Depends(require_permission("items.view")),
    db: Session = Depends(get_db),
) -> BarcodeLookupResponse:
    """Instant barcode lookup for USB/Bluetooth HID scanners, Android camera scanning, and POS."""
    org_id = ctx.active_organization_id
    cleaned = barcode_value.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Barcode value cannot be empty")

    bc = db.scalar(
        select(ItemBarcode).where(
            ItemBarcode.organization_id == org_id,
            ItemBarcode.barcode_value == cleaned,
        )
    )
    itm: Item | None = None
    if bc:
        itm = db.scalar(
            select(Item).where(Item.id == bc.item_id, Item.organization_id == org_id)
        )
    else:
        itm = db.scalar(
            select(Item).where(
                Item.organization_id == org_id,
                Item.primary_barcode == cleaned,
            )
        )
        if itm:
            std = _infer_standard(cleaned)
            bc = ItemBarcode(
                organization_id=org_id,
                item_id=itm.id,
                barcode_value=cleaned,
                barcode_standard=std,
                is_internal_generated=(std == "EAN13" and cleaned.startswith("200")),
                is_primary=True,
            )
            db.add(bc)
            db.commit()
            db.refresh(bc)

    if not itm or not bc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No product or service found for barcode '{cleaned}'",
        )

    item_dto = serialize_items_batch(db, org_id, [itm], ctx.allowed_branch_ids)[0]
    try:
        svg = render_barcode_svg(bc.barcode_value, bc.barcode_standard)
    except ValueError:
        svg = render_barcode_svg(bc.barcode_value, "CODE128")

    return BarcodeLookupResponse(
        barcode=_serialize_barcode(bc),
        item=item_dto,
        svg=svg,
    )


@router.post(
    "/barcodes/generate/{item_id}",
    response_model=GenerateBarcodeResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_internal_barcode_for_item(
    item_id: str,
    payload: GenerateBarcodeRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("barcodes.manage")),
    db: Session = Depends(get_db),
) -> GenerateBarcodeResponse:
    """Generate a unique internal EAN-13 (200-prefix) or Code 128 (SG-prefix) barcode for a product."""
    org_id = ctx.active_organization_id
    itm = db.scalar(select(Item).where(Item.id == item_id, Item.organization_id == org_id))
    if not itm:
        raise HTTPException(status_code=404, detail="Item not found")

    existing_codes = set(
        db.scalars(
            select(ItemBarcode.barcode_value).where(ItemBarcode.organization_id == org_id)
        ).all()
    )
    for p_bc in db.scalars(
        select(Item.primary_barcode).where(
            Item.organization_id == org_id, Item.primary_barcode.is_not(None)
        )
    ).all():
        if p_bc:
            existing_codes.add(p_bc)

    if payload.barcode_standard == "EAN13":
        new_code = generate_internal_ean13(existing_codes, len(existing_codes) + 1)
    else:
        new_code = generate_internal_code128(itm.sku, existing_codes, len(existing_codes) + 1)

    existing_item_bcs = db.scalars(
        select(ItemBarcode).where(
            ItemBarcode.organization_id == org_id,
            ItemBarcode.item_id == itm.id,
        )
    ).all()

    should_be_primary = payload.make_primary or len(existing_item_bcs) == 0 or not itm.primary_barcode
    if should_be_primary:
        for old_bc in existing_item_bcs:
            old_bc.is_primary = False
        itm.primary_barcode = new_code
        itm.version_number = (itm.version_number or 1) + 1

    bc = ItemBarcode(
        organization_id=org_id,
        item_id=itm.id,
        barcode_value=new_code,
        barcode_standard=payload.barcode_standard,
        is_internal_generated=True,
        is_primary=should_be_primary,
    )
    db.add(bc)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=ctx.user.default_branch_id,
            user_id=ctx.user.id,
            action="barcodes.generated",
            entity_type="item_barcode",
            entity_id=bc.id,
            after_json={
                "item_id": itm.id,
                "sku": itm.sku,
                "barcode_value": bc.barcode_value,
                "barcode_standard": bc.barcode_standard,
                "is_internal_generated": True,
                "is_primary": bc.is_primary,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(bc)

    svg = render_barcode_svg(bc.barcode_value, bc.barcode_standard)
    return GenerateBarcodeResponse(
        barcode=_serialize_barcode(bc),
        item_primary_barcode=itm.primary_barcode,
        svg=svg,
    )


@router.post("/barcodes/bulk-generate", response_model=BulkGenerateBarcodesResponse)
def bulk_generate_internal_barcodes(
    payload: BulkGenerateBarcodesRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("barcodes.manage")),
    db: Session = Depends(get_db),
) -> BulkGenerateBarcodesResponse:
    """Bulk-generate unique internal barcodes for active items missing a barcode (or selected items)."""
    org_id = ctx.active_organization_id

    existing_codes = set(
        db.scalars(
            select(ItemBarcode.barcode_value).where(ItemBarcode.organization_id == org_id)
        ).all()
    )
    for p_bc in db.scalars(
        select(Item.primary_barcode).where(
            Item.organization_id == org_id, Item.primary_barcode.is_not(None)
        )
    ).all():
        if p_bc:
            existing_codes.add(p_bc)

    if payload.item_ids:
        target_items = list(
            db.scalars(
                select(Item)
                .where(Item.organization_id == org_id, Item.id.in_(payload.item_ids))
                .order_by(Item.created_at.asc())
            ).all()
        )
    else:
        has_bc_subq = select(ItemBarcode.item_id).where(ItemBarcode.organization_id == org_id)
        target_items = list(
            db.scalars(
                select(Item)
                .where(
                    Item.organization_id == org_id,
                    Item.is_active.is_(True),
                    or_(Item.primary_barcode.is_(None), Item.primary_barcode == ""),
                    ~Item.id.in_(has_bc_subq),
                )
                .order_by(Item.created_at.asc())
            ).all()
        )

    created_records: list[ItemBarcode] = []
    for itm in target_items:
        # Skip if item already has a primary barcode when bulk-filling missing barcodes
        if itm.primary_barcode and not payload.item_ids:
            continue

        if payload.barcode_standard == "EAN13":
            code = generate_internal_ean13(existing_codes, len(existing_codes) + 1)
        else:
            code = generate_internal_code128(itm.sku, existing_codes, len(existing_codes) + 1)

        existing_codes.add(code)
        make_primary = not bool(itm.primary_barcode)
        if make_primary:
            itm.primary_barcode = code
            itm.version_number = (itm.version_number or 1) + 1

        bc = ItemBarcode(
            organization_id=org_id,
            item_id=itm.id,
            barcode_value=code,
            barcode_standard=payload.barcode_standard,
            is_internal_generated=True,
            is_primary=make_primary,
        )
        db.add(bc)
        created_records.append(bc)

    db.flush()
    if created_records:
        db.add(
            AuditLog(
                organization_id=org_id,
                branch_id=ctx.user.default_branch_id,
                user_id=ctx.user.id,
                action="barcodes.bulk_generated",
                entity_type="item_barcode",
                entity_id=None,
                after_json={
                    "count": len(created_records),
                    "standard": payload.barcode_standard,
                    "codes": [b.barcode_value for b in created_records[:30]],
                },
                ip_address=_client_ip(request),
            )
        )
    db.commit()
    for bc in created_records:
        db.refresh(bc)

    return BulkGenerateBarcodesResponse(
        generated_count=len(created_records),
        barcodes=[_serialize_barcode(bc) for bc in created_records],
    )


@router.post(
    "/items/{item_id}/barcodes",
    response_model=ItemBarcodeResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_barcode_to_item(
    item_id: str,
    payload: AssignBarcodeRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("barcodes.manage")),
    db: Session = Depends(get_db),
) -> ItemBarcodeResponse:
    """Assign a scanned or manually entered barcode to a product (supports multiple barcodes per item, prevents duplicates)."""
    org_id = ctx.active_organization_id
    itm = db.scalar(select(Item).where(Item.id == item_id, Item.organization_id == org_id))
    if not itm:
        raise HTTPException(status_code=404, detail="Item not found")

    cleaned = payload.barcode_value.strip()
    if payload.barcode_standard == "EAN13":
        if not is_valid_ean13(cleaned):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid EAN-13 barcode: must be 13 digits with a valid modulo-10 check digit",
            )
    else:
        if not is_valid_code128(cleaned):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Code 128 barcode: must contain 1..64 printable ASCII characters",
            )

    conflict = db.scalar(
        select(ItemBarcode).where(
            ItemBarcode.organization_id == org_id,
            ItemBarcode.barcode_value == cleaned,
        )
    )
    if conflict:
        conflict_item = db.scalar(select(Item).where(Item.id == conflict.item_id))
        conflict_sku = conflict_item.sku if conflict_item else conflict.item_id
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Barcode '{cleaned}' is already assigned to item '{conflict_sku}'",
        )

    existing_bcs = db.scalars(
        select(ItemBarcode).where(
            ItemBarcode.organization_id == org_id,
            ItemBarcode.item_id == itm.id,
        )
    ).all()

    should_be_primary = payload.is_primary or len(existing_bcs) == 0 or not itm.primary_barcode
    if should_be_primary:
        for old_bc in existing_bcs:
            old_bc.is_primary = False
        itm.primary_barcode = cleaned
        itm.version_number = (itm.version_number or 1) + 1

    is_internal = (
        payload.barcode_standard == "EAN13" and cleaned.startswith(("20", "21", "22", "23", "24", "25", "26", "27", "28", "29"))
    ) or cleaned.upper().startswith("SG-")

    bc = ItemBarcode(
        organization_id=org_id,
        item_id=itm.id,
        barcode_value=cleaned,
        barcode_standard=payload.barcode_standard,
        is_internal_generated=is_internal,
        is_primary=should_be_primary,
    )
    db.add(bc)
    db.flush()

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=ctx.user.default_branch_id,
            user_id=ctx.user.id,
            action="barcodes.assigned",
            entity_type="item_barcode",
            entity_id=bc.id,
            after_json={
                "item_id": itm.id,
                "sku": itm.sku,
                "barcode_value": bc.barcode_value,
                "barcode_standard": bc.barcode_standard,
                "is_primary": bc.is_primary,
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(bc)
    return _serialize_barcode(bc)


@router.post("/barcodes/{barcode_id}/set-primary", response_model=ItemBarcodeResponse)
def set_primary_barcode(
    barcode_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission("barcodes.manage")),
    db: Session = Depends(get_db),
) -> ItemBarcodeResponse:
    """Promote one of a product's barcodes to be its primary barcode."""
    org_id = ctx.active_organization_id
    bc = db.scalar(
        select(ItemBarcode).where(
            ItemBarcode.id == barcode_id,
            ItemBarcode.organization_id == org_id,
        )
    )
    if not bc:
        raise HTTPException(status_code=404, detail="Barcode record not found")

    itm = db.scalar(select(Item).where(Item.id == bc.item_id, Item.organization_id == org_id))
    if not itm:
        raise HTTPException(status_code=404, detail="Associated item not found")

    siblings = db.scalars(
        select(ItemBarcode).where(
            ItemBarcode.organization_id == org_id,
            ItemBarcode.item_id == itm.id,
        )
    ).all()
    for sib in siblings:
        sib.is_primary = sib.id == bc.id

    itm.primary_barcode = bc.barcode_value
    itm.version_number = (itm.version_number or 1) + 1

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="barcodes.primary_changed",
            entity_type="item_barcode",
            entity_id=bc.id,
            after_json={"item_id": itm.id, "sku": itm.sku, "primary_barcode": bc.barcode_value},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    db.refresh(bc)
    return _serialize_barcode(bc)


def _perform_delete_barcode(
    barcode_id: str,
    request: Request,
    ctx: AuthContext,
    db: Session,
) -> dict[str, str | None]:
    org_id = ctx.active_organization_id
    bc = db.scalar(
        select(ItemBarcode).where(
            ItemBarcode.id == barcode_id,
            ItemBarcode.organization_id == org_id,
        )
    )
    if not bc:
        raise HTTPException(status_code=404, detail="Barcode record not found")

    itm = db.scalar(select(Item).where(Item.id == bc.item_id, Item.organization_id == org_id))
    removed_value = bc.barcode_value
    was_primary = bc.is_primary
    db.delete(bc)
    db.flush()

    new_primary_value: str | None = itm.primary_barcode if itm else None
    if itm and (was_primary or itm.primary_barcode == removed_value):
        remaining = db.scalars(
            select(ItemBarcode)
            .where(ItemBarcode.organization_id == org_id, ItemBarcode.item_id == itm.id)
            .order_by(ItemBarcode.created_at.asc())
        ).all()
        if remaining:
            remaining[0].is_primary = True
            new_primary_value = remaining[0].barcode_value
        else:
            new_primary_value = None
        itm.primary_barcode = new_primary_value
        itm.version_number = (itm.version_number or 1) + 1

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="barcodes.deleted",
            entity_type="item_barcode",
            entity_id=barcode_id,
            before_json={"barcode_value": removed_value, "item_id": itm.id if itm else None},
            after_json={"new_primary_barcode": new_primary_value},
            ip_address=_client_ip(request),
        )
    )
    db.commit()
    return {"status": "deleted", "primary_barcode": new_primary_value}


@router.delete("/barcodes/{barcode_id}")
def delete_barcode_http(
    barcode_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission("barcodes.manage")),
    db: Session = Depends(get_db),
) -> dict[str, str | None]:
    return _perform_delete_barcode(barcode_id, request, ctx, db)


@router.post("/barcodes/{barcode_id}/delete")
def delete_barcode_post_alias(
    barcode_id: str,
    request: Request,
    ctx: AuthContext = Depends(require_permission("barcodes.manage")),
    db: Session = Depends(get_db),
) -> dict[str, str | None]:
    return _perform_delete_barcode(barcode_id, request, ctx, db)


@router.post("/barcodes/labels/pdf")
def export_barcode_labels_pdf(
    payload: BarcodeLabelPdfRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("barcodes.manage")),
    db: Session = Depends(get_db),
) -> Response:
    """Export printable vector PDF barcode labels (50x30, 40x25, 38x25 thermal rolls or A4 3x8 sheet) in AR/FR/EN."""
    org_id = ctx.active_organization_id
    org = db.scalar(select(Organization).where(Organization.id == org_id))
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")

    currency = db.scalar(select(Currency).where(Currency.code == org.default_currency_code))
    currency_symbol = currency.symbol if currency else "دج"

    org_name = (
        org.name_ar
        if payload.language == "ar"
        else (org.name_fr if payload.language == "fr" else org.name_en)
    )

    requested_ids = list({job.item_id for job in payload.items})
    items_by_id = {
        i.id: i
        for i in db.scalars(
            select(Item).where(Item.organization_id == org_id, Item.id.in_(requested_ids))
        ).all()
    }
    bcs_by_item: dict[str, list[ItemBarcode]] = {iid: [] for iid in requested_ids}
    for bc in db.scalars(
        select(ItemBarcode)
        .where(ItemBarcode.organization_id == org_id, ItemBarcode.item_id.in_(requested_ids))
        .order_by(ItemBarcode.is_primary.desc(), ItemBarcode.created_at.asc())
    ).all():
        bcs_by_item[bc.item_id].append(bc)

    specs: list[LabelPrintSpec] = []
    for job in payload.items:
        itm = items_by_id.get(job.item_id)
        if not itm:
            raise HTTPException(status_code=404, detail=f"Item '{job.item_id}' not found")

        item_bcs = bcs_by_item.get(itm.id, [])
        chosen_bc: ItemBarcode | None = None
        if job.barcode_value:
            chosen_bc = next(
                (b for b in item_bcs if b.barcode_value == job.barcode_value), None
            )
        elif item_bcs:
            chosen_bc = item_bcs[0]

        if chosen_bc:
            bc_val = chosen_bc.barcode_value
            bc_std = chosen_bc.barcode_standard
            is_internal = chosen_bc.is_internal_generated
        elif itm.primary_barcode:
            bc_val = itm.primary_barcode
            bc_std = _infer_standard(bc_val)
            is_internal = bc_std == "EAN13" and bc_val.startswith("200")
        else:
            raise HTTPException(
                status_code=400,
                detail=f"Item '{itm.sku}' does not have an assigned barcode yet",
            )

        prod_name = (
            itm.name_ar
            if payload.language == "ar"
            else (itm.name_fr if payload.language == "fr" else itm.name_en)
        )
        specs.append(
            LabelPrintSpec(
                product_name=prod_name,
                sku=itm.sku,
                barcode_value=bc_val,
                barcode_standard=bc_std,
                is_internal_generated=is_internal,
                selling_price=Decimal(str(itm.selling_price)).quantize(Decimal("0.01")),
                copies=job.copies,
            )
        )

    try:
        pdf_bytes = render_barcode_labels_pdf(
            specs,
            label_size=payload.label_size,
            language=payload.language,
            currency_symbol=currency_symbol,
            org_name=org_name,
            show_price=payload.show_price,
            show_sku=payload.show_sku,
            show_org_name=payload.show_org_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    db.add(
        AuditLog(
            organization_id=org_id,
            branch_id=ctx.user.default_branch_id,
            user_id=ctx.user.id,
            action="barcodes.labels_printed_pdf",
            entity_type="item_barcode",
            entity_id=None,
            after_json={
                "label_size": payload.label_size,
                "language": payload.language,
                "total_copies": sum(s.copies for s in specs),
                "skus": [s.sku for s in specs[:20]],
            },
            ip_address=_client_ip(request),
        )
    )
    db.commit()

    filename = f"smart-gestion-labels-{payload.label_size}-{payload.language}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
