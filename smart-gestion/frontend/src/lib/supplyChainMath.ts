import { fromCents, toCents } from './pos';

export interface PurchaseDraftLine {
  item_id: string;
  sku: string;
  name: string;
  track_inventory: boolean;
  quantity: number;
  unitCost: string;
  taxRate: string;
}

export interface PurchaseDraftTotals {
  subtotal: string;
  tax: string;
  total: string;
  due: string;
}

/** Exact integer-cents purchase line total (qty * unitCost + tax%). */
export function computePurchaseLineCents(line: PurchaseDraftLine): {
  netCents: number;
  taxCents: number;
  totalCents: number;
} {
  const netCents = Math.round(line.quantity * toCents(line.unitCost));
  const rate = Math.max(0, parseFloat(line.taxRate || '0') || 0);
  const taxCents = Math.round((netCents * rate) / 100);
  return { netCents, taxCents, totalCents: netCents + taxCents };
}

/** Exact integer-cents purchase subtotal, tax, total, and unpaid supplier due. */
export function computePurchaseTotals(
  lines: PurchaseDraftLine[],
  paidNow: string
): PurchaseDraftTotals {
  let subtotal = 0;
  let tax = 0;
  for (const ln of lines) {
    const c = computePurchaseLineCents(ln);
    subtotal += c.netCents;
    tax += c.taxCents;
  }
  const total = subtotal + tax;
  const paid = Math.max(0, Math.min(total, toCents(paidNow || '0')));
  return {
    subtotal: fromCents(subtotal),
    tax: fromCents(tax),
    total: fromCents(total),
    due: fromCents(Math.max(0, total - paid)),
  };
}
