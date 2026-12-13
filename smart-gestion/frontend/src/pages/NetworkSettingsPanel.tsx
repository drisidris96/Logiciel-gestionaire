import React, { useCallback, useEffect, useState } from 'react';
import { Bluetooth, Cable, Globe, RefreshCw, Server, Wifi } from 'lucide-react';
import { useI18n } from '../i18n';
import { getServerOrigin, setServerOrigin } from '../lib/api';
import {
  autoDiscoverServer,
  exportBluetoothQueueBundle,
  fetchNetworkInfo,
  getSavedNetworkMode,
  importBluetoothQueueBundle,
  setSavedNetworkMode,
  testServerConnection,
  type ConnectionTestResult,
  type NetworkMode,
  type ServerNetworkInfo,
} from '../lib/networkManager';
import { listOfflineOperations } from '../lib/offlineDb';

const MODES: { id: NetworkMode; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'auto', icon: RefreshCw },
  { id: 'wifi', icon: Wifi },
  { id: 'ethernet', icon: Cable },
  { id: 'windows_lan', icon: Server },
  { id: 'bluetooth', icon: Bluetooth },
  { id: 'manual', icon: Globe },
];

export const NetworkSettingsPanel: React.FC = () => {
  const { t } = useI18n();
  const [mode, setMode] = useState<NetworkMode>(() => getSavedNetworkMode());
  const [manualOrigin, setManualOrigin] = useState(() => getServerOrigin());
  const [status, setStatus] = useState<ConnectionTestResult | null>(null);
  const [info, setInfo] = useState<ServerNetworkInfo | null>(null);
  const [pendingCount, setPendingCount] = useState(0);
  const [btPass, setBtPass] = useState('');
  const [btBundle, setBtBundle] = useState('');
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    const local = await listOfflineOperations();
    setPendingCount(local.length);
    const probe = await testServerConnection();
    setStatus(probe);
    if (probe.reachable) {
      try {
        setInfo(await fetchNetworkInfo());
      } catch {
        // ignore
      }
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const selectMode = (m: NetworkMode) => {
    setMode(m);
    setSavedNetworkMode(m);
  };

  const handleTest = async () => {
    setBusy(true);
    setFeedback(null);
    if (mode === 'manual') {
      setServerOrigin(manualOrigin);
    }
    const res = mode === 'auto' ? await autoDiscoverServer() : await testServerConnection(mode === 'manual' ? manualOrigin : undefined);
    setStatus(res);
    setBusy(false);
  };

  const handleBtExport = async () => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await exportBluetoothQueueBundle(btPass || undefined);
      setBtBundle(res.bundle);
      setFeedback(`${t('networkPage.btExported')} (${res.operations_count})`);
    } catch (e) {
      setFeedback(e instanceof Error ? e.message : t('networkPage.error'));
    } finally {
      setBusy(false);
    }
  };

  const handleBtImport = async () => {
    if (!btBundle.trim()) return;
    setBusy(true);
    setFeedback(null);
    try {
      const res = await importBluetoothQueueBundle(btBundle.trim(), btPass || undefined);
      setFeedback(`${t('networkPage.btImported')}: ${res.applied_count} / ${res.duplicate_count}`);
      await refresh();
    } catch (e) {
      setFeedback(e instanceof Error ? e.message : t('networkPage.error'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="sg-card p-6 space-y-4" id="network-settings-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold flex items-center gap-2">
            <Wifi className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
            <span>{t('networkPage.title')}</span>
          </h2>
          <p className="text-xs mt-1" style={{ color: 'var(--sg-text-muted)' }}>
            {t('networkPage.subtitle')}
          </p>
        </div>
        <div className="text-xs font-bold sg-num">
          {status?.reachable ? (
            <span style={{ color: '#059669' }}>
              ● {t('networkPage.online')} ({status.latencyMs}ms)
            </span>
          ) : (
            <span style={{ color: '#d97706' }}>● {t('networkPage.offlineMode')}</span>
          )}
          {' · '}
          {t('networkPage.queued')}: {pendingCount}
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        {MODES.map(({ id, icon: Icon }) => (
          <button
            key={id}
            type="button"
            id={`net-mode-${id}`}
            onClick={() => selectMode(id)}
            className={
              mode === id
                ? 'sg-btn-primary inline-flex items-center justify-center gap-1.5 cursor-pointer text-xs'
                : 'sg-btn-secondary inline-flex items-center justify-center gap-1.5 cursor-pointer text-xs'
            }
          >
            <Icon className="w-4 h-4" />
            <span>{t(`networkPage.mode_${id}`)}</span>
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm font-semibold flex-1 min-w-[220px]">
          {t('networkPage.serverAddress')}
          <input
            id="net-manual-origin"
            dir="ltr"
            className="sg-input"
            value={manualOrigin}
            onChange={(e) => setManualOrigin(e.target.value)}
            placeholder="https://192.168.1.100:8443"
          />
        </label>
        <button
          id="net-test-btn"
          type="button"
          disabled={busy}
          onClick={() => void handleTest()}
          className="sg-btn-primary cursor-pointer"
        >
          {t('networkPage.testBtn')}
        </button>
      </div>

      {info && (
        <div className="text-xs space-y-1" style={{ color: 'var(--sg-text-secondary)' }}>
          <div className="font-bold">
            {t('networkPage.interfaces')}: {info.interfaces.map((i) => `${i.ip} (${i.kind})`).join(' · ')}
          </div>
        </div>
      )}

      {mode === 'bluetooth' && (
        <div className="sg-surface-muted rounded-xl p-4 space-y-3">
          <div className="text-xs font-bold">{t('networkPage.btNote')}</div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <input
              type="password"
              className="sg-input"
              value={btPass}
              onChange={(e) => setBtPass(e.target.value)}
              placeholder={t('networkPage.btPassphrase')}
            />
            <div className="flex gap-2">
              <button type="button" disabled={busy} onClick={() => void handleBtExport()} className="sg-btn-secondary cursor-pointer">
                {t('networkPage.btExportBtn')}
              </button>
              <button type="button" disabled={busy} onClick={() => void handleBtImport()} className="sg-btn-primary cursor-pointer">
                {t('networkPage.btImportBtn')}
              </button>
            </div>
          </div>
          <textarea
            dir="ltr"
            rows={2}
            className="sg-input font-mono text-xs"
            value={btBundle}
            onChange={(e) => setBtBundle(e.target.value)}
            placeholder=".sgnet.enc"
          />
        </div>
      )}

      {feedback && <div className="text-xs font-bold">{feedback}</div>}
    </section>
  );
};
