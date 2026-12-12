import type { ItemRecord } from '../types';

/** Integer-cents decimal helpers: avoid binary float drift on money. */
export function toCents(v: string | number): number {
  const s = String(v ?? '0').trim() || '0';
  const neg = s.startsWith('-');
  const [i = '0', f = ''] = (neg ? s.slice(1) : s).split('.');
  const cents = parseInt(i || '0', 10) * 100 + parseInt((f + '00').slice(0, 2), 10);
  return neg ? -cents : cents;
}

export function fromCents(c: number): string {
  const neg = c < 0;
  const a = Math.abs(Math.round(c));
  return `${neg ? '-' : ''}${Math.floor(a / 100)}.${String(a % 100).padStart(2, '0')}`;
}

export interface CartLine {
  item: ItemRecord;
  quantity: number;
  unitPrice: string;
  discount: string;
}

export interface CartTotals {
  subtotal: string;
  discount: string;
  tax: string;
  total: string;
}

/** Mirrors backend: line net = qty*price - discount; tax = net*rate/100; order discount applied to total. */
export function computeCartTotals(lines: CartLine[], orderDiscount: string): CartTotals {
  let subtotal = 0;
  let discount = 0;
  let tax = 0;
  for (const l of lines) {
    const gross = Math.round(l.quantity * toCents(l.unitPrice));
    const d = Math.min(toCents(l.discount), gross);
    const net = gross - d;
    subtotal += gross;
    discount += d;
    tax += Math.round((net * parseFloat(l.item.tax_rate || '0')) / 100);
  }
  const od = Math.max(0, toCents(orderDiscount));
  const total = Math.max(0, subtotal - discount + tax - od);
  return {
    subtotal: fromCents(subtotal),
    discount: fromCents(discount + od),
    tax: fromCents(tax),
    total: fromCents(total),
  };
}

export function newIdempotencyKey(): string {
  const r =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `pos-${r}`.slice(0, 80);
}
