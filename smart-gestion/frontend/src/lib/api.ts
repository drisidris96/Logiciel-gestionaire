import type { Language } from '../i18n';
import type {
  AuditLogRecord,
  BarcodeLookupResult,
  BarcodeStandard,
  BranchDetail,
  BulkGenerateBarcodesResponse,
  BusinessActivityRecord,
  CategoryRecord,
  CustomFieldDefinition,
  DashboardSummary,
  EmployeeRecord,
  GenerateBarcodeResponse,
  HealthStatus,
  ItemBarcodeRecord,
  ItemRecord,
  ItemType,
  LabelSize,
  OrganizationListItem,
  OrganizationSettings,
  PaginatedItemsResponse,
  PermissionRecord,
  RoleAssignmentInput,
  RoleDetail,
  SupplierLookup,
  TokenResponse,
  UnitRecord,
  UserProfile,
} from '../types';
import { loadOfflineCache, saveOfflineCache } from './offlineDb';

const SERVER_ORIGIN_KEY = 'sg_server_origin';

export function getServerOrigin(): string {
  try {
    return (window.localStorage.getItem(SERVER_ORIGIN_KEY) || '').replace(/\/+$/, '');
  } catch {
    return '';
  }
}

export function setServerOrigin(origin: string): void {
  try {
    const clean = origin.trim().replace(/\/+$/, '');
    if (clean) {
      window.localStorage.setItem(SERVER_ORIGIN_KEY, clean);
    } else {
      window.localStorage.removeItem(SERVER_ORIGIN_KEY);
    }
  } catch {
    // ignore
  }
}

export function getApiBase(): string {
  const origin = getServerOrigin();
  return origin ? `${origin}/api/v1` : '/api/v1';
}

export const API_BASE = '/api/v1';
const TOKEN_KEY = 'sg_access_token';

export function getStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // Ignore storage access errors
  }
}

export async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json');
  }
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  let lastError: unknown;
  for (let attempt = 0; attempt < 2; attempt += 1) {
    try {
      const response = await fetch(`${getApiBase()}${path}`, {
        ...init,
        headers,
        cache: 'no-store',
      });

      if (response.status >= 502 && attempt === 0) {
        await new Promise((r) => setTimeout(r, 150));
        continue;
      }

      if (!response.ok) {
        const errBody = await response.json().catch(() => ({}));
        throw new Error(errBody.detail || `HTTP ${response.status}`);
      }
      return (await response.json()) as T;
    } catch (err) {
      lastError = err;
      if (attempt === 0 && !(err instanceof Error && err.message.startsWith('HTTP 4'))) {
        await new Promise((r) => setTimeout(r, 150));
        continue;
      }
      throw err;
    }
  }
  throw lastError;
}

export async function fetchHealth(): Promise<HealthStatus> {
  return requestJson<HealthStatus>('/health');
}

export async function loginApi(
  username_or_email: string,
  password: string
): Promise<TokenResponse> {
  const res = await requestJson<TokenResponse>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ username_or_email, password }),
  });
  setStoredToken(res.access_token);
  await saveOfflineCache('current_user', res.user);
  return res;
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  const user = await requestJson<UserProfile>('/auth/me');
  await saveOfflineCache('current_user', user);
  return user;
}

export async function updateLanguagePreferenceApi(
  preferred_language: Language
): Promise<UserProfile> {
  const user = await requestJson<UserProfile>('/auth/preferences', {
    method: 'POST',
    body: JSON.stringify({ preferred_language }),
  });
  await saveOfflineCache('current_user', user);
  return user;
}

export async function changePasswordApi(
  current_password: string,
  new_password: string
): Promise<UserProfile> {
  return requestJson<UserProfile>('/auth/change-password', {
    method: 'POST',
    body: JSON.stringify({ current_password, new_password }),
  });
}

export async function switchOrganizationApi(
  organization_id: string
): Promise<TokenResponse> {
  const res = await requestJson<TokenResponse>('/auth/switch-organization', {
    method: 'POST',
    body: JSON.stringify({ organization_id }),
  });
  setStoredToken(res.access_token);
  await saveOfflineCache('current_user', res.user);
  return res;
}

export interface DashboardFilterParams {
  date_from?: string;
  date_to?: string;
  branch_id?: string;
  business_activity_id?: string;
  user_id?: string;
}

export async function fetchDashboardSummary(
  params: DashboardFilterParams = {}
): Promise<{ data: DashboardSummary; fromCache: boolean }> {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v) query.set(k, v);
  });
  const qs = query.toString();
  const cacheKey = `dashboard_summary:${qs || 'all'}`;

  try {
    const data = await requestJson<DashboardSummary>(
      `/dashboard/summary${qs ? `?${qs}` : ''}`
    );
    await saveOfflineCache(cacheKey, data);
    return { data, fromCache: false };
  } catch (err) {
    const cached = await loadOfflineCache<DashboardSummary>(cacheKey);
    if (cached) {
      return { data: cached, fromCache: true };
    }
    throw err;
  }
}

export async function fetchOrganizationSettings(): Promise<{
  data: OrganizationSettings;
  fromCache: boolean;
}> {
  try {
    const data = await requestJson<OrganizationSettings>('/settings/organization');
    await saveOfflineCache('org_settings', data);
    return { data, fromCache: false };
  } catch (err) {
    const cached = await loadOfflineCache<OrganizationSettings>('org_settings');
    if (cached) {
      return { data: cached, fromCache: true };
    }
    throw err;
  }
}

export async function updateOrganizationSettings(
  payload: Omit<
    OrganizationSettings,
    'id' | 'code' | 'default_currency_code' | 'default_currency_symbol' | 'branches'
  >
): Promise<OrganizationSettings> {
  const data = await requestJson<OrganizationSettings>('/settings/organization', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
  await saveOfflineCache('org_settings', data);
  return data;
}

/* Phase 2 — Employees, Roles, Permissions & Audit Logs APIs */

export async function fetchEmployees(params?: {
  search?: string;
  is_active?: boolean;
}): Promise<EmployeeRecord[]> {
  const q = new URLSearchParams();
  if (params?.search) q.set('search', params.search);
  if (params?.is_active !== undefined) q.set('is_active', String(params.is_active));
  const qs = q.toString();
  return requestJson<EmployeeRecord[]>(`/users${qs ? `?${qs}` : ''}`);
}

export async function createEmployeeApi(payload: {
  username: string;
  email: string;
  full_name: string;
  password: string;
  preferred_language: Language;
  default_branch_id: string | null;
  is_active: boolean;
  assignments: RoleAssignmentInput[];
}): Promise<EmployeeRecord> {
  return requestJson<EmployeeRecord>('/users', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateEmployeeApi(
  userId: string,
  payload: {
    email: string;
    full_name: string;
    new_password?: string;
    preferred_language: Language;
    default_branch_id: string | null;
    is_active: boolean;
    assignments: RoleAssignmentInput[];
  }
): Promise<EmployeeRecord> {
  return requestJson<EmployeeRecord>(`/users/${userId}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchRoles(): Promise<RoleDetail[]> {
  return requestJson<RoleDetail[]>('/roles');
}

export async function fetchPermissions(): Promise<PermissionRecord[]> {
  return requestJson<PermissionRecord[]>('/permissions');
}

export async function createCustomRoleApi(payload: {
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  description?: string;
  permission_codes: string[];
}): Promise<RoleDetail> {
  return requestJson<RoleDetail>('/roles', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateRolePermissionsApi(
  roleId: string,
  payload: {
    name_ar?: string;
    name_fr?: string;
    name_en?: string;
    description?: string;
    permission_codes: string[];
  }
): Promise<RoleDetail> {
  return requestJson<RoleDetail>(`/roles/${roleId}/permissions`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchAuditLogs(params?: {
  action_prefix?: string;
  limit?: number;
}): Promise<AuditLogRecord[]> {
  const q = new URLSearchParams();
  if (params?.action_prefix) q.set('action_prefix', params.action_prefix);
  if (params?.limit) q.set('limit', String(params.limit));
  const qs = q.toString();
  return requestJson<AuditLogRecord[]>(`/audit-logs${qs ? `?${qs}` : ''}`);
}

/* Phase 2 — Organizations, Branches & Business Activities APIs */

export async function fetchOrganizations(): Promise<OrganizationListItem[]> {
  return requestJson<OrganizationListItem[]>('/organizations');
}

export async function createOrganizationApi(payload: {
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  tax_id?: string | null;
  commercial_register?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  default_language: Language;
  brand_color: string;
  business_activity_id?: string | null;
}): Promise<OrganizationListItem> {
  return requestJson<OrganizationListItem>('/organizations', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchBranches(): Promise<BranchDetail[]> {
  return requestJson<BranchDetail[]>('/branches');
}

export async function createBranchApi(payload: {
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  business_activity_id?: string | null;
  address?: string | null;
  phone?: string | null;
  is_main: boolean;
  auto_create_warehouse_and_register: boolean;
}): Promise<BranchDetail> {
  return requestJson<BranchDetail>('/branches', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateBranchApi(
  branchId: string,
  payload: {
    name_ar: string;
    name_fr: string;
    name_en: string;
    business_activity_id?: string | null;
    address?: string | null;
    phone?: string | null;
    is_main: boolean;
    is_active: boolean;
  }
): Promise<BranchDetail> {
  return requestJson<BranchDetail>(`/branches/${branchId}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchBusinessActivities(): Promise<BusinessActivityRecord[]> {
  return requestJson<BusinessActivityRecord[]>('/business-activities');
}

export async function createBusinessActivityApi(payload: {
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
}): Promise<BusinessActivityRecord> {
  return requestJson<BusinessActivityRecord>('/business-activities', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/* Phase 3 — Unified Items (Products & Services), Categories, Units, Custom Fields & Barcodes */

export interface ItemsQueryParams {
  search?: string;
  category_id?: string;
  item_type?: ItemType | '';
  business_activity_id?: string;
  is_active?: boolean | null;
  missing_barcode_only?: boolean;
  low_stock_only?: boolean;
  sort_by?: string;
  sort_dir?: 'asc' | 'desc';
  page?: number;
  page_size?: number;
}

export async function fetchItems(params: ItemsQueryParams = {}): Promise<PaginatedItemsResponse> {
  const q = new URLSearchParams();
  if (params.search) q.set('search', params.search);
  if (params.category_id) q.set('category_id', params.category_id);
  if (params.item_type) q.set('item_type', params.item_type);
  if (params.business_activity_id) q.set('business_activity_id', params.business_activity_id);
  if (params.is_active !== undefined && params.is_active !== null) {
    q.set('is_active', String(params.is_active));
  }
  if (params.missing_barcode_only) q.set('missing_barcode_only', 'true');
  if (params.low_stock_only) q.set('low_stock_only', 'true');
  if (params.sort_by) q.set('sort_by', params.sort_by);
  if (params.sort_dir) q.set('sort_dir', params.sort_dir);
  if (params.page) q.set('page', String(params.page));
  if (params.page_size) q.set('page_size', String(params.page_size));

  const qs = q.toString();
  const cacheKey = `items:${qs || 'default'}`;
  try {
    const res = await requestJson<PaginatedItemsResponse>(`/items${qs ? `?${qs}` : ''}`);
    await saveOfflineCache(cacheKey, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<PaginatedItemsResponse>(cacheKey);
    if (cached) return cached;
    throw err;
  }
}

export async function createItemApi(payload: {
  item_type: ItemType;
  sku: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  description?: string | null;
  category_id?: string | null;
  unit_id?: string | null;
  default_supplier_id?: string | null;
  business_activity_id?: string | null;
  purchase_price: string;
  selling_price: string;
  wholesale_price: string;
  tax_rate: string;
  track_inventory: boolean;
  min_stock_level: string;
  image_url?: string | null;
  custom_attributes_json?: Record<string, unknown> | null;
  is_active: boolean;
  initial_barcode?: string | null;
  initial_barcode_standard?: BarcodeStandard;
  auto_generate_barcode?: boolean;
}): Promise<ItemRecord> {
  return requestJson<ItemRecord>('/items', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateItemApi(
  itemId: string,
  payload: {
    item_type: ItemType;
    sku: string;
    name_ar: string;
    name_fr: string;
    name_en: string;
    description?: string | null;
    category_id?: string | null;
    unit_id?: string | null;
    default_supplier_id?: string | null;
    business_activity_id?: string | null;
    purchase_price: string;
    selling_price: string;
    wholesale_price: string;
    tax_rate: string;
    track_inventory: boolean;
    min_stock_level: string;
    image_url?: string | null;
    custom_attributes_json?: Record<string, unknown> | null;
    is_active: boolean;
  }
): Promise<ItemRecord> {
  return requestJson<ItemRecord>(`/items/${itemId}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function toggleItemStatusApi(itemId: string): Promise<ItemRecord> {
  return requestJson<ItemRecord>(`/items/${itemId}/toggle-status`, {
    method: 'POST',
  });
}

export async function fetchCategories(): Promise<CategoryRecord[]> {
  return requestJson<CategoryRecord[]>('/categories');
}

export async function createCategoryApi(payload: {
  parent_id?: string | null;
  name_ar: string;
  name_fr: string;
  name_en: string;
  is_active: boolean;
}): Promise<CategoryRecord> {
  return requestJson<CategoryRecord>('/categories', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateCategoryApi(
  categoryId: string,
  payload: {
    parent_id?: string | null;
    name_ar: string;
    name_fr: string;
    name_en: string;
    is_active: boolean;
  }
): Promise<CategoryRecord> {
  return requestJson<CategoryRecord>(`/categories/${categoryId}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchUnits(): Promise<UnitRecord[]> {
  return requestJson<UnitRecord[]>('/units');
}

export async function createUnitApi(payload: {
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  allow_decimals: boolean;
}): Promise<UnitRecord> {
  return requestJson<UnitRecord>('/units', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateUnitApi(
  unitId: string,
  payload: {
    code: string;
    name_ar: string;
    name_fr: string;
    name_en: string;
    allow_decimals: boolean;
  }
): Promise<UnitRecord> {
  return requestJson<UnitRecord>(`/units/${unitId}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchSuppliersLookup(): Promise<SupplierLookup[]> {
  return requestJson<SupplierLookup[]>('/catalog/suppliers-lookup');
}

export async function fetchItemCustomFields(): Promise<CustomFieldDefinition[]> {
  return requestJson<CustomFieldDefinition[]>('/catalog/custom-fields');
}

export async function createItemCustomFieldApi(payload: {
  business_activity_id?: string | null;
  field_key: string;
  label_ar: string;
  label_fr: string;
  label_en: string;
  field_type: 'text' | 'number' | 'select' | 'date' | 'boolean';
  options_json?: string[] | null;
  is_required: boolean;
}): Promise<CustomFieldDefinition> {
  return requestJson<CustomFieldDefinition>('/catalog/custom-fields', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function toggleItemCustomFieldApi(fieldId: string): Promise<CustomFieldDefinition> {
  return requestJson<CustomFieldDefinition>(`/catalog/custom-fields/${fieldId}/toggle`, {
    method: 'POST',
  });
}

export async function lookupBarcodeApi(barcodeValue: string): Promise<BarcodeLookupResult> {
  return requestJson<BarcodeLookupResult>(
    `/barcodes/lookup/${encodeURIComponent(barcodeValue.trim())}`
  );
}

export async function generateInternalBarcodeApi(
  itemId: string,
  payload: { barcode_standard: BarcodeStandard; make_primary: boolean }
): Promise<GenerateBarcodeResponse> {
  return requestJson<GenerateBarcodeResponse>(`/barcodes/generate/${itemId}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function bulkGenerateBarcodesApi(payload: {
  barcode_standard: BarcodeStandard;
  item_ids?: string[] | null;
}): Promise<BulkGenerateBarcodesResponse> {
  return requestJson<BulkGenerateBarcodesResponse>('/barcodes/bulk-generate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function assignBarcodeApi(
  itemId: string,
  payload: {
    barcode_value: string;
    barcode_standard: BarcodeStandard;
    is_primary: boolean;
  }
): Promise<ItemBarcodeRecord> {
  return requestJson<ItemBarcodeRecord>(`/items/${itemId}/barcodes`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function setPrimaryBarcodeApi(barcodeId: string): Promise<ItemBarcodeRecord> {
  return requestJson<ItemBarcodeRecord>(`/barcodes/${barcodeId}/set-primary`, {
    method: 'POST',
  });
}

export async function deleteBarcodeApi(
  barcodeId: string
): Promise<{ status: string; primary_barcode: string | null }> {
  return requestJson<{ status: string; primary_barcode: string | null }>(
    `/barcodes/${barcodeId}/delete`,
    { method: 'POST' }
  );
}

export async function downloadBarcodeLabelsPdfApi(payload: {
  items: { item_id: string; barcode_value?: string | null; copies: number }[];
  label_size: LabelSize;
  language: Language;
  show_price: boolean;
  show_sku: boolean;
  show_org_name: boolean;
}): Promise<void> {
  const token = getStoredToken();
  const headers = new Headers({ 'Content-Type': 'application/json' });
  if (token) headers.set('Authorization', `Bearer ${token}`);

  const res = await fetch(`${getApiBase()}/barcodes/labels/pdf`, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    cache: 'no-store',
  });

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({}));
    throw new Error(errBody.detail || `HTTP ${res.status}`);
  }

  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = `smart-gestion-labels-${payload.label_size}-${payload.language}.pdf`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
}

