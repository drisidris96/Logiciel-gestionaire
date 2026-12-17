import React from 'react';
import {
  ShoppingCart,
  Package,
  Barcode,
  Warehouse,
  ShoppingBag,
  Users,
  Truck,
  Vault,
  Calculator,
  Plane,
  BarChart3,
  Building2,
  ShieldCheck,
  HardDriveDownload,
  Settings,
  X,
} from 'lucide-react';
import { useI18n } from '../i18n';
import type { ModuleToggleItem, NavKey, OrganizationSettings, UserProfile } from '../types';

interface SidebarProps {
  user: UserProfile;
  activeNav: NavKey;
  onSelectNav: (key: NavKey) => void;
  orgSettings: OrganizationSettings | null;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

interface NavEntry {
  key: NavKey;
  icon: React.FC<{ className?: string }>;
  moduleGate?: string;
  permissionGate?: string;
  phaseBadge?: number;
}

const CORE_ITEMS: NavEntry[] = [
  { key: 'pos', icon: ShoppingCart, moduleGate: 'pos', permissionGate: 'pos.operate' },
  { key: 'items', icon: Package, moduleGate: 'items', permissionGate: 'items.view' },
  { key: 'barcodes', icon: Barcode, moduleGate: 'barcodes', permissionGate: 'barcodes.manage' },
  { key: 'travel_agency', icon: Plane, moduleGate: 'travel_agency', permissionGate: 'travel.manage' },
];

const FINANCE_ITEMS: NavEntry[] = [
  { key: 'inventory', icon: Warehouse, moduleGate: 'inventory', permissionGate: 'inventory.view' },
  { key: 'purchases', icon: ShoppingBag, moduleGate: 'purchases', permissionGate: 'purchases.manage' },
  { key: 'customers', icon: Users, moduleGate: 'customers', permissionGate: 'partners.manage' },
  { key: 'suppliers', icon: Truck, moduleGate: 'suppliers', permissionGate: 'partners.manage' },
  { key: 'cash_register', icon: Vault, moduleGate: 'cash_register', permissionGate: 'cash_register.operate' },
  { key: 'accounting', icon: Calculator, moduleGate: 'accounting', permissionGate: 'accounting.view' },
  { key: 'reports', icon: BarChart3, moduleGate: 'reports', permissionGate: 'accounting.view' },
];

const ADMIN_ITEMS: NavEntry[] = [
  { key: 'organizations', icon: Building2 },
  { key: 'users', icon: ShieldCheck },
  { key: 'backups', icon: HardDriveDownload, moduleGate: 'backups', permissionGate: 'backups.manage' },
  { key: 'settings', icon: Settings },
];

function isModuleEnabled(modules: ModuleToggleItem[] | undefined, gate?: string): boolean {
  if (!gate || !modules || modules.length === 0) return true;
  const found = modules.find((m) => m.module_key === gate);
  return found ? found.is_enabled : true;
}

function hasNavPermission(user: UserProfile, permGate?: string): boolean {
  if (!permGate || user.is_superuser || user.roles.includes('super_admin')) return true;
  if (!user.permissions || user.permissions.length === 0) return true;
  return user.permissions.includes(permGate);
}

export const Sidebar: React.FC<SidebarProps> = ({
  user,
  activeNav,
  onSelectNav,
  orgSettings,
  mobileOpen,
  onCloseMobile,
}) => {
  const { t, pickLocalized } = useI18n();
  const modules = orgSettings?.modules;

  const orgDisplayName = orgSettings ? pickLocalized(orgSettings) : t('app.name');

  const renderSection = (groupLabelKey: string, items: NavEntry[]) => {
    const visibleItems = items.filter(
      (item) =>
        isModuleEnabled(modules, item.moduleGate) &&
        hasNavPermission(user, item.permissionGate)
    );
    if (visibleItems.length === 0) return null;

    return (
      <div className="mb-5">
        <div
          className="px-3 mb-2 text-xs font-bold uppercase tracking-wider"
          style={{ color: 'var(--sg-text-muted)' }}
        >
          {t(groupLabelKey)}
        </div>
        <ul className="space-y-1">
          {visibleItems.map((entry) => {
            const Icon = entry.icon;
            const isActive = activeNav === entry.key;
            return (
              <li key={entry.key}>
                <button
                  id={`nav-item-${entry.key}`}
                  type="button"
                  onClick={() => {
                    onSelectNav(entry.key);
                    onCloseMobile();
                  }}
                  className="w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl text-sm font-semibold transition-colors cursor-pointer"
                  style={{
                    backgroundColor: isActive ? 'var(--sg-brand)' : 'transparent',
                    color: isActive ? '#ffffff' : 'var(--sg-text-secondary)',
                  }}
                >
                  <span className="flex items-center gap-3 truncate">
                    <Icon className="w-4.5 h-4.5 shrink-0" />
                    <span className="truncate">{t(`nav.${entry.key}`)}</span>
                  </span>
                  {entry.phaseBadge && (
                    <span
                      className="text-[11px] px-1.5 py-0.5 rounded-md font-mono shrink-0"
                      style={{
                        backgroundColor: isActive
                          ? 'rgba(255,255,255,0.22)'
                          : 'var(--sg-surface-muted)',
                        color: isActive ? '#ffffff' : 'var(--sg-text-muted)',
                      }}
                    >
                      P{entry.phaseBadge}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
    );
  };

  const navContent = (
    <div
      className="flex flex-col h-full w-72 shrink-0 select-none"
      style={{
        backgroundColor: 'var(--sg-surface)',
        borderInlineEnd: '1px solid var(--sg-border)',
      }}
    >
      <div
        className="flex items-center justify-between gap-3 px-4 py-4"
        style={{ borderBottom: '1px solid var(--sg-border)' }}
      >
        <div className="flex items-center gap-3 min-w-0">
          {orgSettings?.logo_url ? (
            <img
              src={orgSettings.logo_url}
              alt={orgDisplayName}
              className="w-10 h-10 rounded-xl object-cover shrink-0 border"
              style={{ borderColor: 'var(--sg-border)' }}
            />
          ) : (
            <img
              src="/favicon.svg"
              alt="SMART GESTION"
              className="w-10 h-10 rounded-xl object-cover shrink-0"
            />
          )}
          <div className="min-w-0">
            <div className="font-extrabold text-sm tracking-tight truncate">
              {t('app.name')}
            </div>
            <div
              className="text-xs truncate"
              style={{ color: 'var(--sg-text-muted)' }}
              title={orgDisplayName}
            >
              {orgDisplayName}
            </div>
          </div>
        </div>
        <button
          id="sidebar-mobile-close"
          type="button"
          onClick={onCloseMobile}
          aria-label={t('nav.closeMenu')}
          className="lg:hidden p-2 rounded-lg cursor-pointer"
          style={{ color: 'var(--sg-text-muted)' }}
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4">
        {renderSection('nav.coreGroup', CORE_ITEMS)}
        {renderSection('nav.financeGroup', FINANCE_ITEMS)}
        {renderSection('nav.adminGroup', ADMIN_ITEMS)}
      </nav>

      <div
        className="px-4 py-3 text-xs space-y-1.5"
        style={{
          borderTop: '1px solid var(--sg-border)',
          color: 'var(--sg-text-muted)',
        }}
      >
        <div className="flex items-center justify-between">
          <span>{t('app.currencyCode')} ({t('app.currencySymbol')})</span>
          <span className="sg-num">v1.0.0</span>
        </div>
        <div className="text-[10px] leading-tight opacity-80" dir="ltr">
          benmazouza boubaker esseddik (driss) Tous droits réservés 2027
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block h-screen sticky top-0">{navContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/50"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full">{navContent}</div>
        </div>
      )}
    </>
  );
};
