import { describe, expect, it, vi } from 'vitest';
import { computeCartTotals, fromCents, newIdempotencyKey, toCents } from '../lib/pos';
import type { ItemRecord } from '../types';
import type { CreateSalePayload } from '../types/pos';

const queueStore = new Map<string, { idempotency_key: string; operation_type: string; payload: unknown; created_at: string }>();

vi.mock('../lib/offlineDb', () => ({
  saveOfflineCache: vi.fn(async () => {}),
  loadOfflineCache: vi.fn(async () => null),
  enqueueOfflineOperation: vi.fn(async (rec: { idempotency_key: string; operation_type: string; payload: unknown; created_at: string }) => {
    queueStore.set(rec.idempotency_key, rec);
  }),
  listOfflineOperations: vi.fn(async (opType?: string) => {
    const all = Array.from(queueStore.values());
    return opType ? all.filter((r) => r.operation_type === opType) : all;
  }),
  removeOfflineOperation: vi.fn(async (key: string) => {
    queueStore.delete(key);
  }),
}));

const item = (rate: string) => ({ tax_rate: rate }) as unknown as ItemRecord;

describe('POS cart math', () => {
  it('cents helpers roundtrip', () => {
    expect(toCents('12500.50')).toBe(1250050);
    expect(fromCents(1250050)).toBe('12500.50');
    expect(fromCents(toCents('0.10') + toCents('0.20'))).toBe('0.30');
  });
  it('subtotal, discount, 19% tax, total', () => {
    const t = computeCartTotals(
      [{ item: item('19'), quantity: 2, unitPrice: '1000.00', discount: '100.00' }],
      '50.00'
    );
    expect(t.subtotal).toBe('2000.00');
    expect(t.discount).toBe('150.00');
    expect(t.tax).toBe('361.00');
    expect(t.total).toBe('2211.00');
  });
  it('never negative', () => {
    const t = computeCartTotals([{ item: item('0'), quantity: 1, unitPrice: '10.00', discount: '0' }], '99.00');
    expect(t.total).toBe('0.00');
  });
});

describe('POS offline transaction queue & replay', () => {
  it('queues sale when LAN server is unreachable and replays with identical idempotency_key on reconnect', async () => {
    queueStore.clear();
    const { createSaleApi, flushOfflineSales, pendingSalesCount } = await import('../lib/posApi');

    const idemKey = newIdempotencyKey();
    const payload: CreateSalePayload = {
      branch_id: 'br-1',
      cash_session_id: 'sess-1',
      customer_id: null,
      items: [{ item_id: 'itm-1', quantity: '1', unit_price: '750.00', discount_amount: '0' }],
      order_discount_amount: '0',
      payments: [{ payment_method: 'cash', amount: '750.00' }],
      allow_credit: false,
      idempotency_key: idemKey,
    };

    const origFetch = globalThis.fetch;
    try {
      // Simulate offline LAN failure
      globalThis.fetch = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'));
      const queuedResult = await createSaleApi(payload);
      expect(queuedResult.queued).toBe(true);
      expect(await pendingSalesCount()).toBe(1);

      // Simulate LAN recovery: verify replayed request preserves original idempotency_key
      let replayedKey = '';
      globalThis.fetch = vi.fn(async (_url, init) => {
        const parsed = JSON.parse(String(init?.body)) as CreateSalePayload;
        replayedKey = parsed.idempotency_key;
        return new Response(
          JSON.stringify({ id: 'sale-1', invoice_number: 'INV-2026-00999', status: 'completed' }),
          { status: 201, headers: { 'Content-Type': 'application/json' } }
        );
      }) as typeof fetch;

      const syncRes = await flushOfflineSales();
      expect(syncRes).toEqual({ synced: 1, failed: 0 });
      expect(replayedKey).toBe(idemKey);
      expect(await pendingSalesCount()).toBe(0);
    } finally {
      globalThis.fetch = origFetch;
    }
  });
});

