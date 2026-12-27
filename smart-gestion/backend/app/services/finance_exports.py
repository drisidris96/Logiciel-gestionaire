"""Offline ReportLab A4 PDF and openpyxl Excel (.xlsx) generators for Customer Statements, Payment Receipts, Expense Vouchers, and all 12 Analytics Reports (AR RTL, FR, EN)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from io import BytesIO
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfgen import canvas

from app.schemas.finance import AnalyticsReportResponse, CustomerStatementResponse
from app.services.document_templates import template_accent, template_footer, template_header
from app.schemas.operations import DocumentTemplateConfig
from app.services.barcode_engine import (
    _ensure_unicode_fonts,
    _format_dzd_label,
    _shape_pdf_text,
)


ALGIERS_TZ = ZoneInfo("Africa/Algiers")


FIN_LABELS: dict[str, dict[str, str]] = {
    "ar": {
        "cust_stmt": "كشف حساب زبون",
        "pay_receipt": "وصل استلام / تسديد دفعة",
        "exp_voucher": "سند صرف مصاريف",
        "date": "التاريخ",
        "ref": "المرجع",
        "desc": "البيان",
        "debit": "مدين (مبيعات)",
        "credit": "دائن (دفعات/مرتجع)",
        "balance": "الرصيد",
        "opening": "الرصيد الافتتاحي",
        "closing": "الرصيد الختامي المستحق",
        "customer": "الزبون",
        "partner": "الطرف",
        "branch": "الفرع",
        "category": "التصنيف",
        "method": "طريقة الدفع",
        "amount": "المبلغ",
        "operator": "المسؤول",
        "notes": "ملاحظات",
        "signature": "الإمضاء والختم",
        "period": "الفترة",
        "all_dates": "كل الفترات",
        "footer": "وثيقة مالية صادرة محلياً عبر نظام SMART GESTION",
    },
    "fr": {
        "cust_stmt": "RELEVÉ DE COMPTE CLIENT",
        "pay_receipt": "REÇU DE PAIEMENT",
        "exp_voucher": "BON DE DÉPENSE",
        "date": "Date",
        "ref": "Référence",
        "desc": "Libellé",
        "debit": "Débit (Ventes)",
        "credit": "Crédit (Règl./Ret.)",
        "balance": "Solde",
        "opening": "Solde initial",
        "closing": "Solde final dû",
        "customer": "Client",
        "partner": "Tiers",
        "branch": "Agence",
        "category": "Catégorie",
        "method": "Mode de paiement",
        "amount": "Montant",
        "operator": "Opérateur",
        "notes": "Notes",
        "signature": "Signature & Cachet",
        "period": "Période",
        "all_dates": "Toutes périodes",
        "footer": "Document financier généré hors-ligne par SMART GESTION",
    },
    "en": {
        "cust_stmt": "CUSTOMER ACCOUNT STATEMENT",
        "pay_receipt": "PAYMENT RECEIPT",
        "exp_voucher": "EXPENSE VOUCHER",
        "date": "Date",
        "ref": "Reference",
        "desc": "Description",
        "debit": "Debit (Sales)",
        "credit": "Credit (Paid/Ret.)",
        "balance": "Balance",
        "opening": "Opening Balance",
        "closing": "Closing Receivable Balance",
        "customer": "Customer",
        "partner": "Partner",
        "branch": "Branch",
        "category": "Category",
        "method": "Payment Method",
        "amount": "Amount",
        "operator": "Operator",
        "notes": "Notes",
        "signature": "Authorized Signature & Stamp",
        "period": "Period",
        "all_dates": "All Dates",
        "footer": "Financial document generated offline by SMART GESTION",
    },
}


def _fmt_dt(dt: datetime) -> str:
    local_dt = dt.astimezone(ALGIERS_TZ) if dt.tzinfo else dt
    return local_dt.strftime("%d/%m/%Y %H:%M")


def _draw_band(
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
    pdf.rect(0, page_h - 26 * mm, page_w, 26 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont(font_bold, 14)
    if is_rtl:
        pdf.drawRightString(page_w - margin, page_h - 12 * mm, _shape_pdf_text(org_name))
        pdf.drawString(margin, page_h - 12 * mm, _shape_pdf_text(title))
        pdf.setFont(font_reg, 9)
        pdf.drawString(margin, page_h - 19 * mm, _shape_pdf_text(subtitle))
    else:
        pdf.drawString(margin, page_h - 12 * mm, _shape_pdf_text(org_name))
        pdf.drawRightString(page_w - margin, page_h - 12 * mm, _shape_pdf_text(title))
        pdf.setFont(font_reg, 9)
        pdf.drawRightString(page_w - margin, page_h - 19 * mm, _shape_pdf_text(subtitle))
    return page_h - 34 * mm


# ---------------------------------------------------------------------------
# 1. Customer Account Statement (PDF + Excel .xlsx)
# ---------------------------------------------------------------------------


def render_customer_statement_pdf(
    *,
    org_name: str,
    stmt: CustomerStatementResponse,
    language: str = "ar",
    template: DocumentTemplateConfig | None = None,
) -> bytes:
    lang = language if language in FIN_LABELS else "ar"
    lbl = FIN_LABELS[lang]
    is_rtl = lang == "ar"
    sym = "دج" if is_rtl else "DZD"
    font_reg, font_bold = _ensure_unicode_fonts()

    buf = BytesIO()
    page_w, page_h = A4
    margin = 15 * mm
    pdf = canvas.Canvas(buf, pagesize=A4)
    custom_title = template_header(template, lang)
    custom_footer = template_footer(template, lang)
    accent = template_accent(template)
    pdf.setTitle(f"Customer-Statement-{stmt.customer.code}")

    y = _draw_band(
        pdf,
        page_w=page_w,
        page_h=page_h,
        margin=margin,
        org_name=org_name,
        title=custom_title or lbl["cust_stmt"],
        subtitle=f"{stmt.customer.full_name} ({stmt.customer.code})  |  {_fmt_dt(datetime.now(ALGIERS_TZ))}",
        is_rtl=is_rtl,
        font_bold=font_bold,
        font_reg=font_reg,
        accent=accent,
    )

    pdf.setFillColorRGB(0.12, 0.16, 0.22)
    pdf.setFont(font_bold, 9.5)
    top_stats = (
        f"{lbl['opening']}: {_format_dzd_label(stmt.opening_balance, lang, sym)}   |   "
        f"{lbl['debit']}: {_format_dzd_label(stmt.total_debit, lang, sym)}   |   "
        f"{lbl['credit']}: {_format_dzd_label(stmt.total_credit, lang, sym)}"
    )
    if is_rtl:
        pdf.drawRightString(page_w - margin, y, _shape_pdf_text(top_stats))
    else:
        pdf.drawString(margin, y, _shape_pdf_text(top_stats))
    y -= 6.5 * mm
    closing_txt = f"{lbl['closing']}: {_format_dzd_label(stmt.closing_balance, lang, sym)}"
    pdf.setFillColorRGB(0.06, 0.46, 0.43)
    if is_rtl:
        pdf.drawRightString(page_w - margin, y, _shape_pdf_text(closing_txt))
    else:
        pdf.drawString(margin, y, _shape_pdf_text(closing_txt))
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
    for en in stmt.entries:
        if y < 24 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
            pdf.setFont(font_reg, 8.2)
        pdf.setFillColorRGB(0.10, 0.14, 0.20)
        d_str = _fmt_dt(en.entry_date)[:10]
        desc = f"{en.reference} - {en.description}"[:36]
        deb = _format_dzd_label(en.debit_amount, lang, sym)
        cred = _format_dzd_label(en.credit_amount, lang, sym)
        bal = _format_dzd_label(en.running_balance, lang, sym)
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


def render_customer_statement_xlsx(
    *,
    org_name: str,
    stmt: CustomerStatementResponse,
    language: str = "ar",
) -> bytes:
    lang = language if language in FIN_LABELS else "ar"
    lbl = FIN_LABELS[lang]
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Statement"
    ws.sheet_view.rightToLeft = lang == "ar"

    teal_fill = PatternFill("solid", fgColor="0F766E")
    head_font = Font(bold=True, color="FFFFFF", size=11)
    bold_font = Font(bold=True, size=10)

    ws.append([f"{org_name} — {lbl['cust_stmt']}"])
    ws["A1"].font = Font(bold=True, size=13, color="0F766E")
    ws.append([f"{stmt.customer.full_name} ({stmt.customer.code})", lbl["closing"], float(stmt.closing_balance)])
    ws["B2"].font = bold_font
    ws["C2"].font = bold_font
    ws.append([])

    headers = [lbl["date"], lbl["ref"], lbl["desc"], lbl["debit"], lbl["credit"], lbl["balance"]]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_idx)
        cell.fill = teal_fill
        cell.font = head_font

    for en in stmt.entries:
        ws.append(
            [
                _fmt_dt(en.entry_date),
                en.reference,
                en.description,
                float(en.debit_amount),
                float(en.credit_amount),
                float(en.running_balance),
            ]
        )

    for col_idx in range(1, 7):
        ws.column_dimensions[get_column_letter(col_idx)].width = 22 if col_idx != 3 else 36

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 2. Payment Receipt Voucher & Expense Voucher A4 PDFs (Section 19)
# ---------------------------------------------------------------------------


def render_voucher_pdf(
    *,
    org_name: str,
    voucher_kind: str,  # "payment_receipt" | "expense_voucher"
    reference_code: str,
    branch_name: str,
    party_or_category: str,
    description: str,
    payment_method: str,
    amount: Decimal,
    operator_name: str,
    issued_at: datetime,
    notes: str | None = None,
    language: str = "ar",
    template: DocumentTemplateConfig | None = None,
) -> bytes:
    """Render an A4 Payment Receipt or Expense Voucher PDF in Arabic (RTL), French, or English."""
    lang = language if language in FIN_LABELS else "ar"
    lbl = FIN_LABELS[lang]
    is_rtl = lang == "ar"
    sym = "دج" if is_rtl else "DZD"
    font_reg, font_bold = _ensure_unicode_fonts()

    title = lbl["pay_receipt"] if voucher_kind == "payment_receipt" else lbl["exp_voucher"]
    buf = BytesIO()
    page_w, page_h = A4
    margin = 18 * mm
    pdf = canvas.Canvas(buf, pagesize=A4)
    custom_title = template_header(template, lang)
    custom_footer = template_footer(template, lang)
    accent = template_accent(template)
    pdf.setTitle(f"{reference_code}")

    y = _draw_band(
        pdf,
        page_w=page_w,
        page_h=page_h,
        margin=margin,
        org_name=org_name,
        title=custom_title or title,
        subtitle=f"{lbl['ref']}: {reference_code}  |  {lbl['date']}: {_fmt_dt(issued_at)}",
        is_rtl=is_rtl,
        font_bold=font_bold,
        font_reg=font_reg,
        accent=accent,
    )

    # Boxed voucher body
    box_h = 82 * mm
    pdf.setStrokeColorRGB(0.80, 0.84, 0.88)
    pdf.setFillColorRGB(0.98, 0.99, 1.0)
    pdf.roundRect(margin, y - box_h, page_w - 2 * margin, box_h, 3 * mm, stroke=1, fill=1)

    rows = [
        (lbl["branch"], branch_name),
        (
            lbl["partner"] if voucher_kind == "payment_receipt" else lbl["category"],
            party_or_category,
        ),
        (lbl["desc"], description),
        (lbl["method"], payment_method.upper()),
        (lbl["operator"], operator_name),
        (lbl["notes"], notes or "—"),
    ]
    cy = y - 10 * mm
    for k_txt, v_txt in rows:
        pdf.setFillColorRGB(0.35, 0.40, 0.46)
        pdf.setFont(font_bold, 9.5)
        if is_rtl:
            pdf.drawRightString(page_w - margin - 6 * mm, cy, _shape_pdf_text(f"{k_txt}:"))
            pdf.setFillColorRGB(0.08, 0.12, 0.18)
            pdf.setFont(font_reg, 10)
            pdf.drawRightString(page_w - margin - 42 * mm, cy, _shape_pdf_text(v_txt[:62]))
        else:
            pdf.drawString(margin + 6 * mm, cy, _shape_pdf_text(f"{k_txt}:"))
            pdf.setFillColorRGB(0.08, 0.12, 0.18)
            pdf.setFont(font_reg, 10)
            pdf.drawString(margin + 42 * mm, cy, _shape_pdf_text(v_txt[:62]))
        cy -= 9.5 * mm

    # Highlighted amount bar
    amt_str = _format_dzd_label(amount, lang, sym)
    pdf.setFillColorRGB(0.06, 0.46, 0.43)
    pdf.roundRect(margin + 6 * mm, y - box_h + 6 * mm, page_w - 2 * margin - 12 * mm, 13 * mm, 2 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(1, 1, 1)
    pdf.setFont(font_bold, 12)
    if is_rtl:
        pdf.drawRightString(page_w - margin - 12 * mm, y - box_h + 10.5 * mm, _shape_pdf_text(lbl["amount"]))
        pdf.drawString(margin + 12 * mm, y - box_h + 10.5 * mm, _shape_pdf_text(amt_str))
    else:
        pdf.drawString(margin + 12 * mm, y - box_h + 10.5 * mm, _shape_pdf_text(lbl["amount"]))
        pdf.drawRightString(page_w - margin - 12 * mm, y - box_h + 10.5 * mm, _shape_pdf_text(amt_str))

    # Signature line
    sig_y = y - box_h - 24 * mm
    pdf.setFillColorRGB(0.25, 0.30, 0.36)
    pdf.setFont(font_bold, 9.5)
    pdf.drawCentredString(page_w / 2, sig_y, _shape_pdf_text(lbl["signature"]))
    pdf.line(page_w / 2 - 35 * mm, sig_y - 12 * mm, page_w / 2 + 35 * mm, sig_y - 12 * mm)

    pdf.setFont(font_reg, 8)
    pdf.setFillColorRGB(0.45, 0.50, 0.56)
    pdf.drawCentredString(page_w / 2, 14 * mm, _shape_pdf_text(lbl["footer"]))
    if custom_footer:
        pdf.drawCentredString(page_w / 2, 7 * mm, _shape_pdf_text(custom_footer))
    pdf.save()
    return buf.getvalue()


# ---------------------------------------------------------------------------
# 3. Unified 12-Report Analytics Exports (Landscape A4 PDF + Excel .xlsx)
# ---------------------------------------------------------------------------


def _pick_lang(language: str, ar: str, fr: str, en: str) -> str:
    if language == "ar":
        return ar
    if language == "fr":
        return fr
    return en


def render_analytics_report_pdf(
    *,
    org_name: str,
    report: AnalyticsReportResponse,
    language: str = "ar",
) -> bytes:
    """Render any of the 12 Phase 6 Analytics Reports as a clean Landscape A4 vector PDF."""
    lang = language if language in FIN_LABELS else "ar"
    lbl = FIN_LABELS[lang]
    is_rtl = lang == "ar"
    sym = "دج" if is_rtl else "DZD"
    font_reg, font_bold = _ensure_unicode_fonts()

    title = _pick_lang(lang, report.title_ar, report.title_fr, report.title_en)
    period_str = (
        f"{report.date_from or '...'} -> {report.date_to or '...'}"
        if (report.date_from or report.date_to)
        else lbl["all_dates"]
    )

    buf = BytesIO()
    page_w, page_h = landscape(A4)
    margin = 13 * mm
    pdf = canvas.Canvas(buf, pagesize=(page_w, page_h))
    pdf.setTitle(title)

    y = _draw_band(
        pdf,
        page_w=page_w,
        page_h=page_h,
        margin=margin,
        org_name=org_name,
        title=title,
        subtitle=f"{lbl['period']}: {period_str}  |  {_fmt_dt(datetime.now(ALGIERS_TZ))}",
        is_rtl=is_rtl,
        font_bold=font_bold,
        font_reg=font_reg,
    )

    # KPI summary strip
    if report.kpis:
        kpi_parts: list[str] = []
        for k in report.kpis[:4]:
            k_lbl = _pick_lang(lang, k.label_ar, k.label_fr, k.label_en)
            k_val = (
                _format_dzd_label(Decimal(k.value), lang, sym)
                if k.is_money
                else k.value
            )
            kpi_parts.append(f"{k_lbl}: {k_val}")
        strip = "   |   ".join(kpi_parts)
        pdf.setFont(font_bold, 9)
        pdf.setFillColorRGB(0.06, 0.46, 0.43)
        if is_rtl:
            pdf.drawRightString(page_w - margin, y, _shape_pdf_text(strip))
        else:
            pdf.drawString(margin, y, _shape_pdf_text(strip))
        y -= 7 * mm

    cols = report.columns
    col_count = max(1, len(cols))
    table_w = page_w - 2 * margin
    col_w = table_w / col_count

    ordered_cols = list(reversed(cols)) if is_rtl else cols

    pdf.setFillColorRGB(0.93, 0.95, 0.97)
    pdf.rect(margin, y - 6 * mm, table_w, 8 * mm, stroke=0, fill=1)
    pdf.setFillColorRGB(0.14, 0.20, 0.28)
    pdf.setFont(font_bold, 8.2)
    for idx, c in enumerate(ordered_cols):
        cx = margin + idx * col_w + col_w / 2
        c_title = _pick_lang(lang, c.label_ar, c.label_fr, c.label_en)
        pdf.drawCentredString(cx, y - 3.5 * mm, _shape_pdf_text(c_title[:24]))

    y -= 10 * mm
    pdf.setFont(font_reg, 8)
    for row in report.rows:
        if y < 18 * mm:
            pdf.showPage()
            y = page_h - 18 * mm
            pdf.setFont(font_reg, 8)
        pdf.setFillColorRGB(0.10, 0.14, 0.20)
        for idx, c in enumerate(ordered_cols):
            cx = margin + idx * col_w + col_w / 2
            raw_v = str(row.get(c.key, "—"))
            if c.is_money:
                try:
                    raw_v = _format_dzd_label(Decimal(raw_v), lang, sym)
                except Exception:
                    pass
            pdf.drawCentredString(cx, y, _shape_pdf_text(raw_v[:28]))
        pdf.setStrokeColorRGB(0.90, 0.92, 0.94)
        pdf.line(margin, y - 2.2 * mm, page_w - margin, y - 2.2 * mm)
        y -= 6.5 * mm

    pdf.setFont(font_reg, 7.8)
    pdf.setFillColorRGB(0.45, 0.50, 0.56)
    pdf.drawCentredString(page_w / 2, 9 * mm, _shape_pdf_text(lbl["footer"]))
    pdf.save()
    return buf.getvalue()


def render_analytics_report_xlsx(
    *,
    org_name: str,
    report: AnalyticsReportResponse,
    language: str = "ar",
) -> bytes:
    """Render any of the 12 Phase 6 Analytics Reports as a formatted Excel (.xlsx) workbook."""
    lang = language if language in FIN_LABELS else "ar"
    lbl = FIN_LABELS[lang]
    title = _pick_lang(lang, report.title_ar, report.title_fr, report.title_en)

    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = report.report_type[:28]
    ws.sheet_view.rightToLeft = lang == "ar"

    teal_fill = PatternFill("solid", fgColor="0F766E")
    kpi_fill = PatternFill("solid", fgColor="F1F5F9")
    head_font = Font(bold=True, color="FFFFFF", size=10)
    thin_border = Border(
        bottom=Side(style="thin", color="E2E8F0"),
    )

    ws.append([f"{org_name} — {title}"])
    ws["A1"].font = Font(bold=True, size=13, color="0F766E")
    period_str = (
        f"{report.date_from or '...'} -> {report.date_to or '...'}"
        if (report.date_from or report.date_to)
        else lbl["all_dates"]
    )
    ws.append([f"{lbl['period']}: {period_str}"])
    ws.append([])

    if report.kpis:
        kpi_headers = [_pick_lang(lang, k.label_ar, k.label_fr, k.label_en) for k in report.kpis]
        kpi_vals: list[float | str] = []
        for k in report.kpis:
            if k.is_money:
                try:
                    kpi_vals.append(float(Decimal(k.value)))
                    continue
                except Exception:
                    pass
            kpi_vals.append(k.value)
        ws.append(kpi_headers)
        r_hdr = ws.max_row
        for ci in range(1, len(kpi_headers) + 1):
            c = ws.cell(row=r_hdr, column=ci)
            c.fill = kpi_fill
            c.font = Font(bold=True, size=9)
        ws.append(kpi_vals)
        ws.append([])

    headers = [_pick_lang(lang, c.label_ar, c.label_fr, c.label_en) for c in report.columns]
    ws.append(headers)
    tbl_hdr_row = ws.max_row
    for ci in range(1, len(headers) + 1):
        cell = ws.cell(row=tbl_hdr_row, column=ci)
        cell.fill = teal_fill
        cell.font = head_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for row in report.rows:
        excel_row: list[float | str] = []
        for c in report.columns:
            raw_v = str(row.get(c.key, ""))
            if c.is_money:
                try:
                    excel_row.append(float(Decimal(raw_v)))
                    continue
                except Exception:
                    pass
            excel_row.append(raw_v)
        ws.append(excel_row)
        cur_r = ws.max_row
        for ci, c in enumerate(report.columns, start=1):
            cell = ws.cell(row=cur_r, column=ci)
            cell.border = thin_border
            if c.is_money:
                cell.number_format = "#,##0.00"

    for ci in range(1, max(len(headers), len(report.kpis)) + 1):
        ws.column_dimensions[get_column_letter(ci)].width = 22

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
