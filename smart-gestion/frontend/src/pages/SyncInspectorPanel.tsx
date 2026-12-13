import React, { useCallback, useEffect, useState } from 'react';
import { CloudOff, RefreshCw, RotateCcw, CheckCircle2 } from 'lucide-react';
import { useI18n } from '../i18n';
import {
  fetchSyncOperations,
  hydrateOfflineSnapshot,
  resolveSyncConflictApi,
  retrySyncConflictApi,
  syncLocalQueueBatch,
} from '../lib/operationsApi';
import { listOfflineOperations } from '../lib/offlineDb';
import type { SyncOperationRecord } from '../types/operations';

interface Props {
  canManage: boolean;
}

export const SyncInspectorPanel: React.FC<Props> = ({ canManage }) => {
  const { t } = useI18n();
  const [ops, setOps] = useState<SyncOperationRecord[]>([]);
  const [pendingCount, setPendingCount] = useState(0);
  const [statusFilter, setStatusFilter] = useState<'all' | 'conflict'>('conflict');
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const refresh = useCallback(async () => {
    const local = await listOfflineOperations();
    setPendingCount(local.length);
    if (!canManage) return;
    try {
      const rows = await fetchSyncOperations(statusFilter === 'conflict' ? 'conflict' : undefined);
      setOps(rows);
    } catch {
      // Offline or unreachable
    }
  }, [canManage, statusFilter]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const handleHydrate = async () => {
    setBusy(true);
    setFeedback(null);
    try {
      const snap = await hydrateOfflineSnapshot();
      setFeedback({
        type: 'ok',
        text: `${t('syncPanel.hydrated')} (${snap.items_count} / ${snap.customers_count})`,
      });
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('syncPanel.error') });
    } finally {
      setBusy(false);
    }
  };

  const handleSyncNow = async () => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await syncLocalQueueBatch();
      if (!res) {
        setFeedback({ type: 'ok', text: t('syncPanel.queueEmpty') });
      } else {
        setFeedback({
          type: res.conflict_count > 0 ? 'err' : 'ok',
          text: `${t('syncPanel.synced')}: ${res.applied_count} / ${res.processed_count} (${res.conflict_count} ${t('syncPanel.conflicts')})`,
        });
      }
      await refresh();
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('syncPanel.error') });
    } finally {
      setBusy(false);
    }
  };

  const handleResolve = async (id: string) => {
    setBusy(true);
    try {
      await resolveSyncConflictApi(id);
      await refresh();
    } finally {
      setBusy(false);
    }
  };

  const handleRetry = async (id: string) => {
    setBusy(true);
    try {
      await retrySyncConflictApi(id);
      await refresh();
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('syncPanel.error') });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="sg-card p-6 space-y-4" id="sync-inspector-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold flex items-center gap-2">
            <CloudOff className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
            <span>{t('syncPanel.title')}</span>
          </h2>
          <p className="text-xs mt-1" style={{ color: 'var(--sg-text-muted)' }}>
            {t('syncPanel.hint')} ({t('syncPanel.pendingLocal')}: <strong className="sg-num">{pendingCount}</strong>)
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            id="sync-hydrate-btn"
            type="button"
            disabled={busy}
            onClick={() => void handleHydrate()}
            className="sg-btn-secondary inline-flex items-center gap-2 cursor-pointer"
          >
            <RefreshCw className="w-4 h-4" />
            {t('syncPanel.hydrateBtn')}
          </button>
          <button
            id="sync-flush-btn"
            type="button"
            disabled={busy}
            onClick={() => void handleSyncNow()}
            className="sg-btn-primary inline-flex items-center gap-2 cursor-pointer"
          >
            <RefreshCw className="w-4 h-4" />
            {t('syncPanel.syncNowBtn')}
          </button>
        </div>
      </div>

      {feedback && (
        <div
          className="text-sm font-semibold"
          style={{ color: feedback.type === 'ok' ? '#059669' : '#dc2626' }}
        >
          {feedback.text}
        </div>
      )}

      {canManage && (
        <>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setStatusFilter('conflict')}
              className={statusFilter === 'conflict' ? 'sg-btn-primary cursor-pointer' : 'sg-btn-secondary cursor-pointer'}
            >
              {t('syncPanel.filterConflicts')}
            </button>
            <button
              type="button"
              onClick={() => setStatusFilter('all')}
              className={statusFilter === 'all' ? 'sg-btn-primary cursor-pointer' : 'sg-btn-secondary cursor-pointer'}
            >
              {t('syncPanel.filterAll')}
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr style={{ backgroundColor: 'var(--sg-surface-muted)', color: 'var(--sg-text-muted)' }}>
                  <th className="text-start px-3 py-2">{t('syncPanel.colType')}</th>
                  <th className="text-start px-3 py-2">{t('syncPanel.colKey')}</th>
                  <th className="text-start px-3 py-2">{t('syncPanel.colStatus')}</th>
                  <th className="text-start px-3 py-2">{t('syncPanel.colActions')}</th>
                </tr>
              </thead>
              <tbody>
                {ops.length === 0 && (
                  <tr>
                    <td colSpan={4} className="px-3 py-4 text-center">
                      {t('syncPanel.empty')}
                    </td>
                  </tr>
                )}
                {ops.map((op) => (
                  <tr key={op.id} className="border-t" style={{ borderColor: 'var(--sg-border)' }}>
                    <td className="px-3 py-2 font-mono">{op.operation_type}</td>
                    <td className="px-3 py-2 font-mono">{op.idempotency_key}</td>
                    <td className="px-3 py-2 font-bold">{op.status}</td>
                    <td className="px-3 py-2">
                      {op.status === 'conflict' && (
                        <div className="flex gap-1.5">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void handleResolve(op.id)}
                            className="sg-btn-secondary inline-flex items-center gap-1 cursor-pointer"
                          >
                            <CheckCircle2 className="w-3.5 h-3.5" />
                            {t('syncPanel.resolve')}
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => void handleRetry(op.id)}
                            className="sg-btn-secondary inline-flex items-center gap-1 cursor-pointer"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            {t('syncPanel.retry')}
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
};
