import type { PaymentMethod } from './pos';

export type CustomerCategory = 'regular' | 'wholesale' | 'vip' | 'corporate';

export type ReportType =
  | 'sales'
  | 'purchases'
  | 'profit'
  | 'expenses'
  | 'inventory'
  | 'customers'
  | 'suppliers'
  | 'cashier'
  | 'user_activity'
  | 'branches'
  | 'products'
  | 'activities';

export interface CustomerAttachmentRecord {
  id: string;
  file_name: string;
  file_url: string;
  created_at: string;
}

export interface CustomerRecord {
  id: string;
  organization_id: string;
  code: string;
  full_name: string;
  phone: string | null;
  email: string | null;
  address: string | null;
  national_id_number: string | null;
  category: string;
  opening_balance: string;
  current_balance: string;
  credit_limit: string;
  total_sales: string;
  total_paid: string;
  sales_count: number;
  attachments_count: number;
  notes: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface CustomersSummaryStats {
  total_customers: number;
  active_customers: number;
  customers_with_debt: number;
  over_limit_count: number;
  total_receivable_debt: string;
}

export interface PaginatedCustomers {
  customers: CustomerRecord[];
  total: number;
  summary: CustomersSummaryStats;
}

export interface CustomerPaymentResult {
  payment_id: string;
  customer_id: string;
  sale_id: string | null;
  amount: string;
  payment_method: PaymentMethod | string;
  customer_balance_after: string;
  sale_due_after: string | null;
  sale_status_after: string | null;
  paid_at: string;
}

export interface CustomerStatementEntry {
  entry_date: string;
  entry_type:
    | 'opening_balance'
    | 'sale_invoice'
    | 'sale_return'
    | 'payment'
    | 'travel_file'
    | 'travel_cancellation';
  reference: string;
  description: string;
  debit_amount: string;
  credit_amount: string;
  running_balance: string;
}

export interface CustomerStatement {
  customer: CustomerRecord;
  attachments: CustomerAttachmentRecord[];
  opening_balance: string;
  total_debit: string;
  total_credit: string;
  closing_balance: string;
  entries: CustomerStatementEntry[];
}

// ---------------------------------------------------------------------------
// Accounting, Treasury, Expenses, Other Income, Transfers, Debts & P&L
// ---------------------------------------------------------------------------

export interface FinancialCategoryConfig {
  code: string;
  kind: 'income' | 'expense';
  name_ar: string;
  name_fr: string;
  name_en: string;
}

export interface TreasuryAccountConfig {
  code: string;
  account_type: 'bank' | 'ccp' | 'treasury';
  name_ar: string;
  name_fr: string;
  name_en: string;
  account_number: string | null;
  opening_balance: string;
  current_balance: string;
  is_active: boolean;
}

export interface AccountingStructure {
  categories: FinancialCategoryConfig[];
  accounts: TreasuryAccountConfig[];
}

export interface ExpenseRecord {
  id: string;
  organization_id: string;
  branch_id: string;
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  cash_session_id: string | null;
  category: string;
  title: string;
  amount: string;
  currency_code: string;
  payment_method: string;
  notes: string | null;
  created_by_name: string;
  incurred_at: string;
}

export interface IncomeRecord {
  id: string;
  branch_id: string;
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  category: string;
  title: string;
  amount: string;
  payment_method: string;
  account_code: string | null;
  paid_at: string;
}

export interface CashTransferRecord {
  id: string;
  branch_id: string;
  from_account_code: string;
  to_account_code: string;
  amount: string;
  notes: string;
  created_by_name: string;
  transferred_at: string;
}

export interface CategoryAmountBreakdown {
  category: string;
  total_amount: string;
  count: number;
}

export interface PeriodFinancialPoint {
  period: string;
  sales_revenue: string;
  purchases_total: string;
  expenses_total: string;
  net_profit: string;
}

export interface BranchFinancialRow {
  branch_id: string;
  branch_code: string;
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  sales_revenue: string;
  expenses_total: string;
  purchases_total: string;
  net_profit: string;
}

export interface FinancialSummary {
  date_from: string | null;
  date_to: string | null;
  branch_id: string | null;
  gross_sales_revenue: string;
  sales_discounts: string;
  sales_tax_collected: string;
  net_sales_revenue: string;
  cost_of_goods_sold: string;
  gross_profit: string;
  other_income_total: string;
  operating_expenses_total: string;
  net_profit: string;
  total_customer_receivables: string;
  total_supplier_payables: string;
  cash_registers_balance: string;
  treasury_accounts_balance: string;
  expenses_by_category: CategoryAmountBreakdown[];
  daily_series: PeriodFinancialPoint[];
  monthly_series: PeriodFinancialPoint[];
  branch_breakdown: BranchFinancialRow[];
}

export interface SupplierCreditorRow {
  id: string;
  code: string;
  company_name: string;
  phone: string | null;
  current_balance: string;
}

export interface DebtsOverview {
  total_customer_receivables: string;
  total_supplier_payables: string;
  net_debt_position: string;
  customer_debtors: CustomerRecord[];
  supplier_creditors: SupplierCreditorRow[];
}

// ---------------------------------------------------------------------------
// Unified Reports & Analytics Hub
// ---------------------------------------------------------------------------

export interface ReportKpiItem {
  key: string;
  label_ar: string;
  label_fr: string;
  label_en: string;
  value: string;
  is_money: boolean;
}

export interface ReportColumnDef {
  key: string;
  label_ar: string;
  label_fr: string;
  label_en: string;
  align: 'start' | 'end';
  is_money: boolean;
}

export interface AnalyticsReport {
  report_type: ReportType;
  title_ar: string;
  title_fr: string;
  title_en: string;
  date_from: string | null;
  date_to: string | null;
  branch_id: string | null;
  kpis: ReportKpiItem[];
  columns: ReportColumnDef[];
  rows: Record<string, string>[];
}
