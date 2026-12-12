import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  FileDown,
  FileSpreadsheet,
  RefreshCw,
  X,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchBranches } from '../lib/api';
import {
  downloadAnalyticsReportPdf,
  downloadAnalyticsReportXlsx,
  fetchAnalyticsReport,
} from '../lib/financeApi';
import { formatDzd } from '../lib/format';
import type { BranchDetail, OrganizationSettings, UserProfile } from '../types';
import type { AnalyticsReport, ReportType } from '../types/finance';

interface ReportsPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

const REPORT_TYPES: ReportType[] = [
  'sales',
  'purchases',
  'profit',
  'expenses',
  'inventory',
  'customers',
  'suppliers',
  'cashier',
  'user_activity',
  'branches',
  'products',
  'activities',
];

export const ReportsPage: React.FC<ReportsPageProps> = ({ orgSettings }) => {
  const { t, language, pickLocalized } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);

  const [reportType, setReportType] = useState<ReportType>('sales');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [branchId, setBranchId] = useState('');
  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [report, setReport] = useState<AnalyticsReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReport = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetchAnalyticsReport({
        report_type: reportType,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        branch_id: branchId || undefined,
      });
      setReport(res);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  }, [branchId, dateFrom, dateTo, reportType]);

  useEffect(() => {
    void loadReport();
  }, [loadReport]);

  useEffect(() => {
    void fetchBranches()
      .then((brs) => setBranches(brs))
      .catch(() => {});
  }, []);

  const handleExportPdf = async () => {
    setExporting(true);
    try {
      await downloadAnalyticsReportPdf({
        report_type: reportType,
        language,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        branch_id: branchId || undefined,
      });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setExporting(false);
    }
  };

  const handleExportXlsx = async () => {
    setExporting(true);
    try {
      await downloadAnalyticsReportXlsx({
        report_type: reportType,
        language,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        branch_id: branchId || undefined,
      });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setExporting(false);
    }
  };

  const localizedTitle = report
    ? language === 'ar'
      ? report.title_ar
      : language === 'fr'
      ? report.title_fr
      : report.title_en
    : '';

  return (
    <div className="space-y-6 min-w-0 max-w-full">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-extrabold flex items-center gap-2.5">
            <BarChart3 className="w-7 h-7 shrink-0" style={{ color: 'var(--sg-brand)' }} />
            <span className="truncate">{t('reportsPage.title')}</span>
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('reportsPage.subtitle')}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            id="reports-export-pdf-btn"
            type="button"
            disabled={exporting}
            onClick={() => void handleExportPdf()}
            className="sg-btn-primary"
          >
            <FileDown className="w-4 h-4" />
            {t('reportsPage.exportPdfBtn')}
          </button>
          <button
            id="reports-export-xlsx-btn"
            type="button"
            disabled={exporting}
            onClick={() => void handleExportXlsx()}
            className="sg-btn-secondary"
          >
            <FileSpreadsheet className="w-4 h-4" />
            {t('reportsPage.exportXlsxBtn')}
          </button>
        </div>
      </div>

      {error && (
        <div
          className="sg-card p-3.5 flex items-center justify-between gap-3 text-sm font-semibold"
          style={{ borderColor: '#ef4444', color: '#b91c1c' }}
        >
          <span>{error}</span>
          <button
            id="reports-error-close"
            type="button"
            onClick={() => setError(null)}
            className="cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* 12 Report Types Selector Chips */}
      <div className="sg-card p-4 space-y-4">
        <div className="flex flex-wrap gap-2">
          {REPORT_TYPES.map((rt) => {
            const active = reportType === rt;
            return (
              <button
                key={rt}
                id={`report-type-btn-${rt}`}
                type="button"
                onClick={() => setReportType(rt)}
                className="px-3 py-1.5 rounded-xl text-xs sm:text-sm font-bold transition-colors cursor-pointer"
                style={{
                  backgroundColor: active ? 'var(--sg-brand)' : 'var(--sg-surface-muted)',
                  color: active ? '#ffffff' : 'var(--sg-text-secondary)',
                }}
              >
                {t(`reportsPage.types.${rt}`)}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-end gap-3 pt-2 border-t" style={{ borderColor: 'var(--sg-border)' }}>
          <div>
            <label className="block text-xs font-bold mb-1">{t('reportsPage.dateFrom')}</label>
            <input
              id="reports-date-from"
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="sg-input !w-auto text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-bold mb-1">{t('reportsPage.dateTo')}</label>
            <input
              id="reports-date-to"
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="sg-input !w-auto text-xs"
            />
          </div>
          <div>
            <label className="block text-xs font-bold mb-1">{t('reportsPage.branch')}</label>
            <select
              id="reports-branch-select"
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              className="sg-input !w-auto text-xs min-w-[160px]"
            >
              <option value="">{t('reportsPage.allBranches')}</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {pickLocalized(b)}
                </option>
              ))}
            </select>
          </div>
          <button
            id="reports-refresh-btn"
            type="button"
            onClick={() => void loadReport()}
            className="sg-btn-secondary !py-2 !px-3.5 text-xs"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            {t('reportsPage.generateBtn')}
          </button>
        </div>
      </div>

      {loading && !report ? (
        <div className="sg-card p-8 text-center text-sm font-bold">
          {t('reportsPage.loading')}
        </div>
      ) : (
        report && (
          <div className="space-y-4 min-w-0">
            {/* Report KPI Strip */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {report.kpis.map((kpi) => {
                const label =
                  language === 'ar'
                    ? kpi.label_ar
                    : language === 'fr'
                    ? kpi.label_fr
                    : kpi.label_en;
                return (
                  <div key={kpi.key} className="sg-card p-4 min-w-0">
                    <div className="text-xs font-bold" style={{ color: 'var(--sg-text-muted)' }}>
                      {label}
                    </div>
                    <div className="text-xl font-extrabold sg-num mt-1 truncate">
                      {kpi.is_money ? money(kpi.value) : kpi.value}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Dynamic Report Table */}
            <div className="sg-card p-5 space-y-3 overflow-x-auto">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-base font-extrabold">{localizedTitle}</h2>
                <span className="sg-badge sg-num">
                  {t('reportsPage.rowsCount')}: {report.rows.length}
                </span>
              </div>

              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="text-xs uppercase"
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                    }}
                  >
                    {report.columns.map((col) => {
                      const colLabel =
                        language === 'ar'
                          ? col.label_ar
                          : language === 'fr'
                          ? col.label_fr
                          : col.label_en;
                      return (
                        <th
                          key={col.key}
                          className={`px-3.5 py-2.5 ${
                            col.align === 'end' ? 'text-end' : 'text-start'
                          }`}
                        >
                          {colLabel}
                        </th>
                      );
                    })}
                  </tr>
                </thead>
                <tbody className="divide-y" style={{ borderColor: 'var(--sg-border)' }}>
                  {report.rows.length === 0 ? (
                    <tr>
                      <td
                        colSpan={report.columns.length}
                        className="px-4 py-8 text-center"
                        style={{ color: 'var(--sg-text-muted)' }}
                      >
                        {t('reportsPage.noData')}
                      </td>
                    </tr>
                  ) : (
                    report.rows.map((row, idx) => (
                      <tr key={idx} className="hover:bg-black/[0.02]">
                        {report.columns.map((col) => {
                          const raw = row[col.key] ?? '—';
                          return (
                            <td
                              key={col.key}
                              className={`px-3.5 py-2.5 ${
                                col.align === 'end' ? 'text-end sg-num font-semibold' : 'text-start'
                              }`}
                            >
                              {col.is_money ? money(raw) : raw}
                            </td>
                          );
                        })}
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )
      )}
    </div>
  );
};
