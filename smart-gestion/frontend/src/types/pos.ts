export type PaymentMethod = 'cash' | 'card' | 'ccp' | 'bank_transfer' | 'check';
export type ReceiptFormat = 'a4' | '80mm' | '58mm';

export interface PosCustomer {
  id: string;
  code: string;
  full_name: string;
  phone: string | null;
  category: string;
  current_balance: string;
  credit_limit: string;
}

export interface PosWarehouse {
  id: string;
  branch_id: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  is_default: boolean;
}

export interface PosRegister {
  id: string;
  branch_id: string;
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  code: string;
  name: string;
  current_balance: string;
  is_active: boolean;
  open_session_id: string | null;
  open_session_user_name: string | null;
  open_session_opened_at: string | null;
}

export interface PosBootstrap {
  customers: PosCustomer[];
  warehouses: PosWarehouse[];
  registers: PosRegister[];
  active_session_id: string | null;
  payment_methods: PaymentMethod[];
}

export interface CashTransactionRecord {
  id: string;
  cash_session_id: string;
  transaction_type: string;
  amount: string;
  reference_type: string | null;
  reference_id: string | null;
  description: string | null;
  created_by_name: string | null;
  created_at: string;
}

export interface CashSessionRecord {
  id: string;
  cash_register_id: string;
  register_code: string;
  register_name: string;
  branch_id: string;
  cashier_name: string;
  status: 'open' | 'closed';
  opening_balance: string;
  total_sales_cash: string;
  total_inflows: string;
  total_outflows: string;
  expected_closing_balance: string;
  actual_counted_balance: string | null;
  difference_amount: string | null;
  opened_at: string;
  closed_at: string | null;
  notes: string | null;
  transactions: CashTransactionRecord[];
}

export interface SaleLinePayload {
  item_id: string;
  quantity: string;
  unit_price?: string | null;
  discount_amount: string;
}

export interface SalePaymentPayload {
  payment_method: PaymentMethod;
  amount: string;
  reference_note?: string | null;
}

export interface CreateSalePayload {
  branch_id: string;
  warehouse_id?: string | null;
  cash_session_id?: string | null;
  customer_id?: string | null;
  items: SaleLinePayload[];
  order_discount_amount: string;
  payments: SalePaymentPayload[];
  allow_credit: boolean;
  idempotency_key: string;
}

export interface SaleItemRecord {
  id: string;
  item_id: string;
  sku: string | null;
  item_name_snapshot: string;
  quantity: string;
  unit_price: string;
  discount_amount: string;
  tax_amount: string;
  line_total: string;
}

export interface SalePaymentRecord {
  id: string;
  direction: string;
  payment_method: string;
  amount: string;
  paid_at: string;
}

export interface SaleRecord {
  id: string;
  branch_id: string;
  customer_name: string | null;
  customer_balance_after: string | null;
  invoice_number: string;
  status: string;
  subtotal_amount: string;
  discount_amount: string;
  tax_amount: string;
  total_amount: string;
  paid_amount: string;
  due_amount: string;
  change_due: string;
  cashier_name: string;
  sold_at: string;
  items: SaleItemRecord[];
  payments: SalePaymentRecord[];
}

export interface PaginatedSales {
  sales: SaleRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface DailyReport {
  report_date: string;
  total_sales_count: number;
  completed_count: number;
  returned_count: number;
  cancelled_count: number;
  gross_sales_total: string;
  total_discounts: string;
  total_tax: string;
  total_collected: string;
  total_credit_due: string;
  payment_breakdown: { payment_method: string; total_amount: string; transaction_count: number }[];
}
