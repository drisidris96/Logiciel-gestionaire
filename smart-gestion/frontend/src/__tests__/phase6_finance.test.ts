import { describe, expect, it } from 'vitest';
import arLocale from '../i18n/locales/ar.json';
import enLocale from '../i18n/locales/en.json';
import frLocale from '../i18n/locales/fr.json';
import { computePnlTotals, evaluateCustomerCredit } from '../lib/financeMath';

describe('Phase 6 Finance & Customer Credit Math (Centime Deterministic)', () => {
  it('evaluates customer credit utilization, near-limit, and over-limit statuses accurately', () => {
    const within = evaluateCustomerCredit('25000.00', '80000.00');
    expect(within.isOverLimit).toBe(false);
    expect(within.isNearLimit).toBe(false);
    expect(within.utilizationPercent).toBe(31);
    expect(within.remainingCreditDzd).toBe('55000.00');

    const near = evaluateCustomerCredit('68000.00', '80000.00');
    expect(near.isOverLimit).toBe(false);
    expect(near.isNearLimit).toBe(true);
    expect(near.utilizationPercent).toBe(85);
    expect(near.remainingCreditDzd).toBe('12000.00');

    const over = evaluateCustomerCredit('92500.50', '80000.00');
    expect(over.isOverLimit).toBe(true);
    expect(over.isNearLimit).toBe(false);
    expect(over.remainingCreditDzd).toBe('0.00');
  });

  it('computes P&L gross profit, net profit, and net margin without floating-point drift', () => {
    const pnl = computePnlTotals({
      netSalesDzd: '250000.00',
      cogsDzd: '165000.00',
      otherIncomeDzd: '15000.00',
      operatingExpensesDzd: '37500.25',
    });
    expect(pnl.grossProfitDzd).toBe('85000.00');
    expect(pnl.netProfitDzd).toBe('62499.75');
    expect(pnl.netMarginPercent).toBe(25);
  });

  it('maintains 100% locale parity across Arabic, French, and English for Phase 6 pages and all 12 report types', () => {
    const flatten = (obj: Record<string, unknown>, prefix = ''): string[] =>
      Object.entries(obj).flatMap(([k, v]) => {
        const key = prefix ? `${prefix}.${k}` : k;
        return v && typeof v === 'object'
          ? flatten(v as Record<string, unknown>, key)
          : [key];
      });

    const arKeys = flatten(arLocale as Record<string, unknown>).sort();
    const frKeys = flatten(frLocale as Record<string, unknown>).sort();
    const enKeys = flatten(enLocale as Record<string, unknown>).sort();

    expect(arKeys).toEqual(frKeys);
    expect(arKeys).toEqual(enKeys);
    expect(Object.keys(arLocale.reportsPage.types)).toHaveLength(12);
  });
});
