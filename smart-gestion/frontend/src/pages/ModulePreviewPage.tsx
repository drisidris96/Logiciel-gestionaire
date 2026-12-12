import React from 'react';
import { ArrowLeft, ArrowRight, CheckCircle2, Database, Layers, Server } from 'lucide-react';
import { useI18n } from '../i18n';
import type { NavKey } from '../types';

interface ModulePreviewPageProps {
  moduleKey: NavKey;
  onBackToDashboard: () => void;
}

const MODULE_SPECS: Record<
  string,
  { phase: number; tables: string[]; endpoints: string[] }
> = {
  pos: {
    phase: 4,
    tables: ['sales', 'sale_items', 'payments', 'cash_sessions', 'inventory', 'stock_movements'],
    endpoints: ['POST /api/v1/pos/sales', 'POST /api/v1/pos/returns', 'GET /api/v1/pos/receipts/{id}/pdf'],
  },
  items: {
    phase: 3,
    tables: ['items', 'item_categories', 'units', 'custom_fields'],
    endpoints: ['GET /api/v1/items', 'POST /api/v1/items', 'GET /api/v1/categories', 'GET /api/v1/units'],
  },
  barcodes: {
    phase: 3,
    tables: ['item_barcodes', 'items', 'documents'],
    endpoints: ['POST /api/v1/barcodes/generate', 'GET /api/v1/barcodes/lookup/{code}', 'POST /api/v1/barcodes/labels/pdf'],
  },
  inventory: {
    phase: 5,
    tables: ['warehouses', 'inventory', 'stock_movements'],
    endpoints: ['GET /api/v1/warehouses', 'POST /api/v1/inventory/transfers', 'POST /api/v1/inventory/adjustments'],
  },
  purchases: {
    phase: 5,
    tables: ['purchases', 'purchase_items', 'suppliers', 'payments'],
    endpoints: ['GET /api/v1/purchases', 'POST /api/v1/purchases', 'POST /api/v1/purchases/{id}/payments'],
  },
  customers: {
    phase: 6,
    tables: ['customers', 'sales', 'payments'],
    endpoints: ['GET /api/v1/customers', 'POST /api/v1/customers', 'GET /api/v1/customers/{id}/statement'],
  },
  suppliers: {
    phase: 5,
    tables: ['suppliers', 'purchases', 'payments'],
    endpoints: ['GET /api/v1/suppliers', 'POST /api/v1/suppliers', 'GET /api/v1/suppliers/{id}/statement'],
  },
  cash_register: {
    phase: 4,
    tables: ['cash_registers', 'cash_sessions', 'cash_transactions'],
    endpoints: ['POST /api/v1/cash-sessions/open', 'POST /api/v1/cash-sessions/{id}/close', 'POST /api/v1/cash-transactions'],
  },
  accounting: {
    phase: 6,
    tables: ['payments', 'expenses', 'sales', 'purchases', 'currencies'],
    endpoints: ['GET /api/v1/accounting/profit-loss', 'POST /api/v1/expenses', 'GET /api/v1/accounting/daily-summary'],
  },
  travel_agency: {
    phase: 7,
    tables: ['travel_files', 'customers', 'payments', 'documents'],
    endpoints: ['GET /api/v1/travel/files', 'POST /api/v1/travel/files', 'GET /api/v1/travel/files/{id}/print'],
  },
  reports: {
    phase: 6,
    tables: ['sales', 'purchases', 'inventory', 'expenses', 'audit_logs'],
    endpoints: ['GET /api/v1/reports/sales/export.pdf', 'GET /api/v1/reports/financial/export.xlsx'],
  },
  users: {
    phase: 2,
    tables: ['users', 'roles', 'permissions', 'role_permissions', 'user_roles', 'audit_logs'],
    endpoints: ['GET /api/v1/users', 'POST /api/v1/users', 'GET /api/v1/roles', 'GET /api/v1/audit-logs'],
  },
  backups: {
    phase: 10,
    tables: ['audit_logs', 'settings', 'sync_operations'],
    endpoints: ['POST /api/v1/backups/create', 'POST /api/v1/backups/verify', 'POST /api/v1/backups/restore'],
  },
};

export const ModulePreviewPage: React.FC<ModulePreviewPageProps> = ({
  moduleKey,
  onBackToDashboard,
}) => {
  const { dir, t } = useI18n();
  const spec = MODULE_SPECS[moduleKey] || {
    phase: 2,
    tables: ['organizations', 'branches'],
    endpoints: ['/api/v1'],
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div className="sg-card p-6 sm:p-8 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span
            className="sg-badge"
            style={{
              backgroundColor: 'var(--sg-brand-soft)',
              color: 'var(--sg-brand)',
            }}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>{t('modulePreview.badge')}</span>
          </span>

          <span
            className="sg-badge sg-num"
            style={{
              backgroundColor: 'var(--sg-surface-muted)',
              color: 'var(--sg-text)',
            }}
          >
            {t('modulePreview.phaseLabel')}: {t('modulePreview.phasePrefix')} {spec.phase}
          </span>
        </div>

        <h1 className="text-2xl font-extrabold tracking-tight">
          {t(`nav.${moduleKey}`)}
        </h1>

        <p className="text-sm leading-relaxed" style={{ color: 'var(--sg-text-secondary)' }}>
          {t('modulePreview.honestyNotice')}
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
          <div className="sg-surface-muted rounded-xl p-4 space-y-2.5">
            <div className="text-xs font-extrabold flex items-center gap-2">
              <Database className="w-4 h-4" style={{ color: 'var(--sg-success)' }} />
              <span>{t('modulePreview.dbReadyTitle')}</span>
            </div>
            <ul className="space-y-1.5">
              {spec.tables.map((tbl) => (
                <li
                  key={tbl}
                  className="text-xs flex items-center gap-2 font-semibold sg-num"
                >
                  <CheckCircle2
                    className="w-3.5 h-3.5 shrink-0"
                    style={{ color: 'var(--sg-success)' }}
                  />
                  <span>{tbl}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="sg-surface-muted rounded-xl p-4 space-y-2.5">
            <div className="text-xs font-extrabold flex items-center gap-2">
              <Server className="w-4 h-4" style={{ color: 'var(--sg-brand)' }} />
              <span>{t('modulePreview.apiTitle')}</span>
            </div>
            <ul className="space-y-1.5">
              {spec.endpoints.map((ep) => (
                <li
                  key={ep}
                  className="text-xs font-semibold sg-num"
                  style={{ color: 'var(--sg-text-secondary)' }}
                >
                  {ep}
                </li>
              ))}
            </ul>
          </div>
        </div>

        <div className="pt-2">
          <button
            id="module-back-dashboard-btn"
            type="button"
            onClick={onBackToDashboard}
            className="sg-btn-primary"
          >
            {dir === 'rtl' ? (
              <ArrowRight className="w-4 h-4" />
            ) : (
              <ArrowLeft className="w-4 h-4" />
            )}
            <span>{t('modulePreview.backToDashboard')}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
