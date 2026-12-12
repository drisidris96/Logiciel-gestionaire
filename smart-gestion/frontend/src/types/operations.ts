import type { PaymentMethod } from './pos';

export type TravelPackageType =
  | 'flight'
  | 'hotel'
  | 'visa'
  | 'umrah'
  | 'hajj'
  | 'custom_tour';

export type TravelReservationStatus =
  | 'pending'
  | 'confirmed'
  | 'ticketed'
  | 'completed'
  | 'cancelled';

export type VisaStatus =
  | 'not_required'
  | 'preparing'
  | 'submitted'
  | 'approved'
  | 'rejected';

export type DocumentTemplateKind =
  | 'invoice'
  | 'receipt'
  | 'travel_voucher'
  | 'expense_voucher'
  | 'statement';

export interface TravelFileRecord {
  id: string;
  organization_id: string;
  branch_id: string;
  branch_name_ar: string;
  branch_name_fr: string;
  branch_name_en: string;
  customer_id: string;
  customer_code: string;
  customer_name: string;
  file_number: string;
  package_type: TravelPackageType;
  destination: string;
  passport_number: string | null;
  passport_masked: boolean;
  visa_status: VisaStatus | null;
  departure_date: string | null;
  return_date: string | null;
  ticket_price: string;
  service_charge: string;
  total_amount: string;
  paid_amount: string;
  due_amount: string;
  reservation_status: TravelReservationStatus;
  restricted_notes: string | null;
  created_by_name: string;
  created_at: string;
  updated_at: string;
}

export interface TravelSummaryStats {
  total_files: number;
  active_files: number;
  umrah_hajj_count: number;
  total_revenue: string;
  total_collected: string;
  total_due: string;
}

export interface PaginatedTravelFiles {
  files: TravelFileRecord[];
  total: number;
  summary: TravelSummaryStats;
}

export interface DocumentTemplateConfig {
  template_key: DocumentTemplateKind;
  paper_size: 'a4' | '80mm' | '58mm';
  accent_color: string;
  show_logo: boolean;
  show_tax_id: boolean;
  show_qr_code: boolean;
  header_ar: string;
  header_fr: string;
  header_en: string;
  footer_ar: string;
  footer_fr: string;
  footer_en: string;
}

// Phase 8: Offline Edge Sync & Conflict Inspector
export interface OfflineSnapshot {
  organization_id: string;
  generated_at: string;
  items_count: number;
  customers_count: number;
  warehouses_count: number;
  items: Record<string, unknown>[];
  customers: Record<string, unknown>[];
  warehouses: Record<string, unknown>[];
  business_activities: Record<string, unknown>[];
}

export interface SyncBatchItemResult {
  idempotency_key: string;
  operation_type: string;
  status: 'applied' | 'duplicate' | 'conflict' | 'error';
  message: string;
  response_json: Record<string, unknown> | null;
}

export interface SyncBatchResponse {
  device_id: string;
  processed_count: number;
  applied_count: number;
  duplicate_count: number;
  conflict_count: number;
  results: SyncBatchItemResult[];
}

export interface SyncOperationRecord {
  id: string;
  device_id: string;
  idempotency_key: string;
  operation_type: string;
  status: string;
  payload_hash: string;
  response_json: Record<string, unknown> | null;
  processed_at: string;
}

// Phase 10: Encrypted Backups & Schedule
export interface BackupRecord {
  filename: string;
  label: string;
  engine: string;
  size_bytes: number;
  sha256: string;
  encrypted: boolean;
  created_by: string;
  created_at: string;
}

export interface BackupVerifyResult {
  filename: string;
  verified: boolean;
  sha256_match: boolean;
  decryption_ok: boolean;
  decompressed_bytes: number;
  engine: string;
  detail: string;
}

export interface BackupRestoreResult {
  filename: string;
  dry_run: boolean;
  restored: boolean;
  verified_checksum: boolean;
  detail: string;
}

export interface BackupScheduleConfig {
  enabled: boolean;
  interval_hours: number;
  retention_count: number;
  usb_export_path: string;
}

export interface TravelPaymentPayload {
  amount: string;
  payment_method: PaymentMethod;
  reference_note?: string | null;
}
