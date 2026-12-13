import { getApiBase, getStoredToken, requestJson } from './api';
import { enqueueOfflineOperation, loadOfflineCache, saveOfflineCache } from './offlineDb';
import type { Language } from '../i18n';

function isNetworkError(err: unknown): boolean {
  return (
    err instanceof TypeError ||
    (err instanceof Error && /Failed to fetch|NetworkError|Load failed/i.test(err.message))
  );
}
import type { PaymentMethod } from '../types/pos';
import type {
  AccountingStructure,
  AnalyticsReport,
  CashTransferRecord,
  CustomerAttachmentRecord,
  CustomerPaymentResult,
  CustomerRecord,
  CustomerStatement,
  DebtsOverview,
  ExpenseRecord,
  FinancialCategoryConfig,
  FinancialSummary,
  IncomeRecord,
  PaginatedCustomers,
  ReportType,
  TreasuryAccountConfig,
} from '../types/finance';

async function downloadAuthBlob(pathOrUrl: string, filename: string): Promise<void> {
  const token = getStoredToken();
  const fullUrl = pathOrUrl.startsWith('/api/')
    ? pathOrUrl
    : `${getApiBase()}${pathOrUrl}`;
  const res = await fetch(fullUrl, {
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
// 1. Customers, Credit Settlements, Attachments & Statements
// ---------------------------------------------------------------------------

export async function fetchCustomers(params: {
  search?: string;
  category?: string;
  include_archived?: boolean;
  only_with_debt?: boolean;
} = {}): Promise<PaginatedCustomers> {
  const q = new URLSearchParams();
  if (params.search) q.set('search', params.search);
  if (params.category) q.set('category', params.category);
  if (params.include_archived) q.set('include_archived', 'true');
  if (params.only_with_debt) q.set('only_with_debt', 'true');
  const qs = q.toString();
  const key = `customers:${qs || 'default'}`;
  try {
    const res = await requestJson<PaginatedCustomers>(`/customers${qs ? `?${qs}` : ''}`);
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<PaginatedCustomers>(key);
    if (cached) return cached;
    throw err;
  }
}

export function createCustomerApi(payload: {
  code?: string | null;
  full_name: string;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  national_id_number?: string | null;
  category?: string;
  opening_balance?: string;
  credit_limit?: string;
  notes?: string | null;
}): Promise<CustomerRecord> {
  return requestJson<CustomerRecord>('/customers', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateCustomerApi(
  customerId: string,
  payload: {
    full_name: string;
    phone?: string | null;
    email?: string | null;
    address?: string | null;
    national_id_number?: string | null;
    category?: string;
    credit_limit?: string;
    notes?: string | null;
    is_archived: boolean;
  }
): Promise<CustomerRecord> {
  return requestJson<CustomerRecord>(`/customers/${customerId}/update`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function recordCustomerPaymentApi(
  customerId: string,
  payload: {
    branch_id: string;
    amount: string;
    payment_method: PaymentMethod;
    sale_id?: string | null;
    cash_session_id?: string | null;
    reference_note?: string | null;
  }
): Promise<CustomerPaymentResult> {
  try {
    return await requestJson<CustomerPaymentResult>(`/customers/${customerId}/payments`, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  } catch (err) {
    if (isNetworkError(err) || (typeof navigator !== 'undefined' && !navigator.onLine)) {
      const key = `pay-${crypto.randomUUID()}`;
      await enqueueOfflineOperation({
        idempotency_key: key,
        operation_type: 'customer_payment',
        payload: { customer_id: customerId, ...payload },
        created_at: new Date().toISOString(),
      });
      return {
        payment_id: 'offline-queued',
        customer_id: customerId,
        sale_id: payload.sale_id ?? null,
        amount: payload.amount,
        payment_method: payload.payment_method,
        customer_balance_after: '0.00',
        sale_due_after: null,
        sale_status_after: null,
        paid_at: new Date().toISOString(),
      };
    }
    throw err;
  }
}

export async function uploadCustomerAttachmentApi(
  customerId: string,
  file: File
): Promise<CustomerAttachmentRecord> {
  const token = getStoredToken();
  const form = new FormData();
  form.append('file', file);
  const res = await fetch(`${getApiBase()}/customers/${customerId}/attachments`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body: form,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as CustomerAttachmentRecord;
}

export function downloadCustomerAttachmentFile(
  fileUrl: string,
  fileName: string
): Promise<void> {
  return downloadAuthBlob(fileUrl, fileName);
}

export async function fetchCustomerStatement(
  customerId: string
): Promise<CustomerStatement> {
  const key = `customer_statement:${customerId}`;
  try {
    const res = await requestJson<CustomerStatement>(`/customers/${customerId}/statement`);
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<CustomerStatement>(key);
    if (cached) return cached;
    throw err;
  }
}

export function downloadCustomerStatementPdf(
  customerId: string,
  code: string,
  language: Language
): Promise<void> {
  return downloadAuthBlob(
    `/customers/${customerId}/statement/pdf?language=${language}`,
    `customer-statement-${code}-${language}.pdf`
  );
}

export function downloadCustomerStatementXlsx(
  customerId: string,
  code: string,
  language: Language
): Promise<void> {
  return downloadAuthBlob(
    `/customers/${customerId}/statement/xlsx?language=${language}`,
    `customer-statement-${code}-${language}.xlsx`
  );
}

export function downloadPaymentReceiptPdf(
  paymentId: string,
  language: Language
): Promise<void> {
  return downloadAuthBlob(
    `/payments/${paymentId}/receipt/pdf?language=${language}`,
    `receipt-${paymentId.slice(0, 8).toUpperCase()}-${language}.pdf`
  );
}

// ---------------------------------------------------------------------------
// 2. Accounting Structure, Expenses, Other Income, Transfers, Debts & P&L
// ---------------------------------------------------------------------------

export async function fetchAccountingStructure(): Promise<AccountingStructure> {
  const key = 'accounting:structure';
  try {
    const res = await requestJson<AccountingStructure>('/accounting/structure');
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<AccountingStructure>(key);
    if (cached) return cached;
    throw err;
  }
}

export function updateAccountingStructureApi(payload: {
  categories: FinancialCategoryConfig[];
  accounts: TreasuryAccountConfig[];
}): Promise<AccountingStructure> {
  return requestJson<AccountingStructure>('/accounting/structure', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchExpenses(params: {
  branch_id?: string;
  category?: string;
  date_from?: string;
  date_to?: string;
} = {}): Promise<ExpenseRecord[]> {
  const q = new URLSearchParams();
  if (params.branch_id) q.set('branch_id', params.branch_id);
  if (params.category) q.set('category', params.category);
  if (params.date_from) q.set('date_from', params.date_from);
  if (params.date_to) q.set('date_to', params.date_to);
  const qs = q.toString();
  const key = `accounting:expenses:${qs || 'default'}`;
  try {
    const res = await requestJson<ExpenseRecord[]>(
      `/accounting/expenses${qs ? `?${qs}` : ''}`
    );
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<ExpenseRecord[]>(key);
    if (cached) return cached;
    throw err;
  }
}

export async function createExpenseApi(payload: {
  branch_id: string;
  category: string;
  title: string;
  amount: string;
  payment_method: PaymentMethod;
  account_code?: string | null;
  cash_session_id?: string | null;
  notes?: string | null;
}): Promise<ExpenseRecord> {
  try {
    return await requestJson<ExpenseRecord>('/accounting/expenses', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  } catch (err) {
    if (isNetworkError(err) || (typeof navigator !== 'undefined' && !navigator.onLine)) {
      const key = `exp-${crypto.randomUUID()}`;
      await enqueueOfflineOperation({
        idempotency_key: key,
        operation_type: 'expense',
        payload,
        created_at: new Date().toISOString(),
      });
      return {
        id: 'offline-queued',
        organization_id: '',
        branch_id: payload.branch_id,
        branch_name_ar: '',
        branch_name_fr: '',
        branch_name_en: '',
        cash_session_id: payload.cash_session_id ?? null,
        category: payload.category,
        title: payload.title,
        amount: payload.amount,
        payment_method: payload.payment_method,
        notes: payload.notes ?? null,
        created_by_name: '',
      } as ExpenseRecord;
    }
    throw err;
  }
}

export function downloadExpenseVoucherPdf(
  expenseId: string,
  language: Language
): Promise<void> {
  const code = `EXP-${expenseId.slice(0, 8).toUpperCase()}`;
  return downloadAuthBlob(
    `/accounting/expenses/${expenseId}/pdf?language=${language}`,
    `${code}-${language}.pdf`
  );
}

export async function fetchOtherIncomes(): Promise<IncomeRecord[]> {
  const key = 'accounting:incomes';
  try {
    const res = await requestJson<IncomeRecord[]>('/accounting/incomes');
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<IncomeRecord[]>(key);
    if (cached) return cached;
    throw err;
  }
}

export function createOtherIncomeApi(payload: {
  branch_id: string;
  category: string;
  title: string;
  amount: string;
  payment_method: PaymentMethod;
  account_code?: string | null;
  cash_session_id?: string | null;
  notes?: string | null;
}): Promise<IncomeRecord> {
  return requestJson<IncomeRecord>('/accounting/incomes', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchCashTransfers(): Promise<CashTransferRecord[]> {
  const key = 'accounting:transfers';
  try {
    const res = await requestJson<CashTransferRecord[]>('/accounting/transfers');
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<CashTransferRecord[]>(key);
    if (cached) return cached;
    throw err;
  }
}

export function createCashTransferApi(payload: {
  branch_id: string;
  from_account_code: string;
  to_account_code: string;
  amount: string;
  cash_session_id?: string | null;
  cash_session_direction?: 'none' | 'outflow' | 'inflow';
  notes: string;
}): Promise<CashTransferRecord> {
  return requestJson<CashTransferRecord>('/accounting/transfers', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchDebtsOverview(): Promise<DebtsOverview> {
  const key = 'accounting:debts';
  try {
    const res = await requestJson<DebtsOverview>('/accounting/debts');
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<DebtsOverview>(key);
    if (cached) return cached;
    throw err;
  }
}

export async function fetchFinancialSummary(params: {
  date_from?: string;
  date_to?: string;
  branch_id?: string;
} = {}): Promise<FinancialSummary> {
  const q = new URLSearchParams();
  if (params.date_from) q.set('date_from', params.date_from);
  if (params.date_to) q.set('date_to', params.date_to);
  if (params.branch_id) q.set('branch_id', params.branch_id);
  const qs = q.toString();
  const key = `accounting:summary:${qs || 'default'}`;
  try {
    const res = await requestJson<FinancialSummary>(
      `/accounting/summary${qs ? `?${qs}` : ''}`
    );
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<FinancialSummary>(key);
    if (cached) return cached;
    throw err;
  }
}

// ---------------------------------------------------------------------------
// 3. Unified Reports & Analytics Hub (12 Reports + PDF / Excel Export)
// ---------------------------------------------------------------------------

export async function fetchAnalyticsReport(params: {
  report_type: ReportType;
  date_from?: string;
  date_to?: string;
  branch_id?: string;
  business_activity_id?: string;
}): Promise<AnalyticsReport> {
  const q = new URLSearchParams({ report_type: params.report_type });
  if (params.date_from) q.set('date_from', params.date_from);
  if (params.date_to) q.set('date_to', params.date_to);
  if (params.branch_id) q.set('branch_id', params.branch_id);
  if (params.business_activity_id) q.set('business_activity_id', params.business_activity_id);
  const qs = q.toString();
  const key = `reports:analytics:${qs}`;
  try {
    const res = await requestJson<AnalyticsReport>(`/reports/analytics?${qs}`);
    void saveOfflineCache(key, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<AnalyticsReport>(key);
    if (cached) return cached;
    throw err;
  }
}

export function downloadAnalyticsReportPdf(params: {
  report_type: ReportType;
  language: Language;
  date_from?: string;
  date_to?: string;
  branch_id?: string;
  business_activity_id?: string;
}): Promise<void> {
  const q = new URLSearchParams({
    report_type: params.report_type,
    language: params.language,
  });
  if (params.date_from) q.set('date_from', params.date_from);
  if (params.date_to) q.set('date_to', params.date_to);
  if (params.branch_id) q.set('branch_id', params.branch_id);
  if (params.business_activity_id) q.set('business_activity_id', params.business_activity_id);
  return downloadAuthBlob(
    `/reports/export/pdf?${q.toString()}`,
    `smart-gestion-${params.report_type}-${params.language}.pdf`
  );
}

export function downloadAnalyticsReportXlsx(params: {
  report_type: ReportType;
  language: Language;
  date_from?: string;
  date_to?: string;
  branch_id?: string;
  business_activity_id?: string;
}): Promise<void> {
  const q = new URLSearchParams({
    report_type: params.report_type,
    language: params.language,
  });
  if (params.date_from) q.set('date_from', params.date_from);
  if (params.date_to) q.set('date_to', params.date_to);
  if (params.branch_id) q.set('branch_id', params.branch_id);
  if (params.business_activity_id) q.set('business_activity_id', params.business_activity_id);
  return downloadAuthBlob(
    `/reports/export/xlsx?${q.toString()}`,
    `smart-gestion-${params.report_type}-${params.language}.xlsx`
  );
}
