"""Pure-Python & ReportLab barcode engine for EAN-13 and Code 128 generation, validation, SVG rendering, and vector PDF label sheets.

Compliance note (Master Project Prompt Section 12):
Internally generated EAN-13 barcodes strictly use GS1 Restricted Circulation / In-Store prefix 200..299
(200 + 9-digit sequence + modulo-10 check digit) and are flagged `is_internal_generated=True`.
They are never represented as officially assigned commercial GS1 global prefixes.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from pathlib import Path
import re

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


# ---------------------------------------------------------------------------
# EAN-13 Encoding Tables (ISO/IEC 15420)
# ---------------------------------------------------------------------------

EAN13_L_CODES: tuple[str, ...] = (
    "0001101",  # 0
    "0011001",  # 1
    "0010011",  # 2
    "0111101",  # 3
    "0100011",  # 4
    "0110001",  # 5
    "0101111",  # 6
    "0111011",  # 7
    "0110111",  # 8
    "0001011",  # 9
)

EAN13_G_CODES: tuple[str, ...] = (
    "0100111",  # 0
    "0110011",  # 1
    "0011011",  # 2
    "0100001",  # 3
    "0011101",  # 4
    "0111001",  # 5
    "0000101",  # 6
    "0010001",  # 7
    "0001001",  # 8
    "0010111",  # 9
)

EAN13_R_CODES: tuple[str, ...] = (
    "1110010",  # 0
    "1100110",  # 1
    "1101100",  # 2
    "1000010",  # 3
    "1011100",  # 4
    "1001110",  # 5
    "1010000",  # 6
    "1000100",  # 7
    "1001000",  # 8
    "1110100",  # 9
)

EAN13_PARITY_PATTERNS: tuple[str, ...] = (
    "LLLLLL",  # 0
    "LLGLGG",  # 1
    "LLGGLG",  # 2
    "LLGGGL",  # 3
    "LGLLGG",  # 4
    "LGGLLG",  # 5
    "LGGGLL",  # 6
    "LGLGLG",  # 7
    "LGLGGL",  # 8
    "LGGLGL",  # 9
)


# ---------------------------------------------------------------------------
# Code 128 Subset B Encoding Table (ISO/IEC 15417 — Values 0..106)
# Each string represents alternating bar/space module widths (sum = 11, stop = 13)
# ---------------------------------------------------------------------------

CODE128_WIDTHS: tuple[str, ...] = (
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112",
)
CODE128_START_B = 104
CODE128_STOP = 106


def compute_ean13_check_digit(first_12_digits: str) -> str:
    """Compute the GS1 modulo-10 check digit for a 12-digit numeric prefix."""
    cleaned = first_12_digits.strip()
    if len(cleaned) != 12 or not cleaned.isdigit():
        raise ValueError("EAN-13 prefix must be exactly 12 numeric digits")
    total = 0
    for idx, ch in enumerate(cleaned):
        digit = ord(ch) - 48
        total += digit if idx % 2 == 0 else digit * 3
    check = (10 - (total % 10)) % 10
    return str(check)


def is_valid_ean13(code: str) -> bool:
    """Return True if `code` is 13 digits and satisfies the EAN-13 modulo-10 check digit."""
    cleaned = code.strip()
    if len(cleaned) != 13 or not cleaned.isdigit():
        return False
    return cleaned[12] == compute_ean13_check_digit(cleaned[:12])


def is_valid_code128(code: str) -> bool:
    """Return True if `code` consists of 1..64 printable ASCII characters (Code 128 Subset B)."""
    cleaned = code.strip()
    if not (1 <= len(cleaned) <= 64):
        return False
    return all(32 <= ord(ch) <= 126 for ch in cleaned)


def generate_internal_ean13(existing_codes: set[str], sequence_hint: int = 1) -> str:
    """Generate a unique internal EAN-13 barcode using Restricted Circulation prefix 200."""
    seq = max(1, sequence_hint)
    # Inspect existing 200-prefixed internal codes to jump straight past highest sequence
    for existing in existing_codes:
        if len(existing) == 13 and existing.startswith("200") and existing.isdigit():
            try:
                val = int(existing[3:12])
                if val >= seq:
                    seq = val + 1
            except ValueError:
                pass

    while seq <= 999_999_999:
        prefix12 = f"200{seq:09d}"
        candidate = prefix12 + compute_ean13_check_digit(prefix12)
        if candidate not in existing_codes:
            return candidate
        seq += 1

    raise RuntimeError("Exhausted internal 200-prefix EAN-13 barcode address space")


def generate_internal_code128(
    sku: str | None, existing_codes: set[str], sequence_hint: int = 1
) -> str:
    """Generate a unique internal Code 128 barcode prefixed with `SG-`."""
    if sku:
        sanitized = re.sub(r"[^A-Za-z0-9\-_]", "", sku.strip().upper())[:28]
        if sanitized:
            base_candidate = f"SG-{sanitized}" if not sanitized.startswith("SG-") else sanitized
            if base_candidate not in existing_codes:
                return base_candidate

    seq = max(1, sequence_hint)
    while True:
        candidate = f"SG-{seq:06d}"
        if candidate not in existing_codes:
            return candidate
        seq += 1


def encode_ean13_bits(code: str) -> str:
    """Encode a valid 13-digit EAN-13 barcode into its exact 95-module binary bar string."""
    cleaned = code.strip()
    if not is_valid_ean13(cleaned):
        raise ValueError(f"Invalid EAN-13 barcode or check digit: {cleaned}")

    first_digit = int(cleaned[0])
    parity_pattern = EAN13_PARITY_PATTERNS[first_digit]
    left_digits = cleaned[1:7]
    right_digits = cleaned[7:13]

    bits: list[str] = ["101"]  # Start guard
    for idx, ch in enumerate(left_digits):
        d = int(ch)
        bits.append(EAN13_L_CODES[d] if parity_pattern[idx] == "L" else EAN13_G_CODES[d])
    bits.append("01010")  # Center guard
    for ch in right_digits:
        bits.append(EAN13_R_CODES[int(ch)])
    bits.append("101")  # End guard

    result = "".join(bits)
    assert len(result) == 95
    return result


def _widths_to_bits(widths: str) -> str:
    parts: list[str] = []
    is_bar = True
    for ch in widths:
        count = ord(ch) - 48
        parts.append(("1" if is_bar else "0") * count)
        is_bar = not is_bar
    return "".join(parts)


def encode_code128b_bits(code: str) -> str:
    """Encode a printable ASCII string into Code 128 Subset B binary modules with checksum & stop."""
    cleaned = code.strip()
    if not is_valid_code128(cleaned):
        raise ValueError(f"Invalid Code 128-B value: {cleaned}")

    values: list[int] = [CODE128_START_B]
    checksum = CODE128_START_B
    for pos, ch in enumerate(cleaned, start=1):
        val = ord(ch) - 32
        values.append(val)
        checksum += pos * val

    values.append(checksum % 103)
    values.append(CODE128_STOP)

    return "".join(_widths_to_bits(CODE128_WIDTHS[v]) for v in values)


def encode_barcode_bits(code: str, standard: str) -> str:
    """Dispatch binary module encoding for EAN13 or CODE128."""
    norm_std = standard.upper().replace("-", "").replace(" ", "")
    if norm_std == "EAN13":
        return encode_ean13_bits(code)
    if norm_std == "CODE128":
        return encode_code128b_bits(code)
    raise ValueError(f"Unsupported barcode standard: {standard}")


def render_barcode_svg(
    code: str,
    standard: str = "EAN13",
    bar_height: int = 56,
    module_width: float = 2.0,
    quiet_modules: int = 9,
    show_text: bool = True,
) -> str:
    """Render a crisp, standalone vector SVG barcode for UI display or print sheets."""
    bits = encode_barcode_bits(code, standard)
    norm_std = standard.upper().replace("-", "").replace(" ", "")
    total_modules = len(bits) + quiet_modules * 2
    width = total_modules * module_width
    text_area = 18 if show_text else 4
    total_height = bar_height + text_area + 8

    rects: list[str] = []
    idx = 0
    n = len(bits)
    while idx < n:
        if bits[idx] == "1":
            run_start = idx
            while idx < n and bits[idx] == "1":
                idx += 1
            run_len = idx - run_start
            x = (quiet_modules + run_start) * module_width
            w = run_len * module_width
            # Extend EAN-13 guard bars slightly downward per standard visual convention
            is_ean_guard = norm_std == "EAN13" and (
                run_start < 3 or (45 <= run_start < 50) or run_start >= 92
            )
            h = bar_height + (5 if is_ean_guard and show_text else 0)
            rects.append(
                f'<rect x="{x:.2f}" y="4" width="{w:.2f}" height="{h}" fill="#0f172a"/>'
            )
        else:
            idx += 1

    text_el = ""
    if show_text:
        escaped = (
            code.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
        text_el = (
            f'<text x="{width / 2:.2f}" y="{bar_height + 19}" '
            f'text-anchor="middle" font-family="JetBrains Mono, monospace" '
            f'font-size="12" font-weight="700" fill="#0f172a" letter-spacing="1.2">'
            f"{escaped}</text>"
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.2f} {total_height}" '
        f'width="100%" height="100%" role="img" aria-label="{standard} {code}">'
        f'<rect width="100%" height="100%" fill="#ffffff" rx="4"/>'
        f'{"".join(rects)}'
        f"{text_el}"
        f"</svg>"
    )


# ---------------------------------------------------------------------------
# Vector PDF Barcode Label Sheet & Thermal Roll Renderer (ReportLab + Arabic RTL)
# ---------------------------------------------------------------------------

_REGISTERED_FONT_REGULAR: str | None = None
_REGISTERED_FONT_BOLD: str | None = None


def _ensure_unicode_fonts() -> tuple[str, str]:
    """Register Unicode Arabic-capable TTF fonts across Linux and Windows local servers."""
    global _REGISTERED_FONT_REGULAR, _REGISTERED_FONT_BOLD
    if _REGISTERED_FONT_REGULAR and _REGISTERED_FONT_BOLD:
        return _REGISTERED_FONT_REGULAR, _REGISTERED_FONT_BOLD

    regular_candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/tahoma.ttf"),
    ]
    bold_candidates = [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/tahomabd.ttf"),
    ]

    reg_path = next((p for p in regular_candidates if p.exists()), None)
    bold_path = next((p for p in bold_candidates if p.exists()), reg_path)

    if reg_path is not None:
        pdfmetrics.registerFont(TTFont("SGUnicode", str(reg_path)))
        _REGISTERED_FONT_REGULAR = "SGUnicode"
        if bold_path is not None:
            pdfmetrics.registerFont(TTFont("SGUnicodeBold", str(bold_path)))
            _REGISTERED_FONT_BOLD = "SGUnicodeBold"
        else:
            _REGISTERED_FONT_BOLD = "SGUnicode"
    else:
        _REGISTERED_FONT_REGULAR = "Helvetica"
        _REGISTERED_FONT_BOLD = "Helvetica-Bold"

    return _REGISTERED_FONT_REGULAR, _REGISTERED_FONT_BOLD


_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")


def _shape_pdf_text(text: str) -> str:
    """Shape connected Arabic glyphs and apply Unicode BiDi visual ordering for ReportLab."""
    if not text:
        return ""
    if _ARABIC_CHAR_RE.search(text):
        reshaped = arabic_reshaper.reshape(text)
        return str(get_display(reshaped))
    return text


def _format_dzd_label(price: Decimal, language: str, currency_symbol: str = "دج") -> str:
    quantized = price.quantize(Decimal("0.01"))
    sign = "-" if quantized < 0 else ""
    abs_str = f"{abs(quantized):.2f}"
    int_part, frac_part = abs_str.split(".")
    grouped = f"{int(int_part):,}".replace(",", " ")
    if language == "ar":
        return f"{sign}{grouped},{frac_part} {currency_symbol}"
    return f"{sign}{grouped},{frac_part} DZD"


@dataclass
class LabelPrintSpec:
    """Resolved label content ready for vector PDF rendering."""

    product_name: str
    sku: str
    barcode_value: str
    barcode_standard: str
    is_internal_generated: bool
    selling_price: Decimal
    copies: int = 1


def _draw_single_label(
    pdf: canvas.Canvas,
    x_pt: float,
    y_pt: float,
    w_pt: float,
    h_pt: float,
    spec: LabelPrintSpec,
    *,
    org_name: str,
    language: str,
    currency_symbol: str,
    show_price: bool,
    show_sku: bool,
    show_org_name: bool,
    draw_cut_border: bool = False,
) -> None:
    """Draw a single vector barcode label inside bounding box (x_pt, y_pt, w_pt, h_pt)."""
    font_reg, font_bold = _ensure_unicode_fonts()
    pad = 1.8 * mm

    if draw_cut_border:
        pdf.saveState()
        pdf.setStrokeColorRGB(0.84, 0.87, 0.91)
        pdf.setLineWidth(0.35)
        pdf.roundRect(x_pt, y_pt, w_pt, h_pt, 1.5 * mm, stroke=1, fill=0)
        pdf.restoreState()

    top_cursor = y_pt + h_pt - pad - 2.2 * mm
    center_x = x_pt + w_pt / 2.0

    # 1. Optional organization header + SKU
    header_parts: list[str] = []
    if show_org_name and org_name:
        header_parts.append(org_name[:22])
    if show_sku and spec.sku:
        header_parts.append(spec.sku[:18])
    if header_parts:
        pdf.setFont(font_reg, 5.5)
        pdf.setFillColorRGB(0.32, 0.38, 0.45)
        pdf.drawCentredString(center_x, top_cursor, _shape_pdf_text(" • ".join(header_parts)))
        top_cursor -= 2.8 * mm

    # 2. Product Name
    max_chars = 26 if w_pt < 45 * mm else 34
    truncated_name = (
        spec.product_name[: max_chars - 1] + "…"
        if len(spec.product_name) > max_chars
        else spec.product_name
    )
    pdf.setFont(font_bold, 7.2 if w_pt >= 45 * mm else 6.4)
    pdf.setFillColorRGB(0.06, 0.09, 0.16)
    pdf.drawCentredString(center_x, top_cursor, _shape_pdf_text(truncated_name))
    top_cursor -= 2.0 * mm

    # 3. Bottom Price & Code Line calculation
    bottom_cursor = y_pt + pad + 0.6 * mm
    if show_price:
        price_str = _format_dzd_label(spec.selling_price, language, currency_symbol)
        pdf.setFont(font_bold, 7.6 if w_pt >= 45 * mm else 6.8)
        pdf.setFillColorRGB(0.05, 0.35, 0.32)
        pdf.drawCentredString(center_x, bottom_cursor, _shape_pdf_text(price_str))
        bottom_cursor += 3.2 * mm

    # Human-readable barcode digits + subtle [INT] indicator if internal 200-prefix
    code_caption = (
        f"{spec.barcode_value}  [INT]"
        if spec.is_internal_generated
        else spec.barcode_value
    )
    pdf.setFont(font_bold, 6.4 if w_pt >= 45 * mm else 5.8)
    pdf.setFillColorRGB(0.06, 0.09, 0.16)
    pdf.drawCentredString(center_x, bottom_cursor, code_caption)
    bars_bottom = bottom_cursor + 2.3 * mm

    # 4. Vector Barcode Bars occupying remaining middle band
    bars_height = max(5.5 * mm, top_cursor - bars_bottom)
    bits = encode_barcode_bits(spec.barcode_value, spec.barcode_standard)
    usable_width = w_pt - (2 * pad) - (3.0 * mm)
    module_w = usable_width / float(len(bits))
    start_x = center_x - (usable_width / 2.0)

    pdf.setFillColorRGB(0.04, 0.06, 0.10)
    idx = 0
    n = len(bits)
    while idx < n:
        if bits[idx] == "1":
            run_start = idx
            while idx < n and bits[idx] == "1":
                idx += 1
            run_w = (idx - run_start) * module_w
            bx = start_x + run_start * module_w
            pdf.rect(bx, bars_bottom, run_w, bars_height, stroke=0, fill=1)
        else:
            idx += 1


def render_barcode_labels_pdf(
    specs: list[LabelPrintSpec],
    *,
    label_size: str = "50x30",
    language: str = "ar",
    currency_symbol: str = "دج",
    org_name: str = "SMART GESTION",
    show_price: bool = True,
    show_sku: bool = True,
    show_org_name: bool = True,
) -> bytes:
    """Render expanded label copies into a printable vector PDF (thermal roll or A4 24-up sheet)."""
    expanded: list[LabelPrintSpec] = []
    for item in specs:
        for _ in range(max(1, min(item.copies, 200))):
            expanded.append(item)

    if not expanded:
        raise ValueError("At least one label is required to generate a PDF")

    buf = BytesIO()

    thermal_dimensions: dict[str, tuple[float, float]] = {
        "50x30": (50 * mm, 30 * mm),
        "40x25": (40 * mm, 25 * mm),
        "38x25": (38 * mm, 25 * mm),
    }

    if label_size in thermal_dimensions:
        lw, lh = thermal_dimensions[label_size]
        pdf = canvas.Canvas(buf, pagesize=(lw, lh))
        pdf.setTitle(f"SMART GESTION Barcode Labels ({label_size})")
        for spec in expanded:
            _draw_single_label(
                pdf,
                0,
                0,
                lw,
                lh,
                spec,
                org_name=org_name,
                language=language,
                currency_symbol=currency_symbol,
                show_price=show_price,
                show_sku=show_sku,
                show_org_name=show_org_name,
                draw_cut_border=False,
            )
            pdf.showPage()
        pdf.save()
        return buf.getvalue()

    # A4 3x8 (24-up) sticker sheet layout (210mm x 297mm)
    page_w, page_h = A4
    cols = 3
    rows = 8
    margin_x = 8 * mm
    margin_y = 10 * mm
    gap_x = 3 * mm
    gap_y = 2.5 * mm
    cell_w = (page_w - 2 * margin_x - (cols - 1) * gap_x) / cols
    cell_h = (page_h - 2 * margin_y - (rows - 1) * gap_y) / rows

    pdf = canvas.Canvas(buf, pagesize=A4)
    pdf.setTitle("SMART GESTION Barcode Sheet (A4 3x8)")
    per_page = cols * rows

    for idx, spec in enumerate(expanded):
        slot = idx % per_page
        if idx > 0 and slot == 0:
            pdf.showPage()
        row = slot // cols
        col = slot % cols
        x_pt = margin_x + col * (cell_w + gap_x)
        # Top-to-bottom row placement
        y_pt = page_h - margin_y - (row + 1) * cell_h - row * gap_y
        _draw_single_label(
            pdf,
            x_pt,
            y_pt,
            cell_w,
            cell_h,
            spec,
            org_name=org_name,
            language=language,
            currency_symbol=currency_symbol,
            show_price=show_price,
            show_sku=show_sku,
            show_org_name=show_org_name,
            draw_cut_border=True,
        )

    pdf.showPage()
    pdf.save()
    return buf.getvalue()
