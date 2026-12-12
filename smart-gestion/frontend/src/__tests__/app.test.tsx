import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { I18nProvider } from '../i18n';
import { Sidebar } from '../components/Sidebar';
import { formatDzd } from '../lib/format';
import App from '../App';
import type { UserProfile } from '../types';

describe('SMART GESTION Phase 1 & Phase 2 Frontend Suite', () => {
  beforeEach(() => {
    window.localStorage.clear();
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          status: 'ok',
          app_name: 'SMART GESTION',
          version: '0.2.0-phase2',
          database_status: 'connected',
          database_engine: 'postgresql',
          offline_lan_ready: true,
          default_currency: 'DZD',
          default_currency_symbol: 'دج',
          default_language: 'ar',
          timezone: 'Africa/Algiers',
          server_time_utc: '2026-12-09T10:00:00Z',
        }),
      })
    );
  });

  it('defaults to Arabic (ar) with RTL document direction and switches to French/English LTR live', async () => {
    render(
      <I18nProvider>
        <App />
      </I18nProvider>
    );

    expect(await screen.findByText(/PostgreSQL/)).toBeInTheDocument();
    expect(document.documentElement.lang).toBe('ar');
    expect(document.documentElement.dir).toBe('rtl');
    expect(screen.getByText('تسجيل الدخول إلى النظام المحلي')).toBeInTheDocument();

    // Switch to French (LTR)
    fireEvent.click(screen.getByText('Français'));
    expect(document.documentElement.lang).toBe('fr');
    expect(document.documentElement.dir).toBe('ltr');
    expect(screen.getByText('Connexion au Serveur Local')).toBeInTheDocument();

    // Switch to English (LTR)
    fireEvent.click(screen.getByText('English'));
    expect(document.documentElement.lang).toBe('en');
    expect(document.documentElement.dir).toBe('ltr');
    expect(screen.getByText('Sign In to Local Server')).toBeInTheDocument();
  });

  it('formats exact Decimal DZD currency amounts without floating-point drift', () => {
    expect(formatDzd('246800.5', 'ar', '1 234,56', 'دج')).toBe('246 800,50 دج');
    expect(formatDzd('246800.50', 'fr', '1 234,56', 'دج')).toBe('246 800,50 DZD');
    expect(formatDzd('12500.00', 'en', '1,234.56', 'دج')).toBe('12,500.00 DZD');
  });

  it('enforces RBAC permission visibility in Sidebar for restricted Cashier vs Super Admin', () => {
    const cashierUser: UserProfile = {
      id: 'u-cashier',
      organization_id: 'org-1',
      active_organization_id: 'org-1',
      default_branch_id: 'br-1',
      username: 'cashier',
      email: 'cashier@smartgestion.local',
      full_name: 'Amina Cashier',
      preferred_language: 'ar',
      is_superuser: false,
      roles: ['cashier'],
      permissions: ['dashboard.view', 'pos.operate', 'cash_register.operate', 'items.view'],
      allowed_branch_ids: ['br-1'],
      last_login_at: null,
    };

    render(
      <I18nProvider>
        <Sidebar
          user={cashierUser}
          activeNav="dashboard"
          onSelectNav={() => {}}
          orgSettings={null}
          mobileOpen={false}
          onCloseMobile={() => {}}
        />
      </I18nProvider>
    );

    // Cashier sees POS and Cash Register, but NOT Accounting or Backups
    expect(screen.getByText('نقطة البيع (POS)')).toBeInTheDocument();
    expect(screen.getByText('صندوق النقدية')).toBeInTheDocument();
    expect(screen.queryByText('المحاسبة والمالية')).not.toBeInTheDocument();
    expect(screen.queryByText('النسخ الاحتياطي والاسترجاع')).not.toBeInTheDocument();
  });
});
