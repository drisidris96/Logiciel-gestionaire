"""Offline ReportLab vector PDF generator for A4 Sales Invoices and 80mm / 58mm Thermal Receipts in Arabic (RTL), French, and English."""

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
from reportlab.pdfgen import canvas

from app.services.barcode_engine import (
    _ensure_unicode_fonts,
    _format_dzd_label,
    _shape_pdf_text,
)
from app.services.document_templates import template_accent, template_footer, template_header
from app.schemas.operations import DocumentTemplateConfig


ALGIERS_TZ = ZoneInfo("Africa/Algiers")


LABELS: dict[str, dict[str, str]] = {
    "ar": {
        "invoice_title": "فاتورة بيع",
        "receipt_title": "إيصال بيع",
        "invoice_no": "رقم الفاتورة",
        "date": "التاريخ",
        "branch": "الفرع",
        "cashier": "أمين الصندوق",
        "customer": "الزبون",
        "walk_in": "زبون عابر",
        "status": "الحالة",
        "item": "المنتج / الخدمة",
        "qty": "الكمية",
        "price": "السعر",
        "total": "المجموع",
        "subtotal": "المجموع الفرعي",
        "discount": "التخفيض",
        "tax": "الضريبة (TVA)",
        "grand_total": "الإجمالي المستحق",
        "paid": "المدفوع",
        "due": "المتبقي (دين)",
        "payments": "طرق الدفع",
        "thank_you": "شكراً لتعاملكم معنا — SMART GESTION",
        "nif": "NIF",
        "rc": "RC",
        "phone": "الهاتف",
    },
    "fr": {
        "invoice_title": "FACTURE DE VENTE",
        "receipt_title": "TICKET DE CAISSE",
        "invoice_no": "Facture N°",
        "date": "Date",
        "branch": "Agence",
        "cashier": "Caissier",
        "customer": "Client",
        "walk_in": "Client de passage",
        "status": "Statut",
        "item": "Article / Service",
        "qty": "Qté",
        "price": "P.U.",
        "total": "Total",
        "subtotal": "Sous-total",
        "discount": "Remise",
        "tax": "TVA",
        "grand_total": "TOTAL TTC",
        "paid": "Payé",
        "due": "Reste dû",
        "payments": "Règlements",
        "thank_you": "Merci pour votre confiance — SMART GESTION",
        "nif": "NIF",
        "rc": "RC",
        "phone": "Tél",
    },
    "en": {
        "invoice_title": "SALES INVOICE",
        "receipt_title": "SALES RECEIPT",
        "invoice_no": "Invoice No.",
        "date": "Date",
        "branch": "Branch",
        "cashier": "Cashier",
        "customer": "Customer",
        "walk_in": "Walk-in Customer",
        "status": "Status",
        "item": "Item / Service",
        "qty": "Qty",
        "price": "Price",
        "total": "Total",
        "subtotal": "Subtotal",
        "discount": "Discount",
        "tax": "Tax (VAT)",
        "grand_total": "GRAND TOTAL",
        "paid": "Paid",
        "due": "Balance Due",
        "payments": "Payments",
        "thank_you": "Thank you for your business — SMART GESTION",
        "nif": "Tax ID",
        "rc": "CR",
        "phone": "Tel",
    },
}

METHOD_LABELS: dict[str, dict[str, str]] = {
    "ar": {
        "cash": "نقداً",
        "card": "بطاقة بنكية",
        "ccp": "حساب بريدي CCP",
        "bank_transfer": "تحويل بنكي",
        "check": "شيك",
    },
    "fr": {
        "cash": "Espèces",
        "card": "Carte Bancaire",
        "ccp": "CCP / BaridiMob",
        "bank_transfer": "Virement Bancaire",
        "check": "Chèque",
    },
    "en": {
        "cash": "Cash",
        "card": "Bank Card",
        "ccp": "CCP",
        "bank_transfer": "Bank Transfer",
        "check": "Check",
    },
}


@dataclass
class InvoiceLinePdf:
    name: str
    quantity: Decimal
    unit_price: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    line_total: Decimal


@dataclass
class InvoicePaymentPdf:
    payment_method: str
    amount: Decimal


@dataclass
class InvoiceDocumentData:
    org_name: str
    org_address: str | None
    org_phone: str | None
    org_tax_id: str | None
    org_rc: str | None
    branch_name: str
    invoice_number: str
    status: str
    sold_at: datetime
    cashier_name: str
    customer_name: str | None
    currency_symbol: str
    subtotal_amount: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    due_amount: Decimal
    lines: list[InvoiceLinePdf]
    payments: list[InvoicePaymentPdf]


def _fmt_dt(dt: datetime) -> str:
    local_dt = dt.astimezone(ALGIERS_TZ) if dt.tzinfo else dt
    return local_dt.strftime("%d/%m/%Y %H:%M")


def _fmt_qty(qty: Decimal) -> str:
    q = qty.normalize()
    s = format(q, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def render_sale_document_pdf(
    doc: InvoiceDocumentData,
    *,
    paper_format: str = "a4",
    language: str = "ar",
    template: DocumentTemplateConfig | None = None,
) -> bytes:
    """Render an A4 sales invoice or 80mm / 58mm thermal receipt as an offline vector PDF."""
    lang = language if language in LABELS else "ar"
    lbl = LABELS[lang]
    m_lbl = METHOD_LABELS[lang]
    font_reg, font_bold = _ensure_unicode_fonts()
    is_rtl = lang == "ar"
    custom_title = template_header(template, lang)
    custom_footer = template_footer(template, lang)
    accent = template_accent(template)

    buf = BytesIO()

    if paper_format in ("80mm", "58mm"):
        width_mm = 80 if paper_format == "80mm" else 58
        page_w = width_mm * mm
        # Dynamic height based on lines & payments
        est_height_mm = max(115, 76 + len(doc.lines) * 9 + len(doc.payments) * 6)
        page_h = est_height_mm * mm
        pdf = canvas.Canvas(buf, pagesize=(page_w, page_h))
        pdf.setTitle(f"{doc.invoice_number} ({paper_format})")

        pad = 3.5 * mm
        y = page_h - 6 * mm
        cx = page_w / 2.0

        # Header
        pdf.setFont(font_bold, 9 if width_mm == 80 else 7.8)
        pdf.drawCentredString(cx, y, _shape_pdf_text(doc.org_name[:34]))
        y -= 4.2 * mm

        pdf.setFont(font_reg, 6.8 if width_mm == 80 else 6.0)
        if doc.org_phone:
            pdf.drawCentredString(cx, y, _shape_pdf_text(f"{lbl['phone']}: {doc.org_phone}"))
            y -= 3.5 * mm
        if doc.org_tax_id or doc.org_rc:
            meta = "  ".join(
                p
                for p in (
                    f"{lbl['nif']}: {doc.org_tax_id}" if doc.org_tax_id else "",
                    f"{lbl['rc']}: {doc.org_rc}" if doc.org_rc else "",
                )
                if p
            )
            pdf.drawCentredString(cx, y, _shape_pdf_text(meta))
            y -= 3.6 * mm

        pdf.setDash(2, 2)
        pdf.line(pad, y, page_w - pad, y)
        pdf.setDash()
        y -= 4.5 * mm

        pdf.setFont(font_bold, 8.2 if width_mm == 80 else 7.2)
        pdf.drawCentredString(cx, y, _shape_pdf_text(f"{custom_title or lbl['receipt_title']} — {doc.invoice_number}"))
        y -= 4.2 * mm

        pdf.setFont(font_reg, 6.8 if width_mm == 80 else 6.0)
        meta_rows = [
            (lbl["date"], _fmt_dt(doc.sold_at)),
            (lbl["branch"], doc.branch_name),
            (lbl["cashier"], doc.cashier_name),
            (lbl["customer"], doc.customer_name or lbl["walk_in"]),
        ]
        for k, v in meta_rows:
            if is_rtl:
                pdf.drawRightString(page_w - pad, y, _shape_pdf_text(f"{k}: {v}"))
            else:
                pdf.drawString(pad, y, _shape_pdf_text(f"{k}: {v}"))
            y -= 3.5 * mm

        y -= 1 * mm
        pdf.line(pad, y, page_w - pad, y)
        y -= 4.0 * mm

        # Line items
        for ln in doc.lines:
            pdf.setFont(font_bold, 7.0 if width_mm == 80 else 6.2)
            name_cut = ln.name[:32] if width_mm == 80 else ln.name[:24]
            if is_rtl:
                pdf.drawRightString(page_w - pad, y, _shape_pdf_text(name_cut))
            else:
                pdf.drawString(pad, y, _shape_pdf_text(name_cut))
            y -= 3.4 * mm

            pdf.setFont(font_reg, 6.6 if width_mm == 80 else 5.8)
            qty_price = f"{_fmt_qty(ln.quantity)} x {_format_dzd_label(ln.unit_price, lang, doc.currency_symbol)}"
            tot_str = _format_dzd_label(ln.line_total, lang, doc.currency_symbol)
            if is_rtl:
                pdf.drawRightString(page_w - pad, y, _shape_pdf_text(qty_price))
                pdf.drawString(pad, y, _shape_pdf_text(tot_str))
            else:
                pdf.drawString(pad, y, _shape_pdf_text(qty_price))
                pdf.drawRightString(page_w - pad, y, _shape_pdf_text(tot_str))
            y -= 4.2 * mm

        pdf.line(pad, y, page_w - pad, y)
        y -= 4.2 * mm

        totals_rows = [
            (lbl["subtotal"], doc.subtotal_amount, False),
            (lbl["discount"], doc.discount_amount, False),
            (lbl["tax"], doc.tax_amount, False),
            (lbl["grand_total"], doc.total_amount, True),
            (lbl["paid"], doc.paid_amount, False),
            (lbl["due"], doc.due_amount, False),
        ]
        for label_text, val, is_bold in totals_rows:
            pdf.setFont(font_bold if is_bold else font_reg, 8.0 if is_bold else 6.8)
            val_str = _format_dzd_label(val, lang, doc.currency_symbol)
            if is_rtl:
                pdf.drawRightString(page_w - pad, y, _shape_pdf_text(label_text))
                pdf.drawString(pad, y, _shape_pdf_text(val_str))
            else:
                pdf.drawString(pad, y, _shape_pdf_text(label_text))
                pdf.drawRightString(page_w - pad, y, _shape_pdf_text(val_str))
            y -= 4.0 * mm

        if doc.payments:
            y -= 1.0 * mm
            pdf.setDash(2, 2)
            pdf.line(pad, y, page_w - pad, y)
            pdf.setDash()
            y -= 3.8 * mm
            pdf.setFont(font_bold, 6.8)
            if is_rtl:
                pdf.drawRightString(page_w - pad, y, _shape_pdf_text(lbl["payments"]))
            else:
                pdf.drawString(pad, y, _shape_pdf_text(lbl["payments"]))
            y -= 3.5 * mm
            pdf.setFont(font_reg, 6.5)
            for pay in doc.payments:
                m_name = m_lbl.get(pay.payment_method, pay.payment_method)
                p_str = _format_dzd_label(pay.amount, lang, doc.currency_symbol)
                if is_rtl:
                    pdf.drawRightString(page_w - pad, y, _shape_pdf_text(m_name))
                    pdf.drawString(pad, y, _shape_pdf_text(p_str))
                else:
                    pdf.drawString(pad, y, _shape_pdf_text(m_name))
                    pdf.drawRightString(page_w - pad, y, _shape_pdf_text(p_str))
                y -= 3.4 * mm

        y -= 3.5 * mm
        pdf.setFont(font_reg, 6.2)
        pdf.drawCentredString(cx, y, _shape_pdf_text(lbl["thank_you"]))
        if custom_footer:
            y -= 3.2 * mm
            pdf.drawCentredString(cx, y, _shape_pdf_text(custom_footer[:60]))

        pdf.showPage()
        pdf.save()
        return buf.getvalue()

    # A4 Professional Sales Invoice (210mm x 297mm)
    page_w, page_h = A4
    pdf = canvas.Canvas(buf, pagesize=A4)
    pdf.setTitle(f"{doc.invoice_number} — SMART GESTION")

    margin = 16 * mm
    y = page_h - 18 * mm

    # Brand Accent Header Band
    pdf.setFillColor(accent)
    pdf.rect(margin, y - 16 * mm, page_w - 2 * margin, 18 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont(font_bold, 14)
    doc_title = custom_title or lbl["invoice_title"]
    if is_rtl:
        pdf.drawRightString(page_w - margin - 6 * mm, y - 6 * mm, _shape_pdf_text(doc.org_name))
        pdf.setFont(font_bold, 11)
        pdf.drawString(margin + 6 * mm, y - 6 * mm, _shape_pdf_text(doc_title))
        pdf.setFont(font_reg, 9)
        pdf.drawString(margin + 6 * mm, y - 12 * mm, doc.invoice_number)
    else:
        pdf.drawString(margin + 6 * mm, y - 6 * mm, _shape_pdf_text(doc.org_name))
        pdf.setFont(font_bold, 11)
        pdf.drawRightString(page_w - margin - 6 * mm, y - 6 * mm, _shape_pdf_text(doc_title))
        pdf.setFont(font_reg, 9)
        pdf.drawRightString(page_w - margin - 6 * mm, y - 12 * mm, doc.invoice_number)

    y -= 24 * mm
    pdf.setFillColorRGB(0.08, 0.12, 0.18)
    pdf.setFont(font_reg, 9)

    info_left = [
        f"{lbl['branch']}: {doc.branch_name}",
        f"{lbl['cashier']}: {doc.cashier_name}",
        f"{lbl['customer']}: {doc.customer_name or lbl['walk_in']}",
    ]
    info_right = [
        f"{lbl['invoice_no']}: {doc.invoice_number}",
        f"{lbl['date']}: {_fmt_dt(doc.sold_at)}",
        f"{lbl['nif']}: {doc.org_tax_id or '—'}   |   {lbl['rc']}: {doc.org_rc or '—'}",
    ]
    for idx in range(3):
        if is_rtl:
            pdf.drawRightString(page_w - margin, y, _shape_pdf_text(info_left[idx]))
            pdf.drawString(margin, y, _shape_pdf_text(info_right[idx]))
        else:
            pdf.drawString(margin, y, _shape_pdf_text(info_left[idx]))
            pdf.drawRightString(page_w - margin, y, _shape_pdf_text(info_right[idx]))
        y -= 5.5 * mm

    y -= 4 * mm

    # Table Header
    table_w = page_w - 2 * margin
    pdf.setFillColorRGB(0.94, 0.96, 0.97)
    pdf.rect(margin, y - 6 * mm, table_w, 8 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(0.15, 0.22, 0.30)
    pdf.setFont(font_bold, 9)

    if is_rtl:
        pdf.drawRightString(page_w - margin - 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["item"]))
        pdf.drawCentredString(margin + 78 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["qty"]))
        pdf.drawCentredString(margin + 48 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["price"]))
        pdf.drawString(margin + 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["total"]))
    else:
        pdf.drawString(margin + 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["item"]))
        pdf.drawCentredString(page_w - margin - 78 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["qty"]))
        pdf.drawCentredString(page_w - margin - 48 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["price"]))
        pdf.drawRightString(page_w - margin - 3 * mm, y - 3.5 * mm, _shape_pdf_text(lbl["total"]))

    y -= 11 * mm
    pdf.setFont(font_reg, 9)

    for ln in doc.lines:
        if y < 48 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
            pdf.setFont(font_reg, 9)

        pdf.setFillColorRGB(0.08, 0.12, 0.18)
        price_str = _format_dzd_label(ln.unit_price, lang, doc.currency_symbol)
        tot_str = _format_dzd_label(ln.line_total, lang, doc.currency_symbol)
        if is_rtl:
            pdf.drawRightString(page_w - margin - 3 * mm, y, _shape_pdf_text(ln.name[:48]))
            pdf.drawCentredString(margin + 78 * mm, y, _fmt_qty(ln.quantity))
            pdf.drawCentredString(margin + 48 * mm, y, _shape_pdf_text(price_str))
            pdf.drawString(margin + 3 * mm, y, _shape_pdf_text(tot_str))
        else:
            pdf.drawString(margin + 3 * mm, y, _shape_pdf_text(ln.name[:48]))
            pdf.drawCentredString(page_w - margin - 78 * mm, y, _fmt_qty(ln.quantity))
            pdf.drawCentredString(page_w - margin - 48 * mm, y, _shape_pdf_text(price_str))
            pdf.drawRightString(page_w - margin - 3 * mm, y, _shape_pdf_text(tot_str))

        pdf.setStrokeColorRGB(0.88, 0.90, 0.93)
        pdf.line(margin, y - 2.5 * mm, page_w - margin, y - 2.5 * mm)
        y -= 7.5 * mm

    # Summary Box
    y -= 4 * mm
    box_w = 78 * mm
    box_x = margin if is_rtl else (page_w - margin - box_w)
    summary_rows = [
        (lbl["subtotal"], doc.subtotal_amount, False),
        (lbl["discount"], doc.discount_amount, False),
        (lbl["tax"], doc.tax_amount, False),
        (lbl["grand_total"], doc.total_amount, True),
        (lbl["paid"], doc.paid_amount, False),
        (lbl["due"], doc.due_amount, False),
    ]
    for label_text, val, is_bold in summary_rows:
        pdf.setFont(font_bold if is_bold else font_reg, 10 if is_bold else 9)
        if is_bold:
            pdf.setFillColorRGB(0.06, 0.46, 0.43)
        else:
            pdf.setFillColorRGB(0.15, 0.22, 0.30)
        val_str = _format_dzd_label(val, lang, doc.currency_symbol)
        if is_rtl:
            pdf.drawRightString(box_x + box_w, y, _shape_pdf_text(label_text))
            pdf.drawString(box_x, y, _shape_pdf_text(val_str))
        else:
            pdf.drawString(box_x, y, _shape_pdf_text(label_text))
            pdf.drawRightString(box_x + box_w, y, _shape_pdf_text(val_str))
        y -= 6.0 * mm

    # Footer
    pdf.setFillColorRGB(0.45, 0.50, 0.56)
    pdf.setFont(font_reg, 8.5)
    pdf.drawCentredString(page_w / 2.0, 15 * mm, _shape_pdf_text(lbl["thank_you"]))
    if custom_footer:
        pdf.drawCentredString(page_w / 2.0, 10 * mm, _shape_pdf_text(custom_footer))

    pdf.showPage()
    pdf.save()
    return buf.getvalue()
