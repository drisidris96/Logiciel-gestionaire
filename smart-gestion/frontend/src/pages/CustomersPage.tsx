import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileDown,
  FileSpreadsheet,
  FileText,
  Paperclip,
  Plus,
  Search,
  Upload,
  Users,
  Wallet,
  X,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchBranches } from '../lib/api';
import {
  createCustomerApi,
  downloadCustomerAttachmentFile,
  downloadCustomerStatementPdf,
  downloadCustomerStatementXlsx,
  downloadPaymentReceiptPdf,
  fetchCustomers,
  fetchCustomerStatement,
  recordCustomerPaymentApi,
  updateCustomerApi,
  uploadCustomerAttachmentApi,
} from '../lib/financeApi';
import { evaluateCustomerCredit } from '../lib/financeMath';
import { formatAlgiersDate, formatDzd } from '../lib/format';
import type { BranchDetail, OrganizationSettings, UserProfile } from '../types';
import type {
  CustomerCategory,
  CustomerRecord,
  CustomersSummaryStats,
  CustomerStatement,
} from '../types/finance';
import type { PaymentMethod } from '../types/pos';

interface CustomersPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

const CATEGORIES: CustomerCategory[] = ['regular', 'wholesale', 'vip', 'corporate'];
const METHODS: PaymentMethod[] = ['cash', 'ccp', 'bank_transfer', 'card', 'check'];

export const CustomersPage: React.FC<CustomersPageProps> = ({ orgSettings }) => {
  const { t, language, pickLocalized } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const df = orgSettings?.date_format || 'DD/MM/YYYY';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);

  const [customers, setCustomers] = useState<CustomerRecord[]>([]);
  const [summary, setSummary] = useState<CustomersSummaryStats | null>(null);
  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [onlyDebt, setOnlyDebt] = useState(false);
  const [showArchived, setShowArchived] = useState(false);
  const [banner, setBanner] = useState<{
    type: 'ok' | 'err';
    text: string;
    receiptPaymentId?: string;
  } | null>(null);

  // Create / Edit modal state
  const [editing, setEditing] = useState<CustomerRecord | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [code, setCode] = useState('');
  const [fullName, setFullName] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [nationalId, setNationalId] = useState('');
  const [category, setCategory] = useState<CustomerCategory>('regular');
  const [address, setAddress] = useState('');
  const [openingBalance, setOpeningBalance] = useState('0');
  const [creditLimit, setCreditLimit] = useState('50000');
  const [notes, setNotes] = useState('');
  const [isArchived, setIsArchived] = useState(false);
  const [saving, setSaving] = useState(false);

  // Payment modal state
  const [payCustomer, setPayCustomer] = useState<CustomerRecord | null>(null);
  const [payBranchId, setPayBranchId] = useState('');
  const [payAmount, setPayAmount] = useState('');
  const [payMethod, setPayMethod] = useState<PaymentMethod>('cash');
  const [payNote, setPayNote] = useState('');

  // Statement & Attachments modal state
  const [statement, setStatement] = useState<CustomerStatement | null>(null);
  const [uploadingFile, setUploadingFile] = useState(false);

  const loadCustomers = useCallback(async () => {
    try {
      const res = await fetchCustomers({
        search: search.trim() || undefined,
        category: categoryFilter || undefined,
        include_archived: showArchived,
        only_with_debt: onlyDebt,
      });
      setCustomers(res.customers);
      setSummary(res.summary);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, [categoryFilter, onlyDebt, search, showArchived]);

  useEffect(() => {
    void loadCustomers();
  }, [loadCustomers]);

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
    setCode('');
    setFullName('');
    setPhone('');
    setEmail('');
    setNationalId('');
    setCategory('regular');
    setAddress('');
    setOpeningBalance('0');
    setCreditLimit('50000');
    setNotes('');
    setIsArchived(false);
    setShowForm(true);
  };

  const openEdit = (c: CustomerRecord) => {
    setEditing(c);
    setCode(c.code);
    setFullName(c.full_name);
    setPhone(c.phone || '');
    setEmail(c.email || '');
    setNationalId(c.national_id_number || '');
    setCategory((CATEGORIES.includes(c.category as CustomerCategory) ? c.category : 'regular') as CustomerCategory);
    setAddress(c.address || '');
    setOpeningBalance(c.opening_balance);
    setCreditLimit(c.credit_limit);
    setNotes(c.notes || '');
    setIsArchived(c.is_archived);
    setShowForm(true);
  };

  const handleSaveCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!fullName.trim()) return;
    setSaving(true);
    try {
      if (editing) {
        await updateCustomerApi(editing.id, {
          full_name: fullName.trim(),
          phone: phone.trim() || null,
          email: email.trim() || null,
          national_id_number: nationalId.trim() || null,
          category,
          address: address.trim() || null,
          credit_limit: creditLimit || '0',
          notes: notes.trim() || null,
          is_archived: isArchived,
        });
      } else {
        await createCustomerApi({
          code: code.trim() || null,
          full_name: fullName.trim(),
          phone: phone.trim() || null,
          email: email.trim() || null,
          national_id_number: nationalId.trim() || null,
          category,
          address: address.trim() || null,
          opening_balance: openingBalance || '0',
          credit_limit: creditLimit || '50000',
          notes: notes.trim() || null,
        });
      }
      setShowForm(false);
      setBanner({ type: 'ok', text: t('customersPage.savedOk') });
      await loadCustomers();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const handleCollectPayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!payCustomer || !payBranchId || !payAmount) return;
    setSaving(true);
    try {
      const res = await recordCustomerPaymentApi(payCustomer.id, {
        branch_id: payBranchId,
        amount: payAmount,
        payment_method: payMethod,
        reference_note: payNote.trim() || null,
      });
      setPayCustomer(null);
      setPayAmount('');
      setPayNote('');
      setBanner({
        type: 'ok',
        text: t('customersPage.paySuccess'),
        receiptPaymentId: res.payment_id,
      });
      await loadCustomers();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const openStatement = async (c: CustomerRecord) => {
    try {
      const st = await fetchCustomerStatement(c.id);
      setStatement(st);
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    }
  };

  const handleUploadAttachment = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !statement) return;
    setUploadingFile(true);
    try {
      await uploadCustomerAttachmentApi(statement.customer.id, file);
      const refreshed = await fetchCustomerStatement(statement.customer.id);
      setStatement(refreshed);
      setBanner({ type: 'ok', text: t('customersPage.attachmentUploaded') });
      await loadCustomers();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setUploadingFile(false);
      e.target.value = '';
    }
  };

  const renderCategoryLabel = (cat: string) => {
    const key = `customersPage.cat_${cat}`;
    const tr = t(key);
    return tr === key ? cat : tr;
  };

  return (
    <div className="space-y-6 min-w-0 max-w-full">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-extrabold flex items-center gap-2.5">
            <Users className="w-7 h-7 shrink-0" style={{ color: 'var(--sg-brand)' }} />
            <span className="truncate">{t('customersPage.title')}</span>
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('customersPage.subtitle')}
          </p>
        </div>
        <button
          id="customers-add-btn"
          type="button"
          onClick={openCreate}
          className="sg-btn-primary"
        >
          <Plus className="w-4 h-4" />
          {t('customersPage.addBtn')}
        </button>
      </div>

      {banner && (
        <div
          className="sg-card p-3.5 flex flex-wrap items-center justify-between gap-3 text-sm font-semibold"
          style={{
            borderColor: banner.type === 'ok' ? '#10b981' : '#ef4444',
            color: banner.type === 'ok' ? '#047857' : '#b91c1c',
          }}
        >
          <div className="flex flex-wrap items-center gap-3">
            <span>{banner.text}</span>
            {banner.receiptPaymentId && (
              <button
                id="customers-download-receipt-btn"
                type="button"
                onClick={() =>
                  void downloadPaymentReceiptPdf(banner.receiptPaymentId!, language)
                }
                className="sg-btn-secondary !py-1 !px-2.5 text-xs"
              >
                <FileDown className="w-3.5 h-3.5" />
                {t('customersPage.downloadReceipt')}
              </button>
            )}
          </div>
          <button
            id="customers-banner-close"
            type="button"
            onClick={() => setBanner(null)}
            className="cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          <div className="sg-card p-4 min-w-0">
            <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('customersPage.totalCustomers')}
            </div>
            <div className="text-2xl font-extrabold sg-num mt-1">
              {summary.total_customers}
            </div>
          </div>
          <div className="sg-card p-4 min-w-0">
            <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('customersPage.activeCustomers')}
            </div>
            <div className="text-2xl font-extrabold sg-num mt-1" style={{ color: '#0f766e' }}>
              {summary.active_customers}
            </div>
          </div>
          <div className="sg-card p-4 min-w-0">
            <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('customersPage.customersWithDebt')}
            </div>
            <div className="text-2xl font-extrabold sg-num mt-1" style={{ color: '#d97706' }}>
              {summary.customers_with_debt}
            </div>
          </div>
          <div className="sg-card p-4 min-w-0">
            <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('customersPage.overLimitCount')}
            </div>
            <div className="text-2xl font-extrabold sg-num mt-1" style={{ color: '#dc2626' }}>
              {summary.over_limit_count}
            </div>
          </div>
          <div className="sg-card p-4 min-w-0">
            <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('customersPage.totalReceivable')}
            </div>
            <div className="text-xl font-extrabold sg-num mt-1 truncate" style={{ color: '#b91c1c' }}>
              {money(summary.total_receivable_debt)}
            </div>
          </div>
        </div>
      )}

      {/* Filter Bar */}
      <div className="sg-card p-4 flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px]">
          <Search
            className="w-4 h-4 absolute top-1/2 -translate-y-1/2 start-3.5 pointer-events-none"
            style={{ color: 'var(--sg-text-muted)' }}
          />
          <input
            id="customers-search-input"
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('customersPage.searchPlaceholder')}
            className="sg-input !ps-10"
          />
        </div>
        <select
          id="customers-category-filter"
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="sg-input !w-auto min-w-[160px]"
        >
          <option value="">{t('customersPage.allCategories')}</option>
          {CATEGORIES.map((cat) => (
            <option key={cat} value={cat}>
              {t(`customersPage.cat_${cat}`)}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
          <input
            id="customers-only-debt-toggle"
            type="checkbox"
            checked={onlyDebt}
            onChange={(e) => setOnlyDebt(e.target.checked)}
          />
          {t('customersPage.onlyWithDebt')}
        </label>
        <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
          <input
            id="customers-show-archived-toggle"
            type="checkbox"
            checked={showArchived}
            onChange={(e) => setShowArchived(e.target.checked)}
          />
          {t('customersPage.showArchived')}
        </label>
      </div>

      {/* Customers Table */}
      <div className="sg-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr
              className="text-xs uppercase"
              style={{
                backgroundColor: 'var(--sg-surface-muted)',
                color: 'var(--sg-text-muted)',
              }}
            >
              <th className="text-start px-4 py-3">{t('customersPage.code')}</th>
              <th className="text-start px-4 py-3">{t('customersPage.fullName')}</th>
              <th className="text-start px-4 py-3">{t('customersPage.category')}</th>
              <th className="text-end px-4 py-3">{t('customersPage.totalSales')}</th>
              <th className="text-end px-4 py-3">{t('customersPage.creditLimit')}</th>
              <th className="text-end px-4 py-3">{t('customersPage.currentBalance')}</th>
              <th className="text-start px-4 py-3">{t('customersPage.creditStatus')}</th>
              <th className="text-end px-4 py-3">{t('customersPage.actions')}</th>
            </tr>
          </thead>
          <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
            {customers.length === 0 ? (
              <tr>
                <td
                  colSpan={8}
                  className="px-4 py-8 text-center"
                  style={{ color: 'var(--sg-text-muted)' }}
                >
                  {t('customersPage.noCustomers')}
                </td>
              </tr>
            ) : (
              customers.map((c) => {
                const credit = evaluateCustomerCredit(c.current_balance, c.credit_limit);
                return (
                  <tr key={c.id} className="hover:bg-black/[0.02]">
                    <td className="px-4 py-3 font-mono font-bold text-xs">{c.code}</td>
                    <td className="px-4 py-3">
                      <div className="font-bold flex items-center gap-1.5">
                        <span>{c.full_name}</span>
                        {c.attachments_count > 0 && (
                          <span
                            className="inline-flex items-center gap-0.5 text-xs px-1.5 py-0.5 rounded-md"
                            style={{ backgroundColor: 'var(--sg-surface-muted)' }}
                          >
                            <Paperclip className="w-3 h-3" />
                            {c.attachments_count}
                          </span>
                        )}
                      </div>
                      <div className="text-xs" style={{ color: 'var(--sg-text-muted)' }}>
                        {[c.phone, c.national_id_number].filter(Boolean).join(' • ') || '—'}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="sg-badge">{renderCategoryLabel(c.category)}</span>
                    </td>
                    <td className="px-4 py-3 text-end sg-num">{money(c.total_sales)}</td>
                    <td className="px-4 py-3 text-end sg-num">{money(c.credit_limit)}</td>
                    <td
                      className="px-4 py-3 text-end sg-num font-extrabold"
                      style={{
                        color: credit.balanceCents > 0 ? '#b91c1c' : '#0f766e',
                      }}
                    >
                      {money(c.current_balance)}
                    </td>
                    <td className="px-4 py-3">
                      {credit.isOverLimit ? (
                        <span
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-bold"
                          style={{ backgroundColor: '#fee2e2', color: '#b91c1c' }}
                        >
                          <AlertTriangle className="w-3 h-3" />
                          {t('customersPage.overLimitBadge')} ({credit.utilizationPercent}%)
                        </span>
                      ) : credit.isNearLimit ? (
                        <span
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-bold"
                          style={{ backgroundColor: '#fef3c7', color: '#b45309' }}
                        >
                          {t('customersPage.nearLimitBadge')} ({credit.utilizationPercent}%)
                        </span>
                      ) : (
                        <span
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-bold"
                          style={{ backgroundColor: '#dcfce7', color: '#15803d' }}
                        >
                          {t('customersPage.withinLimitBadge')}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center justify-end gap-1.5 flex-wrap">
                        <button
                          id={`customer-pay-${c.code}`}
                          type="button"
                          onClick={() => {
                            setPayCustomer(c);
                            setPayAmount(
                              Number(c.current_balance) > 0 ? c.current_balance : ''
                            );
                          }}
                          className="sg-btn-secondary !py-1.5 !px-2.5 text-xs"
                        >
                          <Wallet className="w-3.5 h-3.5" />
                          {t('customersPage.collectBtn')}
                        </button>
                        <button
                          id={`customer-stmt-${c.code}`}
                          type="button"
                          onClick={() => void openStatement(c)}
                          className="sg-btn-secondary !py-1.5 !px-2.5 text-xs"
                        >
                          <FileText className="w-3.5 h-3.5" />
                          {t('customersPage.statementBtn')}
                        </button>
                        <button
                          id={`customer-edit-${c.code}`}
                          type="button"
                          onClick={() => openEdit(c)}
                          className="sg-btn-secondary !py-1.5 !px-2.5 text-xs"
                        >
                          {t('customersPage.editBtn')}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Add / Edit Customer Modal */}
      {showForm && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="sg-card w-full max-w-2xl p-6 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-extrabold">
                {editing ? t('customersPage.editTitle') : t('customersPage.createTitle')}
              </h2>
              <button
                id="customer-form-close"
                type="button"
                onClick={() => setShowForm(false)}
                className="cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <form onSubmit={handleSaveCustomer} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {!editing && (
                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('customersPage.code')}
                    </label>
                    <input
                      id="customer-code-input"
                      type="text"
                      value={code}
                      onChange={(e) => setCode(e.target.value)}
                      placeholder={t('customersPage.codeAuto')}
                      className="sg-input"
                    />
                  </div>
                )}
                <div className={editing ? 'sm:col-span-2' : ''}>
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.fullName')} *
                  </label>
                  <input
                    id="customer-fullname-input"
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="sg-input"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.category')}
                  </label>
                  <select
                    id="customer-category-select"
                    value={category}
                    onChange={(e) => setCategory(e.target.value as CustomerCategory)}
                    className="sg-input"
                  >
                    {CATEGORIES.map((cat) => (
                      <option key={cat} value={cat}>
                        {t(`customersPage.cat_${cat}`)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.phone')}
                  </label>
                  <input
                    id="customer-phone-input"
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    className="sg-input"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.email')}
                  </label>
                  <input
                    id="customer-email-input"
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="sg-input"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.nationalId')}
                  </label>
                  <input
                    id="customer-nid-input"
                    type="text"
                    value={nationalId}
                    onChange={(e) => setNationalId(e.target.value)}
                    className="sg-input"
                  />
                </div>
                {!editing && (
                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('customersPage.openingBalance')}
                    </label>
                    <input
                      id="customer-opening-input"
                      type="number"
                      min="0"
                      step="0.01"
                      value={openingBalance}
                      onChange={(e) => setOpeningBalance(e.target.value)}
                      className="sg-input sg-num"
                    />
                  </div>
                )}
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.creditLimit')}
                  </label>
                  <input
                    id="customer-limit-input"
                    type="number"
                    min="0"
                    step="0.01"
                    value={creditLimit}
                    onChange={(e) => setCreditLimit(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.address')}
                  </label>
                  <input
                    id="customer-address-input"
                    type="text"
                    value={address}
                    onChange={(e) => setAddress(e.target.value)}
                    className="sg-input"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-bold mb-1">
                    {t('customersPage.notes')}
                  </label>
                  <textarea
                    id="customer-notes-input"
                    rows={2}
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="sg-input"
                  />
                </div>
              </div>
              {editing && (
                <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
                  <input
                    id="customer-archive-checkbox"
                    type="checkbox"
                    checked={isArchived}
                    onChange={(e) => setIsArchived(e.target.checked)}
                  />
                  {t('customersPage.archived')}
                </label>
              )}
              <div className="flex flex-wrap justify-end gap-2 pt-2">
                <button
                  id="customer-form-cancel"
                  type="button"
                  onClick={() => setShowForm(false)}
                  className="sg-btn-secondary"
                >
                  {t('customersPage.cancelBtn')}
                </button>
                <button
                  id="customer-form-print"
                  type="button"
                  disabled={!fullName.trim()}
                  onClick={() => {
                    const w = window.open('', '_blank', 'width=520,height=640');
                    if (!w) return;
                    const esc = (s: string) =>
                      s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
                    w.document.write(`<!doctype html><html dir="rtl" lang="ar"><head><meta charset="utf-8"/><title>SMART GESTION — ${esc(fullName)}</title><style>body{font-family:Segoe UI,Tahoma,sans-serif;padding:24px;color:#0f172a}h2{color:#2563eb;margin:0 0 12px}table{width:100%;border-collapse:collapse}td{padding:8px 10px;border-bottom:1px solid #e2e8f0}td.k{font-weight:700;width:38%;color:#475569}.ft{margin-top:20px;font-size:11px;color:#64748b;text-align:center;direction:ltr}</style></head><body><h2>SMART GESTION — بطاقة زبون</h2><table><tr><td class="k">الاسم الكامل</td><td>${esc(fullName)}</td></tr><tr><td class="k">الهاتف</td><td>${esc(phone || '-')}</td></tr><tr><td class="k">البريد الإلكتروني</td><td>${esc(email || '-')}</td></tr><tr><td class="k">رقم التعريف الوطني</td><td>${esc(nationalId || '-')}</td></tr><tr><td class="k">العنوان</td><td>${esc(address || '-')}</td></tr><tr><td class="k">سقف الدين</td><td>${esc(creditLimit || '0')}</td></tr><tr><td class="k">ملاحظات</td><td>${esc(notes || '-')}</td></tr></table><div class="ft">benmazouza boubaker esseddik (driss) Tous droits réservés 2027</div><script>window.onload=function(){window.print();}</script></body></html>`);
                    w.document.close();
                  }}
                  className="sg-btn-secondary"
                >
                  طباعة (اختياري)
                </button>
                <button
                  id="customer-form-submit"
                  type="submit"
                  disabled={saving}
                  className="sg-btn-primary"
                >
                  {t('customersPage.saveBtn')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Collect Payment Modal */}
      {payCustomer && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="sg-card w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-extrabold">{t('customersPage.payTitle')}</h2>
              <button
                id="customer-pay-close"
                type="button"
                onClick={() => setPayCustomer(null)}
                className="cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div
              className="p-3 rounded-xl mb-4 text-sm"
              style={{ backgroundColor: 'var(--sg-surface-muted)' }}
            >
              <div className="font-bold">
                {payCustomer.full_name} ({payCustomer.code})
              </div>
              <div className="text-xs mt-1">
                {t('customersPage.currentBalance')}:{' '}
                <strong className="sg-num">{money(payCustomer.current_balance)}</strong>
              </div>
            </div>
            <form onSubmit={handleCollectPayment} className="space-y-4">
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('customersPage.payBranch')}
                </label>
                <select
                  id="customer-pay-branch"
                  value={payBranchId}
                  onChange={(e) => setPayBranchId(e.target.value)}
                  className="sg-input"
                >
                  {branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {pickLocalized(b)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('customersPage.payAmount')} *
                </label>
                <input
                  id="customer-pay-amount"
                  type="number"
                  required
                  min="0.01"
                  step="0.01"
                  value={payAmount}
                  onChange={(e) => setPayAmount(e.target.value)}
                  className="sg-input sg-num"
                />
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('customersPage.payMethod')}
                </label>
                <select
                  id="customer-pay-method"
                  value={payMethod}
                  onChange={(e) => setPayMethod(e.target.value as PaymentMethod)}
                  className="sg-input"
                >
                  {METHODS.map((m) => (
                    <option key={m} value={m}>
                      {t(`pos.method_${m}`)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('customersPage.payReference')}
                </label>
                <input
                  id="customer-pay-note"
                  type="text"
                  value={payNote}
                  onChange={(e) => setPayNote(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <button
                  id="customer-pay-cancel"
                  type="button"
                  onClick={() => setPayCustomer(null)}
                  className="sg-btn-secondary"
                >
                  {t('customersPage.cancelBtn')}
                </button>
                <button
                  id="customer-pay-submit"
                  type="submit"
                  disabled={saving}
                  className="sg-btn-primary"
                >
                  {t('customersPage.confirmPay')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Statement & Local Attachments Modal */}
      {statement && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="sg-card w-full max-w-4xl p-6 max-h-[92vh] overflow-y-auto space-y-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-extrabold">{t('customersPage.stmtTitle')}</h2>
                <div className="text-sm font-semibold" style={{ color: 'var(--sg-text-secondary)' }}>
                  {statement.customer.full_name} ({statement.customer.code})
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  id="customer-stmt-pdf-btn"
                  type="button"
                  onClick={() =>
                    void downloadCustomerStatementPdf(
                      statement.customer.id,
                      statement.customer.code,
                      language
                    )
                  }
                  className="sg-btn-primary !py-1.5 !px-3 text-xs"
                >
                  <FileDown className="w-4 h-4" />
                  {t('customersPage.exportPdf')}
                </button>
                <button
                  id="customer-stmt-xlsx-btn"
                  type="button"
                  onClick={() =>
                    void downloadCustomerStatementXlsx(
                      statement.customer.id,
                      statement.customer.code,
                      language
                    )
                  }
                  className="sg-btn-secondary !py-1.5 !px-3 text-xs"
                >
                  <FileSpreadsheet className="w-4 h-4" />
                  {t('customersPage.exportXlsx')}
                </button>
                <button
                  id="customer-stmt-close"
                  type="button"
                  onClick={() => setStatement(null)}
                  className="p-1.5 cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-xl" style={{ backgroundColor: 'var(--sg-surface-muted)' }}>
                <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                  {t('customersPage.opening')}
                </div>
                <div className="text-base font-extrabold sg-num mt-0.5">
                  {money(statement.opening_balance)}
                </div>
              </div>
              <div className="p-3 rounded-xl" style={{ backgroundColor: 'var(--sg-surface-muted)' }}>
                <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                  {t('customersPage.totalDebit')}
                </div>
                <div className="text-base font-extrabold sg-num mt-0.5" style={{ color: '#b91c1c' }}>
                  {money(statement.total_debit)}
                </div>
              </div>
              <div className="p-3 rounded-xl" style={{ backgroundColor: 'var(--sg-surface-muted)' }}>
                <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                  {t('customersPage.totalCredit')}
                </div>
                <div className="text-base font-extrabold sg-num mt-0.5" style={{ color: '#0f766e' }}>
                  {money(statement.total_credit)}
                </div>
              </div>
              <div className="p-3 rounded-xl" style={{ backgroundColor: 'var(--sg-surface-muted)' }}>
                <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                  {t('customersPage.closing')}
                </div>
                <div className="text-base font-extrabold sg-num mt-0.5">
                  {money(statement.closing_balance)}
                </div>
              </div>
            </div>

            {/* Attachments Strip */}
            <div
              className="p-4 rounded-xl border space-y-3"
              style={{ borderColor: 'var(--sg-border)' }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm font-bold flex items-center gap-2">
                  <Paperclip className="w-4 h-4" />
                  {t('customersPage.attachmentsTitle')} ({statement.attachments.length})
                </div>
                <label className="sg-btn-secondary !py-1.5 !px-3 text-xs cursor-pointer">
                  <Upload className="w-3.5 h-3.5" />
                  {uploadingFile
                    ? t('customersPage.uploading')
                    : t('customersPage.uploadAttachment')}
                  <input
                    id="customer-attachment-file-input"
                    type="file"
                    onChange={handleUploadAttachment}
                    disabled={uploadingFile}
                    className="hidden"
                  />
                </label>
              </div>
              {statement.attachments.length === 0 ? (
                <div className="text-xs" style={{ color: 'var(--sg-text-muted)' }}>
                  {t('customersPage.noAttachments')}
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  {statement.attachments.map((att) => (
                    <button
                      key={att.id}
                      id={`customer-att-dl-${att.id}`}
                      type="button"
                      onClick={() =>
                        void downloadCustomerAttachmentFile(att.file_url, att.file_name)
                      }
                      className="sg-btn-secondary !py-1 !px-2.5 text-xs"
                    >
                      <Download className="w-3.5 h-3.5" />
                      {att.file_name}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {/* Chronological Statement Ledger */}
            <div className="overflow-x-auto border rounded-xl" style={{ borderColor: 'var(--sg-border)' }}>
              <table className="w-full text-xs">
                <thead>
                  <tr
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                    }}
                  >
                    <th className="text-start px-3 py-2.5">{t('customersPage.entryDate')}</th>
                    <th className="text-start px-3 py-2.5">{t('customersPage.entryType')}</th>
                    <th className="text-start px-3 py-2.5">{t('customersPage.reference')}</th>
                    <th className="text-start px-3 py-2.5">{t('customersPage.description')}</th>
                    <th className="text-end px-3 py-2.5">{t('customersPage.debit')}</th>
                    <th className="text-end px-3 py-2.5">{t('customersPage.credit')}</th>
                    <th className="text-end px-3 py-2.5">{t('customersPage.runningBalance')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                  {statement.entries.map((en, idx) => (
                    <tr key={`${en.reference}-${idx}`}>
                      <td className="px-3 py-2 sg-num">{formatAlgiersDate(en.entry_date, df)}</td>
                      <td className="px-3 py-2 font-semibold">
                        {t(`customersPage.type_${en.entry_type}`)}
                      </td>
                      <td className="px-3 py-2 font-mono">{en.reference}</td>
                      <td className="px-3 py-2">{en.description}</td>
                      <td className="px-3 py-2 text-end sg-num" style={{ color: '#b91c1c' }}>
                        {Number(en.debit_amount) > 0 ? money(en.debit_amount) : '—'}
                      </td>
                      <td className="px-3 py-2 text-end sg-num" style={{ color: '#0f766e' }}>
                        {Number(en.credit_amount) > 0 ? money(en.credit_amount) : '—'}
                      </td>
                      <td className="px-3 py-2 text-end sg-num font-bold">
                        {money(en.running_balance)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
