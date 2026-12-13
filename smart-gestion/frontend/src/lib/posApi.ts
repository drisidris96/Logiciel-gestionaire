import { getApiBase, getStoredToken, requestJson } from './api';
import {
  enqueueOfflineOperation,
  listOfflineOperations,
  loadOfflineCache,
  removeOfflineOperation,
  saveOfflineCache,
} from './offlineDb';
import type {
  CashSessionRecord,
  CreateSalePayload,
  DailyReport,
  PaginatedSales,
  PosBootstrap,
  PosRegister,
  ReceiptFormat,
  SaleRecord,
} from '../types/pos';

const SALE_OP = 'pos_sale';

export async function fetchPosBootstrap(): Promise<PosBootstrap> {
  try {
    const data = await requestJson<PosBootstrap>('/pos/bootstrap');
    void saveOfflineCache('pos_bootstrap', data);
    return data;
  } catch (err) {
    const cached = await loadOfflineCache<PosBootstrap>('pos_bootstrap');
    if (cached) return cached;
    throw err;
  }
}

function isNetworkError(err: unknown): boolean {
  return err instanceof TypeError || (err instanceof Error && /Failed to fetch|NetworkError|Load failed/i.test(err.message));
}

export type CreateSaleOutcome = { queued: false; sale: SaleRecord } | { queued: true };

/** Creates sale; if LAN server unreachable, stores in IndexedDB queue (dedup by idempotency key). */
export async function createSaleApi(payload: CreateSalePayload): Promise<CreateSaleOutcome> {
  try {
    const sale = await requestJson<SaleRecord>('/pos/sales', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return { queued: false, sale };
  } catch (err) {
    if (isNetworkError(err) || (typeof navigator !== 'undefined' && !navigator.onLine)) {
      await enqueueOfflineOperation({
        idempotency_key: payload.idempotency_key,
        operation_type: SALE_OP,
        payload,
        created_at: new Date().toISOString(),
      });
      return { queued: true };
    }
    throw err;
  }
}

export async function pendingSalesCount(): Promise<number> {
  return (await listOfflineOperations(SALE_OP)).length;
}

/** Replays queued sales; server dedupes via idempotency_key. Returns number synced. */
export async function flushOfflineSales(): Promise<{ synced: number; failed: number }> {
  const ops = await listOfflineOperations(SALE_OP);
  let synced = 0;
  let failed = 0;
  for (const op of ops) {
    try {
      await requestJson<SaleRecord>('/pos/sales', { method: 'POST', body: JSON.stringify(op.payload) });
      await removeOfflineOperation(op.idempotency_key);
      synced += 1;
    } catch (err) {
      if (isNetworkError(err)) break;
      // business rejection (e.g. stock): keep queued for review, don't loop forever
      failed += 1;
    }
  }
  return { synced, failed };
}

export function fetchSales(params: { search?: string; page?: number; page_size?: number } = {}): Promise<PaginatedSales> {
  const q = new URLSearchParams();
  if (params.search) q.set('search', params.search);
  q.set('page', String(params.page ?? 1));
  q.set('page_size', String(params.page_size ?? 20));
  return requestJson<PaginatedSales>(`/pos/sales?${q.toString()}`);
}

export function returnSaleApi(id: string, reason: string, refund_method = 'cash'): Promise<SaleRecord> {
  return requestJson<SaleRecord>(`/pos/sales/${id}/return`, {
    method: 'POST',
    body: JSON.stringify({ reason, refund_method }),
  });
}

export function cancelSaleApi(id: string, reason: string): Promise<SaleRecord> {
  return requestJson<SaleRecord>(`/pos/sales/${id}/cancel`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  });
}

export function fetchDailyReport(): Promise<DailyReport> {
  return requestJson<DailyReport>('/pos/reports/daily');
}

export async function fetchSalePdfBlob(id: string, format: ReceiptFormat, language: string): Promise<Blob> {
  const token = getStoredToken();
  const res = await fetch(`${getApiBase()}/pos/sales/${id}/pdf?format=${format}&language=${language}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: 'no-store',
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.blob();
}

export async function downloadSalePdf(sale: SaleRecord, format: ReceiptFormat, language: string): Promise<void> {
  const blob = await fetchSalePdfBlob(sale.id, format, language);
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${sale.invoice_number}-${format}.pdf`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
}

/** Prints receipt: loads PDF in hidden iframe and calls print(). Works with thermal drivers (58/80mm page size baked in PDF). */
export async function printSale(sale: SaleRecord, format: ReceiptFormat, language: string): Promise<void> {
  const blob = await fetchSalePdfBlob(sale.id, format, language);
  const url = URL.createObjectURL(blob);
  const iframe = document.createElement('iframe');
  iframe.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0';
  iframe.src = url;
  iframe.onload = () => {
    try {
      iframe.contentWindow?.focus();
      iframe.contentWindow?.print();
    } catch {
      window.open(url, '_blank');
    }
    window.setTimeout(() => {
      document.body.removeChild(iframe);
      URL.revokeObjectURL(url);
    }, 60000);
  };
  document.body.appendChild(iframe);
}

// Cash register
export const fetchCashRegisters = () => requestJson<PosRegister[]>('/cash-registers');
export const fetchCashSessions = () => requestJson<CashSessionRecord[]>('/cash-sessions');
export const openCashSessionApi = (cash_register_id: string, opening_balance: string) =>
  requestJson<CashSessionRecord>('/cash-sessions/open', {
    method: 'POST',
    body: JSON.stringify({ cash_register_id, opening_balance }),
  });
export const cashTransactionApi = (
  sessionId: string,
  transaction_type: 'inflow' | 'outflow',
  amount: string,
  description: string
) =>
  requestJson<unknown>(`/cash-sessions/${sessionId}/transactions`, {
    method: 'POST',
    body: JSON.stringify({ transaction_type, amount, description }),
  });
export const closeCashSessionApi = (sessionId: string, actual_counted_balance: string, notes?: string) =>
  requestJson<CashSessionRecord>(`/cash-sessions/${sessionId}/close`, {
    method: 'POST',
    body: JSON.stringify({ actual_counted_balance, notes: notes ?? null }),
  });
