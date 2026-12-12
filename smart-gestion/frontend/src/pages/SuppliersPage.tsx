import React, { useCallback, useEffect, useState } from 'react';
import { FileDown, FileText, Plus, Search, Truck, Wallet, X } from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchBranches } from '../lib/api';
import { formatAlgiersDate, formatDzd } from '../lib/format';
import {
  createSupplierApi,
  downloadSupplierStatementPdf,
  fetchSuppliers,
  fetchSupplierStatement,
  recordSupplierPaymentApi,
  updateSupplierApi,
} from '../lib/supplyChainApi';
import type { BranchDetail, OrganizationSettings, UserProfile } from '../types';
import type { PaymentMethod } from '../types/pos';
import type {
  SupplierRecord,
  SuppliersSummary,
  SupplierStatement,
} from '../types/supplyChain';

interface SuppliersPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

const METHODS: PaymentMethod[] = ['cash', 'bank_transfer', 'ccp', 'card', 'check'];

export const SuppliersPage: React.FC<SuppliersPageProps> = ({ orgSettings }) => {
  const { t, language, pickLocalized } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const df = orgSettings?.date_format || 'DD/MM/YYYY';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);

  const [suppliers, setSuppliers] = useState<SupplierRecord[]>([]);
  const [summary, setSummary] = useState<SuppliersSummary | null>(null);
  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [search, setSearch] = useState('');
  const [onlyDebt, setOnlyDebt] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Add / Edit modal state
  const [editing, setEditing] = useState<SupplierRecord | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [companyName, setCompanyName] = useState('');
  const [contactName, setContactName] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [taxId, setTaxId] = useState('');
  const [address, setAddress] = useState('');
  const [openingBalance, setOpeningBalance] = useState('0');
  const [notes, setNotes] = useState('');
  const [isArchived, setIsArchived] = useState(false);
  const [saving, setSaving] = useState(false);

  // Payment modal state
  const [paySupplier, setPaySupplier] = useState<SupplierRecord | null>(null);
  const [payBranchId, setPayBranchId] = useState('');
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState<PaymentMethod>('bank_transfer');
  const [payNote, setPayNote] = useState('');

  // Statement modal state
  const [statement, setStatement] = useState<SupplierStatement | null>(null);

  const loadSuppliers = useCallback(async () => {
    try {
      const res = await fetchSuppliers({
        search: search.trim() || undefined,
        include_archived: showArchived,
        only_with_debt: onlyDebt,
      });
      setSuppliers(res.suppliers);
      setSummary(res.summary);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, [onlyDebt, search, showArchived]);

  useEffect(() => {
    void loadSuppliers();
  }, [loadSuppliers]);

  useEffect(() => {
    void fetchBranches()
      .then((brs) => {
        setBranches(brs);
        if (brs[0]) setPayBranchId(brs[0].id);
      })
      .catch(() => {});
  }, []);

  const openCreate = () => {
    setEditing(null);
    setCompanyName('');
    setContactName('');
    setPhone('');
    setEmail('');
    setTaxId('');
    setAddress('');
    setOpeningBalance('0');
    setNotes('');
    setIsArchived(false);
    setShowForm(true);
  };

  const openEdit = (s: SupplierRecord) => {
    setEditing(s);
    setCompanyName(s.company_name);
    setContactName(s.contact_name || '');
    setPhone(s.phone || '');
    setEmail(s.email || '');
    setTaxId(s.tax_id || '');
    setAddress(s.address || '');
    setOpeningBalance(s.opening_balance);
    setNotes(s.notes || '');
    setIsArchived(s.is_archived);
    setShowForm(true);
  };

  const submitSupplier = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setBanner(null);
    try {
      if (editing) {
        await updateSupplierApi(editing.id, {
          company_name: companyName,
          contact_name: contactName || null,
          phone: phone || null,
          email: email || null,
          tax_id: taxId || null,
          address: address || null,
          notes: notes || null,
          is_archived: isArchived,
        });
      } else {
        await createSupplierApi({
          company_name: companyName,
          contact_name: contactName || null,
          phone: phone || null,
          email: email || null,
          tax_id: taxId || null,
          address: address || null,
          opening_balance: openingBalance || '0',
          notes: notes || null,
        });
      }
      setShowForm(false);
      setBanner({ type: 'ok', text: t('suppliersPage.savedOk') });
      await loadSuppliers();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const submitPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!paySupplier || !payBranchId) return;
    setSaving(true);
    setBanner(null);
    try {
      await recordSupplierPaymentApi(paySupplier.id, {
        branch_id: payBranchId,
        amount: payAmount,
        payment_method: payMethod,
        reference_note: payNote || null,
      });
      setPaySupplier(null);
      setPayAmount('');
      setPayNote('');
      setBanner({ type: 'ok', text: t('suppliersPage.paymentSaved') });
      await loadSuppliers();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const openStatement = async (s: SupplierRecord) => {
    try {
      const st = await fetchSupplierStatement(s.id);
      setStatement(st);
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    }
  };

  return (
    <div className="space-y-4" id="suppliers-page">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Truck size={20} /> {t('suppliersPage.title')}
          </h1>
          <p className="text-sm opacity-70">{t('suppliersPage.subtitle')}</p>
        </div>
        <button id="suppliers-add-btn" className="sg-btn-primary" onClick={openCreate}>
          <Plus size={16} /> {t('suppliersPage.addSupplier')}
        </button>
      </div>

      {banner && (
        <div
          id="suppliers-banner"
          className={`sg-card p-3 text-sm ${banner.type === 'ok' ? 'text-emerald-700' : 'text-red-600'}`}
        >
          {banner.text}
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Kpi label={t('suppliersPage.totalSuppliers')} value={String(summary.total_suppliers)} />
          <Kpi label={t('suppliersPage.activeSuppliers')} value={String(summary.active_suppliers)} />
          <Kpi label={t('suppliersPage.withDebt')} value={String(summary.suppliers_with_debt)} />
          <Kpi label={t('suppliersPage.totalPayable')} value={money(summary.total_payable_debt)} highlight />
        </div>
      )}

      <div className="sg-card p-3 space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search size={16} className="pointer-events-none absolute top-1/2 -translate-y-1/2 start-3 opacity-50" />
            <input
              id="suppliers-search"
              className="sg-input w-full !ps-10"
              placeholder={t('suppliersPage.searchPlaceholder')}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <label className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap">
            <input
              id="suppliers-only-debt"
              type="checkbox"
              checked={onlyDebt}
              onChange={(e) => setOnlyDebt(e.target.checked)}
            />
            {t('suppliersPage.onlyWithDebt')}
          </label>
          <label className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap">
            <input
              id="suppliers-show-archived"
              type="checkbox"
              checked={showArchived}
              onChange={(e) => setShowArchived(e.target.checked)}
            />
            {t('suppliersPage.showArchived')}
          </label>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr className="border-b text-xs opacity-70" style={{ borderColor: 'var(--sg-border)' }}>
                <th className="text-start py-2 px-2">{t('suppliersPage.companyName')}</th>
                <th className="text-start py-2 px-2">{t('suppliersPage.phone')}</th>
                <th className="text-end py-2 px-2">{t('suppliersPage.purchased')}</th>
                <th className="text-end py-2 px-2">{t('suppliersPage.paid')}</th>
                <th className="text-end py-2 px-2">{t('suppliersPage.currentBalance')}</th>
                <th className="text-end py-2 px-2">{t('suppliersPage.actions')}</th>
              </tr>
            </thead>
            <tbody>
              {suppliers.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-6 text-center opacity-60">
                    {t('suppliersPage.noSuppliers')}
                  </td>
                </tr>
              ) : (
                suppliers.map((s) => (
                  <tr
                    key={s.id}
                    className="border-b hover:bg-black/[0.02]"
                    style={{ borderColor: 'var(--sg-border)' }}
                  >
                    <td className="py-2 px-2">
                      <div className="font-semibold">{s.company_name}</div>
                      <div className="text-xs opacity-65 flex items-center gap-1.5">
                        <span className="sg-num" dir="ltr">{s.code}</span>
                        {s.contact_name && <span>· {s.contact_name}</span>}
                        {s.is_archived && <span className="sg-badge">{t('suppliersPage.archived')}</span>}
                      </div>
                    </td>
                    <td className="py-2 px-2 sg-num text-xs" dir="ltr">{s.phone || '—'}</td>
                    <td className="py-2 px-2 text-end sg-num whitespace-nowrap">{money(s.total_purchased)}</td>
                    <td className="py-2 px-2 text-end sg-num whitespace-nowrap">{money(s.total_paid)}</td>
                    <td className="py-2 px-2 text-end sg-num font-bold whitespace-nowrap">
                      {money(s.current_balance)}
                    </td>
                    <td className="py-2 px-2">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          id={`sup-pay-${s.code}`}
                          className="sg-btn-secondary text-xs px-2 py-1"
                          onClick={() => {
                            setPaySupplier(s);
                            setPayAmount(Number(s.current_balance) > 0 ? s.current_balance : '');
                          }}
                        >
                          <Wallet size={12} /> {t('suppliersPage.payBtn')}
                        </button>
                        <button
                          id={`sup-stmt-${s.code}`}
                          className="sg-btn-secondary text-xs px-2 py-1"
                          onClick={() => void openStatement(s)}
                        >
                          <FileText size={12} /> {t('suppliersPage.statementBtn')}
                        </button>
                        <button
                          id={`sup-edit-${s.code}`}
                          className="sg-btn-secondary text-xs px-2 py-1"
                          onClick={() => openEdit(s)}
                        >
                          {t('suppliersPage.editBtn')}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {showForm && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <form
            id="supplier-form-modal"
            onSubmit={(e) => void submitSupplier(e)}
            className="sg-card w-full max-w-lg p-4 space-y-3 max-h-[90vh] overflow-y-auto"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-bold">
                {editing ? t('suppliersPage.editSupplier') : t('suppliersPage.addSupplier')}
              </h2>
              <button type="button" onClick={() => setShowForm(false)}><X size={18} /></button>
            </div>
            <label className="block text-sm">
              {t('suppliersPage.companyName')} *
              <input
                id="sup-company-name"
                required
                className="sg-input mt-1"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
              />
            </label>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <label className="block text-sm">
                {t('suppliersPage.contactName')}
                <input
                  id="sup-contact-name"
                  className="sg-input mt-1"
                  value={contactName}
                  onChange={(e) => setContactName(e.target.value)}
                />
              </label>
              <label className="block text-sm">
                {t('suppliersPage.phone')}
                <input
                  id="sup-phone"
                  className="sg-input mt-1"
                  value={phone}
                  onChange={(e) => setPhone(e.target.value)}
                />
              </label>
              <label className="block text-sm">
                {t('suppliersPage.email')}
                <input
                  id="sup-email"
                  className="sg-input mt-1"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </label>
              <label className="block text-sm">
                {t('suppliersPage.taxId')}
                <input
                  id="sup-tax-id"
                  className="sg-input mt-1"
                  value={taxId}
                  onChange={(e) => setTaxId(e.target.value)}
                />
              </label>
            </div>
            {!editing && (
              <label className="block text-sm">
                {t('suppliersPage.openingBalance')}
                <input
                  id="sup-opening-balance"
                  inputMode="decimal"
                  className="sg-input mt-1 text-end"
                  value={openingBalance}
                  onChange={(e) => setOpeningBalance(e.target.value)}
                />
              </label>
            )}
            <label className="block text-sm">
              {t('suppliersPage.address')}
              <input
                id="sup-address"
                className="sg-input mt-1"
                value={address}
                onChange={(e) => setAddress(e.target.value)}
              />
            </label>
            <label className="block text-sm">
              {t('suppliersPage.notes')}
              <input
                id="sup-notes"
                className="sg-input mt-1"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </label>
            {editing && (
              <label className="inline-flex items-center gap-2 text-sm">
                <input
                  id="sup-archived-toggle"
                  type="checkbox"
                  checked={isArchived}
                  onChange={(e) => setIsArchived(e.target.checked)}
                />
                {t('suppliersPage.archived')}
              </label>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" className="sg-btn-secondary" onClick={() => setShowForm(false)}>
                {t('suppliersPage.cancel')}
              </button>
              <button id="sup-save-btn" type="submit" disabled={saving} className="sg-btn-primary">
                {t('suppliersPage.save')}
              </button>
            </div>
          </form>
        </div>
      )}

      {paySupplier && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <form
            id="supplier-payment-modal"
            onSubmit={(e) => void submitPayment(e)}
            className="sg-card w-full max-w-md p-4 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-bold">{t('suppliersPage.paymentModalTitle')} — {paySupplier.company_name}</h2>
              <button type="button" onClick={() => setPaySupplier(null)}><X size={18} /></button>
            </div>
            <div className="text-xs opacity-75">
              {t('suppliersPage.currentBalance')}: <span className="sg-num font-bold">{money(paySupplier.current_balance)}</span>
            </div>
            <label className="block text-sm">
              {t('suppliersPage.branch')}
              <select
                id="sup-pay-branch"
                className="sg-input mt-1"
                value={payBranchId}
                onChange={(e) => setPayBranchId(e.target.value)}
              >
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>{pickLocalized(b)}</option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              {t('suppliersPage.amount')} *
              <input
                id="sup-pay-amount"
                required
                inputMode="decimal"
                className="sg-input mt-1 text-end"
                value={payAmount}
                onChange={(e) => setPayAmount(e.target.value)}
              />
            </label>
            <label className="block text-sm">
              {t('suppliersPage.method')}
              <select
                id="sup-pay-method"
                className="sg-input mt-1"
                value={payMethod}
                onChange={(e) => setPayMethod(e.target.value as PaymentMethod)}
              >
                {METHODS.map((m) => (
                  <option key={m} value={m}>{t(`pos.method_${m}`)}</option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              {t('suppliersPage.refNote')}
              <input
                id="sup-pay-note"
                className="sg-input mt-1"
                value={payNote}
                onChange={(e) => setPayNote(e.target.value)}
              />
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" className="sg-btn-secondary" onClick={() => setPaySupplier(null)}>
                {t('suppliersPage.cancel')}
              </button>
              <button id="sup-pay-submit" type="submit" disabled={saving || !payAmount} className="sg-btn-primary">
                {t('suppliersPage.save')}
              </button>
            </div>
          </form>
        </div>
      )}

      {statement && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <div id="supplier-statement-modal" className="sg-card w-full max-w-3xl p-4 space-y-3 max-h-[90vh] overflow-y-auto">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-bold">{t('suppliersPage.statementTitle')} — {statement.supplier.company_name}</h2>
                <div className="text-xs opacity-70 sg-num" dir="ltr">{statement.supplier.code}</div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  id="sup-stmt-pdf-btn"
                  className="sg-btn-secondary text-xs"
                  onClick={() =>
                    void downloadSupplierStatementPdf(
                      statement.supplier.code,
                      statement.supplier.id,
                      language
                    ).catch((e: Error) => setBanner({ type: 'err', text: e.message }))
                  }
                >
                  <FileDown size={14} /> {t('suppliersPage.exportPdf')}
                </button>
                <button id="sup-stmt-close" onClick={() => setStatement(null)}><X size={18} /></button>
              </div>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <Kpi label={t('suppliersPage.openingBalance')} value={money(statement.opening_balance)} />
              <Kpi label={t('suppliersPage.debit')} value={money(statement.total_debit)} />
              <Kpi label={t('suppliersPage.credit')} value={money(statement.total_credit)} />
              <Kpi label={t('suppliersPage.closingBalance')} value={money(statement.closing_balance)} highlight />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b opacity-70" style={{ borderColor: 'var(--sg-border)' }}>
                    <th className="text-start py-2 px-2">{t('suppliersPage.date')}</th>
                    <th className="text-start py-2 px-2">{t('suppliersPage.ref')}</th>
                    <th className="text-start py-2 px-2">{t('suppliersPage.desc')}</th>
                    <th className="text-end py-2 px-2">{t('suppliersPage.debit')}</th>
                    <th className="text-end py-2 px-2">{t('suppliersPage.credit')}</th>
                    <th className="text-end py-2 px-2">{t('suppliersPage.running')}</th>
                  </tr>
                </thead>
                <tbody>
                  {statement.entries.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="py-4 text-center opacity-60">{t('suppliersPage.noEntries')}</td>
                    </tr>
                  ) : (
                    statement.entries.map((en, idx) => (
                      <tr key={idx} className="border-b" style={{ borderColor: 'var(--sg-border)' }}>
                        <td className="py-1.5 px-2 sg-num whitespace-nowrap">{formatAlgiersDate(en.entry_date, df)}</td>
                        <td className="py-1.5 px-2 sg-num whitespace-nowrap" dir="ltr">{en.reference}</td>
                        <td className="py-1.5 px-2">{en.description}</td>
                        <td className="py-1.5 px-2 text-end sg-num whitespace-nowrap">{money(en.debit_amount)}</td>
                        <td className="py-1.5 px-2 text-end sg-num whitespace-nowrap">{money(en.credit_amount)}</td>
                        <td className="py-1.5 px-2 text-end sg-num font-semibold whitespace-nowrap">{money(en.running_balance)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

const Kpi: React.FC<{ label: string; value: string; highlight?: boolean }> = ({ label, value, highlight }) => (
  <div className="sg-card p-3">
    <div className="text-xs opacity-65">{label}</div>
    <div className={`sg-num text-base font-bold mt-0.5 whitespace-nowrap ${highlight ? 'text-teal-700' : ''}`}>
      {value}
    </div>
  </div>
);
