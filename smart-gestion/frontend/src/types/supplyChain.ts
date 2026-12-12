import type { PaymentMethod } from './pos';

export type StockOperationType = 'entry' | 'exit' | 'adjustment' | 'damaged' | 'expired';
export type PurchaseMode = 'order' | 'receipt';
export type PurchaseStatus = 'draft' | 'ordered' | 'received' | 'partially_paid' | 'paid' | 'returned';

export interface SupplierRecord {
  id: string;
  organization_id: string;
  code: string;
  company_name: string;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  tax_id: string | null;
  opening_balance: string;
  current_balance: string;
  total_purchased: string;
  total_paid: string;
  purchase_count: number;
  notes: string | null;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface SuppliersSummary {
  total_suppliers: number;
  active_suppliers: number;
  suppliers_with_debt: number;
  total_payable_debt: string;
}

export interface PaginatedSuppliers {
  suppliers: SupplierRecord[];
  total: number;
  summary: SuppliersSummary;
}

export interface SupplierStatementEntry {
  entry_date: string;
  entry_type: 'opening_balance' | 'purchase_invoice' | 'purchase_return' | 'payment';
  reference: string;
  description: string;
  debit_amount: string;
  credit_amount: string;
  running_balance: string;
}

export interface SupplierStatement {
  supplier: SupplierRecord;
  opening_balance: string;
  total_debit: string;
  total_credit: string;
  closing_balance: string;
  entries: SupplierStatementEntry[];
}

export interface WarehouseRecord {
  id: string;
  organization_id: string;
  branch_id: string;
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  code: string;
  name_ar: string;
  name_fr: string;
  name_en: string;
  is_default: boolean;
  is_active: boolean;
  distinct_items_count: number;
  total_units: string;
  total_cost_value: string;
}

export interface InventoryLevelRecord {
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name_ar: string;
  warehouse_name_fr: string;
  warehouse_name_en: string;
  item_id: string;
  sku: string;
  primary_barcode: string | null;
  name_ar: string;
  name_fr: string;
  name_en: string;
  unit_code: string | null;
  quantity_on_hand: string;
  reserved_quantity: string;
  min_stock_level: string;
  is_low_stock: boolean;
  average_cost: string;
  purchase_price: string;
  selling_price: string;
  cost_valuation: string;
  retail_valuation: string;
}

export interface InventorySummary {
  warehouse_count: number;
  tracked_items_count: number;
  low_stock_count: number;
  damaged_expired_movements_count: number;
  total_cost_valuation: string;
  total_retail_valuation: string;
}

export interface InventoryOverview {
  levels: InventoryLevelRecord[];
  summary: InventorySummary;
}

export interface StockMovementRecord {
  id: string;
  warehouse_id: string;
  warehouse_code: string;
  warehouse_name_ar: string;
  warehouse_name_fr: string;
  warehouse_name_en: string;
  item_id: string;
  sku: string;
  item_name_ar: string;
  item_name_fr: string;
  item_name_en: string;
  movement_type: string;
  quantity_delta: string;
  balance_after: string;
  unit_cost: string;
  reference_type: string | null;
  reference_id: string | null;
  expiry_date: string | null;
  notes: string | null;
  created_by_name: string | null;
  created_at: string;
}

export interface PaginatedStockMovements {
  movements: StockMovementRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PhysicalCountCommitResult {
  warehouse_id: string;
  adjusted_items_count: number;
  unchanged_items_count: number;
  variances: {
    item_id: string;
    sku: string;
    system_quantity: string;
    counted_quantity: string;
    variance_delta: string;
  }[];
}

export interface PurchaseItemRecord {
  id: string;
  item_id: string;
  sku: string;
  item_name_ar: string;
  item_name_fr: string;
  item_name_en: string;
  track_inventory: boolean;
  quantity: string;
  unit_cost: string;
  tax_amount: string;
  line_total: string;
}

export interface PurchasePaymentRecord {
  id: string;
  direction: string;
  payment_method: string;
  amount: string;
  reference_note: string | null;
  paid_at: string;
}

export interface PurchaseRecord {
  id: string;
  organization_id: string;
  branch_id: string;
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  warehouse_id: string | null;
  warehouse_code: string | null;
  warehouse_name_ar: string | null;
  warehouse_name_fr: string | null;
  warehouse_name_en: string | null;
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  supplier_balance_after: string;
  reference_number: string;
  status: PurchaseStatus;
  subtotal_amount: string;
  tax_amount: string;
  total_amount: string;
  paid_amount: string;
  due_amount: string;
  currency_code: string;
  created_by_id: string;
  created_by_name: string;
  purchased_at: string;
  items: PurchaseItemRecord[];
  payments: PurchasePaymentRecord[];
}

export interface PurchasesSummary {
  total_purchases_count: number;
  pending_orders_count: number;
  received_total_amount: string;
  total_paid_amount: string;
  total_due_amount: string;
}

export interface PaginatedPurchases {
  purchases: PurchaseRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  summary: PurchasesSummary;
}

export interface PurchasesBootstrap {
  suppliers: SupplierRecord[];
  warehouses: WarehouseRecord[];
  active_session_id: string | null;
  payment_methods: PaymentMethod[];
}
