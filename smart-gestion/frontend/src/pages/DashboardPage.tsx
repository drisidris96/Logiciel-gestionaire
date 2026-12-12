import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowDownUp,
  Banknote,
  Building2,
  Calendar,
  CreditCard,
  PackageCheck,
  RefreshCw,
  RotateCcw,
  Search,
  ShoppingBag,
  TrendingUp,
  Truck,
  Users,
  Vault,
  Wallet,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchDashboardSummary, type DashboardFilterParams } from '../lib/api';
import { formatAlgiersDate, formatDzd } from '../lib/format';
import type { DashboardSummary, OrganizationSettings } from '../types';

interface DashboardPageProps {
  orgSettings: OrganizationSettings | null;
  onCacheStatusChange: (isCached: boolean) => void;
}

const PAGE_SIZE = 5;

export const DashboardPage: React.FC<DashboardPageProps> = ({
  orgSettings,
  onCacheStatusChange,
}) => {
  const { language, t, pickLocalized } = useI18n();

  const [filters, setFilters] = useState<DashboardFilterParams>({
    date_from: '',
    date_to: '',
    branch_id: '',
    business_activity_id: '',
    user_id: '',
  });
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [sortField, setSortField] = useState<'occurred_at' | 'amount'>('occurred_at');
  const [sortAsc, setSortAsc] = useState<boolean>(false);
  const [page, setPage] = useState<number>(1);

  const numberFmt = orgSettings?.number_format || '1 234,56';
  const dateFmt = orgSettings?.date_format || 'DD/MM/YYYY';

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    try {
      const { data, fromCache } = await fetchDashboardSummary(filters);
      setSummary(data);
      onCacheStatusChange(fromCache);
    } catch {
      // Handled gracefully
    } finally {
      setLoading(false);
    }
  }, [filters, onCacheStatusChange]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const money = useCallback(
    (val: string | number) =>
      formatDzd(
        val,
        language,
        numberFmt,
        summary?.currency_symbol || 'دج'
      ),
    [language, numberFmt, summary?.currency_symbol]
  );

  // Filtered, sorted & paginated recent transactions
  const filteredTransactions = useMemo(() => {
    if (!summary) return [];
    const q = searchQuery.trim().toLowerCase();
    const list = summary.recent_transactions.filter((tx) => {
      if (!q) return true;
      const branchName = pickLocalized({
        name_ar: tx.branch_name_ar,
        name_fr: tx.branch_name_fr,
        name_en: tx.branch_name_en,
      }).toLowerCase();
      return (
        tx.reference_number.toLowerCase().includes(q) ||
        (tx.partner_name || '').toLowerCase().includes(q) ||
        branchName.includes(q)
      );
    });

    list.sort((a, b) => {
      const cmp =
        sortField === 'amount'
          ? Number(a.amount) - Number(b.amount)
          : new Date(a.occurred_at).getTime() - new Date(b.occurred_at).getTime();
      return sortAsc ? cmp : -cmp;
    });
    return list;
  }, [summary, searchQuery, sortField, sortAsc, pickLocalized]);

  const totalPages = Math.max(1, Math.ceil(filteredTransactions.length / PAGE_SIZE));
  const paginatedTransactions = filteredTransactions.slice(
    (page - 1) * PAGE_SIZE,
    page * PAGE_SIZE
  );

  // Max value for SVG bar chart scaling
  const chartMax = useMemo(() => {
    if (!summary || summary.sales_chart.length === 0) return 1;
    let maxVal = 1;
    for (const pt of summary.sales_chart) {
      maxVal = Math.max(
        maxVal,
        Number(pt.sales_total) || 0,
        Number(pt.purchases_total) || 0,
        Number(pt.profit_estimate) || 0
      );
    }
    return maxVal;
  }, [summary]);

  const toggleSort = (field: 'occurred_at' | 'amount') => {
    if (sortField === field) {
      setSortAsc((prev) => !prev);
    } else {
      setSortField(field);
      setSortAsc(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">
            {t('dashboard.title')}
          </h1>
          <p className="text-sm mt-0.5" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('dashboard.subtitle')}
          </p>
        </div>

        <button
          id="dashboard-refresh-btn"
          type="button"
          onClick={loadDashboard}
          className="sg-btn-secondary"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          <span>{t('dashboard.filters.refresh')}</span>
        </button>
      </div>

      {/* Multi-Dimensional Filter Bar (Date, Branch, Business Activity, User) */}
      <section className="sg-card p-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
          <div>
            <label
              htmlFor="filter-date-from"
              className="block text-xs font-bold mb-1"
              style={{ color: 'var(--sg-text-secondary)' }}
            >
              <Calendar className="w-3.5 h-3.5 inline mx-1" />
              {t('dashboard.filters.dateFrom')}
            </label>
            <input
              id="filter-date-from"
              type="date"
              value={filters.date_from || ''}
              onChange={(e) => {
                setPage(1);
                setFilters((f) => ({ ...f, date_from: e.target.value }));
              }}
              className="sg-input !min-h-10 !text-xs"
            />
          </div>

          <div>
            <label
              htmlFor="filter-date-to"
              className="block text-xs font-bold mb-1"
              style={{ color: 'var(--sg-text-secondary)' }}
            >
              <Calendar className="w-3.5 h-3.5 inline mx-1" />
              {t('dashboard.filters.dateTo')}
            </label>
            <input
              id="filter-date-to"
              type="date"
              value={filters.date_to || ''}
              onChange={(e) => {
                setPage(1);
                setFilters((f) => ({ ...f, date_to: e.target.value }));
              }}
              className="sg-input !min-h-10 !text-xs"
            />
          </div>

          <div>
            <label
              htmlFor="filter-branch"
              className="block text-xs font-bold mb-1"
              style={{ color: 'var(--sg-text-secondary)' }}
            >
              <Building2 className="w-3.5 h-3.5 inline mx-1" />
              {t('dashboard.filters.branch')}
            </label>
            <select
              id="filter-branch"
              value={filters.branch_id || ''}
              onChange={(e) => {
                setPage(1);
                setFilters((f) => ({ ...f, branch_id: e.target.value }));
              }}
              className="sg-input !min-h-10 !text-xs"
            >
              <option value="">{t('dashboard.filters.allBranches')}</option>
              {summary?.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {pickLocalized(b)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="filter-activity"
              className="block text-xs font-bold mb-1"
              style={{ color: 'var(--sg-text-secondary)' }}
            >
              {t('dashboard.filters.activity')}
            </label>
            <select
              id="filter-activity"
              value={filters.business_activity_id || ''}
              onChange={(e) => {
                setPage(1);
                setFilters((f) => ({ ...f, business_activity_id: e.target.value }));
              }}
              className="sg-input !min-h-10 !text-xs"
            >
              <option value="">{t('dashboard.filters.allActivities')}</option>
              {summary?.business_activities.map((a) => (
                <option key={a.id} value={a.id}>
                  {pickLocalized(a)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="filter-user"
              className="block text-xs font-bold mb-1"
              style={{ color: 'var(--sg-text-secondary)' }}
            >
              {t('dashboard.filters.user')}
            </label>
            <select
              id="filter-user"
              value={filters.user_id || ''}
              onChange={(e) => {
                setPage(1);
                setFilters((f) => ({ ...f, user_id: e.target.value }));
              }}
              className="sg-input !min-h-10 !text-xs"
            >
              <option value="">{t('dashboard.filters.allUsers')}</option>
              {summary?.users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.full_name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <button
              id="filter-reset-btn"
              type="button"
              onClick={() => {
                setPage(1);
                setFilters({
                  date_from: '',
                  date_to: '',
                  branch_id: '',
                  business_activity_id: '',
                  user_id: '',
                });
              }}
              className="sg-btn-secondary w-full !min-h-10 !text-xs"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>{t('dashboard.filters.reset')}</span>
            </button>
          </div>
        </div>
      </section>

      {/* Primary Financial & Operational KPI Grid (12 Core Cards) */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-4">
        {[
          {
            id: 'kpi-total-sales',
            label: t('dashboard.kpis.totalSales'),
            value: money(summary?.total_sales ?? '0.00'),
            icon: TrendingUp,
            accent: 'var(--sg-brand)',
          },
          {
            id: 'kpi-daily-revenue',
            label: t('dashboard.kpis.dailyRevenue'),
            value: money(summary?.daily_revenue ?? '0.00'),
            icon: Banknote,
            accent: 'var(--sg-success)',
          },
          {
            id: 'kpi-monthly-revenue',
            label: t('dashboard.kpis.monthlyRevenue'),
            value: money(summary?.monthly_revenue ?? '0.00'),
            icon: Wallet,
            accent: 'var(--sg-brand)',
          },
          {
            id: 'kpi-net-profit',
            label: t('dashboard.kpis.netProfit'),
            value: money(summary?.net_profit ?? '0.00'),
            icon: TrendingUp,
            accent: 'var(--sg-success)',
          },
          {
            id: 'kpi-total-purchases',
            label: t('dashboard.kpis.totalPurchases'),
            value: money(summary?.total_purchases ?? '0.00'),
            icon: ShoppingBag,
            accent: 'var(--sg-text-secondary)',
          },
          {
            id: 'kpi-expenses',
            label: t('dashboard.kpis.expenses'),
            value: money(summary?.total_expenses ?? '0.00'),
            icon: CreditCard,
            accent: 'var(--sg-warning)',
          },
          {
            id: 'kpi-customer-debts',
            label: t('dashboard.kpis.customerDebts'),
            value: money(summary?.outstanding_customer_debts ?? '0.00'),
            icon: Users,
            accent: 'var(--sg-warning)',
          },
          {
            id: 'kpi-supplier-debts',
            label: t('dashboard.kpis.supplierDebts'),
            value: money(summary?.outstanding_supplier_debts ?? '0.00'),
            icon: Truck,
            accent: 'var(--sg-danger)',
          },
          {
            id: 'kpi-cash-balance',
            label: t('dashboard.kpis.cashBalance'),
            value: money(summary?.cash_register_balance ?? '0.00'),
            icon: Vault,
            accent: 'var(--sg-brand)',
          },
          {
            id: 'kpi-inventory-value',
            label: t('dashboard.kpis.inventoryValue'),
            value: money(summary?.inventory_value ?? '0.00'),
            icon: PackageCheck,
            accent: 'var(--sg-brand)',
          },
          {
            id: 'kpi-customer-count',
            label: t('dashboard.kpis.customerCount'),
            value: String(summary?.customer_count ?? 0),
            icon: Users,
            accent: 'var(--sg-text-secondary)',
          },
          {
            id: 'kpi-supplier-count',
            label: t('dashboard.kpis.supplierCount'),
            value: String(summary?.supplier_count ?? 0),
            icon: Truck,
            accent: 'var(--sg-text-secondary)',
          },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.id}
              id={card.id}
              className="sg-card sg-card-interactive p-4 flex items-start justify-between gap-3"
            >
              <div className="min-w-0">
                <div
                  className="text-xs font-bold mb-1.5"
                  style={{ color: 'var(--sg-text-muted)' }}
                >
                  {card.label}
                </div>
                <div className="text-base sm:text-lg font-extrabold sg-num whitespace-nowrap">
                  {card.value}
                </div>
              </div>
              <div
                className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0"
                style={{ backgroundColor: 'var(--sg-surface-muted)', color: card.accent }}
              >
                <Icon className="w-5 h-5" />
              </div>
            </div>
          );
        })}
      </section>

      {/* Business Performance Indicators Strip */}
      <section className="sg-card p-5">
        <h2 className="text-sm font-extrabold mb-3">{t('dashboard.performance.title')}</h2>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="sg-surface-muted rounded-xl p-3.5">
            <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('dashboard.performance.grossMargin')}
            </div>
            <div className="text-lg font-extrabold sg-num mt-1">
              {summary?.performance_indicators.gross_margin_percent ?? '0.00'}%
            </div>
          </div>
          <div className="sg-surface-muted rounded-xl p-3.5">
            <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('dashboard.performance.collectionRate')}
            </div>
            <div className="text-lg font-extrabold sg-num mt-1">
              {summary?.performance_indicators.collection_rate_percent ?? '0.00'}%
            </div>
          </div>
          <div className="sg-surface-muted rounded-xl p-3.5">
            <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('dashboard.performance.averageBasket')}
            </div>
            <div className="text-lg font-extrabold sg-num mt-1">
              {money(summary?.performance_indicators.average_basket_dzd ?? '0.00')}
            </div>
          </div>
          <div className="sg-surface-muted rounded-xl p-3.5">
            <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
              {t('dashboard.performance.activeSessions')}
            </div>
            <div className="text-lg font-extrabold sg-num mt-1">
              {summary?.performance_indicators.active_sessions_count ?? 0}
            </div>
          </div>
        </div>
      </section>

      {/* Sales Chart + Low-Stock Alerts */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* 7-Day Sales, Purchases & Profit Vector Bar Chart */}
        <div className="sg-card p-5 lg:col-span-2 flex flex-col justify-between">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <h2 className="text-base font-extrabold">{t('dashboard.chart.title')}</h2>
            <div className="flex items-center gap-4 text-xs font-semibold">
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="w-3 h-3 rounded-sm inline-block"
                  style={{ backgroundColor: 'var(--sg-brand)' }}
                />
                {t('dashboard.chart.sales')}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="w-3 h-3 rounded-sm inline-block"
                  style={{ backgroundColor: '#64748b' }}
                />
                {t('dashboard.chart.purchases')}
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span
                  className="w-3 h-3 rounded-sm inline-block"
                  style={{ backgroundColor: 'var(--sg-success)' }}
                />
                {t('dashboard.chart.profit')}
              </span>
            </div>
          </div>

          <div className="w-full overflow-x-auto">
            <svg
              viewBox="0 0 640 220"
              className="w-full h-52"
              role="img"
              aria-label={t('dashboard.chart.title')}
            >
              {[0, 0.25, 0.5, 0.75, 1].map((ratio) => {
                const y = 180 - ratio * 150;
                return (
                  <line
                    key={ratio}
                    x1={24}
                    y1={y}
                    x2={620}
                    y2={y}
                    stroke="var(--sg-border)"
                    strokeDasharray="3 3"
                  />
                );
              })}

              {summary?.sales_chart.map((pt, idx) => {
                const groupX = 42 + idx * 82;
                const salesH = Math.max(2, (Number(pt.sales_total) / chartMax) * 150);
                const purchH = Math.max(2, (Number(pt.purchases_total) / chartMax) * 150);
                const profH = Math.max(2, (Math.max(0, Number(pt.profit_estimate)) / chartMax) * 150);

                return (
                  <g key={pt.date_label}>
                    <rect
                      x={groupX}
                      y={180 - salesH}
                      width={16}
                      height={salesH}
                      rx={4}
                      fill="var(--sg-brand)"
                    >
                      <title>{`${pt.date_label} • ${t('dashboard.chart.sales')}: ${money(pt.sales_total)}`}</title>
                    </rect>
                    <rect
                      x={groupX + 19}
                      y={180 - purchH}
                      width={16}
                      height={purchH}
                      rx={4}
                      fill="#64748b"
                    >
                      <title>{`${pt.date_label} • ${t('dashboard.chart.purchases')}: ${money(pt.purchases_total)}`}</title>
                    </rect>
                    <rect
                      x={groupX + 38}
                      y={180 - profH}
                      width={16}
                      height={profH}
                      rx={4}
                      fill="var(--sg-success)"
                    >
                      <title>{`${pt.date_label} • ${t('dashboard.chart.profit')}: ${money(pt.profit_estimate)}`}</title>
                    </rect>
                    <text
                      x={groupX + 27}
                      y={202}
                      textAnchor="middle"
                      fontSize="11"
                      fill="var(--sg-text-muted)"
                      fontFamily="var(--font-mono)"
                    >
                      {pt.date_label}
                    </text>
                  </g>
                );
              })}
            </svg>
          </div>
        </div>

        {/* Low-Stock Alerts Card */}
        <div className="sg-card p-5 flex flex-col">
          <div className="flex items-center justify-between gap-2 mb-4">
            <h2 className="text-base font-extrabold flex items-center gap-2">
              <AlertTriangle className="w-4.5 h-4.5" style={{ color: 'var(--sg-warning)' }} />
              <span>{t('dashboard.lowStock.title')}</span>
            </h2>
            <span
              className="sg-badge sg-num"
              style={{
                backgroundColor: 'var(--sg-warning-soft)',
                color: 'var(--sg-warning)',
              }}
            >
              {summary?.low_stock_alerts.length ?? 0}
            </span>
          </div>

          {!summary || summary.low_stock_alerts.length === 0 ? (
            <div
              className="flex-1 flex items-center justify-center text-sm text-center py-8"
              style={{ color: 'var(--sg-text-muted)' }}
            >
              {t('dashboard.lowStock.empty')}
            </div>
          ) : (
            <ul className="space-y-3">
              {summary.low_stock_alerts.map((item) => (
                <li
                  key={`${item.item_id}-${item.warehouse_name_en}`}
                  className="sg-surface-muted rounded-xl p-3"
                >
                  <div className="font-bold text-sm leading-snug">
                    {pickLocalized(item)}
                  </div>
                  <div
                    className="text-xs mt-1 flex items-center justify-between"
                    style={{ color: 'var(--sg-text-muted)' }}
                  >
                    <span className="sg-num">{item.sku}</span>
                    <span>
                      {pickLocalized({
                        name_ar: item.warehouse_name_ar,
                        name_fr: item.warehouse_name_fr,
                        name_en: item.warehouse_name_en,
                      })}
                    </span>
                  </div>
                  <div className="mt-2 flex items-center justify-between text-xs font-bold">
                    <span style={{ color: 'var(--sg-danger)' }}>
                      {t('dashboard.lowStock.current')}:{' '}
                      <span className="sg-num">{item.quantity_on_hand}</span>
                    </span>
                    <span style={{ color: 'var(--sg-text-secondary)' }}>
                      {t('dashboard.lowStock.minimum')}:{' '}
                      <span className="sg-num">{item.min_stock_level}</span>
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Recent Transactions Table with Search, Sorting & Pagination */}
      <section className="sg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h2 className="text-base font-extrabold">{t('dashboard.transactions.title')}</h2>

          <div className="relative w-full sm:w-72">
            <Search
              className="w-4 h-4 absolute top-3 start-3 pointer-events-none"
              style={{ color: 'var(--sg-text-muted)' }}
            />
            <input
              id="transactions-search-input"
              type="search"
              value={searchQuery}
              onChange={(e) => {
                setPage(1);
                setSearchQuery(e.target.value);
              }}
              placeholder={t('dashboard.transactions.searchPlaceholder')}
              className="sg-input !min-h-10 !ps-9 !text-xs"
            />
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr
                className="text-xs uppercase"
                style={{
                  borderBottom: '1px solid var(--sg-border)',
                  color: 'var(--sg-text-muted)',
                }}
              >
                <th className="py-2.5 px-3 text-start font-bold">
                  {t('dashboard.transactions.reference')}
                </th>
                <th className="py-2.5 px-3 text-start font-bold">
                  {t('dashboard.transactions.type')}
                </th>
                <th className="py-2.5 px-3 text-start font-bold">
                  {t('dashboard.transactions.branch')}
                </th>
                <th className="py-2.5 px-3 text-start font-bold">
                  {t('dashboard.transactions.partner')}
                </th>
                <th className="py-2.5 px-3 text-start font-bold">
                  <button
                    id="sort-amount-btn"
                    type="button"
                    onClick={() => toggleSort('amount')}
                    className="inline-flex items-center gap-1 font-bold cursor-pointer"
                  >
                    <span>{t('dashboard.transactions.amount')}</span>
                    <ArrowDownUp className="w-3.5 h-3.5" />
                  </button>
                </th>
                <th className="py-2.5 px-3 text-start font-bold">
                  {t('dashboard.transactions.status')}
                </th>
                <th className="py-2.5 px-3 text-start font-bold">
                  <button
                    id="sort-date-btn"
                    type="button"
                    onClick={() => toggleSort('occurred_at')}
                    className="inline-flex items-center gap-1 font-bold cursor-pointer"
                  >
                    <span>{t('dashboard.transactions.date')}</span>
                    <ArrowDownUp className="w-3.5 h-3.5" />
                  </button>
                </th>
              </tr>
            </thead>
            <tbody>
              {paginatedTransactions.length === 0 ? (
                <tr>
                  <td
                    colSpan={7}
                    className="py-8 text-center text-sm"
                    style={{ color: 'var(--sg-text-muted)' }}
                  >
                    {t('dashboard.transactions.empty')}
                  </td>
                </tr>
              ) : (
                paginatedTransactions.map((tx) => (
                  <tr
                    key={`${tx.transaction_type}-${tx.id}`}
                    style={{ borderBottom: '1px solid var(--sg-border)' }}
                  >
                    <td className="py-3 px-3 font-bold sg-num">{tx.reference_number}</td>
                    <td className="py-3 px-3">
                      {t(`dashboard.transactions.types.${tx.transaction_type}`)}
                    </td>
                    <td className="py-3 px-3">
                      {pickLocalized({
                        name_ar: tx.branch_name_ar,
                        name_fr: tx.branch_name_fr,
                        name_en: tx.branch_name_en,
                      })}
                    </td>
                    <td className="py-3 px-3">
                      {tx.partner_name || t('dashboard.transactions.walkIn')}
                    </td>
                    <td className="py-3 px-3 font-extrabold sg-num">{money(tx.amount)}</td>
                    <td className="py-3 px-3">
                      <span
                        className="sg-badge"
                        style={{
                          backgroundColor:
                            tx.status === 'completed'
                              ? 'var(--sg-success-soft)'
                              : 'var(--sg-warning-soft)',
                          color:
                            tx.status === 'completed'
                              ? 'var(--sg-success)'
                              : 'var(--sg-warning)',
                        }}
                      >
                        {t(`dashboard.transactions.statuses.${tx.status}`)}
                      </span>
                    </td>
                    <td
                      className="py-3 px-3 text-xs sg-num"
                      style={{ color: 'var(--sg-text-secondary)' }}
                    >
                      {formatAlgiersDate(tx.occurred_at, dateFmt)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Controls */}
        <div className="mt-4 flex items-center justify-between text-xs">
          <span style={{ color: 'var(--sg-text-muted)' }}>
            {t('dashboard.transactions.pageOf', { current: page, total: totalPages })}
          </span>
          <div className="flex items-center gap-2">
            <button
              id="tx-prev-page"
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="sg-btn-secondary !min-h-8 !px-3 !text-xs disabled:opacity-40"
            >
              {t('dashboard.transactions.prev')}
            </button>
            <button
              id="tx-next-page"
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="sg-btn-secondary !min-h-8 !px-3 !text-xs disabled:opacity-40"
            >
              {t('dashboard.transactions.next')}
            </button>
          </div>
        </div>
      </section>
    </div>
  );
};
