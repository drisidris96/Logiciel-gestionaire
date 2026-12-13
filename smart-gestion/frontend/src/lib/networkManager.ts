import { getServerOrigin, requestJson, setServerOrigin } from './api';
import { getOrCreateDeviceId, syncLocalQueueBatch } from './operationsApi';
import { listOfflineOperations } from './offlineDb';

export type NetworkMode =
  | 'auto'
  | 'wifi'
  | 'ethernet'
  | 'windows_lan'
  | 'vpn'
  | 'bluetooth'
  | 'manual';

export interface NetworkInterfaceInfo {
  name: string;
  ip: string;
  kind: 'loopback' | 'wifi' | 'ethernet' | 'direct_ethernet';
  is_up: boolean;
}

export interface ServerNetworkInfo {
  service: string;
  version: string;
  organization_id: string;
  scheme: string;
  host: string;
  interfaces: NetworkInterfaceInfo[];
  bluetooth_mode: string;
  postgres_exposed: boolean;
}

export interface ConnectionTestResult {
  reachable: boolean;
  origin: string;
  latencyMs: number;
  detail: string;
}

const MODE_KEY = 'sg_network_mode';

export function getSavedNetworkMode(): NetworkMode {
  try {
    const v = window.localStorage.getItem(MODE_KEY) as NetworkMode | null;
    return v || 'auto';
  } catch {
    return 'auto';
  }
}

export function setSavedNetworkMode(mode: NetworkMode): void {
  try {
    window.localStorage.setItem(MODE_KEY, mode);
  } catch {
    // ignore
  }
}

export async function testServerConnection(origin?: string): Promise<ConnectionTestResult> {
  const target = (origin ?? getServerOrigin()).trim().replace(/\/+$/, '');
  const url = target ? `${target}/api/v1/health` : '/api/v1/health';
  const start = performance.now();
  try {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => ctrl.abort(), 3500);
    const res = await fetch(url, { cache: 'no-store', signal: ctrl.signal });
    window.clearTimeout(timer);
    const latencyMs = Math.round(performance.now() - start);
    if (!res.ok) {
      return { reachable: false, origin: target || 'same-origin', latencyMs, detail: `HTTP ${res.status}` };
    }
    const data = (await res.json()) as { offline_lan_ready?: boolean; database_status?: string };
    return {
      reachable: true,
      origin: target || 'same-origin',
      latencyMs,
      detail: data.database_status || 'ok',
    };
  } catch (err) {
    return {
      reachable: false,
      origin: target || 'same-origin',
      latencyMs: Math.round(performance.now() - start),
      detail: err instanceof Error ? err.message : 'Unreachable',
    };
  }
}

export async function autoDiscoverServer(): Promise<ConnectionTestResult> {
  const candidates = [getServerOrigin(), ''].filter((v, i, a) => a.indexOf(v) === i);
  for (const c of candidates) {
    const res = await testServerConnection(c);
    if (res.reachable) {
      setServerOrigin(c);
      return res;
    }
  }
  return { reachable: false, origin: 'none', latencyMs: 0, detail: 'No LAN server responded' };
}

export function fetchNetworkInfo(): Promise<ServerNetworkInfo> {
  return requestJson<ServerNetworkInfo>('/network/info');
}

export async function exportBluetoothQueueBundle(passphrase?: string): Promise<{
  filename: string;
  bundle: string;
  operations_count: number;
}> {
  const pending = await listOfflineOperations();
  return requestJson('/network/bluetooth/export', {
    method: 'POST',
    body: JSON.stringify({
      device_id: getOrCreateDeviceId(),
      passphrase: passphrase || null,
      operations: pending.map((op) => ({
        idempotency_key: op.idempotency_key,
        operation_type: op.operation_type,
        payload: op.payload,
      })),
    }),
  });
}

export function importBluetoothQueueBundle(
  bundle: string,
  passphrase?: string
): Promise<{ applied_count: number; duplicate_count: number; conflict_count: number }> {
  return requestJson('/network/bluetooth/import', {
    method: 'POST',
    body: JSON.stringify({ bundle, passphrase: passphrase || null }),
  });
}

export function registerAutoReconnectSync(onSynced?: (applied: number) => void): () => void {
  const handler = () => {
    void syncLocalQueueBatch().then((res) => {
      if (res && res.applied_count > 0 && onSynced) {
        onSynced(res.applied_count);
      }
    });
  };
  window.addEventListener('online', handler);
  return () => window.removeEventListener('online', handler);
}


export interface RegisteredDevice {
  device_id: string;
  label: string;
  connection_type: string;
  authorized: boolean;
  user: string;
  last_seen_at: string;
  ip: string | null;
}

export function fetchRegisteredDevices(): Promise<RegisteredDevice[]> {
  return requestJson<RegisteredDevice[]>('/network/devices');
}

export function registerCurrentDevice(label: string, connectionType: NetworkMode): Promise<RegisteredDevice> {
  return requestJson<RegisteredDevice>('/network/devices/register', {
    method: 'POST',
    body: JSON.stringify({
      device_id: getOrCreateDeviceId(),
      label,
      connection_type: connectionType,
    }),
  });
}

export function revokeRegisteredDevice(deviceId: string): Promise<RegisteredDevice> {
  return requestJson<RegisteredDevice>(`/network/devices/${encodeURIComponent(deviceId)}/revoke`, {
    method: 'POST',
  });
}
