import React, { useCallback, useEffect, useState } from 'react';
import { Eye, EyeOff, FileDown, Plane, Plus, Search, Wallet, X } from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchBranches } from '../lib/api';
import { fetchCustomers } from '../lib/financeApi';
import { formatAlgiersDate, formatDzd } from '../lib/format';
import {
  createTravelFileApi,
  downloadTravelVoucherPdf,
  fetchTravelFiles,
  recordTravelPaymentApi,
  updateTravelFileApi,
} from '../lib/operationsApi';
import type { BranchDetail, OrganizationSettings, UserProfile } from '../types';
import type { CustomerRecord } from '../types/finance';
import type {
  TravelFileRecord,
  TravelPackageType,
  TravelReservationStatus,
  TravelSummaryStats,
  VisaStatus,
} from '../types/operations';
import type { PaymentMethod } from '../types/pos';

interface TravelAgencyPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

export const PACKAGE_TYPES: TravelPackageType[] = [
  'flight',
  'hotel',
  'visa',
  'umrah',
  'hajj',
  'custom_tour',
];
export const RESERVATION_STATUSES: TravelReservationStatus[] = [
  'pending',
  'confirmed',
  'ticketed',
  'completed',
  'cancelled',
];
export const VISA_STATUSES: VisaStatus[] = [
  'not_required',
  'preparing',
  'submitted',
  'approved',
  'rejected',
];
const METHODS: PaymentMethod[] = ['cash', 'ccp', 'bank_transfer', 'card', 'check'];

interface FormState {
  branch_id: string;
  customer_id: string;
  package_type: TravelPackageType;
  destination: string;
  passport_number: string;
  visa_status: VisaStatus;
  departure_date: string;
  return_date: string;
  ticket_price: string;
  service_charge: string;
  initial_payment: string;
  payment_method: PaymentMethod;
  reservation_status: TravelReservationStatus;
  restricted_notes: string;
}

const emptyForm = (branchId: string): FormState => ({
  branch_id: branchId,
  customer_id: '',
  package_type: 'flight',
  destination: '',
  passport_number: '',
  visa_status: 'not_required',
  departure_date: '',
  return_date: '',
  ticket_price: '0.00',
  service_charge: '0.00',
  initial_payment: '0.00',
  payment_method: 'cash',
  reservation_status: 'pending',
  restricted_notes: '',
});

export const TravelAgencyPage: React.FC<TravelAgencyPageProps> = ({ user, orgSettings }) => {
  const { t, language, pickLocalized } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);
  const df = orgSettings?.date_format || 'DD/MM/YYYY';

  const [files, setFiles] = useState<TravelFileRecord[]>([]);
  const [summary, setSummary] = useState<TravelSummaryStats | null>(null);
  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [customers, setCustomers] = useState<CustomerRecord[]>([]);
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [reveal, setReveal] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<TravelFileRecord | null>(null);
  const [form, setForm] = useState<FormState>(emptyForm(''));
  const [saving, setSaving] = useState(false);

  const [payFile, setPayFile] = useState<TravelFileRecord | null>(null);
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState<PaymentMethod>('cash');
  const [payNote, setPayNote] = useState('');

  const canReveal = user.is_superuser || user.permissions.includes('travel.manage');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchTravelFiles({
        search: search || undefined,
        package_type: typeFilter || undefined,
        reservation_status: statusFilter || undefined,
        reveal_sensitive: reveal,
      });
      setFiles(res.files);
      setSummary(res.summary);
    } catch (e) {
      setError(e instanceof Error ? e.message : t('travelPage.loadError'));
    } finally {
      setLoading(false);
    }
  }, [search, typeFilter, statusFilter, reveal, t]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    void (async () => {
      try {
        const [br, cu] = await Promise.all([fetchBranches(), fetchCustomers()]);
        setBranches(br);
        setCustomers(cu.customers);
      } catch {
        // lookups are optional until the user opens the form
      }
    })();
  }, []);

  const openCreate = () => {
    setEditing(null);
    setForm(emptyForm(user.default_branch_id || branches[0]?.id || ''));
    setShowForm(true);
  };

  const openEdit = (f: TravelFileRecord) => {
    if (f.passport_masked) {
      // Editing with a masked passport would erase the stored value.
      setError(t('travelPage.revealBeforeEdit'));
      return;
    }
    setEditing(f);
    setForm({
      branch_id: f.branch_id,
      customer_id: f.customer_id,
      package_type: f.package_type,
      destination: f.destination,
      passport_number: f.passport_number || '',
      visa_status: f.visa_status || 'not_required',
      departure_date: f.departure_date || '',
      return_date: f.return_date || '',
      ticket_price: f.ticket_price,
      service_charge: f.service_charge,
      initial_payment: '0.00',
      payment_method: 'cash',
      reservation_status: f.reservation_status,
      restricted_notes: f.restricted_notes || '',
    });
    setShowForm(true);
  };

  const submitForm = async (ev: React.FormEvent) => {
    ev.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (editing) {
        await updateTravelFileApi(editing.id, {
          package_type: form.package_type,
          destination: form.destination,
          passport_number: form.passport_number || null,
          visa_status: form.visa_status,
          departure_date: form.departure_date || null,
          return_date: form.return_date || null,
          ticket_price: form.ticket_price,
          service_charge: form.service_charge,
          reservation_status: form.reservation_status,
          restricted_notes: form.restricted_notes || null,
        });
      } else {
        await createTravelFileApi({
          branch_id: form.branch_id,
          customer_id: form.customer_id,
          package_type: form.package_type,
          destination: form.destination,
          passport_number: form.passport_number || null,
          visa_status: form.visa_status,
          departure_date: form.departure_date || null,
          return_date: form.return_date || null,
          ticket_price: form.ticket_price,
          service_charge: form.service_charge,
          initial_payment: form.initial_payment,
          payment_method: form.payment_method,
          reservation_status: form.reservation_status,
          restricted_notes: form.restricted_notes || null,
        });
      }
      setShowForm(false);
      setNotice(t('travelPage.saved'));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t('travelPage.saveError'));
    } finally {
      setSaving(false);
    }
  };

  const submitPayment = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!payFile) return;
    setSaving(true);
    setError(null);
    try {
      await recordTravelPaymentApi(payFile.id, {
        amount: payAmount,
        payment_method: payMethod,
        reference_note: payNote || null,
      });
      setPayFile(null);
      setNotice(t('travelPage.paymentSaved'));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : t('travelPage.saveError'));
    } finally {
      setSaving(false);
    }
  };

  const set = <K extends keyof FormState>(k: K, v: FormState[K]) =>
    setForm((p) => ({ ...p, [k]: v }));

  const total = (Number(form.ticket_price) || 0) + (Number(form.service_charge) || 0);

  return (
    <div className="space-y-5" id="travel-agency-page">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Plane className="w-6 h-6" style={{ color: 'var(--sg-brand)' }} />
          <div>
            <h1 className="text-xl font-extrabold">{t('travelPage.title')}</h1>
            <p className="text-sm" style={{ color: 'var(--sg-text-secondary)' }}>
              {t('travelPage.subtitle')}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {canReveal && (
            <button
              id="travel-reveal-toggle"
              type="button"
              className="sg-btn-secondary inline-flex items-center gap-2 cursor-pointer"
              onClick={() => setReveal((r) => !r)}
            >
              {reveal ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              {reveal ? t('travelPage.hideSensitive') : t('travelPage.revealSensitive')}
            </button>
          )}
          <button
            id="travel-create-btn"
            type="button"
            className="sg-btn-primary inline-flex items-center gap-2 cursor-pointer"
            onClick={openCreate}
          >
            <Plus className="w-4 h-4" />
            {t('travelPage.newFile')}
          </button>
        </div>
      </div>

      {error && (
        <div className="sg-card p-3 text-sm font-semibold" style={{ color: '#dc2626' }} role="alert">
          {error}
        </div>
      )}
      {notice && (
        <div
          className="sg-card p-3 text-sm font-semibold cursor-pointer"
          style={{ color: '#059669' }}
          onClick={() => setNotice(null)}
        >
          {notice}
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-6 gap-3" id="travel-kpis">
          {[
            ['totalFiles', String(summary.total_files)],
            ['activeFiles', String(summary.active_files)],
            ['umrahHajj', String(summary.umrah_hajj_count)],
            ['revenue', money(summary.total_revenue)],
            ['collected', money(summary.total_collected)],
            ['due', money(summary.total_due)],
          ].map(([k, v]) => (
            <div key={k} className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                {t(`travelPage.kpi_${k}`)}
              </div>
              <div className="text-lg font-extrabold sg-num mt-1 truncate">{v}</div>
            </div>
          ))}
        </div>
      )}

      <div className="sg-card p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search
            className="w-4 h-4 absolute top-1/2 -translate-y-1/2 start-3.5 pointer-events-none"
            style={{ color: 'var(--sg-text-muted)' }}
          />
          <input
            id="travel-search-input"
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('travelPage.searchPlaceholder')}
            className="sg-input !ps-10"
          />
        </div>
        <select
          id="travel-type-filter"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="sg-input !w-auto min-w-[150px]"
        >
          <option value="">{t('travelPage.allTypes')}</option>
          {PACKAGE_TYPES.map((p) => (
            <option key={p} value={p}>
              {t(`travelPage.type_${p}`)}
            </option>
          ))}
        </select>
        <select
          id="travel-status-filter"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="sg-input !w-auto min-w-[150px]"
        >
          <option value="">{t('travelPage.allStatuses')}</option>
          {RESERVATION_STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`travelPage.status_${s}`)}
            </option>
          ))}
        </select>
      </div>

      <div className="sg-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr
              className="text-xs uppercase"
              style={{ backgroundColor: 'var(--sg-surface-muted)', color: 'var(--sg-text-muted)' }}
            >
              {['fileNo', 'customer', 'type', 'destination', 'passport', 'departure', 'total', 'paid', 'due', 'status', 'actions'].map(
                (c) => (
                  <th key={c} className="text-start px-3 py-3">
                    {t(`travelPage.col_${c}`)}
                  </th>
                )
              )}
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={11} className="px-4 py-6 text-center">
                  {t('travelPage.loading')}
                </td>
              </tr>
            )}
            {!loading && files.length === 0 && (
              <tr>
                <td colSpan={11} className="px-4 py-6 text-center">
                  {t('travelPage.empty')}
                </td>
              </tr>
            )}
            {files.map((f) => {
              const cancelled = f.reservation_status === 'cancelled';
              return (
                <tr
                  key={f.id}
                  className="border-t"
                  style={{ borderColor: 'var(--sg-border)', opacity: cancelled ? 0.6 : 1 }}
                >
                  <td className="px-3 py-2.5 font-mono sg-num">{f.file_number}</td>
                  <td className="px-3 py-2.5">{f.customer_name}</td>
                  <td className="px-3 py-2.5">{t(`travelPage.type_${f.package_type}`)}</td>
                  <td className="px-3 py-2.5">{f.destination}</td>
                  <td className="px-3 py-2.5 font-mono" dir="ltr">
                    {f.passport_number || '—'}
                  </td>
                  <td className="px-3 py-2.5 sg-num">
                    {f.departure_date ? formatAlgiersDate(f.departure_date, df) : '—'}
                  </td>
                  <td className="px-3 py-2.5 sg-num">{money(f.total_amount)}</td>
                  <td className="px-3 py-2.5 sg-num">{money(f.paid_amount)}</td>
                  <td className="px-3 py-2.5 sg-num font-bold">{money(f.due_amount)}</td>
                  <td className="px-3 py-2.5">{t(`travelPage.status_${f.reservation_status}`)}</td>
                  <td className="px-3 py-2.5">
                    <div className="flex items-center gap-1.5">
                      {!cancelled && (
                        <button
                          type="button"
                          className="sg-btn-secondary cursor-pointer"
                          onClick={() => openEdit(f)}
                        >
                          {t('travelPage.edit')}
                        </button>
                      )}
                      {!cancelled && Number(f.due_amount) > 0 && (
                        <button
                          type="button"
                          title={t('travelPage.collect')}
                          className="sg-btn-secondary cursor-pointer"
                          onClick={() => {
                            setPayFile(f);
                            setPayAmount(f.due_amount);
                            setPayMethod('cash');
                            setPayNote('');
                          }}
                        >
                          <Wallet className="w-4 h-4" />
                        </button>
                      )}
                      <button
                        type="button"
                        title={t('travelPage.voucherPdf')}
                        className="sg-btn-secondary cursor-pointer"
                        onClick={() => void downloadTravelVoucherPdf(f.id, f.file_number, language)}
                      >
                        <FileDown className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {showForm && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form
            id="travel-form"
            onSubmit={submitForm}
            className="sg-card w-full max-w-2xl p-6 max-h-[90vh] overflow-y-auto space-y-3"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold">
                {editing ? t('travelPage.editTitle') : t('travelPage.createTitle')}
              </h2>
              <button type="button" className="cursor-pointer" onClick={() => setShowForm(false)}>
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {!editing && (
                <>
                  <label className="text-sm font-semibold">
                    {t('travelPage.branch')}
                    <select
                      required
                      className="sg-input"
                      value={form.branch_id}
                      onChange={(e) => set('branch_id', e.target.value)}
                    >
                      <option value="">—</option>
                      {branches.map((b) => (
                        <option key={b.id} value={b.id}>
                          {pickLocalized(b)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="text-sm font-semibold">
                    {t('travelPage.customer')}
                    <select
                      required
                      className="sg-input"
                      value={form.customer_id}
                      onChange={(e) => set('customer_id', e.target.value)}
                    >
                      <option value="">—</option>
                      {customers.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.full_name}
                        </option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              <label className="text-sm font-semibold">
                {t('travelPage.col_type')}
                <select
                  className="sg-input"
                  value={form.package_type}
                  onChange={(e) => set('package_type', e.target.value as TravelPackageType)}
                >
                  {PACKAGE_TYPES.map((p) => (
                    <option key={p} value={p}>
                      {t(`travelPage.type_${p}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">
                {t('travelPage.col_destination')}
                <input
                  required
                  className="sg-input"
                  value={form.destination}
                  onChange={(e) => set('destination', e.target.value)}
                />
              </label>
              <label className="text-sm font-semibold">
                {t('travelPage.col_passport')}
                <input
                  dir="ltr"
                  className="sg-input"
                  value={form.passport_number}
                  onChange={(e) => set('passport_number', e.target.value)}
                />
              </label>
              <label className="text-sm font-semibold">
                {t('travelPage.visaStatus')}
                <select
                  className="sg-input"
                  value={form.visa_status}
                  onChange={(e) => set('visa_status', e.target.value as VisaStatus)}
                >
                  {VISA_STATUSES.map((v) => (
                    <option key={v} value={v}>
                      {t(`travelPage.visa_${v}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="text-sm font-semibold">
                {t('travelPage.departureDate')}
                <input
                  type="date"
                  className="sg-input"
                  value={form.departure_date}
                  onChange={(e) => set('departure_date', e.target.value)}
                />
              </label>
              <label className="text-sm font-semibold">
                {t('travelPage.returnDate')}
                <input
                  type="date"
                  className="sg-input"
                  value={form.return_date}
                  onChange={(e) => set('return_date', e.target.value)}
                />
              </label>
              <label className="text-sm font-semibold">
                {t('travelPage.ticketPrice')}
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  className="sg-input"
                  value={form.ticket_price}
                  onChange={(e) => set('ticket_price', e.target.value)}
                />
              </label>
              <label className="text-sm font-semibold">
                {t('travelPage.serviceCharge')}
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  className="sg-input"
                  value={form.service_charge}
                  onChange={(e) => set('service_charge', e.target.value)}
                />
              </label>
              {!editing && (
                <>
                  <label className="text-sm font-semibold">
                    {t('travelPage.initialPayment')}
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      className="sg-input"
                      value={form.initial_payment}
                      onChange={(e) => set('initial_payment', e.target.value)}
                    />
                  </label>
                  <label className="text-sm font-semibold">
                    {t('travelPage.paymentMethod')}
                    <select
                      className="sg-input"
                      value={form.payment_method}
                      onChange={(e) => set('payment_method', e.target.value as PaymentMethod)}
                    >
                      {METHODS.map((m) => (
                        <option key={m} value={m}>
                          {t(`travelPage.method_${m}`)}
                        </option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              <label className="text-sm font-semibold">
                {t('travelPage.col_status')}
                <select
                  className="sg-input"
                  value={form.reservation_status}
                  onChange={(e) => set('reservation_status', e.target.value as TravelReservationStatus)}
                >
                  {RESERVATION_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {t(`travelPage.status_${s}`)}
                    </option>
                  ))}
                </select>
              </label>
              <div className="text-sm font-bold flex items-end sg-num">
                {t('travelPage.col_total')}: {money(total.toFixed(2))}
              </div>
            </div>
            <label className="text-sm font-semibold block">
              {t('travelPage.restrictedNotes')}
              <textarea
                className="sg-input"
                rows={2}
                value={form.restricted_notes}
                onChange={(e) => set('restricted_notes', e.target.value)}
              />
            </label>
            {form.reservation_status === 'cancelled' && editing && (
              <p className="text-sm font-semibold" style={{ color: '#d97706' }}>
                {t('travelPage.cancelWarning')}
              </p>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" className="sg-btn-secondary cursor-pointer" onClick={() => setShowForm(false)}>
                {t('travelPage.cancel')}
              </button>
              <button type="submit" disabled={saving} className="sg-btn-primary cursor-pointer">
                {t('travelPage.save')}
              </button>
            </div>
          </form>
        </div>
      )}

      {payFile && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <form
            id="travel-pay-form"
            onSubmit={submitPayment}
            className="sg-card w-full max-w-md p-6 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold">
                {t('travelPage.collect')} — {payFile.file_number}
              </h2>
              <button type="button" className="cursor-pointer" onClick={() => setPayFile(null)}>
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="text-sm sg-num">
              {t('travelPage.col_due')}: <strong>{money(payFile.due_amount)}</strong>
            </div>
            <label className="text-sm font-semibold block">
              {t('travelPage.amount')}
              <input
                required
                type="number"
                min="0.01"
                step="0.01"
                max={payFile.due_amount}
                className="sg-input"
                value={payAmount}
                onChange={(e) => setPayAmount(e.target.value)}
              />
            </label>
            <label className="text-sm font-semibold block">
              {t('travelPage.paymentMethod')}
              <select
                className="sg-input"
                value={payMethod}
                onChange={(e) => setPayMethod(e.target.value as PaymentMethod)}
              >
                {METHODS.map((m) => (
                  <option key={m} value={m}>
                    {t(`travelPage.method_${m}`)}
                  </option>
                ))}
              </select>
            </label>
            <label className="text-sm font-semibold block">
              {t('travelPage.note')}
              <input className="sg-input" value={payNote} onChange={(e) => setPayNote(e.target.value)} />
            </label>
            <div className="flex justify-end gap-2">
              <button type="button" className="sg-btn-secondary cursor-pointer" onClick={() => setPayFile(null)}>
                {t('travelPage.cancel')}
              </button>
              <button type="submit" disabled={saving} className="sg-btn-primary cursor-pointer">
                {t('travelPage.collect')}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export default TravelAgencyPage;
