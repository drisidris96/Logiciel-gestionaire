import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import { useI18n } from '../i18n';
import { formatDzd } from '../lib/format';
import { fromCents, toCents } from '../lib/pos';
import {
  cashTransactionApi,
  closeCashSessionApi,
  fetchCashRegisters,
  fetchCashSessions,
  fetchDailyReport,
  openCashSessionApi,
} from '../lib/posApi';
import type { OrganizationSettings, UserProfile } from '../types';
import type { CashSessionRecord, DailyReport, PosRegister } from '../types/pos';

interface Props {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

export const CashRegisterPage: React.FC<Props> = ({ orgSettings }) => {
  const { t, language } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = (v: string) => formatDzd(v, language, nf, sym);

  const [registers, setRegisters] = useState<PosRegister[]>([]);
  const [sessions, setSessions] = useState<CashSessionRecord[]>([]);
  const [report, setReport] = useState<DailyReport | null>(null);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [opening, setOpening] = useState('0');
  const [txType, setTxType] = useState<'inflow' | 'outflow'>('inflow');
  const [txAmount, setTxAmount] = useState('');
  const [txDesc, setTxDesc] = useState('');
  const [counted, setCounted] = useState('');

  const load = useCallback(async () => {
    try {
      const [r, s, d] = await Promise.all([fetchCashRegisters(), fetchCashSessions(), fetchDailyReport()]);
      setRegisters(r);
      setSessions(s);
      setReport(d);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const active = sessions.find((s) => s.status === 'open') || null;

  const run = async (fn: () => Promise<unknown>, okText?: string) => {
    try {
      await fn();
      if (okText) setBanner({ type: 'ok', text: okText });
      await load();
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  };

  return (
    <div className="space-y-4" id="cash-page">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold">{t('cashPage.title')}</h1>
          <p className="text-sm opacity-70">{t('cashPage.subtitle')}</p>
        </div>
        <button id="cash-reload" className="sg-btn-secondary flex items-center gap-1" onClick={() => void load()}>
          <RefreshCw size={14} /> {t('cashPage.reload')}
        </button>
      </div>
      {banner && (
        <div id="cash-banner" className={`sg-card p-3 text-sm ${banner.type === 'ok' ? 'text-emerald-700' : 'text-red-600'}`}>{banner.text}</div>
      )}

      <div className="sg-card p-3 space-y-2">
        <h2 className="font-semibold">{t('cashPage.registers')}</h2>
        {registers.map((r) => (
          <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 text-sm border rounded-lg p-2" style={{ borderColor: 'var(--sg-border, #e5e7eb)' }}>
            <span className="font-medium">{r.name} <span className="opacity-60 sg-num" dir="ltr">{r.code}</span></span>
            <span className="sg-badge">
              {r.open_session_id ? `${t('cashPage.openStatus')} — ${r.open_session_user_name ?? ''}` : t('cashPage.noOpen')}
            </span>
            {!r.open_session_id && !active && (
              <span className="flex items-center gap-1.5">
                <input id={`cash-opening-${r.code}`} className="sg-input !w-32 text-end" inputMode="decimal" value={opening} onChange={(e) => setOpening(e.target.value)} aria-label={t('cashPage.openingBalance')} />
                <button id={`cash-open-${r.code}`} className="sg-btn-primary whitespace-nowrap" onClick={() => void run(() => openCashSessionApi(r.id, opening || '0'))}>{t('cashPage.openSession')}</button>
              </span>
            )}
          </div>
        ))}
      </div>

      {active && (
        <div className="sg-card p-3 space-y-3" id="cash-active">
          <h2 className="font-semibold">{t('cashPage.currentSession')} — {active.register_name}</h2>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">
            <Stat label={t('cashPage.openingBalance')} value={money(active.opening_balance)} />
            <Stat label={t('cashPage.salesCash')} value={money(active.total_sales_cash)} />
            <Stat label={t('cashPage.inflows')} value={money(active.total_inflows)} />
            <Stat label={t('cashPage.outflows')} value={money(active.total_outflows)} />
          </div>
          <div id="cash-expected" className="text-lg font-bold">{t('cashPage.expected')}: <span className="sg-num">{money(active.expected_closing_balance)}</span></div>

          <div className="grid gap-2 md:grid-cols-[auto_1fr_1fr_auto] items-end">
            <select id="cash-tx-type" className="sg-input" value={txType} onChange={(e) => setTxType(e.target.value as 'inflow' | 'outflow')}>
              <option value="inflow">{t('cashPage.deposit')}</option>
              <option value="outflow">{t('cashPage.withdraw')}</option>
            </select>
            <input id="cash-tx-amount" className="sg-input" inputMode="decimal" placeholder={t('cashPage.amount')} value={txAmount} onChange={(e) => setTxAmount(e.target.value)} />
            <input id="cash-tx-desc" className="sg-input" placeholder={t('cashPage.description')} value={txDesc} onChange={(e) => setTxDesc(e.target.value)} />
            <button id="cash-tx-submit" className="sg-btn-primary" disabled={!txAmount || txDesc.trim().length < 2}
              onClick={() => void run(async () => { await cashTransactionApi(active.id, txType, txAmount, txDesc); setTxAmount(''); setTxDesc(''); })}>
              {t('cashPage.submit')}
            </button>
          </div>

          <div className="flex flex-wrap items-end gap-3 border-t pt-3" style={{ borderColor: 'var(--sg-border, #e5e7eb)' }}>
            <label className="text-sm">{t('cashPage.counted')}
              <input id="cash-counted" className="sg-input !w-44 block mt-1 text-end" inputMode="decimal" value={counted} onChange={(e) => setCounted(e.target.value)} />
            </label>
            {counted !== '' && (
              <span id="cash-diff-preview" className="text-sm pb-2">{t('cashPage.difference')}: <span className="sg-num font-semibold">{money(fromCents(toCents(counted) - toCents(active.expected_closing_balance)))}</span></span>
            )}
            <button id="cash-close" className="sg-btn-primary" disabled={counted === ''} onClick={() => void run(() => closeCashSessionApi(active.id, counted), t('cashPage.closedOk')).then(() => setCounted(''))}>
              {t('cashPage.closeSession')}
            </button>
          </div>

          <div>
            <h3 className="font-semibold text-sm mb-1">{t('cashPage.ledger')}</h3>
            <div className="text-xs space-y-1" id="cash-ledger">
              {active.transactions.map((x) => (
                <div key={x.id} className="flex justify-between gap-2">
                  <span>{x.transaction_type}</span>
                  <span className="opacity-70 truncate">{x.description}</span>
                  <span className="sg-num">{money(x.amount)}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {report && (
        <div className="sg-card p-3 space-y-2" id="cash-report">
          <h2 className="font-semibold">{t('cashPage.dailyReport')} — <span className="sg-num">{report.report_date}</span></h2>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-sm">
            <Stat label={t('cashPage.salesCount')} value={String(report.total_sales_count)} />
            <Stat label={t('cashPage.gross')} value={money(report.gross_sales_total)} />
            <Stat label={t('cashPage.collected')} value={money(report.total_collected)} />
            <Stat label={t('cashPage.creditDue')} value={money(report.total_credit_due)} />
            <Stat label={t('cashPage.returned')} value={String(report.returned_count)} />
            <Stat label={t('cashPage.cancelled')} value={String(report.cancelled_count)} />
          </div>
          <h3 className="text-sm font-semibold">{t('cashPage.byMethod')}</h3>
          {report.payment_breakdown.map((p) => (
            <div key={p.payment_method} className="flex justify-between text-sm">
              <span>{t(`pos.method_${p.payment_method}`)} ({p.transaction_count})</span>
              <span className="sg-num">{money(p.total_amount)}</span>
            </div>
          ))}
        </div>
      )}

      <div className="sg-card p-3 space-y-1" id="cash-history">
        <h2 className="font-semibold">{t('cashPage.history')}</h2>
        {sessions.length === 0 && <p className="text-sm opacity-60">{t('cashPage.noSessions')}</p>}
        {sessions.map((s) => (
          <div key={s.id} className="flex flex-wrap justify-between gap-2 text-sm">
            <span>{s.register_name} · {s.cashier_name}</span>
            <span className="sg-badge">{s.status === 'open' ? t('cashPage.openStatus') : t('cashPage.closedSession')}</span>
            <span className="sg-num">{money(s.expected_closing_balance)}</span>
            {s.difference_amount !== null && <span className="sg-num">{t('cashPage.difference')}: {money(s.difference_amount)}</span>}
          </div>
        ))}
      </div>
    </div>
  );
};

const Stat: React.FC<{ label: string; value: string }> = ({ label, value }) => (
  <div className="border rounded-lg p-2" style={{ borderColor: 'var(--sg-border, #e5e7eb)' }}>
    <div className="text-xs opacity-60">{label}</div>
    <div className="sg-num font-semibold">{value}</div>
  </div>
);
