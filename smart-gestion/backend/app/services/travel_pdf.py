"""Phase 7 Offline ReportLab PDF generator for Travel Agency & Tourism Vouchers (Flight, Hotel, Visa, Umrah, Hajj) honoring Custom Multilingual Document Templates."""


from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
import io
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from app.schemas.operations import DocumentTemplateConfig, TravelFileResponse
from app.services.barcode_engine import (
    _ensure_unicode_fonts,
    _format_dzd_label,
    _shape_pdf_text,
)

ALGIERS_TZ = ZoneInfo("Africa/Algiers")

LABELS = {
    "ar": {
        "default_title": "وصل حجز وملف سياحي / عمرة وحج",
        "file_number": "رقم الملف",
        "customer": "المسافر / الزبون",
        "package": "نوع الباقة",
        "destination": "الوجهة",
        "passport": "رقم جواز السفر",
        "visa": "حالة التأشيرة",
        "dates": "تواريخ السفر",
        "status": "حالة الحجز",
        "ticket": "سعر التذكرة / البرنامج",
        "service": "رسوم الخدمة والوكالة",
        "total": "المبلغ الإجمالي",
        "paid": "المدفوع",
        "due": "المتبقي للدفع",
        "branch": "الوكالة / الفرع",
        "operator": "المسؤول",
        "issued": "تاريخ الإصدار",
    },
    "fr": {
        "default_title": "Bon de Réservation & Dossier Voyage / Omra",
        "file_number": "N° Dossier",
        "customer": "Voyageur / Client",
        "package": "Type de formule",
        "destination": "Destination",
        "passport": "N° Passeport",
        "visa": "Statut Visa",
        "dates": "Dates du voyage",
        "status": "Statut réservation",
        "ticket": "Tarif billet / forfait",
        "service": "Frais d'agence",
        "total": "Total général",
        "paid": "Montant payé",
        "due": "Reste à payer",
        "branch": "Agence",
        "operator": "Agent",
        "issued": "Date d'émission",
    },
    "en": {
        "default_title": "Travel Reservation & Umrah/Hajj Voucher",
        "file_number": "File Number",
        "customer": "Traveler / Customer",
        "package": "Package Type",
        "destination": "Destination",
        "passport": "Passport Number",
        "visa": "Visa Status",
        "dates": "Travel Dates",
        "status": "Reservation Status",
        "ticket": "Ticket / Package Price",
        "service": "Agency Service Fee",
        "total": "Grand Total",
        "paid": "Amount Paid",
        "due": "Balance Due",
        "branch": "Branch",
        "operator": "Issued By",
        "issued": "Issue Date",
    },
}


def _fmt_date(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "—"


def render_travel_voucher_pdf(
    *,
    org_name: str,
    org_tax_id: str | None,
    travel_file: TravelFileResponse,
    template: DocumentTemplateConfig | None = None,
    language: str = "ar",
) -> bytes:
    """Render an offline A4 Travel Dossier / Umrah-Hajj Voucher PDF in ar (RTL), fr, or en."""
    font_reg, font_bold = _ensure_unicode_fonts()
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    w, h = A4
    is_rtl = language == "ar"
    lbl = LABELS.get(language, LABELS["ar"])

    accent_hex = (template.accent_color if template else "#2563eb") or "#2563eb"
    try:
        accent = colors.HexColor(accent_hex)
    except Exception:
        accent = colors.HexColor("#2563eb")

    title_text = lbl["default_title"]
    footer_text = ""
    if template:
        title_text = (
            template.header_ar
            if language == "ar"
            else template.header_fr
            if language == "fr"
            else template.header_en
        ) or title_text
        footer_text = (
            template.footer_ar
            if language == "ar"
            else template.footer_fr
            if language == "fr"
            else template.footer_en
        ) or ""

    # Header banner
    c.setFillColor(accent)
    c.rect(0, h - 34 * mm, w, 34 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont(font_bold, 15)
    if is_rtl:
        c.drawRightString(w - 16 * mm, h - 14 * mm, _shape_pdf_text(org_name))
        c.setFont(font_reg, 11)
        c.drawRightString(w - 16 * mm, h - 23 * mm, _shape_pdf_text(title_text))
        if org_tax_id and (not template or template.show_tax_id):
            c.setFont(font_reg, 8.5)
            c.drawString(16 * mm, h - 14 * mm, f"NIF: {org_tax_id}")
    else:
        c.drawString(16 * mm, h - 14 * mm, _shape_pdf_text(org_name))
        c.setFont(font_reg, 11)
        c.drawString(16 * mm, h - 23 * mm, _shape_pdf_text(title_text))
        if org_tax_id and (not template or template.show_tax_id):
            c.setFont(font_reg, 8.5)
            c.drawRightString(w - 16 * mm, h - 14 * mm, f"NIF: {org_tax_id}")

    # Body details box
    y = h - 46 * mm
    br_name = (
        travel_file.branch_name_ar
        if language == "ar"
        else travel_file.branch_name_fr
        if language == "fr"
        else travel_file.branch_name_en
    )
    dates_str = f"{_fmt_date(travel_file.departure_date)} -> {_fmt_date(travel_file.return_date)}"
    issued_str = datetime.now(ALGIERS_TZ).strftime("%d/%m/%Y %H:%M")

    info_rows = [
        (lbl["file_number"], travel_file.file_number),
        (lbl["customer"], f"{travel_file.customer_name} ({travel_file.customer_code})"),
        (lbl["package"], travel_file.package_type.upper()),
        (lbl["destination"], travel_file.destination),
        (lbl["passport"], travel_file.passport_number or "—"),
        (lbl["visa"], (travel_file.visa_status or "not_required").upper()),
        (lbl["dates"], dates_str),
        (lbl["status"], travel_file.reservation_status.upper()),
        (lbl["branch"], br_name),
        (lbl["operator"], travel_file.created_by_name),
        (lbl["issued"], issued_str),
    ]

    c.setStrokeColor(colors.HexColor("#cbd5e1"))
    c.setFillColor(colors.HexColor("#f8fafc"))
    c.roundRect(16 * mm, y - len(info_rows) * 8.5 * mm - 4 * mm, w - 32 * mm, len(info_rows) * 8.5 * mm + 8 * mm, 3 * mm, stroke=1, fill=1)

    row_y = y - 3 * mm
    for k, v in info_rows:
        c.setFillColor(colors.HexColor("#475569"))
        c.setFont(font_bold, 9.5)
        if is_rtl:
            c.drawRightString(w - 22 * mm, row_y, _shape_pdf_text(f"{k}:"))
            c.setFillColor(colors.HexColor("#0f172a"))
            c.setFont(font_reg, 9.5)
            c.drawRightString(w - 72 * mm, row_y, _shape_pdf_text(v))
        else:
            c.drawString(22 * mm, row_y, _shape_pdf_text(f"{k}:"))
            c.setFillColor(colors.HexColor("#0f172a"))
            c.setFont(font_reg, 9.5)
            c.drawString(72 * mm, row_y, _shape_pdf_text(v))
        row_y -= 8.5 * mm

    # Financial summary table
    fin_y = row_y - 12 * mm
    fin_rows = [
        (lbl["ticket"], travel_file.ticket_price, False),
        (lbl["service"], travel_file.service_charge, False),
        (lbl["total"], travel_file.total_amount, True),
        (lbl["paid"], travel_file.paid_amount, False),
        (lbl["due"], travel_file.due_amount, True),
    ]

    c.setStrokeColor(accent)
    c.setFillColor(colors.white)
    c.roundRect(16 * mm, fin_y - len(fin_rows) * 9.5 * mm - 4 * mm, w - 32 * mm, len(fin_rows) * 9.5 * mm + 8 * mm, 3 * mm, stroke=1, fill=1)

    fy = fin_y - 3 * mm
    for label_txt, amt, is_bold in fin_rows:
        c.setFont(font_bold if is_bold else font_reg, 10.5 if is_bold else 9.5)
        c.setFillColor(accent if is_bold else colors.HexColor("#0f172a"))
        amt_str = _format_dzd_label(Decimal(str(amt)), language)
        if is_rtl:
            c.drawRightString(w - 22 * mm, fy, _shape_pdf_text(label_txt))
            c.drawString(22 * mm, fy, _shape_pdf_text(amt_str))
        else:
            c.drawString(22 * mm, fy, _shape_pdf_text(label_txt))
            c.drawRightString(w - 22 * mm, fy, _shape_pdf_text(amt_str))
        fy -= 9.5 * mm

    # Footer
    if footer_text:
        c.setFillColor(colors.HexColor("#64748b"))
        c.setFont(font_reg, 8.5)
        c.drawCentredString(w / 2, 16 * mm, _shape_pdf_text(footer_text))

    c.showPage()
    c.save()
    return buf.getvalue()
