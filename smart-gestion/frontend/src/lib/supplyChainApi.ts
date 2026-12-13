import { getApiBase, getStoredToken, requestJson } from './api';
import { loadOfflineCache, saveOfflineCache } from './offlineDb';
import type { PaymentMethod } from '../types/pos';
import type {
  InventoryOverview,
  PaginatedPurchases,
  PaginatedStockMovements,
  PaginatedSuppliers,
  PhysicalCountCommitResult,
  PurchaseMode,
  PurchaseRecord,
  PurchasesBootstrap,
  StockMovementRecord,
  StockOperationType,
  SupplierRecord,
  SupplierStatement,
  WarehouseRecord,
} from '../types/supplyChain';

async function downloadAuthPdf(path: string, filename: string): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${getApiBase()}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    cache: 'no-store',
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
}

// ---------------------------------------------------------------------------
// Suppliers
// ---------------------------------------------------------------------------

export async function fetchSuppliers(params: {
  search?: string;
  include_archived?: boolean;
  only_with_debt?: boolean;
} = {}): Promise<PaginatedSuppliers> {
  const q = new URLSearchParams();
  if (params.search) q.set('search', params.search);
  if (params.include_archived) q.set('include_archived', 'true');
  if (params.only_with_debt) q.set('only_with_debt', 'true');
  const qs = q.toString();
  const key = `suppliers:${qs || 'default'}`;
  try {
    const res = await requestJson<PaginatedSuppliers>(`/suppliers${qs ? `?${qs}` : ''}`);
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<PaginatedSuppliers>(key);
    if (cached) return cached;
    throw err;
  }
}

export function createSupplierApi(payload: {
  code?: string | null;
  company_name: string;
  contact_name?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  tax_id?: string | null;
  opening_balance?: string;
  notes?: string | null;
}): Promise<SupplierRecord> {
  return requestJson<SupplierRecord>('/suppliers', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateSupplierApi(
  supplierId: string,
  payload: {
    company_name: string;
    contact_name?: string | null;
    phone?: string | null;
    email?: string | null;
    address?: string | null;
    tax_id?: string | null;
    notes?: string | null;
    is_archived: boolean;
  }
): Promise<SupplierRecord> {
  return requestJson<SupplierRecord>(`/suppliers/${supplierId}/update`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function recordSupplierPaymentApi(
  supplierId: string,
  payload: {
    branch_id: string;
    amount: string;
    payment_method: PaymentMethod;
    purchase_id?: string | null;
    cash_session_id?: string | null;
    reference_note?: string | null;
  }
): Promise<{
  payment_id: string;
  supplier_balance_after: string;
}> {
  return requestJson(`/suppliers/${supplierId}/payments`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchSupplierStatement(supplierId: string): Promise<SupplierStatement> {
  return requestJson<SupplierStatement>(`/suppliers/${supplierId}/statement`);
}

export function downloadSupplierStatementPdf(
  supplierCode: string,
  supplierId: string,
  language: string
): Promise<void> {
  return downloadAuthPdf(
    `/suppliers/${supplierId}/statement/pdf?language=${language}`,
    `statement-${supplierCode}-${language}.pdf`
  );
}

// ---------------------------------------------------------------------------
// Warehouses & Inventory
// ---------------------------------------------------------------------------

export async function fetchWarehouses(includeInactive = true): Promise<WarehouseRecord[]> {
  const key = `warehouses:${includeInactive}`;
  try {
    const res = await requestJson<WarehouseRecord[]>(
      `/warehouses?include_inactive=${includeInactive}`
    );
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<WarehouseRecord[]>(key);
    if (cached) return cached;
    throw err;
  }
}

export function createWarehouseApi(payload: {
  branch_id: string;
  code?: string | null;
  name_ar: string;
  name_fr: string;
  name_en: string;
  is_default: boolean;
  is_active: boolean;
}): Promise<WarehouseRecord> {
  return requestJson<WarehouseRecord>('/warehouses', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateWarehouseApi(
  warehouseId: string,
  payload: {
    name_ar: string;
    name_fr: string;
    name_en: string;
    is_default: boolean;
    is_active: boolean;
  }
): Promise<WarehouseRecord> {
  return requestJson<WarehouseRecord>(`/warehouses/${warehouseId}/update`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchInventoryOverview(params: {
  warehouse_id?: string;
  search?: string;
  low_stock_only?: boolean;
} = {}): Promise<InventoryOverview> {
  const q = new URLSearchParams();
  if (params.warehouse_id) q.set('warehouse_id', params.warehouse_id);
  if (params.search) q.set('search', params.search);
  if (params.low_stock_only) q.set('low_stock_only', 'true');
  const qs = q.toString();
  const key = `inventory:${qs || 'default'}`;
  try {
    const res = await requestJson<InventoryOverview>(`/inventory${qs ? `?${qs}` : ''}`);
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<InventoryOverview>(key);
    if (cached) return cached;
    throw err;
  }
}

export function executeStockOperationApi(payload: {
  warehouse_id: string;
  item_id: string;
  operation_type: StockOperationType;
  quantity: string;
  unit_cost?: string | null;
  expiry_date?: string | null;
  notes: string;
}): Promise<StockMovementRecord> {
  return requestJson<StockMovementRecord>('/inventory/operations', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function transferStockApi(payload: {
  source_warehouse_id: string;
  target_warehouse_id: string;
  item_id: string;
  quantity: string;
  notes?: string | null;
}): Promise<{
  status: string;
  sku: string;
  quantity: string;
  source_balance_after: string;
  target_balance_after: string;
}> {
  return requestJson('/inventory/transfers', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function commitPhysicalCountApi(payload: {
  warehouse_id: string;
  notes?: string | null;
  lines: { item_id: string; counted_quantity: string }[];
}): Promise<PhysicalCountCommitResult> {
  return requestJson<PhysicalCountCommitResult>('/inventory/physical-count', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchStockMovements(params: {
  warehouse_id?: string;
  movement_type?: string;
  search?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedStockMovements> {
  const q = new URLSearchParams();
  if (params.warehouse_id) q.set('warehouse_id', params.warehouse_id);
  if (params.movement_type) q.set('movement_type', params.movement_type);
  if (params.search) q.set('search', params.search);
  q.set('page', String(params.page ?? 1));
  q.set('page_size', String(params.page_size ?? 25));
  return requestJson<PaginatedStockMovements>(`/inventory/movements?${q.toString()}`);
}

export function downloadInventoryValuationPdf(params: {
  warehouse_id?: string;
  low_stock_only?: boolean;
  language: string;
}): Promise<void> {
  const q = new URLSearchParams({ language: params.language });
  if (params.warehouse_id) q.set('warehouse_id', params.warehouse_id);
  if (params.low_stock_only) q.set('low_stock_only', 'true');
  return downloadAuthPdf(
    `/inventory/report/pdf?${q.toString()}`,
    `inventory-valuation-${params.language}.pdf`
  );
}

// ---------------------------------------------------------------------------
// Purchases
// ---------------------------------------------------------------------------

export async function fetchPurchasesBootstrap(): Promise<PurchasesBootstrap> {
  try {
    const res = await requestJson<PurchasesBootstrap>('/purchases/bootstrap');
    void saveOfflineCache('purchases_bootstrap', res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<PurchasesBootstrap>('purchases_bootstrap');
    if (cached) return cached;
    throw err;
  }
}

export async function fetchPurchases(params: {
  supplier_id?: string;
  warehouse_id?: string;
  status?: string;
  search?: string;
  page?: number;
  page_size?: number;
} = {}): Promise<PaginatedPurchases> {
  const q = new URLSearchParams();
  if (params.supplier_id) q.set('supplier_id', params.supplier_id);
  if (params.warehouse_id) q.set('warehouse_id', params.warehouse_id);
  if (params.status) q.set('status', params.status);
  if (params.search) q.set('search', params.search);
  q.set('page', String(params.page ?? 1));
  q.set('page_size', String(params.page_size ?? 20));
  const qs = q.toString();
  const key = `purchases:${qs}`;
  try {
    const res = await requestJson<PaginatedPurchases>(`/purchases?${qs}`);
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<PaginatedPurchases>(key);
    if (cached) return cached;
    throw err;
  }
}

export function createPurchaseApi(payload: {
  branch_id: string;
  warehouse_id: string;
  supplier_id: string;
  mode: PurchaseMode;
  items: {
    item_id: string;
    quantity: string;
    unit_cost: string;
    tax_rate?: string | null;
    expiry_date?: string | null;
  }[];
  paid_amount: string;
  payment_method: PaymentMethod;
  cash_session_id?: string | null;
  reference_note?: string | null;
}): Promise<PurchaseRecord> {
  return requestJson<PurchaseRecord>('/purchases', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function receivePurchaseOrderApi(
  purchaseId: string,
  payload: {
    warehouse_id?: string | null;
    paid_amount: string;
    payment_method: PaymentMethod;
    cash_session_id?: string | null;
    reference_note?: string | null;
  }
): Promise<PurchaseRecord> {
  return requestJson<PurchaseRecord>(`/purchases/${purchaseId}/receive`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function addPurchasePaymentApi(
  purchaseId: string,
  payload: {
    amount: string;
    payment_method: PaymentMethod;
    cash_session_id?: string | null;
    reference_note?: string | null;
  }
): Promise<PurchaseRecord> {
  return requestJson<PurchaseRecord>(`/purchases/${purchaseId}/payments`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function returnPurchaseApi(
  purchaseId: string,
  payload: {
    reason: string;
    refund_method: PaymentMethod;
    cash_session_id?: string | null;
  }
): Promise<PurchaseRecord> {
  return requestJson<PurchaseRecord>(`/purchases/${purchaseId}/return`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function downloadPurchasePdf(
  referenceNumber: string,
  purchaseId: string,
  language: string
): Promise<void> {
  return downloadAuthPdf(
    `/purchases/${purchaseId}/pdf?language=${language}`,
    `${referenceNumber}-${language}.pdf`
  );
}
