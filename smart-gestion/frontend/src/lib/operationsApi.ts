import { getApiBase, getStoredToken, requestJson } from './api';
import {
  listOfflineOperations,
  loadOfflineCache,
  removeOfflineOperation,
  saveOfflineCache,
} from './offlineDb';
import type { Language } from '../i18n';
import type { PaymentMethod } from '../types/pos';
import type {
  BackupRecord,
  BackupRestoreResult,
  BackupScheduleConfig,
  BackupVerifyResult,
  DocumentTemplateConfig,
  OfflineSnapshot,
  PaginatedTravelFiles,
  SyncBatchResponse,
  SyncOperationRecord,
  TravelFileRecord,
  TravelPackageType,
  TravelReservationStatus,
  VisaStatus,
} from '../types/operations';

async function downloadAuthFile(path: string, filename: string): Promise<void> {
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

export function getOrCreateDeviceId(): string {
  const key = 'sg_edge_device_id';
  try {
    const existing = window.localStorage.getItem(key);
    if (existing) return existing;
    const created = `sg-device-${Math.random().toString(36).slice(2, 10)}`;
    window.localStorage.setItem(key, created);
    return created;
  } catch {
    return 'sg-device-local';
  }
}

// ---------------------------------------------------------------------------
// Phase 7: Travel Agency & Custom Document Templates
// ---------------------------------------------------------------------------

export async function fetchTravelFiles(params: {
  search?: string;
  package_type?: string;
  reservation_status?: string;
  reveal_sensitive?: boolean;
} = {}): Promise<PaginatedTravelFiles> {
  const q = new URLSearchParams();
  if (params.search) q.set('search', params.search);
  if (params.package_type) q.set('package_type', params.package_type);
  if (params.reservation_status) q.set('reservation_status', params.reservation_status);
  if (params.reveal_sensitive) q.set('reveal_sensitive', 'true');
  const qs = q.toString();
  const cacheKey = `travel:files:${qs || 'default'}`;
  try {
    const res = await requestJson<PaginatedTravelFiles>(
      `/travel/files${qs ? `?${qs}` : ''}`
    );
    void saveOfflineCache(cacheKey, res);
    return res;
  } catch (err) {
    const cached = await loadOfflineCache<PaginatedTravelFiles>(cacheKey);
    if (cached) return cached;
    throw err;
  }
}

export function createTravelFileApi(payload: {
  branch_id: string;
  customer_id: string;
  package_type: TravelPackageType;
  destination: string;
  passport_number?: string | null;
  visa_status?: VisaStatus;
  departure_date?: string | null;
  return_date?: string | null;
  ticket_price: string;
  service_charge: string;
  initial_payment: string;
  payment_method: PaymentMethod;
  reservation_status: TravelReservationStatus;
  restricted_notes?: string | null;
}): Promise<TravelFileRecord> {
  return requestJson<TravelFileRecord>('/travel/files', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateTravelFileApi(
  fileId: string,
  payload: {
    package_type: TravelPackageType;
    destination: string;
    passport_number?: string | null;
    visa_status: VisaStatus;
    departure_date?: string | null;
    return_date?: string | null;
    ticket_price: string;
    service_charge: string;
    reservation_status: TravelReservationStatus;
    restricted_notes?: string | null;
  }
): Promise<TravelFileRecord> {
  return requestJson<TravelFileRecord>(`/travel/files/${fileId}/update`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function recordTravelPaymentApi(
  fileId: string,
  payload: {
    amount: string;
    payment_method: PaymentMethod;
    reference_note?: string | null;
  }
): Promise<TravelFileRecord> {
  return requestJson<TravelFileRecord>(`/travel/files/${fileId}/payments`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function downloadTravelVoucherPdf(
  fileId: string,
  fileNumber: string,
  language: Language
): Promise<void> {
  return downloadAuthFile(
    `/travel/files/${fileId}/pdf?language=${language}`,
    `${fileNumber}-${language}.pdf`
  );
}

export async function fetchDocumentTemplates(): Promise<DocumentTemplateConfig[]> {
  const res = await requestJson<{ templates: DocumentTemplateConfig[] }>(
    '/document-templates'
  );
  return res.templates;
}

export async function updateDocumentTemplatesApi(
  templates: DocumentTemplateConfig[]
): Promise<DocumentTemplateConfig[]> {
  const res = await requestJson<{ templates: DocumentTemplateConfig[] }>(
    '/document-templates',
    {
      method: 'POST',
      body: JSON.stringify({ templates }),
    }
  );
  return res.templates;
}

// ---------------------------------------------------------------------------
// Phase 8: Offline Edge Snapshot, Batch Sync & Conflict Inspector
// ---------------------------------------------------------------------------

export async function hydrateOfflineSnapshot(): Promise<OfflineSnapshot> {
  const snap = await requestJson<OfflineSnapshot>('/sync/snapshot');
  await saveOfflineCache('edge:snapshot:latest', snap);
  return snap;
}

export async function getCachedOfflineSnapshot(): Promise<OfflineSnapshot | null> {
  return loadOfflineCache<OfflineSnapshot>('edge:snapshot:latest');
}

export async function syncLocalQueueBatch(): Promise<SyncBatchResponse | null> {
  const pending = await listOfflineOperations();
  if (pending.length === 0) return null;
  const supported = pending.filter(
    (p) =>
      p.operation_type === 'pos_sale' ||
      p.operation_type === 'customer_payment' ||
      p.operation_type === 'expense'
  );
  if (supported.length === 0) return null;

  const res = await requestJson<SyncBatchResponse>('/sync/batch', {
    method: 'POST',
    body: JSON.stringify({
      device_id: getOrCreateDeviceId(),
      operations: supported.map((op) => ({
        idempotency_key: op.idempotency_key,
        operation_type: op.operation_type,
        payload: op.payload,
      })),
    }),
  });

  for (const r of res.results) {
    if (r.status === 'applied' || r.status === 'duplicate') {
      await removeOfflineOperation(r.idempotency_key);
    }
  }
  return res;
}

export function fetchSyncOperations(statusFilter?: string): Promise<SyncOperationRecord[]> {
  const qs = statusFilter ? `?status_filter=${encodeURIComponent(statusFilter)}` : '';
  return requestJson<SyncOperationRecord[]>(`/sync/operations${qs}`);
}

export function resolveSyncConflictApi(opId: string): Promise<SyncOperationRecord> {
  return requestJson<SyncOperationRecord>(`/sync/operations/${opId}/resolve`, {
    method: 'POST',
  });
}

export function retrySyncConflictApi(
  opId: string
): Promise<{ idempotency_key: string; status: string }> {
  return requestJson<{ idempotency_key: string; status: string }>(
    `/sync/operations/${opId}/retry`,
    { method: 'POST' }
  );
}

// ---------------------------------------------------------------------------
// Phase 10: Encrypted Backups, Verification, USB Download & Restore
// ---------------------------------------------------------------------------

export function fetchBackups(): Promise<BackupRecord[]> {
  return requestJson<BackupRecord[]>('/backups');
}

export function createEncryptedBackupApi(payload: {
  label?: string;
  passphrase?: string;
}): Promise<BackupRecord> {
  return requestJson<BackupRecord>('/backups/create', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function verifyBackupApi(filename: string): Promise<BackupVerifyResult> {
  return requestJson<BackupVerifyResult>(
    `/backups/${encodeURIComponent(filename)}/verify`,
    { method: 'POST' }
  );
}

export function restoreBackupApi(
  filename: string,
  payload: { confirm_restore: boolean; dry_run: boolean; passphrase?: string }
): Promise<BackupRestoreResult> {
  return requestJson<BackupRestoreResult>(
    `/backups/${encodeURIComponent(filename)}/restore`,
    {
      method: 'POST',
      body: JSON.stringify(payload),
    }
  );
}

export function downloadBackupArchiveFile(filename: string): Promise<void> {
  return downloadAuthFile(
    `/backups/${encodeURIComponent(filename)}/download`,
    filename
  );
}

export function fetchBackupSchedule(): Promise<BackupScheduleConfig> {
  return requestJson<BackupScheduleConfig>('/backups/schedule');
}

export function updateBackupScheduleApi(
  payload: BackupScheduleConfig
): Promise<BackupScheduleConfig> {
  return requestJson<BackupScheduleConfig>('/backups/schedule', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
