import { openDB, type IDBPDatabase } from 'idb';

const DB_NAME = 'smart_gestion_offline_v1';
const DB_VERSION = 1;

interface OfflineSyncRecord {
  idempotency_key: string;
  operation_type: string;
  payload: unknown;
  created_at: string;
}

let dbPromise: Promise<IDBPDatabase> | null = null;

function getDb(): Promise<IDBPDatabase> | null {
  if (typeof indexedDB === 'undefined') {
    return null;
  }
  if (!dbPromise) {
    dbPromise = openDB(DB_NAME, DB_VERSION, {
      upgrade(db) {
        if (!db.objectStoreNames.contains('kv_cache')) {
          db.createObjectStore('kv_cache');
        }
        if (!db.objectStoreNames.contains('sync_queue')) {
          db.createObjectStore('sync_queue', { keyPath: 'idempotency_key' });
        }
      },
    });
  }
  return dbPromise;
}

export async function saveOfflineCache<T>(key: string, data: T): Promise<void> {
  try {
    const db = await getDb();
    if (db) {
      await db.put('kv_cache', { updatedAt: new Date().toISOString(), data }, key);
    }
  } catch {
    // Fallback gracefully in environments without IndexedDB
  }
}

export async function loadOfflineCache<T>(key: string): Promise<T | null> {
  try {
    const db = await getDb();
    if (!db) return null;
    const entry = await db.get('kv_cache', key);
    return entry ? (entry.data as T) : null;
  } catch {
    return null;
  }
}

export async function enqueueOfflineOperation(record: OfflineSyncRecord): Promise<void> {
  const db = await getDb();
  if (db) {
    await db.put('sync_queue', record);
  }
}

export async function listOfflineOperations(operationType?: string): Promise<OfflineSyncRecord[]> {
  try {
    const db = await getDb();
    if (!db) return [];
    const all = (await db.getAll('sync_queue')) as OfflineSyncRecord[];
    return operationType ? all.filter((r) => r.operation_type === operationType) : all;
  } catch {
    return [];
  }
}

export async function removeOfflineOperation(idempotencyKey: string): Promise<void> {
  try {
    const db = await getDb();
    if (db) await db.delete('sync_queue', idempotencyKey);
  } catch {
    // ignore
  }
}
