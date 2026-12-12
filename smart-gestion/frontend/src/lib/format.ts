import type { Language } from '../i18n';

/**
 * Format exact string-backed Decimal monetary values into Algerian Dinar (DZD / دج)
 * without converting critical totals through lossy binary floating-point rounding.
 */
export function formatDzd(
  amount: string | number,
  language: Language = 'ar',
  numberFormat: string = '1 234,56',
  currencySymbol: string = 'دج'
): string {
  const normalized = String(amount ?? '0').trim();
  const isNegative = normalized.startsWith('-');
  const unsigned = isNegative ? normalized.slice(1) : normalized;
  const [rawInt = '0', rawFrac = '00'] = unsigned.split('.');
  const cleanInt = rawInt.replace(/\D/g, '') || '0';
  const cleanFrac = (rawFrac.replace(/\D/g, '') + '00').slice(0, 2);

  const useCommaDecimal = numberFormat.lastIndexOf(',') > numberFormat.lastIndexOf('.');
  const groupSep = useCommaDecimal ? ' ' : ',';
  const decSep = useCommaDecimal ? ',' : '.';

  const groupedInt = cleanInt.replace(/\B(?=(\d{3})+(?!\d))/g, groupSep);
  const formattedNumber = `${isNegative ? '-' : ''}${groupedInt}${decSep}${cleanFrac}`;

  if (language === 'ar') {
    return `${formattedNumber} ${currencySymbol}`;
  }
  return `${formattedNumber} DZD`;
}

/**
 * Format UTC ISO datetime strings in Africa/Algiers timezone according to configured pattern.
 */
export function formatAlgiersDate(
  isoString: string,
  dateFormat: string = 'DD/MM/YYYY'
): string {
  try {
    const dt = new Date(isoString);
    if (Number.isNaN(dt.getTime())) return isoString;

    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Africa/Algiers',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(dt);

    const map: Record<string, string> = {};
    for (const p of parts) {
      map[p.type] = p.value;
    }

    const datePart =
      dateFormat === 'YYYY-MM-DD'
        ? `${map.year}-${map.month}-${map.day}`
        : `${map.day}/${map.month}/${map.year}`;

    return `${datePart} ${map.hour}:${map.minute}`;
  } catch {
    return isoString;
  }
}
