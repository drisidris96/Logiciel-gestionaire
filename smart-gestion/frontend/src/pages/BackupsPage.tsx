import React, { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  Download,
  HardDriveDownload,
  Plus,
  RotateCcw,
  Save,
  ShieldCheck,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { formatAlgiersDate } from '../lib/format';
import {
  createEncryptedBackupApi,
  downloadBackupArchiveFile,
  fetchBackupSchedule,
  fetchBackups,
  restoreBackupApi,
  updateBackupScheduleApi,
  verifyBackupApi,
} from '../lib/operationsApi';
import type { OrganizationSettings, UserProfile } from '../types';
import type { BackupRecord, BackupScheduleConfig } from '../types/operations';

interface BackupsPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

export const BackupsPage: React.FC<BackupsPageProps> = ({ orgSettings }) => {
  const { t } = useI18n();
  const df = orgSettings?.date_format || 'DD/MM/YYYY';

  const [backups, setBackups] = useState<BackupRecord[]>([]);
  const [schedule, setSchedule] = useState<BackupScheduleConfig>({
    enabled: false,
    interval_hours: 24,
    retention_count: 14,
    usb_export_path: '',
  });
  const [label, setLabel] = useState('');
  const [passphrase, setPassphrase] = useState('');
  const [confirmRestore, setConfirmRestore] = useState<string | null>(null);
  const [dryRun, setDryRun] = useState(true);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const [list, sched] = await Promise.all([fetchBackups(), fetchBackupSchedule()]);
      setBackups(list);
      setSchedule(sched);
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('backupsPage.loadError') });
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    setFeedback(null);
    try {
      const rec = await createEncryptedBackupApi({
        label: label.trim() || 'manual',
        passphrase: passphrase || undefined,
      });
      setLabel('');
      setFeedback({ type: 'ok', text: `${t('backupsPage.created')}: ${rec.filename}` });
      await load();
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('backupsPage.error') });
    } finally {
      setBusy(false);
    }
  };

  const handleVerify = async (filename: string) => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await verifyBackupApi(filename);
      setFeedback({ type: res.verified ? 'ok' : 'err', text: res.detail });
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('backupsPage.error') });
    } finally {
      setBusy(false);
    }
  };

  const handleRestore = async (filename: string) => {
    setBusy(true);
    setFeedback(null);
    try {
      const res = await restoreBackupApi(filename, {
        confirm_restore: true,
        dry_run: dryRun,
        passphrase: passphrase || undefined,
      });
      setConfirmRestore(null);
      setFeedback({ type: 'ok', text: res.detail });
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('backupsPage.error') });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveSchedule = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    setFeedback(null);
    try {
      setSchedule(await updateBackupScheduleApi(schedule));
      setFeedback({ type: 'ok', text: t('backupsPage.scheduleSaved') });
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('backupsPage.error') });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5" id="backups-page">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <HardDriveDownload className="w-6 h-6" style={{ color: 'var(--sg-brand)' }} />
          <div>
            <h1 className="text-xl font-extrabold">{t('backupsPage.title')}</h1>
            <p className="text-sm" style={{ color: 'var(--sg-text-secondary)' }}>
              {t('backupsPage.subtitle')}
            </p>
          </div>
        </div>
      </div>

      {feedback && (
        <div
          className="sg-card p-3 text-sm font-semibold"
          style={{ color: feedback.type === 'ok' ? '#059669' : '#dc2626' }}
        >
          {feedback.text}
        </div>
      )}

      <form onSubmit={handleCreate} className="sg-card p-5 grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
        <label className="text-sm font-semibold">
          {t('backupsPage.label')}
          <input
            className="sg-input"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            placeholder="daily-close"
          />
        </label>
        <label className="text-sm font-semibold">
          {t('backupsPage.passphrase')}
          <input
            type="password"
            className="sg-input"
            value={passphrase}
            onChange={(e) => setPassphrase(e.target.value)}
            placeholder={t('backupsPage.passphraseHint')}
          />
        </label>
        <button
          id="backup-create-btn"
          type="submit"
          disabled={busy}
          className="sg-btn-primary inline-flex items-center justify-center gap-2 cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          {t('backupsPage.createBtn')}
        </button>
      </form>

      <div className="sg-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr style={{ backgroundColor: 'var(--sg-surface-muted)', color: 'var(--sg-text-muted)' }}>
              <th className="text-start px-3 py-3">{t('backupsPage.colFile')}</th>
              <th className="text-start px-3 py-3">{t('backupsPage.colEngine')}</th>
              <th className="text-start px-3 py-3">{t('backupsPage.colSize')}</th>
              <th className="text-start px-3 py-3">{t('backupsPage.colDate')}</th>
              <th className="text-start px-3 py-3">{t('backupsPage.colActions')}</th>
            </tr>
          </thead>
          <tbody>
            {backups.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center">
                  {t('backupsPage.empty')}
                </td>
              </tr>
            )}
            {backups.map((b) => (
              <tr key={b.filename} className="border-t" style={{ borderColor: 'var(--sg-border)' }}>
                <td className="px-3 py-2.5 font-mono text-xs">{b.filename}</td>
                <td className="px-3 py-2.5 font-mono text-xs">{b.engine}</td>
                <td className="px-3 py-2.5 sg-num">{(b.size_bytes / 1024).toFixed(1)} KB</td>
                <td className="px-3 py-2.5 sg-num">{formatAlgiersDate(b.created_at, df)}</td>
                <td className="px-3 py-2.5">
                  <div className="flex flex-wrap gap-1.5">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleVerify(b.filename)}
                      className="sg-btn-secondary inline-flex items-center gap-1 cursor-pointer"
                    >
                      <ShieldCheck className="w-4 h-4" />
                      {t('backupsPage.verify')}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void downloadBackupArchiveFile(b.filename)}
                      className="sg-btn-secondary inline-flex items-center gap-1 cursor-pointer"
                    >
                      <Download className="w-4 h-4" />
                      {t('backupsPage.downloadUsb')}
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setConfirmRestore(b.filename)}
                      className="sg-btn-secondary inline-flex items-center gap-1 cursor-pointer"
                    >
                      <RotateCcw className="w-4 h-4" />
                      {t('backupsPage.restore')}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {confirmRestore && (
        <div className="sg-card p-5 space-y-3 border-2" style={{ borderColor: '#d97706' }}>
          <div className="text-sm font-extrabold">
            {t('backupsPage.restoreConfirmTitle')}: <span className="font-mono">{confirmRestore}</span>
          </div>
          <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
            <input type="checkbox" checked={dryRun} onChange={(e) => setDryRun(e.target.checked)} />
            {t('backupsPage.dryRunLabel')}
          </label>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void handleRestore(confirmRestore)}
              className="sg-btn-primary inline-flex items-center gap-1 cursor-pointer"
            >
              <CheckCircle2 className="w-4 h-4" />
              {t('backupsPage.confirmRestoreBtn')}
            </button>
            <button
              type="button"
              className="sg-btn-secondary cursor-pointer"
              onClick={() => setConfirmRestore(null)}
            >
              {t('backupsPage.cancel')}
            </button>
          </div>
        </div>
      )}

      <form onSubmit={handleSaveSchedule} className="sg-card p-5 space-y-3">
        <h2 className="text-base font-extrabold">{t('backupsPage.scheduleTitle')}</h2>
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 items-end">
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input
              type="checkbox"
              checked={schedule.enabled}
              onChange={(e) => setSchedule((s) => ({ ...s, enabled: e.target.checked }))}
            />
            {t('backupsPage.scheduleEnabled')}
          </label>
          <label className="text-sm font-semibold">
            {t('backupsPage.intervalHours')}
            <input
              type="number"
              min={1}
              max={168}
              className="sg-input"
              value={schedule.interval_hours}
              onChange={(e) => setSchedule((s) => ({ ...s, interval_hours: Number(e.target.value) || 24 }))}
            />
          </label>
          <label className="text-sm font-semibold">
            {t('backupsPage.retentionCount')}
            <input
              type="number"
              min={1}
              max={365}
              className="sg-input"
              value={schedule.retention_count}
              onChange={(e) => setSchedule((s) => ({ ...s, retention_count: Number(e.target.value) || 14 }))}
            />
          </label>
          <label className="text-sm font-semibold">
            {t('backupsPage.usbPath')}
            <input
              className="sg-input"
              value={schedule.usb_export_path}
              onChange={(e) => setSchedule((s) => ({ ...s, usb_export_path: e.target.value }))}
              placeholder="E:\\SMART_GESTION_BACKUPS"
            />
          </label>
        </div>
        <button type="submit" disabled={busy} className="sg-btn-primary inline-flex items-center gap-2 cursor-pointer">
          <Save className="w-4 h-4" />
          {t('backupsPage.saveSchedule')}
        </button>
      </form>
    </div>
  );
};

export default BackupsPage;
