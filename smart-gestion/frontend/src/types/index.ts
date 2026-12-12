import type { Language } from '../i18n';

export type NavKey =
  | 'dashboard'
  | 'pos'
  | 'items'
  | 'barcodes'
  | 'inventory'
  | 'purchases'
  | 'customers'
  | 'suppliers'
  | 'cash_register'
  | 'accounting'
  | 'travel_agency'
  | 'reports'
  | 'organizations'
  | 'users'
  | 'backups'
  | 'settings';

export interface HealthStatus {
  status: string;
  app_name: string;
  version: string;
  database_status: string;
  database_engine: string;
  offline_lan_ready: boolean;
  default_currency: string;
  default_currency_symbol: string;
  default_language: Language;
  timezone: string;
  server_time_utc: string;
}

export interface UserProfile {
  id: string;
  organization_id: string;
  active_organization_id: string;
  default_branch_id: string | null;
  username: string;
  email: string;
  full_name: string;
  preferred_language: Language;
  is_superuser: boolean;
  roles: string[];
  permissions: string[];
  allowed_branch_ids: string[] | null;
  last_login_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface LowStockAlertItem {
  item_id: string;
  sku: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  warehouse_name_ar: string;
  warehouse_name_fr: string;
  warehouse_name_en: string;
  quantity_on_hand: string;
  min_stock_level: string;
}

export interface RecentTransactionItem {
  id: string;
  reference_number: string;
  transaction_type: 'sale' | 'purchase' | 'expense';
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  partner_name: string | null;
  amount: string;
  status: string;
  occurred_at: string;
}

export interface DailySalesPoint {
  date_label: string;
  sales_total: string;
  purchases_total: string;
  profit_estimate: string;
}

export interface FilterOption {
  id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
}

export interface UserFilterOption {
  id: string;
  full_name: string;
  username: string;
}

export interface DashboardSummary {
  currency_code: string;
  currency_symbol: string;
  total_sales: string;
  total_purchases: string;
  daily_revenue: string;
  monthly_revenue: string;
  total_expenses: string;
  net_profit: string;
  outstanding_customer_debts: string;
  outstanding_supplier_debts: string;
  customer_count: number;
  supplier_count: number;
  inventory_value: string;
  cash_register_balance: string;
  low_stock_alerts: LowStockAlertItem[];
  recent_transactions: RecentTransactionItem[];
  sales_chart: DailySalesPoint[];
  performance_indicators: {
    gross_margin_percent: string;
    collection_rate_percent: string;
    average_basket_dzd: string;
    active_sessions_count: number;
  };
  branches: FilterOption[];
  business_activities: FilterOption[];
  users: UserFilterOption[];
}

export interface ModuleToggleItem {
  module_key: string;
  is_enabled: boolean;
}

export interface BranchSummaryItem {
  id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  is_main: boolean;
  is_active: boolean;
}

export interface OrganizationSettings {
  id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  tax_id: string | null;
  commercial_register: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  logo_url: string | null;
  default_currency_code: string;
  default_currency_symbol: string;
  default_language: Language;
  timezone: string;
  date_format: string;
  number_format: string;
  brand_color: string;
  modules: ModuleToggleItem[];
  branches: BranchSummaryItem[];
}

/* Phase 2 — Employees, RBAC Roles, Permissions & Audit Logs */

export interface UserRoleAssignment {
  id: string;
  role_id: string;
  role_code: string;
  role_name_ar: string;
  role_name_fr: string;
  role_name_en: string;
  branch_id: string | null;
  branch_name_ar: string | null;
  branch_name_fr: string | null;
  branch_name_en: string | null;
}

export interface EmployeeRecord {
  id: string;
  organization_id: string;
  default_branch_id: string | null;
  username: string;
  email: string;
  full_name: string;
  preferred_language: Language;
  is_active: boolean;
  is_superuser: boolean;
  last_login_at: string | null;
  created_at: string;
  assignments: UserRoleAssignment[];
}

export interface RoleAssignmentInput {
  role_id: string;
  branch_id: string | null;
}

export interface PermissionRecord {
  id: string;
  code: string;
  module_key: string;
  description: string;
}

export interface RoleDetail {
  id: string;
  organization_id: string | null;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  description: string | null;
  is_system: boolean;
  user_count: number;
  permission_codes: string[];
}

export interface AuditLogRecord {
  id: string;
  organization_id: string;
  branch_id: string | null;
  user_id: string | null;
  actor_username: string | null;
  actor_full_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before_json: Record<string, unknown> | null;
  after_json: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

/* Phase 2 — Organizations, Branches & Business Activities */

export interface BusinessActivityRecord {
  id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  is_system: boolean;
  is_active: boolean;
}

export interface BranchDetail {
  id: string;
  organization_id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  business_activity_id: string | null;
  activity_name_ar: string | null;
  activity_name_fr: string | null;
  activity_name_en: string | null;
  address: string | null;
  phone: string | null;
  is_main: boolean;
  is_active: boolean;
  warehouse_count: number;
  cash_register_count: number;
  created_at: string;
}

export interface OrganizationListItem {
  id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  tax_id: string | null;
  phone: string | null;
  default_currency_code: string;
  default_language: Language;
  timezone: string;
  brand_color: string;
  is_active: boolean;
  branch_count: number;
  user_count: number;
  created_at: string;
}

/* Phase 3 — Unified Items (Products & Services), Categories, Units, Custom Fields & Barcodes */

export type ItemType = 'physical' | 'service' | 'non_stock' | 'package' | 'custom';
export type BarcodeStandard = 'EAN13' | 'CODE128';
export type LabelSize = '50x30' | '40x25' | '38x25' | 'A4_3x8';

export interface UnitRecord {
  id: string;
  organization_id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  allow_decimals: boolean;
  item_count: number;
  created_at: string;
}

export interface CategoryRecord {
  id: string;
  organization_id: string;
  parent_id: string | null;
  parent_name_ar: string | null;
  parent_name_fr: string | null;
  parent_name_en: string | null;
  name_ar: string;
  name_fr: string;
  name_en: string;
  is_active: boolean;
  item_count: number;
  created_at: string;
}

export interface SupplierLookup {
  id: string;
  code: string;
  company_name: string;
}

export interface CustomFieldDefinition {
  id: string;
  organization_id: string;
  business_activity_id: string | null;
  activity_name_ar: string | null;
  activity_name_fr: string | null;
  activity_name_en: string | null;
  entity_type: string;
  field_key: string;
  label_ar: string;
  label_fr: string;
  label_en: string;
  field_type: 'text' | 'number' | 'select' | 'date' | 'boolean';
  options_json: string[] | null;
  is_required: boolean;
  is_active: boolean;
}

export interface ItemBarcodeRecord {
  id: string;
  organization_id: string;
  item_id: string;
  barcode_value: string;
  barcode_standard: BarcodeStandard;
  is_internal_generated: boolean;
  is_primary: boolean;
  created_at: string;
}

export interface ItemRecord {
  id: string;
  organization_id: string;
  category_id: string | null;
  category_name_ar: string | null;
  category_name_fr: string | null;
  category_name_en: string | null;
  unit_id: string | null;
  unit_code: string | null;
  unit_name_ar: string | null;
  unit_name_fr: string | null;
  unit_name_en: string | null;
  default_supplier_id: string | null;
  supplier_name: string | null;
  business_activity_id: string | null;
  activity_name_ar: string | null;
  activity_name_fr: string | null;
  activity_name_en: string | null;

  item_type: ItemType;
  sku: string;
  primary_barcode: string | null;

  name_ar: string;
  name_fr: string;
  name_en: string;
  description: string | null;

  purchase_price: string;
  selling_price: string;
  wholesale_price: string;
  tax_rate: string;

  track_inventory: boolean;
  min_stock_level: string;
  stock_on_hand: string;
  is_low_stock: boolean;

  image_url: string | null;
  custom_attributes_json: Record<string, unknown> | null;

  is_active: boolean;
  version_number: number;
  barcodes: ItemBarcodeRecord[];
  created_at: string;
  updated_at: string;
}

export interface CatalogSummaryStats {
  total_items: number;
  active_items: number;
  physical_count: number;
  service_count: number;
  low_stock_count: number;
  without_barcode_count: number;
}

export interface PaginatedItemsResponse {
  items: ItemRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  summary: CatalogSummaryStats;
}

export interface GenerateBarcodeResponse {
  barcode: ItemBarcodeRecord;
  item_primary_barcode: string | null;
  svg: string;
}

export interface BulkGenerateBarcodesResponse {
  generated_count: number;
  barcodes: ItemBarcodeRecord[];
}

export interface BarcodeLookupResult {
  barcode: ItemBarcodeRecord;
  item: ItemRecord;
  svg: string;
}

export interface LabelPrintQueueEntry {
  item: ItemRecord;
  barcode_value: string;
  barcode_standard: BarcodeStandard;
  is_internal_generated: boolean;
  copies: number;
}

