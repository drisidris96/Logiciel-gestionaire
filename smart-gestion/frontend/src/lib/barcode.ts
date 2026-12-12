/**
 * Offline-capable client-side EAN-13 (ISO/IEC 15420) and Code 128-B (ISO/IEC 15417)
 * checksum validator, binary module encoder, vector SVG renderer, and thermal/A4 print sheet helper.
 */

import type { Language } from '../i18n';
import type { BarcodeStandard, LabelPrintQueueEntry, LabelSize } from '../types';
import { formatDzd } from './format';

const EAN13_L_CODES = [
  '0001101', '0011001', '0010011', '0111101', '0100011',
  '0110001', '0101111', '0111011', '0110111', '0001011',
] as const;

const EAN13_G_CODES = [
  '0100111', '0110011', '0011011', '0100001', '0011101',
  '0111001', '0000101', '0010001', '0001001', '0010111',
] as const;

const EAN13_R_CODES = [
  '1110010', '1100110', '1101100', '1000010', '1011100',
  '1001110', '1010000', '1000100', '1001000', '1110100',
] as const;

const EAN13_PARITY = [
  'LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG',
  'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL',
] as const;

const CODE128_WIDTHS = [
  '212222', '222122', '222221', '121223', '121322', '131222', '122213', '122312',
  '132212', '221213', '221312', '231212', '112232', '122132', '122231', '113222',
  '123122', '123221', '223211', '221132', '221231', '213212', '223112', '312131',
  '311222', '321122', '321221', '312212', '322112', '322211', '212123', '212321',
  '232121', '111323', '131123', '131321', '112313', '132113', '132311', '211313',
  '231113', '231311', '112133', '112331', '132131', '113123', '113321', '133121',
  '313121', '211331', '231131', '213113', '213311', '213131', '311123', '311321',
  '331121', '312113', '312311', '332111', '314111', '221411', '431111', '111224',
  '111422', '121124', '121421', '141122', '141221', '112214', '112412', '122114',
  '122411', '142112', '142211', '241211', '221114', '413111', '241112', '134111',
  '111242', '121142', '121241', '114212', '124112', '124211', '411212', '421112',
  '421211', '212141', '214121', '412121', '111143', '111341', '131141', '114113',
  '114311', '411113', '411311', '113141', '114131', '311141', '411131', '211412',
  '211214', '211232', '2331112',
] as const;

export function computeEan13CheckDigit(first12Digits: string): string {
  const cleaned = first12Digits.trim();
  if (!/^\d{12}$/.test(cleaned)) {
    throw new Error('EAN-13 prefix must be 12 numeric digits');
  }
  let sum = 0;
  for (let i = 0; i < 12; i += 1) {
    const d = cleaned.charCodeAt(i) - 48;
    sum += i % 2 === 0 ? d : d * 3;
  }
  return String((10 - (sum % 10)) % 10);
}

export function isValidEan13(code: string): boolean {
  const cleaned = code.trim();
  if (!/^\d{13}$/.test(cleaned)) return false;
  return cleaned[12] === computeEan13CheckDigit(cleaned.slice(0, 12));
}

export function isValidCode128(code: string): boolean {
  const cleaned = code.trim();
  if (cleaned.length < 1 || cleaned.length > 64) return false;
  for (let i = 0; i < cleaned.length; i += 1) {
    const c = cleaned.charCodeAt(i);
    if (c < 32 || c > 126) return false;
  }
  return true;
}

export function encodeEan13Bits(code: string): string {
  const cleaned = code.trim();
  if (!isValidEan13(cleaned)) {
    throw new Error(`Invalid EAN-13 barcode: ${cleaned}`);
  }
  const firstDigit = Number(cleaned[0]);
  const parity = EAN13_PARITY[firstDigit];
  let bits = '101';
  for (let i = 0; i < 6; i += 1) {
    const d = Number(cleaned[1 + i]);
    bits += parity[i] === 'L' ? EAN13_L_CODES[d] : EAN13_G_CODES[d];
  }
  bits += '01010';
  for (let i = 0; i < 6; i += 1) {
    const d = Number(cleaned[7 + i]);
    bits += EAN13_R_CODES[d];
  }
  bits += '101';
  return bits;
}

function widthsToBits(widths: string): string {
  let out = '';
  let isBar = true;
  for (let i = 0; i < widths.length; i += 1) {
    const count = widths.charCodeAt(i) - 48;
    out += (isBar ? '1' : '0').repeat(count);
    isBar = !isBar;
  }
  return out;
}

export function encodeCode128bBits(code: string): string {
  const cleaned = code.trim();
  if (!isValidCode128(cleaned)) {
    throw new Error(`Invalid Code 128 barcode: ${cleaned}`);
  }
  const values: number[] = [104]; // Start Code B
  let checksum = 104;
  for (let i = 0; i < cleaned.length; i += 1) {
    const val = cleaned.charCodeAt(i) - 32;
    values.push(val);
    checksum += (i + 1) * val;
  }
  values.push(checksum % 103);
  values.push(106); // Stop
  return values.map((v) => widthsToBits(CODE128_WIDTHS[v])).join('');
}

export function encodeBarcodeBits(code: string, standard: BarcodeStandard): string {
  if (standard === 'EAN13' && isValidEan13(code)) {
    return encodeEan13Bits(code);
  }
  return encodeCode128bBits(code);
}

function escapeXml(val: string): string {
  return val
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

export function renderBarcodeSvgMarkup(
  code: string,
  standard: BarcodeStandard = 'EAN13',
  options?: { barHeight?: number; moduleWidth?: number; showText?: boolean }
): string {
  const barHeight = options?.barHeight ?? 48;
  const moduleWidth = options?.moduleWidth ?? 2;
  const showText = options?.showText ?? true;
  const quiet = 8;

  const effectiveStd: BarcodeStandard =
    standard === 'EAN13' && isValidEan13(code) ? 'EAN13' : 'CODE128';
  const bits = encodeBarcodeBits(code, effectiveStd);

  const totalModules = bits.length + quiet * 2;
  const width = totalModules * moduleWidth;
  const totalHeight = barHeight + (showText ? 20 : 6);

  const rects: string[] = [];
  let idx = 0;
  while (idx < bits.length) {
    if (bits[idx] === '1') {
      const start = idx;
      while (idx < bits.length && bits[idx] === '1') idx += 1;
      const len = idx - start;
      const x = (quiet + start) * moduleWidth;
      const w = len * moduleWidth;
      const isGuard =
        effectiveStd === 'EAN13' &&
        (start < 3 || (start >= 45 && start < 50) || start >= 92);
      const h = barHeight + (isGuard && showText ? 4 : 0);
      rects.push(`<rect x="${x}" y="3" width="${w}" height="${h}" fill="#0f172a"/>`);
    } else {
      idx += 1;
    }
  }

  const textTag = showText
    ? `<text x="${(width / 2).toFixed(1)}" y="${barHeight + 17}" text-anchor="middle" font-family="JetBrains Mono, monospace" font-size="11.5" font-weight="700" fill="#0f172a" letter-spacing="1.1">${escapeXml(
        code
      )}</text>`
    : '';

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${totalHeight}" width="100%" height="100%" role="img" aria-label="${effectiveStd} ${escapeXml(
    code
  )}"><rect width="100%" height="100%" fill="#ffffff"/>${rects.join('')}${textTag}</svg>`;
}

export function openPrintableBarcodeSheet(params: {
  entries: LabelPrintQueueEntry[];
  labelSize: LabelSize;
  printLanguage: Language;
  orgName: string;
  numberFormat: string;
  currencySymbol: string;
  showPrice: boolean;
  showSku: boolean;
  showOrgName: boolean;
}): boolean {
  const win = window.open('', '_blank', 'width=880,height=720');
  if (!win) return false;

  const dir = params.printLanguage === 'ar' ? 'rtl' : 'ltr';
  const expanded: LabelPrintQueueEntry[] = [];
  for (const entry of params.entries) {
    const count = Math.max(1, Math.min(entry.copies, 200));
    for (let c = 0; c < count; c += 1) {
      expanded.push(entry);
    }
  }

  const sizeCss: Record<LabelSize, { page: string; card: string; grid: string }> = {
    '50x30': {
      page: '@page { size: 50mm 30mm; margin: 0; }',
      grid: 'display:flex; flex-direction:column; gap:0;',
      card: 'width:50mm; height:30mm; page-break-after:always; padding:1.6mm 2mm;',
    },
    '40x25': {
      page: '@page { size: 40mm 25mm; margin: 0; }',
      grid: 'display:flex; flex-direction:column; gap:0;',
      card: 'width:40mm; height:25mm; page-break-after:always; padding:1.2mm 1.6mm;',
    },
    '38x25': {
      page: '@page { size: 38mm 25mm; margin: 0; }',
      grid: 'display:flex; flex-direction:column; gap:0;',
      card: 'width:38mm; height:25mm; page-break-after:always; padding:1.2mm 1.5mm;',
    },
    A4_3x8: {
      page: '@page { size: A4 portrait; margin: 10mm 8mm; }',
      grid: 'display:grid; grid-template-columns:repeat(3, 1fr); gap:2.5mm 3mm;',
      card: 'height:33.5mm; border:0.3mm dashed #cbd5e1; border-radius:1.5mm; padding:1.8mm 2mm; break-inside:avoid;',
    },
  };

  const preset = sizeCss[params.labelSize];

  const cardsHtml = expanded
    .map((entry) => {
      const prodName =
        params.printLanguage === 'ar'
          ? entry.item.name_ar
          : params.printLanguage === 'fr'
            ? entry.item.name_fr
            : entry.item.name_en;
      const svg = renderBarcodeSvgMarkup(entry.barcode_value, entry.barcode_standard, {
        barHeight: 40,
        showText: true,
      });
      const metaParts: string[] = [];
      if (params.showOrgName && params.orgName) metaParts.push(escapeXml(params.orgName));
      if (params.showSku) metaParts.push(escapeXml(entry.item.sku));
      if (entry.is_internal_generated) metaParts.push('INT-200');
      const priceText = params.showPrice
        ? formatDzd(
            entry.item.selling_price,
            params.printLanguage,
            params.numberFormat,
            params.currencySymbol
          )
        : '';

      return `<div class="lbl">
        ${metaParts.length ? `<div class="meta">${metaParts.join(' • ')}</div>` : ''}
        <div class="title">${escapeXml(prodName)}</div>
        <div class="bc">${svg}</div>
        ${priceText ? `<div class="price">${escapeXml(priceText)}</div>` : ''}
      </div>`;
    })
    .join('');

  win.document.open();
  win.document.write(`<!doctype html>
<html lang="${params.printLanguage}" dir="${dir}">
<head>
<meta charset="utf-8"/>
<title>SMART GESTION — Barcode Labels (${params.labelSize})</title>
<style>
  ${preset.page}
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: "Cairo", "Segoe UI", Tahoma, Arial, sans-serif; background: #fff; color: #0f172a; }
  .sheet { ${preset.grid} }
  .lbl { ${preset.card} display:flex; flex-direction:column; align-items:center; justify-content:space-between; text-align:center; overflow:hidden; }
  .meta { font-size: 6.5pt; color: #475569; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .title { font-size: 7.5pt; font-weight: 700; line-height: 1.15; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 100%; }
  .bc { width: 96%; flex: 1; display:flex; align-items:center; justify-content:center; min-height: 10mm; }
  .bc svg { max-height: 13.5mm; width: 100%; }
  .price { font-size: 8pt; font-weight: 800; color: #0f766e; direction: ltr; }
</style>
</head>
<body>
  <div class="sheet">${cardsHtml}</div>
  <script>
    window.onload = function() { setTimeout(function() { window.focus(); window.print(); }, 180); };
  </script>
</body>
</html>`);
  win.document.close();
  return true;
}
