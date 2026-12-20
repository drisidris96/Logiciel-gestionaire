import React, { useCallback, useEffect, useState } from 'react';
import { Sidebar } from './components/Sidebar';
import { Topbar } from './components/Topbar';
import { useI18n, type Language } from './i18n';
import {
  fetchCurrentUser,
  fetchOrganizationSettings,
  getStoredToken,
  requestJson,
  setStoredToken,
  updateLanguagePreferenceApi,
} from './lib/api';
import { AccountingPage } from './pages/AccountingPage';
import { BackupsPage } from './pages/BackupsPage';
import { BarcodesPage } from './pages/BarcodesPage';
import { CustomersPage } from './pages/CustomersPage';
import { FirstRunSetupPage } from './pages/FirstRunSetupPage';
import { ItemsPage } from './pages/ItemsPage';
import { LoginPage } from './pages/LoginPage';
import { ModulePreviewPage } from './pages/ModulePreviewPage';
import { PosPage } from './pages/PosPage';
import { CashRegisterPage } from './pages/CashRegisterPage';
import { InventoryPage } from './pages/InventoryPage';
import { OrganizationsBranchesPage } from './pages/OrganizationsBranchesPage';
import { PurchasesPage } from './pages/PurchasesPage';
import { ReportsPage } from './pages/ReportsPage';
import { SettingsPage } from './pages/SettingsPage';
import { SuppliersPage } from './pages/SuppliersPage';
import { TravelAgencyPage } from './pages/TravelAgencyPage';
import { UsersAndRolesPage } from './pages/UsersAndRolesPage';
import type { NavKey, OrganizationSettings, UserProfile } from './types';

const THEME_STORAGE_KEY = 'sg_theme';

export const App: React.FC = () => {
  const { setLanguage, t } = useI18n();

  const [theme, setTheme] = useState<'light' | 'dark'>(() => {
    try {
      return window.localStorage.getItem(THEME_STORAGE_KEY) === 'dark' ? 'dark' : 'light';
    } catch {
      return 'light';
    }
  });

  const [user, setUser] = useState<UserProfile | null>(null);
  const [orgSettings, setOrgSettings] = useState<OrganizationSettings | null>(null);
  const [bootstrapping, setBootstrapping] = useState<boolean>(true);
  const [needsSetup, setNeedsSetup] = useState<boolean>(false);
  const [activeNav, setActiveNav] = useState<NavKey>('pos');
  const [focusedBarcodeItemId, setFocusedBarcodeItemId] = useState<string | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState<boolean>(false);
  const [isOfflineCached, setIsOfflineCached] = useState<boolean>(false);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // Ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    document.title = `${t('app.name')} — ${t(`nav.${activeNav}`)}`;
  }, [activeNav, t]);

  useEffect(() => {
    if (orgSettings?.brand_color) {
      const resolved =
        orgSettings.brand_color.toLowerCase() === '#0f766e' ? '#2563eb' : orgSettings.brand_color;
      document.documentElement.style.setProperty('--sg-brand', resolved);
    }
  }, [orgSettings?.brand_color]);

  const loadAuthenticatedContext = useCallback(async () => {
    try {
      const { data: settingsData, fromCache } = await fetchOrganizationSettings();
      setOrgSettings(settingsData);
      setIsOfflineCached(fromCache);
    } catch {
      // Organization settings optional on initial fallback
    }
  }, []);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      requestJson<{ needs_setup: boolean }>('/auth/setup-status')
        .then((r) => setNeedsSetup(Boolean(r.needs_setup)))
        .catch(() => setNeedsSetup(false))
        .finally(() => setBootstrapping(false));
      return;
    }

    fetchCurrentUser()
      .then(async (profile) => {
        setUser(profile);
        setLanguage(profile.preferred_language);
        await loadAuthenticatedContext();
      })
      .catch(() => {
        setStoredToken(null);
        setUser(null);
      })
      .finally(() => {
        setBootstrapping(false);
      });
  }, [loadAuthenticatedContext, setLanguage]);

  const handleToggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  const handleChangeLanguage = useCallback(
    (lang: Language) => {
      setLanguage(lang);
      if (user) {
        updateLanguagePreferenceApi(lang)
          .then((updatedUser) => setUser(updatedUser))
          .catch(() => {
            // Keep local language active even if temporarily offline
          });
      }
    },
    [setLanguage, user]
  );

  const handleLoginSuccess = useCallback(
    async (loggedInUser: UserProfile) => {
      setUser(loggedInUser);
      setLanguage(loggedInUser.preferred_language);
      setActiveNav('pos');
      await loadAuthenticatedContext();
    },
    [loadAuthenticatedContext, setLanguage]
  );

  const handleOrganizationSwitched = useCallback(
    async (updatedUser: UserProfile) => {
      setUser(updatedUser);
      await loadAuthenticatedContext();
    },
    [loadAuthenticatedContext]
  );

  const handleLogout = useCallback(() => {
    setStoredToken(null);
    setUser(null);
    setOrgSettings(null);
    setActiveNav('pos');
  }, []);

  if (bootstrapping) {
    return (
      <div
        className="min-h-screen flex flex-col items-center justify-center p-6"
        style={{
          background: 'linear-gradient(135deg, #1e3a8a 0%, #2563eb 55%, #1d4ed8 100%)',
          color: '#ffffff',
        }}
      >
        <div className="flex flex-col items-center text-center space-y-5 max-w-md w-full">
          <img
            src="/favicon.svg"
            alt="SMART GESTION"
            className="w-24 h-24 rounded-3xl shadow-2xl border-2 border-white/25"
          />
          <div>
            <h1 className="text-3xl font-black tracking-tight">{t('app.name')}</h1>
            <p className="text-sm text-blue-100 mt-1">{t('app.subtitle')}</p>
          </div>
          <div className="w-48 h-1.5 rounded-full bg-white/20 overflow-hidden">
            <div className="h-full w-2/3 bg-white rounded-full animate-pulse" />
          </div>
          <div className="pt-4 text-xs font-bold tracking-wide text-blue-100/90 leading-relaxed" dir="ltr">
            <div>DEVELOPED BY BENMAZOUZA BOUBAKER ESSEDDIK (DRISS)</div>
            <div>MASCARA-29</div>
          </div>
        </div>
      </div>
    );
  }

  if (!user && needsSetup) {
    return (
      <FirstRunSetupPage
        onSetupComplete={(u) => {
          setNeedsSetup(false);
          void handleLoginSuccess(u);
        }}
      />
    );
  }

  if (!user) {
    return (
      <LoginPage
        theme={theme}
        onToggleTheme={handleToggleTheme}
        onLoginSuccess={handleLoginSuccess}
      />
    );
  }

  return (
    <div className="min-h-screen flex" style={{ backgroundColor: 'var(--sg-bg)' }}>
      <Sidebar
        user={user}
        activeNav={activeNav}
        onSelectNav={setActiveNav}
        orgSettings={orgSettings}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <Topbar
          user={user}
          orgSettings={orgSettings}
          isOfflineCached={isOfflineCached}
          theme={theme}
          onToggleTheme={handleToggleTheme}
          onChangeLanguage={handleChangeLanguage}
          onLogout={handleLogout}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          onNavigateOrganizations={() => setActiveNav('organizations')}
        />

        <main className="flex-1 p-4 sm:p-6 lg:p-8 overflow-x-hidden">
          {activeNav === 'items' ? (
            <ItemsPage
              key={user.active_organization_id}
              user={user}
              orgSettings={orgSettings}
              onOpenBarcodesForItem={(itemId) => {
                setFocusedBarcodeItemId(itemId);
                setActiveNav('barcodes');
              }}
            />
          ) : activeNav === 'barcodes' ? (
            <BarcodesPage
              key={user.active_organization_id}
              user={user}
              orgSettings={orgSettings}
              focusedItemId={focusedBarcodeItemId}
            />
          ) : activeNav === 'users' ? (
            <UsersAndRolesPage
              key={user.active_organization_id}
              user={user}
              orgSettings={orgSettings}
            />
          ) : activeNav === 'organizations' ? (
            <OrganizationsBranchesPage
              user={user}
              onOrganizationSwitched={handleOrganizationSwitched}
            />
          ) : activeNav === 'settings' ? (
            <SettingsPage
              key={user.active_organization_id}
              user={user}
              orgSettings={orgSettings}
              onSettingsUpdated={setOrgSettings}
            />
          ) : activeNav === 'pos' ? (
            <PosPage user={user} orgSettings={orgSettings} onNavigate={setActiveNav} onLogout={handleLogout} />
          ) : activeNav === 'cash_register' ? (
            <CashRegisterPage user={user} orgSettings={orgSettings} />
          ) : activeNav === 'inventory' ? (
            <InventoryPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : activeNav === 'purchases' ? (
            <PurchasesPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : activeNav === 'suppliers' ? (
            <SuppliersPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : activeNav === 'customers' ? (
            <CustomersPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : activeNav === 'accounting' ? (
            <AccountingPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : activeNav === 'travel_agency' ? (
            <TravelAgencyPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : activeNav === 'backups' ? (
            <BackupsPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : activeNav === 'reports' ? (
            <ReportsPage key={user.active_organization_id} user={user} orgSettings={orgSettings} />
          ) : (
            <ModulePreviewPage
              moduleKey={activeNav}
              onBackToDashboard={() => setActiveNav('pos')}
            />
          )}
        </main>
        <footer
          className="px-6 py-2.5 text-center text-xs"
          style={{
            borderTop: '1px solid var(--sg-border)',
            color: 'var(--sg-text-muted)',
          }}
          dir="ltr"
        >
          benmazouza boubaker esseddik (driss) Tous droits réservés 2027
        </footer>
      </div>
    </div>
  );
};

export default App;
