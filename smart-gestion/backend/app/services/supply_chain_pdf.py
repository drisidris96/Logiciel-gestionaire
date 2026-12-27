"""Offline ReportLab A4 PDF generators for Purchase Orders/Invoices, Supplier Statements, and Inventory Valuation Reports (AR RTL, FR, EN)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from io import BytesIO
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas

from app.services.document_templates import template_accent, template_footer, template_header
from app.schemas.operations import DocumentTemplateConfig
from app.services.barcode_engine import (
    _ensure_unicode_fonts,
    _format_dzd_label,
    _shape_pdf_text,
)


ALGIERS_TZ = ZoneInfo("Africa/Algiers")


SC_LABELS: dict[str, dict[str, str]] = {
    "ar": {
        "po_title": "طلب شراء",
        "pur_title": "فاتورة واستلام مشتريات",
        "ret_title": "إشعار مرتجع مشتريات",
        "stmt_title": "كشف حساب مورد",
        "inv_title": "تقرير جرد وتقييم المخزون",
        "ref_no": "المرجع",
        "date": "التاريخ",
        "branch": "الفرع",
        "warehouse": "المستودع",
        "all_warehouses": "جميع المستودعات",
        "supplier": "المورد",
        "status": "الحالة",
        "operator": "المسؤول",
        "item": "الصنف",
        "sku": "الرمز",
        "qty": "الكمية",
        "unit_cost": "تكلفة الوحدة",
        "retail_price": "سعر البيع",
        "cost_val": "قيمة التكلفة",
        "total": "الإجمالي",
        "subtotal": "المجموع قبل الضريبة",
        "tax": "الضريبة (TVA)",
        "grand_total": "الإجمالي المستحق",
        "paid": "المدفوع",
        "due": "المتبقي للمورد",
        "opening": "الرصيد الافتتاحي",
        "debit": "مدين (مشتريات)",
        "credit": "دائن (دفعات/مرتجع)",
        "balance": "الرصيد",
        "closing": "الرصيد الختامي المستحق",
        "desc": "البيان",
        "footer": "وثيقة صادرة محلياً عبر نظام SMART GESTION",
    },
    "fr": {
        "po_title": "BON DE COMMANDE FOURNISSEUR",
        "pur_title": "FACTURE & RÉCEPTION D'ACHAT",
        "ret_title": "AVOIR / RETOUR FOURNISSEUR",
        "stmt_title": "RELEVÉ DE COMPTE FOURNISSEUR",
        "inv_title": "RAPPORT D'INVENTAIRE & VALORISATION",
        "ref_no": "Référence",
        "date": "Date",
        "branch": "Agence",
        "warehouse": "Entrepôt",
        "all_warehouses": "Tous les entrepôts",
        "supplier": "Fournisseur",
        "status": "Statut",
        "operator": "Opérateur",
        "item": "Article",
        "sku": "SKU",
        "qty": "Qté",
        "unit_cost": "Coût U.",
        "retail_price": "Prix vente",
        "cost_val": "Valeur coût",
        "total": "Total",
        "subtotal": "Sous-total HT",
        "tax": "TVA",
        "grand_total": "TOTAL TTC",
        "paid": "Payé",
        "due": "Reste dû",
        "opening": "Solde initial",
        "debit": "Débit (Achats)",
        "credit": "Crédit (Règl./Ret.)",
        "balance": "Solde",
        "closing": "Solde final dû",
        "desc": "Libellé",
        "footer": "Document généré hors-ligne par SMART GESTION",
    },
    "en": {
        "po_title": "PURCHASE ORDER",
        "pur_title": "SUPPLIER INVOICE & RECEIPT",
        "ret_title": "PURCHASE RETURN VOUCHER",
        "stmt_title": "SUPPLIER ACCOUNT STATEMENT",
        "inv_title": "INVENTORY & VALUATION REPORT",
        "ref_no": "Reference",
        "date": "Date",
        "branch": "Branch",
        "warehouse": "Warehouse",
        "all_warehouses": "All Warehouses",
        "supplier": "Supplier",
        "status": "Status",
        "operator": "Operator",
        "item": "Item",
        "sku": "SKU",
        "qty": "Qty",
        "unit_cost": "Unit Cost",
        "retail_price": "Sell Price",
        "cost_val": "Cost Value",
        "total": "Total",
        "subtotal": "Subtotal",
        "tax": "VAT",
        "grand_total": "GRAND TOTAL",
        "paid": "Paid",
        "due": "Balance Due",
        "opening": "Opening Balance",
        "debit": "Debit (Purchases)",
        "credit": "Credit (Paid/Ret.)",
        "balance": "Balance",
        "closing": "Closing Payable Balance",
        "desc": "Description",
        "footer": "Generated offline by SMART GESTION",
    },
}


def _fmt_dt(dt: datetime) -> str:
    local_dt = dt.astimezone(ALGIERS_TZ) if dt.tzinfo else dt
    return local_dt.strftime("%d/%m/%Y %H:%M")


def _fmt_qty(qty: Decimal) -> str:
    q = qty.normalize()
    s = format(q, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


@dataclass
class PurchasePdfLine:
    name: str
    sku: str
    quantity: Decimal
    unit_cost: Decimal
    tax_amount: Decimal
    line_total: Decimal


@dataclass
class PurchasePdfData:
    org_name: str
    org_tax_id: str | None
    branch_name: str
    warehouse_name: str
    supplier_name: str
    supplier_code: str
    reference_number: str
    status: str
    purchased_at: datetime
    operator_name: str
    currency_symbol: str
    subtotal_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    due_amount: Decimal
    lines: list[PurchasePdfLine]


def _draw_header_band(
    pdf: canvas.Canvas,
    *,
    page_w: float,
    page_h: float,
    margin: float,
    org_name: str,
    title: str,
    subtitle: str,
    is_rtl: bool,
    font_bold: str,
    font_reg: str,
    accent: colors.Color | None = None,
) -> float:
    pdf.setFillColor(accent or colors.HexColor("#2563eb"))
    pdf.rect(0, page_h - 28 * mm, page_w, 28 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont(font_bold, 15)
    if is_rtl:
        pdf.drawRightString(page_w - margin, page_h - 13 * mm, _shape_pdf_text(org_name))
        pdf.drawString(margin, page_h - 13 * mm, _shape_pdf_text(title))
        pdf.setFont(font_reg, 9)
        pdf.drawString(margin, page_h - 20 * mm, _shape_pdf_text(subtitle))
    else:
        pdf.drawString(margin, page_h - 13 * mm, _shape_pdf_text(org_name))
        pdf.drawRightString(page_w - margin, page_h - 13 * mm, _shape_pdf_text(title))
        pdf.setFont(font_reg, 9)
        pdf.drawRightString(page_w - margin, page_h - 20 * mm, _shape_pdf_text(subtitle))
    return page_h - 36 * mm


def render_purchase_document_pdf(doc: PurchasePdfData, *, language: str = "ar") -> bytes:
    """Render an A4 Purchase Order, Supplier Receipt/Invoice, or Purchase Return PDF."""
    lang = language if language in SC_LABELS else "ar"
    lbl = SC_LABELS[lang]
    is_rtl = lang == "ar"
    font_reg, font_bold = _ensure_unicode_fonts()

    if doc.status in ("draft", "ordered"):
        title = lbl["po_title"]
    elif doc.status == "returned":
        title = lbl["ret_title"]
    else:
        title = lbl["pur_title"]

    buf = BytesIO()
    page_w, page_h = A4
    margin = 15 * mm
    pdf = canvas.Canvas(buf, pagesize=A4)
    pdf.setTitle(f"{doc.reference_number}")

    y = _draw_header_band(
        pdf,
        page_w=page_w,
        page_h=page_h,
        margin=margin,
        org_name=doc.org_name,
        title=title,
        subtitle=f"{lbl['ref_no']}: {doc.reference_number}  |  {lbl['date']}: {_fmt_dt(doc.purchased_at)}",
        is_rtl=is_rtl,
        font_bold=font_bold,
        font_reg=font_reg,
    )

    pdf.setFillColorRGB(0.12, 0.16, 0.22)
    pdf.setFont(font_reg, 9.5)
    meta_a = [
        f"{lbl['supplier']}: {doc.supplier_name} ({doc.supplier_code})",
        f"{lbl['branch']}: {doc.branch_name}",
    ]
    meta_b = [
        f"{lbl['warehouse']}: {doc.warehouse_name}",
        f"{lbl['status']}: {doc.status.upper()}  |  {lbl['operator']}: {doc.operator_name}",
    ]
    for i in range(2):
        if is_rtl:
            pdf.drawRightString(page_w - margin, y, _shape_pdf_text(meta_a[i]))
            pdf.drawString(margin, y, _shape_pdf_text(meta_b[i]))
        else:
            pdf.drawString(margin, y, _shape_pdf_text(meta_a[i]))
            pdf.drawRightString(page_w - margin, y, _shape_pdf_text(meta_b[i]))
        y -= 5.5 * mm

    y -= 4 * mm
    table_w = page_w - 2 * margin
    pdf.setFillColorRGB(0.94, 0.96, 0.97)
    pdf.rect(margin, y - 6 * mm, table_w, 8 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(0.15, 0.22, 0.30)
    pdf.setFont(font_bold, 9)

    if is_rtl:
        pdf.drawRightString(page_w - margin - 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["item"]))
        pdf.drawCentredString(margin + 82 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["qty"]))
        pdf.drawCentredString(margin + 50 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["unit_cost"]))
        pdf.drawString(margin + 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["total"]))
    else:
        pdf.drawString(margin + 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["item"]))
        pdf.drawCentredString(page_w - margin - 82 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["qty"]))
        pdf.drawCentredString(page_w - margin - 50 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["unit_cost"]))
        pdf.drawRightString(page_w - margin - 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["total"]))

    y -= 11 * mm
    pdf.setFont(font_reg, 9)
    for ln in doc.lines:
        if y < 48 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
            pdf.setFont(font_reg, 9)
        pdf.setFillColorRGB(0.08, 0.12, 0.18)
        c_str = _format_dzd_label(ln.unit_cost, lang, doc.currency_symbol)
        t_str = _format_dzd_label(ln.line_total, lang, doc.currency_symbol)
        label_name = f"{ln.name[:38]} [{ln.sku}]"
        if is_rtl:
            pdf.drawRightString(page_w - margin - 3 * mm, y, _shape_pdf_text(label_name))
            pdf.drawCentredString(margin + 82 * mm, y, _fmt_qty(ln.quantity))
            pdf.drawCentredString(margin + 50 * mm, y, _shape_pdf_text(c_str))
            pdf.drawString(margin + 3 * mm, y, _shape_pdf_text(t_str))
        else:
            pdf.drawString(margin + 3 * mm, y, _shape_pdf_text(label_name))
            pdf.drawCentredString(page_w - margin - 82 * mm, y, _fmt_qty(ln.quantity))
            pdf.drawCentredString(page_w - margin - 50 * mm, y, _shape_pdf_text(c_str))
            pdf.drawRightString(page_w - margin - 3 * mm, y, _shape_pdf_text(t_str))
        pdf.setStrokeColorRGB(0.88, 0.90, 0.93)
        pdf.line(margin, y - 2.5 * mm, page_w - margin, y - 2.5 * mm)
        y -= 7.5 * mm

    y -= 4 * mm
    summary_rows = [
        (lbl["subtotal"], doc.subtotal_amount, False),
        (lbl["tax"], doc.tax_amount, False),
        (lbl["grand_total"], doc.total_amount, True),
        (lbl["paid"], doc.paid_amount, False),
        (lbl["due"], doc.due_amount, False),
    ]
    box_w = 82 * mm
    box_x = margin if is_rtl else (page_w - margin - box_w)
    for txt, val, is_b in summary_rows:
        pdf.setFont(font_bold if is_b else font_reg, 10 if is_b else 9)
        pdf.setFillColorRGB(0.06, 0.46, 0.43) if is_b else pdf.setFillColorRGB(0.12, 0.16, 0.22)
        v_str = _format_dzd_label(val, lang, doc.currency_symbol)
        if is_rtl:
            pdf.drawRightString(box_x + box_w, y, _shape_pdf_text(txt))
            pdf.drawString(box_x, y, _shape_pdf_text(v_str))
        else:
            pdf.drawString(box_x, y, _shape_pdf_text(txt))
            pdf.drawRightString(box_x + box_w, y, _shape_pdf_text(v_str))
        y -= 6 * mm

    pdf.setFont(font_reg, 8)
    pdf.setFillColorRGB(0.45, 0.50, 0.56)
    pdf.drawCentredString(page_w / 2, 12 * mm, _shape_pdf_text(lbl["footer"]))
    pdf.save()
    return buf.getvalue()


@dataclass
class StatementPdfRow:
    entry_date: datetime
    reference: str
    description: str
    debit_amount: Decimal
    credit_amount: Decimal
    running_balance: Decimal


def render_supplier_statement_pdf(
    *,
    org_name: str,
    supplier_name: str,
    supplier_code: str,
    currency_symbol: str,
    opening_balance: Decimal,
    total_debit: Decimal,
    total_credit: Decimal,
    closing_balance: Decimal,
    rows: list[StatementPdfRow],
    language: str = "ar",
    template: DocumentTemplateConfig | None = None,
) -> bytes:
    """Render an A4 chronological Supplier Account Statement PDF."""
    lang = language if language in SC_LABELS else "ar"
    lbl = SC_LABELS[lang]
    is_rtl = lang == "ar"
    font_reg, font_bold = _ensure_unicode_fonts()

    buf = BytesIO()
    page_w, page_h = A4
    margin = 15 * mm
    pdf = canvas.Canvas(buf, pagesize=A4)
    custom_title = template_header(template, lang)
    custom_footer = template_footer(template, lang)
    accent = template_accent(template)
    pdf.setTitle(f"Statement-{supplier_code}")

    y = _draw_header_band(
        pdf,
        page_w=page_w,
        page_h=page_h,
        margin=margin,
        org_name=org_name,
        title=custom_title or lbl["stmt_title"],
        subtitle=f"{supplier_name} ({supplier_code})  |  {_fmt_dt(datetime.now(ALGIERS_TZ))}",
        is_rtl=is_rtl,
        font_bold=font_bold,
        font_reg=font_reg,
        accent=accent,
    )

    pdf.setFillColorRGB(0.12, 0.16, 0.22)
    pdf.setFont(font_bold, 9.5)
    summary_line = (
        f"{lbl['opening']}: {_format_dzd_label(opening_balance, lang, currency_symbol)}   |   "
        f"{lbl['debit']}: {_format_dzd_label(total_debit, lang, currency_symbol)}   |   "
        f"{lbl['credit']}: {_format_dzd_label(total_credit, lang, currency_symbol)}"
    )
    if is_rtl:
        pdf.drawRightString(page_w - margin, y, _shape_pdf_text(summary_line))
    else:
        pdf.drawString(margin, y, _shape_pdf_text(summary_line))
    y -= 6.5 * mm
    closing_line = f"{lbl['closing']}: {_format_dzd_label(closing_balance, lang, currency_symbol)}"
    pdf.setFillColorRGB(0.06, 0.46, 0.43)
    if is_rtl:
        pdf.drawRightString(page_w - margin, y, _shape_pdf_text(closing_line))
    else:
        pdf.drawString(margin, y, _shape_pdf_text(closing_line))
    y -= 8 * mm

    table_w = page_w - 2 * margin
    pdf.setFillColorRGB(0.94, 0.96, 0.97)
    pdf.rect(margin, y - 6 * mm, table_w, 8 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(0.15, 0.22, 0.30)
    pdf.setFont(font_bold, 8.5)
    if is_rtl:
        pdf.drawRightString(page_w - margin - 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["date"]))
        pdf.drawRightString(page_w - margin - 34 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["desc"]))
        pdf.drawCentredString(margin + 78 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["debit"]))
        pdf.drawCentredString(margin + 46 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["credit"]))
        pdf.drawString(margin + 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["balance"]))
    else:
        pdf.drawString(margin + 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["date"]))
        pdf.drawString(margin + 34 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["desc"]))
        pdf.drawCentredString(page_w - margin - 78 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["debit"]))
        pdf.drawCentredString(page_w - margin - 46 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["credit"]))
        pdf.drawRightString(page_w - margin - 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["balance"]))

    y -= 10.5 * mm
    pdf.setFont(font_reg, 8.2)
    for r in rows:
        if y < 25 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
            pdf.setFont(font_reg, 8.2)
        pdf.setFillColorRGB(0.10, 0.14, 0.20)
        d_str = _fmt_dt(r.entry_date)[:10]
        desc = f"{r.reference} - {r.description}"[:34]
        deb = _format_dzd_label(r.debit_amount, lang, currency_symbol)
        cred = _format_dzd_label(r.credit_amount, lang, currency_symbol)
        bal = _format_dzd_label(r.running_balance, lang, currency_symbol)
        if is_rtl:
            pdf.drawRightString(page_w - margin - 2 * mm, y, d_str)
            pdf.drawRightString(page_w - margin - 34 * mm, y, _shape_pdf_text(desc))
            pdf.drawCentredString(margin + 78 * mm, y, _shape_pdf_text(deb))
            pdf.drawCentredString(margin + 46 * mm, y, _shape_pdf_text(cred))
            pdf.drawString(margin + 2 * mm, y, _shape_pdf_text(bal))
        else:
            pdf.drawString(margin + 2 * mm, y, d_str)
            pdf.drawString(margin + 34 * mm, y, _shape_pdf_text(desc))
            pdf.drawCentredString(page_w - margin - 78 * mm, y, _shape_pdf_text(deb))
            pdf.drawCentredString(page_w - margin - 46 * mm, y, _shape_pdf_text(cred))
            pdf.drawRightString(page_w - margin - 2 * mm, y, _shape_pdf_text(bal))
        pdf.setStrokeColorRGB(0.90, 0.92, 0.94)
        pdf.line(margin, y - 2.2 * mm, page_w - margin, y - 2.2 * mm)
        y -= 6.8 * mm

    pdf.setFont(font_reg, 8)
    pdf.setFillColorRGB(0.45, 0.50, 0.56)
    pdf.drawCentredString(page_w / 2, 12 * mm, _shape_pdf_text(lbl["footer"]))
    if custom_footer:
        pdf.drawCentredString(page_w / 2, 7 * mm, _shape_pdf_text(custom_footer))
    pdf.save()
    return buf.getvalue()


@dataclass
class InventoryPdfRow:
    sku: str
    item_name: str
    warehouse_name: str
    quantity_on_hand: Decimal
    average_cost: Decimal
    cost_valuation: Decimal


def render_inventory_valuation_pdf(
    *,
    org_name: str,
    warehouse_title: str | None,
    currency_symbol: str,
    total_cost_valuation: Decimal,
    total_retail_valuation: Decimal,
    rows: list[InventoryPdfRow],
    language: str = "ar",
) -> bytes:
    """Render an A4 Inventory Stock & Valuation Report PDF."""
    lang = language if language in SC_LABELS else "ar"
    lbl = SC_LABELS[lang]
    is_rtl = lang == "ar"
    font_reg, font_bold = _ensure_unicode_fonts()

    buf = BytesIO()
    page_w, page_h = A4
    margin = 15 * mm
    pdf = canvas.Canvas(buf, pagesize=A4)
    pdf.setTitle("Inventory-Valuation")

    wh_label = warehouse_title or lbl["all_warehouses"]
    y = _draw_header_band(
        pdf,
        page_w=page_w,
        page_h=page_h,
        margin=margin,
        org_name=org_name,
        title=lbl["inv_title"],
        subtitle=f"{lbl['warehouse']}: {wh_label}  |  {_fmt_dt(datetime.now(ALGIERS_TZ))}",
        is_rtl=is_rtl,
        font_bold=font_bold,
        font_reg=font_reg,
    )

    pdf.setFont(font_bold, 9.5)
    pdf.setFillColorRGB(0.06, 0.46, 0.43)
    totals_line = (
        f"{lbl['cost_val']}: {_format_dzd_label(total_cost_valuation, lang, currency_symbol)}   |   "
        f"{lbl['retail_price']}: {_format_dzd_label(total_retail_valuation, lang, currency_symbol)}"
    )
    if is_rtl:
        pdf.drawRightString(page_w - margin, y, _shape_pdf_text(totals_line))
    else:
        pdf.drawString(margin, y, _shape_pdf_text(totals_line))
    y -= 8 * mm

    table_w = page_w - 2 * margin
    pdf.setFillColorRGB(0.94, 0.96, 0.97)
    pdf.rect(margin, y - 6 * mm, table_w, 8 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(0.15, 0.22, 0.30)
    pdf.setFont(font_bold, 8.5)
    if is_rtl:
        pdf.drawRightString(page_w - margin - 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["item"]))
        pdf.drawCentredString(margin + 78 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["qty"]))
        pdf.drawCentredString(margin + 46 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["unit_cost"]))
        pdf.drawString(margin + 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["cost_val"]))
    else:
        pdf.drawString(margin + 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["item"]))
        pdf.drawCentredString(page_w - margin - 78 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["qty"]))
        pdf.drawCentredString(page_w - margin - 46 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["unit_cost"]))
        pdf.drawRightString(page_w - margin - 2 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["cost_val"]))

    y -= 10.5 * mm
    pdf.setFont(font_reg, 8.5)
    for r in rows:
        if y < 25 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
            pdf.setFont(font_reg, 8.5)
        pdf.setFillColorRGB(0.10, 0.14, 0.20)
        item_label = f"{r.item_name[:34]} [{r.sku}]"
        c_str = _format_dzd_label(r.average_cost, lang, currency_symbol)
        v_str = _format_dzd_label(r.cost_valuation, lang, currency_symbol)
        if is_rtl:
            pdf.drawRightString(page_w - margin - 2 * mm, y, _shape_pdf_text(item_label))
            pdf.drawCentredString(margin + 78 * mm, y, _fmt_qty(r.quantity_on_hand))
            pdf.drawCentredString(margin + 46 * mm, y, _shape_pdf_text(c_str))
            pdf.drawString(margin + 2 * mm, y, _shape_pdf_text(v_str))
        else:
            pdf.drawString(margin + 2 * mm, y, _shape_pdf_text(item_label))
            pdf.drawCentredString(page_w - margin - 78 * mm, y, _fmt_qty(r.quantity_on_hand))
            pdf.drawCentredString(page_w - margin - 46 * mm, y, _shape_pdf_text(c_str))
            pdf.drawRightString(page_w - margin - 2 * mm, y, _shape_pdf_text(v_str))
        pdf.setStrokeColorRGB(0.90, 0.92, 0.94)
        pdf.line(margin, y - 2.2 * mm, page_w - margin, y - 2.2 * mm)
        y -= 6.8 * mm

    pdf.setFont(font_reg, 8)
    pdf.setFillColorRGB(0.45, 0.50, 0.56)
    pdf.drawCentredString(page_w / 2, 12 * mm, _shape_pdf_text(lbl["footer"]))
    pdf.save()
    return buf.getvalue()
