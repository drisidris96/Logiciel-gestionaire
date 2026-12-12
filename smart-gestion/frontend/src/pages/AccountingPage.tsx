import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ArrowLeftRight,
  Building,
  Calculator,
  FileDown,
  Landmark,
  Plus,
  RefreshCw,
  Scale,
  Settings2,
  TrendingDown,
  TrendingUp,
  X,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchBranches } from '../lib/api';
import {
  createCashTransferApi,
  createExpenseApi,
  createOtherIncomeApi,
  downloadExpenseVoucherPdf,
  fetchAccountingStructure,
  fetchCashTransfers,
  fetchDebtsOverview,
  fetchExpenses,
  fetchFinancialSummary,
  fetchOtherIncomes,
  updateAccountingStructureApi,
} from '../lib/financeApi';
import { computePnlTotals, evaluateCustomerCredit } from '../lib/financeMath';
import { formatAlgiersDate, formatDzd } from '../lib/format';
import type { BranchDetail, OrganizationSettings, UserProfile } from '../types';
import type {
  AccountingStructure,
  CashTransferRecord,
  DebtsOverview,
  ExpenseRecord,
  FinancialCategoryConfig,
  FinancialSummary,
  IncomeRecord,
  TreasuryAccountConfig,
} from '../types/finance';
import type { PaymentMethod } from '../types/pos';

interface AccountingPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

type AccountingTab =
  | 'summary'
  | 'expenses'
  | 'incomes'
  | 'treasury'
  | 'debts'
  | 'config';

const METHODS: PaymentMethod[] = ['cash', 'bank_transfer', 'ccp', 'card', 'check'];

export const AccountingPage: React.FC<AccountingPageProps> = ({ user, orgSettings }) => {
  const { t, language, pickLocalized } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const df = orgSettings?.date_format || 'DD/MM/YYYY';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);

  const canManage = useMemo(
    () =>
      user.is_superuser ||
      user.roles.includes('super_admin') ||
      user.permissions.includes('accounting.manage'),
    [user]
  );

  const [activeTab, setActiveTab] = useState<AccountingTab>('summary');
  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [filterBranchId, setFilterBranchId] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const [structure, setStructure] = useState<AccountingStructure | null>(null);
  const [summary, setSummary] = useState<FinancialSummary | null>(null);
  const [expenses, setExpenses] = useState<ExpenseRecord[]>([]);
  const [incomes, setIncomes] = useState<IncomeRecord[]>([]);
  const [transfers, setTransfers] = useState<CashTransferRecord[]>([]);
  const [debts, setDebts] = useState<DebtsOverview | null>(null);
  const [saving, setSaving] = useState(false);

  // Expense form state
  const [expBranchId, setExpBranchId] = useState('');
  const [expCategory, setExpCategory] = useState('RENT');
  const [expTitle, setExpTitle] = useState('');
  const [expAmount, setExpAmount] = useState('');
  const [expMethod, setExpMethod] = useState<PaymentMethod>('cash');
  const [expAccount, setExpAccount] = useState('SAFE-MAIN');
  const [expNotes, setExpNotes] = useState('');

  // Income form state
  const [incBranchId, setIncBranchId] = useState('');
  const [incCategory, setIncCategory] = useState('OTHER_INCOME');
  const [incTitle, setIncTitle] = useState('');
  const [incAmount, setIncAmount] = useState('');
  const [incMethod, setIncMethod] = useState<PaymentMethod>('bank_transfer');
  const [incAccount, setIncAccount] = useState('BANK-BNA');
  const [incNotes, setIncNotes] = useState('');

  // Transfer form state
  const [trBranchId, setTrBranchId] = useState('');
  const [trFrom, setTrFrom] = useState('BANK-BNA');
  const [trTo, setTrTo] = useState('SAFE-MAIN');
  const [trAmount, setTrAmount] = useState('');
  const [trNotes, setTrNotes] = useState('');

  // Editable structure draft state
  const [draftCategories, setDraftCategories] = useState<FinancialCategoryConfig[]>([]);
  const [draftAccounts, setDraftAccounts] = useState<TreasuryAccountConfig[]>([]);

  const loadAll = useCallback(async () => {
    try {
      const [st, sum, exps, incs, trs, dbts] = await Promise.all([
        fetchAccountingStructure(),
        fetchFinancialSummary({
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          branch_id: filterBranchId || undefined,
        }),
        fetchExpenses({
          branch_id: filterBranchId || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
        }),
        fetchOtherIncomes(),
        fetchCashTransfers(),
        fetchDebtsOverview(),
      ]);
      setStructure(st);
      setDraftCategories(st.categories);
      setDraftAccounts(st.accounts);
      setSummary(sum);
      setExpenses(exps);
      setIncomes(incs);
      setTransfers(trs);
      setDebts(dbts);

      const firstExpCat = st.categories.find((c) => c.kind === 'expense');
      if (firstExpCat) setExpCategory((prev) => prev || firstExpCat.code);
      const firstIncCat = st.categories.find((c) => c.kind === 'income');
      if (firstIncCat) setIncCategory((prev) => prev || firstIncCat.code);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, [dateFrom, dateTo, filterBranchId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    void fetchBranches()
      .then((brs) => {
        setBranches(brs);
        if (brs[0]) {
          setExpBranchId(brs[0].id);
          setIncBranchId(brs[0].id);
          setTrBranchId(brs[0].id);
        }
      })
      .catch(() => {});
  }, []);

  const catLabel = useCallback(
    (code: string) => {
      const upper = code.trim().toUpperCase();
      const normalized = upper === 'LOGISTICS' ? 'TRANSPORT' : upper;
      const found = structure?.categories.find(
        (c) => c.code.toUpperCase() === upper || c.code.toUpperCase() === normalized
      );
      if (!found) return code;
      return pickLocalized(found);
    },
    [pickLocalized, structure]
  );

  const accLabel = useCallback(
    (code: string) => {
      const found = structure?.accounts.find((a) => a.code === code);
      if (!found) return code;
      return `${pickLocalized(found)} (${found.code})`;
    },
    [pickLocalized, structure]
  );

  const handleCreateExpense = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!expBranchId || !expTitle.trim() || !expAmount) return;
    setSaving(true);
    try {
      await createExpenseApi({
        branch_id: expBranchId,
        category: expCategory,
        title: expTitle.trim(),
        amount: expAmount,
        payment_method: expMethod,
        account_code: expAccount || null,
        notes: expNotes.trim() || null,
      });
      setExpTitle('');
      setExpAmount('');
      setExpNotes('');
      setBanner({ type: 'ok', text: t('accountingPage.expenseSaved') });
      await loadAll();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const handleCreateIncome = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!incBranchId || !incTitle.trim() || !incAmount) return;
    setSaving(true);
    try {
      await createOtherIncomeApi({
        branch_id: incBranchId,
        category: incCategory,
        title: incTitle.trim(),
        amount: incAmount,
        payment_method: incMethod,
        account_code: incAccount || null,
        notes: incNotes.trim() || null,
      });
      setIncTitle('');
      setIncAmount('');
      setIncNotes('');
      setBanner({ type: 'ok', text: t('accountingPage.incomeSaved') });
      await loadAll();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const handleCreateTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!trBranchId || !trFrom || !trTo || !trAmount || !trNotes.trim()) return;
    setSaving(true);
    try {
      await createCashTransferApi({
        branch_id: trBranchId,
        from_account_code: trFrom,
        to_account_code: trTo,
        amount: trAmount,
        notes: trNotes.trim(),
      });
      setTrAmount('');
      setTrNotes('');
      setBanner({ type: 'ok', text: t('accountingPage.transferSaved') });
      await loadAll();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const handleSaveStructure = async () => {
    setSaving(true);
    try {
      const updated = await updateAccountingStructureApi({
        categories: draftCategories,
        accounts: draftAccounts,
      });
      setStructure(updated);
      setDraftCategories(updated.categories);
      setDraftAccounts(updated.accounts);
      setBanner({ type: 'ok', text: t('accountingPage.configSaved') });
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const pnlMetrics = useMemo(() => {
    if (!summary) return null;
    return computePnlTotals({
      netSalesDzd: summary.net_sales_revenue,
      cogsDzd: summary.cost_of_goods_sold,
      otherIncomeDzd: summary.other_income_total,
      operatingExpensesDzd: summary.operating_expenses_total,
    });
  }, [summary]);

  const expenseCategories = useMemo(
    () => (structure?.categories || []).filter((c) => c.kind === 'expense'),
    [structure]
  );
  const incomeCategories = useMemo(
    () => (structure?.categories || []).filter((c) => c.kind === 'income'),
    [structure]
  );

  const tabs: { key: AccountingTab; labelKey: string; icon: React.FC<{ className?: string }> }[] = [
    { key: 'summary', labelKey: 'accountingPage.tabSummary', icon: Calculator },
    { key: 'expenses', labelKey: 'accountingPage.tabExpenses', icon: TrendingDown },
    { key: 'incomes', labelKey: 'accountingPage.tabIncomes', icon: TrendingUp },
    { key: 'treasury', labelKey: 'accountingPage.tabTreasury', icon: Landmark },
    { key: 'debts', labelKey: 'accountingPage.tabDebts', icon: Scale },
    { key: 'config', labelKey: 'accountingPage.tabConfig', icon: Settings2 },
  ];

  return (
    <div className="space-y-6 min-w-0 max-w-full">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-extrabold flex items-center gap-2.5">
            <Calculator className="w-7 h-7 shrink-0" style={{ color: 'var(--sg-brand)' }} />
            <span className="truncate">{t('accountingPage.title')}</span>
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('accountingPage.subtitle')}
          </p>
        </div>

        {/* Global Period & Branch Filter Strip */}
        <div className="flex flex-wrap items-center gap-2">
          <input
            id="accounting-date-from"
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label={t('accountingPage.dateFrom')}
            className="sg-input !w-auto text-xs"
          />
          <input
            id="accounting-date-to"
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label={t('accountingPage.dateTo')}
            className="sg-input !w-auto text-xs"
          />
          <select
            id="accounting-branch-filter"
            value={filterBranchId}
            onChange={(e) => setFilterBranchId(e.target.value)}
            className="sg-input !w-auto text-xs min-w-[150px]"
          >
            <option value="">{t('accountingPage.allBranches')}</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {pickLocalized(b)}
              </option>
            ))}
          </select>
          <button
            id="accounting-refresh-btn"
            type="button"
            onClick={() => void loadAll()}
            className="sg-btn-secondary !py-2 !px-3 text-xs"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            {t('accountingPage.refreshBtn')}
          </button>
        </div>
      </div>

      {banner && (
        <div
          className="sg-card p-3.5 flex items-center justify-between gap-3 text-sm font-semibold"
          style={{
            borderColor: banner.type === 'ok' ? '#10b981' : '#ef4444',
            color: banner.type === 'ok' ? '#047857' : '#b91c1c',
          }}
        >
          <span>{banner.text}</span>
          <button
            id="accounting-banner-close"
            type="button"
            onClick={() => setBanner(null)}
            className="cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Navigation Tabs */}
      <div className="flex flex-wrap gap-2">
        {tabs.map((tb) => {
          const Icon = tb.icon;
          const active = activeTab === tb.key;
          return (
            <button
              key={tb.key}
              id={`accounting-tab-${tb.key}`}
              type="button"
              onClick={() => setActiveTab(tb.key)}
              className="flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs sm:text-sm font-bold transition-colors cursor-pointer"
              style={{
                backgroundColor: active ? 'var(--sg-brand)' : 'var(--sg-surface)',
                color: active ? '#ffffff' : 'var(--sg-text-secondary)',
                border: `1px solid ${active ? 'var(--sg-brand)' : 'var(--sg-border)'}`,
              }}
            >
              <Icon className="w-4 h-4 shrink-0" />
              <span>{t(tb.labelKey)}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: PROFIT & LOSS (P&L) & FINANCIAL SUMMARIES */}
      {activeTab === 'summary' && summary && (
        <div className="space-y-6 min-w-0">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('accountingPage.netSales')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1" style={{ color: '#0f766e' }}>
                {money(summary.net_sales_revenue)}
              </div>
            </div>
            <div className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('accountingPage.grossProfit')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1">
                {money(summary.gross_profit)}
              </div>
            </div>
            <div className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('accountingPage.operatingExpenses')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1" style={{ color: '#b91c1c' }}>
                {money(summary.operating_expenses_total)}
              </div>
            </div>
            <div className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold flex items-center justify-between">
                <span style={{ color: 'var(--sg-text-muted)' }}>
                  {t('accountingPage.netProfit')}
                </span>
                {pnlMetrics && (
                  <span className="sg-badge">
                    {t('accountingPage.netMargin')}:{' '}
                    <span className="sg-num">{pnlMetrics.netMarginPercent}%</span>
                  </span>
                )}
              </div>
              <div
                className="text-xl font-extrabold sg-num mt-1"
                style={{
                  color: Number(summary.net_profit) >= 0 ? '#047857' : '#b91c1c',
                }}
              >
                {money(summary.net_profit)}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Detailed Income Statement */}
            <div className="sg-card p-5 space-y-3 min-w-0">
              <h2 className="text-base font-extrabold">{t('accountingPage.pnlCardTitle')}</h2>
              <div className="divide-y text-sm" style={{ borderColor: 'var(--sg-border)' }}>
                {[
                  { label: t('accountingPage.grossSales'), val: summary.gross_sales_revenue },
                  { label: `(-) ${t('accountingPage.discounts')}`, val: summary.sales_discounts },
                  { label: `(+) ${t('accountingPage.taxCollected')}`, val: summary.sales_tax_collected },
                  { label: t('accountingPage.netSales'), val: summary.net_sales_revenue, bold: true },
                  { label: `(-) ${t('accountingPage.cogs')}`, val: summary.cost_of_goods_sold },
                  { label: t('accountingPage.grossProfit'), val: summary.gross_profit, bold: true },
                  { label: `(+) ${t('accountingPage.otherIncome')}`, val: summary.other_income_total },
                  { label: `(-) ${t('accountingPage.operatingExpenses')}`, val: summary.operating_expenses_total },
                  { label: t('accountingPage.netProfit'), val: summary.net_profit, highlight: true },
                ].map((row, idx) => (
                  <div
                    key={idx}
                    className={`py-2.5 flex items-center justify-between gap-3 ${
                      row.bold || row.highlight ? 'font-extrabold' : ''
                    }`}
                  >
                    <span>{row.label}</span>
                    <span
                      className="sg-num"
                      style={
                        row.highlight
                          ? {
                              color: Number(row.val) >= 0 ? '#047857' : '#b91c1c',
                              fontSize: '1.05rem',
                            }
                          : undefined
                      }
                    >
                      {money(row.val)}
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Liquidity & Expenses by Category */}
            <div className="space-y-4 min-w-0">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="sg-card p-4 min-w-0">
                  <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                    {t('accountingPage.cashRegistersBal')}
                  </div>
                  <div className="text-lg font-extrabold sg-num mt-1">
                    {money(summary.cash_registers_balance)}
                  </div>
                </div>
                <div className="sg-card p-4 min-w-0">
                  <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                    {t('accountingPage.treasuryAccountsBal')}
                  </div>
                  <div className="text-lg font-extrabold sg-num mt-1" style={{ color: '#0f766e' }}>
                    {money(summary.treasury_accounts_balance)}
                  </div>
                </div>
              </div>

              <div className="sg-card p-5 space-y-3 min-w-0">
                <h2 className="text-base font-extrabold">{t('accountingPage.expByCatTitle')}</h2>
                {summary.expenses_by_category.length === 0 ? (
                  <div className="text-xs py-4" style={{ color: 'var(--sg-text-muted)' }}>
                    {t('accountingPage.noRecords')}
                  </div>
                ) : (
                  <div className="divide-y text-sm" style={{ borderColor: 'var(--sg-border)' }}>
                    {summary.expenses_by_category.map((ec) => (
                      <div
                        key={ec.category}
                        className="py-2 flex items-center justify-between gap-2"
                      >
                        <span className="font-semibold">
                          {catLabel(ec.category)}{' '}
                          <span className="text-xs opacity-70">({ec.count})</span>
                        </span>
                        <span className="sg-num font-bold">{money(ec.total_amount)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Branch Financial Breakdown */}
          <div className="sg-card p-5 space-y-3 overflow-x-auto">
            <h2 className="text-base font-extrabold flex items-center gap-2">
              <Building className="w-4 h-4" />
              {t('accountingPage.branchReportTitle')}
            </h2>
            <table className="w-full text-sm">
              <thead>
                <tr
                  className="text-xs uppercase"
                  style={{
                    backgroundColor: 'var(--sg-surface-muted)',
                    color: 'var(--sg-text-muted)',
                  }}
                >
                  <th className="text-start px-3 py-2.5">{t('accountingPage.codeCol')}</th>
                  <th className="text-start px-3 py-2.5">{t('accountingPage.branch')}</th>
                  <th className="text-end px-3 py-2.5">{t('accountingPage.salesCol')}</th>
                  <th className="text-end px-3 py-2.5">{t('accountingPage.purchasesCol')}</th>
                  <th className="text-end px-3 py-2.5">{t('accountingPage.expensesCol')}</th>
                  <th className="text-end px-3 py-2.5">{t('accountingPage.profitCol')}</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                {summary.branch_breakdown.map((br) => (
                  <tr key={br.branch_id}>
                    <td className="px-3 py-2.5 font-mono text-xs font-bold">{br.branch_code}</td>
                    <td className="px-3 py-2.5 font-semibold">
                      {language === 'ar'
                        ? br.branch_name_ar
                        : language === 'fr'
                        ? br.branch_name_fr
                        : br.branch_name_en}
                    </td>
                    <td className="px-3 py-2.5 text-end sg-num">{money(br.sales_revenue)}</td>
                    <td className="px-3 py-2.5 text-end sg-num">{money(br.purchases_total)}</td>
                    <td className="px-3 py-2.5 text-end sg-num">{money(br.expenses_total)}</td>
                    <td
                      className="px-3 py-2.5 text-end sg-num font-bold"
                      style={{ color: Number(br.net_profit) >= 0 ? '#047857' : '#b91c1c' }}
                    >
                      {money(br.net_profit)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Daily & Monthly Financial Summaries */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="sg-card p-5 space-y-3 overflow-x-auto min-w-0">
              <h3 className="text-sm font-extrabold">{t('accountingPage.dailySeriesTitle')}</h3>
              <table className="w-full text-xs">
                <thead>
                  <tr
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                    }}
                  >
                    <th className="text-start px-3 py-2">{t('accountingPage.period')}</th>
                    <th className="text-end px-3 py-2">{t('accountingPage.salesCol')}</th>
                    <th className="text-end px-3 py-2">{t('accountingPage.expensesCol')}</th>
                    <th className="text-end px-3 py-2">{t('accountingPage.profitCol')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                  {summary.daily_series.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-3 py-4 text-center">
                        {t('accountingPage.noRecords')}
                      </td>
                    </tr>
                  ) : (
                    summary.daily_series.map((pt) => (
                      <tr key={pt.period}>
                        <td className="px-3 py-2 font-mono">{pt.period}</td>
                        <td className="px-3 py-2 text-end sg-num">{money(pt.sales_revenue)}</td>
                        <td className="px-3 py-2 text-end sg-num">{money(pt.expenses_total)}</td>
                        <td className="px-3 py-2 text-end sg-num font-bold">
                          {money(pt.net_profit)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            <div className="sg-card p-5 space-y-3 overflow-x-auto min-w-0">
              <h3 className="text-sm font-extrabold">{t('accountingPage.monthlySeriesTitle')}</h3>
              <table className="w-full text-xs">
                <thead>
                  <tr
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                    }}
                  >
                    <th className="text-start px-3 py-2">{t('accountingPage.period')}</th>
                    <th className="text-end px-3 py-2">{t('accountingPage.salesCol')}</th>
                    <th className="text-end px-3 py-2">{t('accountingPage.expensesCol')}</th>
                    <th className="text-end px-3 py-2">{t('accountingPage.profitCol')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                  {summary.monthly_series.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-3 py-4 text-center">
                        {t('accountingPage.noRecords')}
                      </td>
                    </tr>
                  ) : (
                    summary.monthly_series.map((pt) => (
                      <tr key={pt.period}>
                        <td className="px-3 py-2 font-mono">{pt.period}</td>
                        <td className="px-3 py-2 text-end sg-num">{money(pt.sales_revenue)}</td>
                        <td className="px-3 py-2 text-end sg-num">{money(pt.expenses_total)}</td>
                        <td className="px-3 py-2 text-end sg-num font-bold">
                          {money(pt.net_profit)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: EXPENSES & EXPENSE VOUCHER PDFs */}
      {activeTab === 'expenses' && (
        <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)] gap-6 min-w-0">
          {canManage && (
            <form onSubmit={handleCreateExpense} className="sg-card p-5 space-y-3.5 h-fit min-w-0">
              <h2 className="text-base font-extrabold">{t('accountingPage.newExpenseTitle')}</h2>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.branch')}
                </label>
                <select
                  id="expense-branch-select"
                  value={expBranchId}
                  onChange={(e) => setExpBranchId(e.target.value)}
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
                  {t('accountingPage.expenseCategory')}
                </label>
                <select
                  id="expense-category-select"
                  value={expCategory}
                  onChange={(e) => setExpCategory(e.target.value)}
                  className="sg-input"
                >
                  {expenseCategories.map((c) => (
                    <option key={c.code} value={c.code}>
                      {pickLocalized(c)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.expenseTitle')} *
                </label>
                <input
                  id="expense-title-input"
                  type="text"
                  required
                  value={expTitle}
                  onChange={(e) => setExpTitle(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.amount')} *
                  </label>
                  <input
                    id="expense-amount-input"
                    type="number"
                    required
                    min="0.01"
                    step="0.01"
                    value={expAmount}
                    onChange={(e) => setExpAmount(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.paymentMethod')}
                  </label>
                  <select
                    id="expense-method-select"
                    value={expMethod}
                    onChange={(e) => setExpMethod(e.target.value as PaymentMethod)}
                    className="sg-input"
                  >
                    {METHODS.map((m) => (
                      <option key={m} value={m}>
                        {t(`pos.method_${m}`)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.accountCode')}
                </label>
                <select
                  id="expense-account-select"
                  value={expAccount}
                  onChange={(e) => setExpAccount(e.target.value)}
                  className="sg-input"
                >
                  <option value="">{t('accountingPage.noAccount')}</option>
                  {(structure?.accounts || []).map((a) => (
                    <option key={a.code} value={a.code}>
                      {pickLocalized(a)} ({a.code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.notes')}
                </label>
                <input
                  id="expense-notes-input"
                  type="text"
                  value={expNotes}
                  onChange={(e) => setExpNotes(e.target.value)}
                  className="sg-input"
                />
              </div>
              <button
                id="accounting-expense-submit"
                type="submit"
                disabled={saving}
                className="sg-btn-primary w-full justify-center"
              >
                <Plus className="w-4 h-4" />
                {t('accountingPage.saveExpenseBtn')}
              </button>
            </form>
          )}

          <div className="sg-card p-5 space-y-3 overflow-x-auto min-w-0">
            <h2 className="text-base font-extrabold">{t('accountingPage.expensesHistory')}</h2>
            <table className="w-full text-sm">
              <thead>
                <tr
                  className="text-xs uppercase"
                  style={{
                    backgroundColor: 'var(--sg-surface-muted)',
                    color: 'var(--sg-text-muted)',
                  }}
                >
                  <th className="text-start px-3 py-2.5">{t('accountingPage.dateCol')}</th>
                  <th className="text-start px-3 py-2.5">{t('accountingPage.expenseCategory')}</th>
                  <th className="text-start px-3 py-2.5">{t('accountingPage.expenseTitle')}</th>
                  <th className="text-start px-3 py-2.5">{t('accountingPage.paymentMethod')}</th>
                  <th className="text-end px-3 py-2.5">{t('accountingPage.amount')}</th>
                  <th className="text-end px-3 py-2.5">PDF</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                {expenses.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-3 py-6 text-center">
                      {t('accountingPage.noRecords')}
                    </td>
                  </tr>
                ) : (
                  expenses.map((ex) => (
                    <tr key={ex.id}>
                      <td className="px-3 py-2.5 text-xs sg-num">
                        {formatAlgiersDate(ex.incurred_at, df)}
                      </td>
                      <td className="px-3 py-2.5">
                        <span className="sg-badge">{catLabel(ex.category)}</span>
                      </td>
                      <td className="px-3 py-2.5 font-semibold">
                        <div>{ex.title}</div>
                        {ex.notes && (
                          <div className="text-xs opacity-70">{ex.notes}</div>
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-xs">
                        {t(`pos.method_${ex.payment_method}`)}
                      </td>
                      <td className="px-3 py-2.5 text-end sg-num font-bold" style={{ color: '#b91c1c' }}>
                        {money(ex.amount)}
                      </td>
                      <td className="px-3 py-2.5 text-end">
                        <button
                          id={`expense-pdf-${ex.id.slice(0, 8)}`}
                          type="button"
                          onClick={() => void downloadExpenseVoucherPdf(ex.id, language)}
                          className="sg-btn-secondary !py-1 !px-2.5 text-xs"
                        >
                          <FileDown className="w-3.5 h-3.5" />
                          {t('accountingPage.voucherPdf')}
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: OTHER OPERATING INCOME */}
      {activeTab === 'incomes' && (
        <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)] gap-6 min-w-0">
          {canManage && (
            <form onSubmit={handleCreateIncome} className="sg-card p-5 space-y-3.5 h-fit min-w-0">
              <h2 className="text-base font-extrabold">{t('accountingPage.newIncomeTitle')}</h2>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.branch')}
                </label>
                <select
                  id="income-branch-select"
                  value={incBranchId}
                  onChange={(e) => setIncBranchId(e.target.value)}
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
                  {t('accountingPage.incomeCategory')}
                </label>
                <select
                  id="income-category-select"
                  value={incCategory}
                  onChange={(e) => setIncCategory(e.target.value)}
                  className="sg-input"
                >
                  {incomeCategories.map((c) => (
                    <option key={c.code} value={c.code}>
                      {pickLocalized(c)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.incomeTitle')} *
                </label>
                <input
                  id="income-title-input"
                  type="text"
                  required
                  value={incTitle}
                  onChange={(e) => setIncTitle(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.amount')} *
                  </label>
                  <input
                    id="income-amount-input"
                    type="number"
                    required
                    min="0.01"
                    step="0.01"
                    value={incAmount}
                    onChange={(e) => setIncAmount(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.paymentMethod')}
                  </label>
                  <select
                    id="income-method-select"
                    value={incMethod}
                    onChange={(e) => setIncMethod(e.target.value as PaymentMethod)}
                    className="sg-input"
                  >
                    {METHODS.map((m) => (
                      <option key={m} value={m}>
                        {t(`pos.method_${m}`)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.accountCode')}
                </label>
                <select
                  id="income-account-select"
                  value={incAccount}
                  onChange={(e) => setIncAccount(e.target.value)}
                  className="sg-input"
                >
                  <option value="">{t('accountingPage.noAccount')}</option>
                  {(structure?.accounts || []).map((a) => (
                    <option key={a.code} value={a.code}>
                      {pickLocalized(a)} ({a.code})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('accountingPage.notes')}
                </label>
                <input
                  id="income-notes-input"
                  type="text"
                  value={incNotes}
                  onChange={(e) => setIncNotes(e.target.value)}
                  className="sg-input"
                />
              </div>
              <button
                id="accounting-income-submit"
                type="submit"
                disabled={saving}
                className="sg-btn-primary w-full justify-center"
              >
                <Plus className="w-4 h-4" />
                {t('accountingPage.saveIncomeBtn')}
              </button>
            </form>
          )}

          <div className="sg-card p-5 space-y-3 overflow-x-auto min-w-0">
            <h2 className="text-base font-extrabold">{t('accountingPage.incomesHistory')}</h2>
            <table className="w-full text-sm">
              <thead>
                <tr
                  className="text-xs uppercase"
                  style={{
                    backgroundColor: 'var(--sg-surface-muted)',
                    color: 'var(--sg-text-muted)',
                  }}
                >
                  <th className="text-start px-3 py-2.5">{t('accountingPage.dateCol')}</th>
                  <th className="text-start px-3 py-2.5">{t('accountingPage.incomeCategory')}</th>
                  <th className="text-start px-3 py-2.5">{t('accountingPage.incomeTitle')}</th>
                  <th className="text-start px-3 py-2.5">{t('accountingPage.accountCode')}</th>
                  <th className="text-end px-3 py-2.5">{t('accountingPage.amount')}</th>
                </tr>
              </thead>
              <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                {incomes.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-3 py-6 text-center">
                      {t('accountingPage.noRecords')}
                    </td>
                  </tr>
                ) : (
                  incomes.map((inc) => (
                    <tr key={inc.id}>
                      <td className="px-3 py-2.5 text-xs sg-num">
                        {formatAlgiersDate(inc.paid_at, df)}
                      </td>
                      <td className="px-3 py-2.5">
                        <span className="sg-badge">{catLabel(inc.category)}</span>
                      </td>
                      <td className="px-3 py-2.5 font-semibold">{inc.title}</td>
                      <td className="px-3 py-2.5 font-mono text-xs">{inc.account_code || '—'}</td>
                      <td
                        className="px-3 py-2.5 text-end sg-num font-bold"
                        style={{ color: '#047857' }}
                      >
                        {money(inc.amount)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 4: TREASURY SAFE, BANK & CCP ACCOUNTS + INTERNAL TRANSFERS */}
      {activeTab === 'treasury' && structure && (
        <div className="space-y-6 min-w-0">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {structure.accounts.map((acc) => (
              <div key={acc.code} className="sg-card p-5 space-y-2 min-w-0">
                <div className="flex items-center justify-between gap-2">
                  <span className="sg-badge">
                    {t(`accountingPage.accType_${acc.account_type}`)}
                  </span>
                  <span className="font-mono text-xs font-bold">{acc.code}</span>
                </div>
                <div className="font-extrabold text-base truncate">{pickLocalized(acc)}</div>
                {acc.account_number && (
                  <div className="text-xs font-mono" style={{ color: 'var(--sg-text-muted)' }}>
                    {t('accountingPage.accountNumber')}: {acc.account_number}
                  </div>
                )}
                <div className="pt-2 border-t flex items-center justify-between text-xs" style={{ borderColor: 'var(--sg-border)' }}>
                  <span style={{ color: 'var(--sg-text-muted)' }}>
                    {t('accountingPage.openingBal')}: {money(acc.opening_balance)}
                  </span>
                </div>
                <div className="text-xl font-extrabold sg-num" style={{ color: '#0f766e' }}>
                  {money(acc.current_balance)}
                </div>
              </div>
            ))}
          </div>

          <div className="grid grid-cols-1 xl:grid-cols-[minmax(0,380px)_minmax(0,1fr)] gap-6 min-w-0">
            {canManage && (
              <form onSubmit={handleCreateTransfer} className="sg-card p-5 space-y-3.5 h-fit min-w-0">
                <h2 className="text-base font-extrabold flex items-center gap-2">
                  <ArrowLeftRight className="w-4 h-4" />
                  {t('accountingPage.transferFormTitle')}
                </h2>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.branch')}
                  </label>
                  <select
                    id="transfer-branch-select"
                    value={trBranchId}
                    onChange={(e) => setTrBranchId(e.target.value)}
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
                    {t('accountingPage.fromAccount')}
                  </label>
                  <select
                    id="transfer-from-select"
                    value={trFrom}
                    onChange={(e) => setTrFrom(e.target.value)}
                    className="sg-input"
                  >
                    {structure.accounts.map((a) => (
                      <option key={a.code} value={a.code}>
                        {pickLocalized(a)} ({a.code})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.toAccount')}
                  </label>
                  <select
                    id="transfer-to-select"
                    value={trTo}
                    onChange={(e) => setTrTo(e.target.value)}
                    className="sg-input"
                  >
                    {structure.accounts.map((a) => (
                      <option key={a.code} value={a.code}>
                        {pickLocalized(a)} ({a.code})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.amount')} *
                  </label>
                  <input
                    id="transfer-amount-input"
                    type="number"
                    required
                    min="0.01"
                    step="0.01"
                    value={trAmount}
                    onChange={(e) => setTrAmount(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('accountingPage.transferReason')} *
                  </label>
                  <input
                    id="transfer-notes-input"
                    type="text"
                    required
                    value={trNotes}
                    onChange={(e) => setTrNotes(e.target.value)}
                    className="sg-input"
                  />
                </div>
                <button
                  id="accounting-transfer-submit"
                  type="submit"
                  disabled={saving}
                  className="sg-btn-primary w-full justify-center"
                >
                  <ArrowLeftRight className="w-4 h-4" />
                  {t('accountingPage.submitTransfer')}
                </button>
              </form>
            )}

            <div className="sg-card p-5 space-y-3 overflow-x-auto min-w-0">
              <h2 className="text-base font-extrabold">{t('accountingPage.transfersHistory')}</h2>
              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="text-xs uppercase"
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                    }}
                  >
                    <th className="text-start px-3 py-2.5">{t('accountingPage.dateCol')}</th>
                    <th className="text-start px-3 py-2.5">{t('accountingPage.fromAccount')}</th>
                    <th className="text-start px-3 py-2.5">{t('accountingPage.toAccount')}</th>
                    <th className="text-start px-3 py-2.5">{t('accountingPage.transferReason')}</th>
                    <th className="text-end px-3 py-2.5">{t('accountingPage.amount')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                  {transfers.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="px-3 py-6 text-center">
                        {t('accountingPage.noRecords')}
                      </td>
                    </tr>
                  ) : (
                    transfers.map((tr) => (
                      <tr key={tr.id}>
                        <td className="px-3 py-2.5 text-xs sg-num">
                          {formatAlgiersDate(tr.transferred_at, df)}
                        </td>
                        <td className="px-3 py-2.5 font-semibold">{accLabel(tr.from_account_code)}</td>
                        <td className="px-3 py-2.5 font-semibold">{accLabel(tr.to_account_code)}</td>
                        <td className="px-3 py-2.5 text-xs">{tr.notes}</td>
                        <td className="px-3 py-2.5 text-end sg-num font-bold">
                          {money(tr.amount)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 5: CUSTOMER RECEIVABLES & SUPPLIER PAYABLES */}
      {activeTab === 'debts' && debts && (
        <div className="space-y-6 min-w-0">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('accountingPage.customerReceivables')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1" style={{ color: '#0f766e' }}>
                {money(debts.total_customer_receivables)}
              </div>
            </div>
            <div className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('accountingPage.supplierPayables')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1" style={{ color: '#b91c1c' }}>
                {money(debts.total_supplier_payables)}
              </div>
            </div>
            <div className="sg-card p-4 min-w-0">
              <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('accountingPage.netDebtPosition')}
              </div>
              <div
                className="text-xl font-extrabold sg-num mt-1"
                style={{
                  color: Number(debts.net_debt_position) >= 0 ? '#047857' : '#b91c1c',
                }}
              >
                {money(debts.net_debt_position)}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="sg-card p-5 space-y-3 overflow-x-auto min-w-0">
              <h2 className="text-base font-extrabold">{t('accountingPage.topCustomerDebtors')}</h2>
              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="text-xs uppercase"
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                    }}
                  >
                    <th className="text-start px-3 py-2">{t('customersPage.code')}</th>
                    <th className="text-start px-3 py-2">{t('customersPage.fullName')}</th>
                    <th className="text-end px-3 py-2">{t('customersPage.creditLimit')}</th>
                    <th className="text-end px-3 py-2">{t('customersPage.currentBalance')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                  {debts.customer_debtors.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-3 py-6 text-center">
                        {t('accountingPage.noRecords')}
                      </td>
                    </tr>
                  ) : (
                    debts.customer_debtors.map((c) => {
                      const cr = evaluateCustomerCredit(c.current_balance, c.credit_limit);
                      return (
                        <tr key={c.id}>
                          <td className="px-3 py-2 font-mono text-xs">{c.code}</td>
                          <td className="px-3 py-2 font-semibold">{c.full_name}</td>
                          <td className="px-3 py-2 text-end sg-num">{money(c.credit_limit)}</td>
                          <td
                            className="px-3 py-2 text-end sg-num font-bold"
                            style={{ color: cr.isOverLimit ? '#dc2626' : '#b45309' }}
                          >
                            {money(c.current_balance)}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            <div className="sg-card p-5 space-y-3 overflow-x-auto min-w-0">
              <h2 className="text-base font-extrabold">
                {t('accountingPage.topSupplierCreditors')}
              </h2>
              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="text-xs uppercase"
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                    }}
                  >
                    <th className="text-start px-3 py-2">{t('customersPage.code')}</th>
                    <th className="text-start px-3 py-2">{t('customersPage.fullName')}</th>
                    <th className="text-start px-3 py-2">{t('customersPage.phone')}</th>
                    <th className="text-end px-3 py-2">{t('customersPage.currentBalance')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                  {debts.supplier_creditors.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-3 py-6 text-center">
                        {t('accountingPage.noRecords')}
                      </td>
                    </tr>
                  ) : (
                    debts.supplier_creditors.map((s) => (
                      <tr key={s.id}>
                        <td className="px-3 py-2 font-mono text-xs">{s.code}</td>
                        <td className="px-3 py-2 font-semibold">{s.company_name}</td>
                        <td className="px-3 py-2 text-xs">{s.phone || '—'}</td>
                        <td
                          className="px-3 py-2 text-end sg-num font-bold"
                          style={{ color: '#b91c1c' }}
                        >
                          {money(s.current_balance)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* TAB 6: CONFIGURABLE CATEGORIES & ACCOUNTS */}
      {activeTab === 'config' && (
        <div className="space-y-6 min-w-0">
          <div className="sg-card p-5 space-y-4 overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-extrabold">
                {t('accountingPage.configCategoriesTitle')}
              </h2>
              {canManage && (
                <button
                  id="accounting-add-category-btn"
                  type="button"
                  onClick={() =>
                    setDraftCategories((prev) => [
                      ...prev,
                      {
                        code: `CAT_${prev.length + 1}`,
                        kind: 'expense',
                        name_ar: 'تصنيف جديد',
                        name_fr: 'Nouvelle catégorie',
                        name_en: 'New Category',
                      },
                    ])
                  }
                  className="sg-btn-secondary !py-1.5 !px-3 text-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  {t('accountingPage.addCategoryBtn')}
                </button>
              )}
            </div>
            <div className="space-y-2">
              {draftCategories.map((cat, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-1 sm:grid-cols-5 gap-2 items-center"
                >
                  <input
                    type="text"
                    disabled={!canManage}
                    value={cat.code}
                    onChange={(e) => {
                      const val = e.target.value.toUpperCase();
                      setDraftCategories((prev) =>
                        prev.map((c, i) => (i === idx ? { ...c, code: val } : c))
                      );
                    }}
                    placeholder={t('accountingPage.codeCol')}
                    className="sg-input font-mono text-xs"
                  />
                  <select
                    disabled={!canManage}
                    value={cat.kind}
                    onChange={(e) => {
                      const val = e.target.value as 'income' | 'expense';
                      setDraftCategories((prev) =>
                        prev.map((c, i) => (i === idx ? { ...c, kind: val } : c))
                      );
                    }}
                    className="sg-input text-xs"
                  >
                    <option value="expense">{t('accountingPage.kind_expense')}</option>
                    <option value="income">{t('accountingPage.kind_income')}</option>
                  </select>
                  <input
                    type="text"
                    disabled={!canManage}
                    value={cat.name_ar}
                    onChange={(e) =>
                      setDraftCategories((prev) =>
                        prev.map((c, i) => (i === idx ? { ...c, name_ar: e.target.value } : c))
                      )
                    }
                    placeholder={t('accountingPage.nameAr')}
                    className="sg-input text-xs"
                  />
                  <input
                    type="text"
                    disabled={!canManage}
                    value={cat.name_fr}
                    onChange={(e) =>
                      setDraftCategories((prev) =>
                        prev.map((c, i) => (i === idx ? { ...c, name_fr: e.target.value } : c))
                      )
                    }
                    placeholder={t('accountingPage.nameFr')}
                    className="sg-input text-xs"
                  />
                  <input
                    type="text"
                    disabled={!canManage}
                    value={cat.name_en}
                    onChange={(e) =>
                      setDraftCategories((prev) =>
                        prev.map((c, i) => (i === idx ? { ...c, name_en: e.target.value } : c))
                      )
                    }
                    placeholder={t('accountingPage.nameEn')}
                    className="sg-input text-xs"
                  />
                </div>
              ))}
            </div>
          </div>

          <div className="sg-card p-5 space-y-4 overflow-x-auto">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-extrabold">
                {t('accountingPage.configAccountsTitle')}
              </h2>
              {canManage && (
                <button
                  id="accounting-add-account-btn"
                  type="button"
                  onClick={() =>
                    setDraftAccounts((prev) => [
                      ...prev,
                      {
                        code: `BANK-${prev.length + 1}`,
                        account_type: 'bank',
                        name_ar: 'حساب بنكي جديد',
                        name_fr: 'Nouveau compte bancaire',
                        name_en: 'New Bank Account',
                        account_number: '',
                        opening_balance: '0.00',
                        current_balance: '0.00',
                        is_active: true,
                      },
                    ])
                  }
                  className="sg-btn-secondary !py-1.5 !px-3 text-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  {t('accountingPage.addAccountBtn')}
                </button>
              )}
            </div>
            <div className="space-y-2">
              {draftAccounts.map((acc, idx) => (
                <div
                  key={idx}
                  className="grid grid-cols-1 sm:grid-cols-6 gap-2 items-center"
                >
                  <input
                    type="text"
                    disabled={!canManage}
                    value={acc.code}
                    onChange={(e) => {
                      const val = e.target.value.toUpperCase();
                      setDraftAccounts((prev) =>
                        prev.map((a, i) => (i === idx ? { ...a, code: val } : a))
                      );
                    }}
                    className="sg-input font-mono text-xs"
                  />
                  <select
                    disabled={!canManage}
                    value={acc.account_type}
                    onChange={(e) => {
                      const val = e.target.value as 'bank' | 'ccp' | 'treasury';
                      setDraftAccounts((prev) =>
                        prev.map((a, i) => (i === idx ? { ...a, account_type: val } : a))
                      );
                    }}
                    className="sg-input text-xs"
                  >
                    <option value="treasury">{t('accountingPage.accType_treasury')}</option>
                    <option value="bank">{t('accountingPage.accType_bank')}</option>
                    <option value="ccp">{t('accountingPage.accType_ccp')}</option>
                  </select>
                  <input
                    type="text"
                    disabled={!canManage}
                    value={acc.name_ar}
                    onChange={(e) =>
                      setDraftAccounts((prev) =>
                        prev.map((a, i) => (i === idx ? { ...a, name_ar: e.target.value } : a))
                      )
                    }
                    placeholder={t('accountingPage.nameAr')}
                    className="sg-input text-xs"
                  />
                  <input
                    type="text"
                    disabled={!canManage}
                    value={acc.name_fr}
                    onChange={(e) =>
                      setDraftAccounts((prev) =>
                        prev.map((a, i) => (i === idx ? { ...a, name_fr: e.target.value } : a))
                      )
                    }
                    placeholder={t('accountingPage.nameFr')}
                    className="sg-input text-xs"
                  />
                  <input
                    type="text"
                    disabled={!canManage}
                    value={acc.account_number || ''}
                    onChange={(e) =>
                      setDraftAccounts((prev) =>
                        prev.map((a, i) =>
                          i === idx ? { ...a, account_number: e.target.value } : a
                        )
                      )
                    }
                    placeholder={t('accountingPage.accountNumber')}
                    className="sg-input font-mono text-xs"
                  />
                  <input
                    type="number"
                    step="0.01"
                    disabled={!canManage}
                    value={acc.opening_balance}
                    onChange={(e) =>
                      setDraftAccounts((prev) =>
                        prev.map((a, i) =>
                          i === idx ? { ...a, opening_balance: e.target.value } : a
                        )
                      )
                    }
                    placeholder={t('accountingPage.openingBal')}
                    className="sg-input sg-num text-xs"
                  />
                </div>
              ))}
            </div>

            {canManage && (
              <div className="flex justify-end pt-2">
                <button
                  id="accounting-save-config-btn"
                  type="button"
                  disabled={saving}
                  onClick={() => void handleSaveStructure()}
                  className="sg-btn-primary"
                >
                  {t('accountingPage.saveConfigBtn')}
                </button>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
