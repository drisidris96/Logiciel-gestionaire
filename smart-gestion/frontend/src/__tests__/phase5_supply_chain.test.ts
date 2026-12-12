import { describe, expect, it } from 'vitest';
import {
  computePurchaseLineCents,
  computePurchaseTotals,
  type PurchaseDraftLine,
} from '../lib/supplyChainMath';

describe('Phase 5 purchase & supplier debt exact cents math', () => {
  it('computes multi-line purchase subtotal, mixed VAT (19% and 9%), total, and remaining supplier due', () => {
    const lines: PurchaseDraftLine[] = [
      {
        item_id: 'itm-1',
        sku: 'POS-PRN-80',
        name: 'Thermal Printer',
        track_inventory: true,
        quantity: 4,
        unitCost: '15000.00',
        taxRate: '19',
      },
      {
        item_id: 'itm-2',
        sku: 'SRV-LAN-SETUP',
        name: 'LAN Setup Service',
        track_inventory: false,
        quantity: 1,
        unitCost: '5000.00',
        taxRate: '9',
      },
    ];

    expect(computePurchaseLineCents(lines[0])).toEqual({
      netCents: 6000000,
      taxCents: 1140000,
      totalCents: 7140000,
    });

    const partial = computePurchaseTotals(lines, '20000.00');
    expect(partial.subtotal).toBe('65000.00');
    expect(partial.tax).toBe('11850.00');
    expect(partial.total).toBe('76850.00');
    expect(partial.due).toBe('56850.00');

    const full = computePurchaseTotals(lines, '76850.00');
    expect(full.due).toBe('0.00');
  });
});
