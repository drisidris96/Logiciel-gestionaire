import React, { useCallback, useEffect, useState } from 'react';
import { KeyRound, ShieldAlert, ShieldCheck, Trash2, Ban } from 'lucide-react';
import { useI18n } from '../i18n';
import { requestJson } from '../lib/api';
import { formatAlgiersDate } from '../lib/format';
import { getOrCreateDeviceId } from '../lib/operationsApi';

interface LicensedDevice {
  device_id: string;
  device_name: string;
  role: 'SERVER' | 'CLIENT';
  transport: string;
  first_activated_at: string;
  last_connected_at: string;
  status: string;
}

interface LicenseStatusResponse {
  activated: boolean;
  active: boolean;
  reason: string;
  serial_number?: string;
  license_type?: string;
  customer_name?: string;
  business_name?: string;
  issued_at?: string;
  expires_at?: string | null;
  max_devices: number;
  occupied_slots: number;
  devices: LicensedDevice[];
}

export const LicenseActivationPanel: React.FC<{ canManage: boolean }> = ({ canManage }) => {
  const { t } = useI18n();
  const [status, setStatus] = useState<LicenseStatusResponse | null>(null);
  const [sglicText, setSglicText] = useState('');
  const [serverName, setServerName] = useState('Primary-Office-Server');
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      setStatus(await requestJson<LicenseStatusResponse>('/license/status'));
    } catch {
      // ignore when offline
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleActivate = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    setFeedback(null);
    try {
      const envelope = JSON.parse(sglicText);
      await requestJson('/license/activate', {
        method: 'POST',
        body: JSON.stringify({
          envelope,
          server_device_id: getOrCreateDeviceId(),
          server_name: serverName,
        }),
      });
      setSglicText('');
      setFeedback({ type: 'ok', text: t('licensePage.activatedOk') });
      await load();
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('licensePage.error') });
    } finally {
      setBusy(false);
    }
  };

  const handleRevoke = async (id: string) => {
    setBusy(true);
    try {
      await requestJson(`/license/devices/${encodeURIComponent(id)}/revoke`, { method: 'POST' });
      await load();
    } finally {
      setBusy(false);
    }
  };

  const handleRemove = async (id: string) => {
    setBusy(true);
    try {
      await requestJson(`/license/devices/${encodeURIComponent(id)}`, { method: 'DELETE' });
      await load();
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="sg-card p-6 space-y-4" id="license-activation-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-extrabold flex items-center gap-2">
            <KeyRound className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
            <span>{t('licensePage.title')}</span>
          </h2>
          <p className="text-xs mt-1" style={{ color: 'var(--sg-text-muted)' }}>
            {t('licensePage.subtitle')}
          </p>
        </div>
        {status && (
          <div className="flex items-center gap-2 text-xs font-bold">
            {status.active ? (
              <span className="inline-flex items-center gap-1" style={{ color: '#059669' }}>
                <ShieldCheck className="w-4 h-4" />
                {status.serial_number} ({status.license_type})
              </span>
            ) : (
              <span className="inline-flex items-center gap-1" style={{ color: '#d97706' }}>
                <ShieldAlert className="w-4 h-4" />
                {status.reason}
              </span>
            )}
            <span className="sg-num">
              · {t('licensePage.slots')}: {status.occupied_slots} / {status.max_devices}
            </span>
          </div>
        )}
      </div>

      {status?.activated && (
        <div className="sg-surface-muted rounded-xl p-3 text-xs grid grid-cols-1 sm:grid-cols-3 gap-2">
          <div>
            <strong>{t('licensePage.business')}:</strong> {status.business_name} ({status.customer_name})
          </div>
          <div>
            <strong>{t('licensePage.expires')}:</strong>{' '}
            {status.expires_at ? formatAlgiersDate(status.expires_at, 'DD/MM/YYYY') : t('licensePage.lifetime')}
          </div>
          <div>
            <strong>{t('licensePage.slots')}:</strong> {status.occupied_slots} / {status.max_devices}
          </div>
        </div>
      )}

      {canManage && (
        <form onSubmit={handleActivate} className="space-y-2">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <input
              className="sg-input"
              value={serverName}
              onChange={(e) => setServerName(e.target.value)}
              placeholder={t('licensePage.serverName')}
            />
            <input
              type="file"
              accept=".sglic,.json"
              className="sg-input"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void f.text().then(setSglicText);
              }}
            />
          </div>
          <textarea
            dir="ltr"
            rows={2}
            className="sg-input font-mono text-xs"
            value={sglicText}
            onChange={(e) => setSglicText(e.target.value)}
            placeholder={t('licensePage.pasteSglic')}
          />
          <button type="submit" disabled={busy || !sglicText.trim()} className="sg-btn-primary cursor-pointer">
            {t('licensePage.activateBtn')}
          </button>
        </form>
      )}

      {feedback && (
        <div className="text-xs font-bold" style={{ color: feedback.type === 'ok' ? '#059669' : '#dc2626' }}>
          {feedback.text}
        </div>
      )}

      {status && status.devices.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr style={{ backgroundColor: 'var(--sg-surface-muted)', color: 'var(--sg-text-muted)' }}>
                <th className="text-start px-3 py-2">{t('licensePage.colDevice')}</th>
                <th className="text-start px-3 py-2">{t('licensePage.colRole')}</th>
                <th className="text-start px-3 py-2">{t('licensePage.colTransport')}</th>
                <th className="text-start px-3 py-2">{t('licensePage.colStatus')}</th>
                <th className="text-start px-3 py-2">{t('licensePage.colActions')}</th>
              </tr>
            </thead>
            <tbody>
              {status.devices.map((d) => (
                <tr key={d.device_id} className="border-t" style={{ borderColor: 'var(--sg-border)' }}>
                  <td className="px-3 py-2">
                    <div className="font-bold">{d.device_name}</div>
                    <div className="font-mono opacity-70">{d.device_id}</div>
                  </td>
                  <td className="px-3 py-2 font-mono">{d.role}</td>
                  <td className="px-3 py-2 font-mono">{d.transport}</td>
                  <td className="px-3 py-2 font-bold">{d.status}</td>
                  <td className="px-3 py-2">
                    {canManage && d.role !== 'SERVER' && (
                      <div className="flex gap-1.5">
                        {d.status === 'authorized' && (
                          <button type="button" onClick={() => void handleRevoke(d.device_id)} className="sg-btn-secondary inline-flex items-center gap-1 cursor-pointer">
                            <Ban className="w-3.5 h-3.5" />
                            {t('licensePage.revoke')}
                          </button>
                        )}
                        <button type="button" onClick={() => void handleRemove(d.device_id)} className="sg-btn-secondary inline-flex items-center gap-1 cursor-pointer">
                          <Trash2 className="w-3.5 h-3.5" />
                          {t('licensePage.remove')}
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
};
