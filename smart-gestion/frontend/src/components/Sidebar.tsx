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
      <div className="mb-4">
        <div
          className="px-3 mb-2 text-[11px] font-bold uppercase tracking-wider"
          style={{ color: 'rgba(191, 219, 254, 0.55)' }}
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
                  className="w-full flex items-center justify-between gap-2.5 px-3.5 py-2.5 rounded-xl text-sm font-bold transition-all cursor-pointer"
                  style={{
                    background: isActive
                      ? 'linear-gradient(90deg, #0ea5e9 0%, #2563eb 100%)'
                      : 'transparent',
                    color: isActive ? '#ffffff' : 'rgba(226, 232, 240, 0.88)',
                    boxShadow: isActive ? '0 6px 18px -4px rgba(14, 165, 233, 0.55)' : 'none',
                  }}
                >
                  <span className="flex items-center gap-3 truncate">
                    <Icon className="w-5 h-5 shrink-0" />
                    <span className="truncate">{t(`nav.${entry.key}`)}</span>
                  </span>
                  {entry.phaseBadge && (
                    <span
                      className="text-[11px] px-1.5 py-0.5 rounded-md font-mono shrink-0"
                      style={{
                        backgroundColor: 'rgba(255,255,255,0.16)',
                        color: '#ffffff',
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
      className="flex flex-col h-full w-72 shrink-0 select-none text-white"
      style={{
        background: 'linear-gradient(180deg, #0f2454 0%, #091738 100%)',
        boxShadow: '4px 0 24px rgba(9, 23, 56, 0.18)',
      }}
    >
      <div
        className="flex items-center justify-between gap-3 px-4 py-5"
        style={{ borderBottom: '1px solid rgba(255,255,255,0.08)' }}
      >
        <div className="flex items-center gap-3 min-w-0">
          {orgSettings?.logo_url ? (
            <img
              src={orgSettings.logo_url}
              alt={orgDisplayName}
              className="w-11 h-11 rounded-2xl object-cover shrink-0 border border-white/20"
            />
          ) : (
            <div
              className="w-11 h-11 rounded-2xl flex items-center justify-center shrink-0 shadow-lg"
              style={{
                background: 'linear-gradient(135deg, #0ea5e9 0%, #2563eb 100%)',
              }}
            >
              <ShoppingCart className="w-6 h-6 text-white" />
            </div>
          )}
          <div className="min-w-0">
            <div className="font-black text-base tracking-tight leading-none flex items-center gap-1" dir="ltr">
              <span className="text-white">SMART</span>
              <span style={{ color: '#f59e0b' }}>GESTION</span>
            </div>
            <div
              className="text-[11px] truncate mt-1"
              style={{ color: 'rgba(191, 219, 254, 0.75)' }}
              title={orgDisplayName}
            >
              Gérez mieux... Vendez plus...
            </div>
          </div>
        </div>
        <button
          id="sidebar-mobile-close"
          type="button"
          onClick={onCloseMobile}
          aria-label={t('nav.closeMenu')}
          className="lg:hidden p-2 rounded-lg cursor-pointer text-blue-200 hover:bg-white/10"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4">
        {renderSection('nav.coreGroup', CORE_ITEMS)}
        {renderSection('nav.financeGroup', FINANCE_ITEMS)}
        {renderSection('nav.adminGroup', ADMIN_ITEMS)}
      </nav>

      <div className="p-3">
        <div
          className="px-3.5 py-3 rounded-2xl text-xs space-y-1.5"
          style={{
            backgroundColor: 'rgba(255, 255, 255, 0.07)',
            border: '1px solid rgba(255, 255, 255, 0.1)',
            color: 'rgba(219, 234, 254, 0.85)',
          }}
        >
          <div className="flex items-center justify-between font-bold">
            <span>{t('app.currencyCode')} ({t('app.currencySymbol')})</span>
            <span className="sg-num text-sky-300">v1.0.0</span>
          </div>
          <div className="text-[10px] leading-tight opacity-80" dir="ltr">
            benmazouza boubaker esseddik (driss) Tous droits réservés 2027
          </div>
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
