import React from 'react';
import { Building2, Calendar, Globe, LogOut, Menu, Moon, Sun, UserCircle2, Wifi, WifiOff } from 'lucide-react';
import { useI18n, type Language } from '../i18n';
import type { OrganizationSettings, UserProfile } from '../types';

interface TopbarProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
  isOfflineCached: boolean;
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
  onChangeLanguage: (lang: Language) => void;
  onLogout: () => void;
  onOpenMobileMenu: () => void;
  onNavigateOrganizations: () => void;
}

const LANGUAGES: { code: Language; label: string }[] = [
  { code: 'ar', label: 'العربية' },
  { code: 'fr', label: 'FR' },
  { code: 'en', label: 'EN' },
];

export const Topbar: React.FC<TopbarProps> = ({
  user,
  orgSettings,
  isOfflineCached,
  theme,
  onToggleTheme,
  onChangeLanguage,
  onLogout,
  onOpenMobileMenu,
  onNavigateOrganizations,
}) => {
  const { language, t, pickLocalized } = useI18n();
  const primaryRole = user.roles[0] || 'read_only';
  const todayFormatted = new Intl.DateTimeFormat(
    language === 'ar' ? 'ar-DZ' : language === 'fr' ? 'fr-FR' : 'en-US',
    { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }
  ).format(new Date());

  return (
    <header
      className="sticky top-0 z-30 px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3"
      style={{
        backgroundColor: 'var(--sg-surface)',
        borderBottom: '1px solid var(--sg-border)',
        boxShadow: 'var(--sg-shadow-sm)',
      }}
    >
      <div className="flex items-center gap-3 flex-wrap">
        <button
          id="topbar-open-menu"
          type="button"
          onClick={onOpenMobileMenu}
          aria-label={t('nav.openMenu')}
          className="lg:hidden sg-btn-secondary !px-2.5 !min-h-10"
        >
          <Menu className="w-5 h-5" />
        </button>

        <div
          id="lan-status-badge"
          className="sg-badge"
          style={{
            backgroundColor: isOfflineCached
              ? 'var(--sg-warning-soft)'
              : 'var(--sg-success-soft)',
            color: isOfflineCached ? 'var(--sg-warning)' : 'var(--sg-success)',
          }}
        >
          {isOfflineCached ? (
            <WifiOff className="w-3.5 h-3.5" />
          ) : (
            <Wifi className="w-3.5 h-3.5" />
          )}
          <span>{isOfflineCached ? t('app.offlineCached') : t('app.lanConnected')}</span>
        </div>

        {orgSettings && (
          <button
            id="topbar-active-org-pill"
            type="button"
            onClick={onNavigateOrganizations}
            className="sg-badge cursor-pointer transition-opacity hover:opacity-85"
            style={{
              backgroundColor: 'var(--sg-brand-soft)',
              color: 'var(--sg-brand)',
            }}
            title={pickLocalized(orgSettings)}
          >
            <Building2 className="w-3.5 h-3.5 shrink-0" />
            <span className="sg-num">{orgSettings.code}</span>
          </button>
        )}
      </div>

      <div className="flex items-center gap-2.5 flex-wrap">
        {/* Instant Language Switcher (ar / fr / en) without logging out */}
        <div
          className="inline-flex items-center rounded-xl p-1 gap-1"
          style={{
            backgroundColor: 'var(--sg-surface-muted)',
            border: '1px solid var(--sg-border)',
          }}
          role="group"
          aria-label={t('languages.switchLabel')}
        >
          <Globe className="w-3.5 h-3.5 mx-1.5" style={{ color: 'var(--sg-text-muted)' }} />
          {LANGUAGES.map((item) => {
            const active = language === item.code;
            return (
              <button
                key={item.code}
                id={`topbar-lang-${item.code}`}
                type="button"
                onClick={() => onChangeLanguage(item.code)}
                className="px-2.5 py-1 rounded-lg text-xs font-bold transition-colors cursor-pointer"
                style={{
                  backgroundColor: active ? 'var(--sg-brand)' : 'transparent',
                  color: active ? '#ffffff' : 'var(--sg-text-secondary)',
                }}
              >
                {item.label}
              </button>
            );
          })}
        </div>

        {/* Date Pill */}
        <div
          className="hidden xl:inline-flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-bold"
          style={{
            backgroundColor: 'var(--sg-surface-muted)',
            border: '1px solid var(--sg-border)',
            color: 'var(--sg-text-secondary)',
          }}
        >
          <Calendar className="w-3.5 h-3.5" style={{ color: 'var(--sg-brand)' }} />
          <span>{todayFormatted}</span>
        </div>

        {/* Light / Dark Theme Toggle */}
        <button
          id="topbar-theme-toggle"
          type="button"
          onClick={onToggleTheme}
          title={t('theme.toggle')}
          aria-label={t('theme.toggle')}
          className="sg-btn-secondary !px-2.5 !min-h-10"
        >
          {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
        </button>

        {/* User Badge with Avatar */}
        <div
          className="hidden sm:flex items-center gap-2.5 px-2.5"
          style={{ borderInlineStart: '1px solid var(--sg-border)' }}
        >
          <div
            className="w-9 h-9 rounded-full flex items-center justify-center text-white shrink-0"
            style={{ background: 'linear-gradient(135deg, #2563eb 0%, #0ea5e9 100%)' }}
          >
            <UserCircle2 className="w-5 h-5" />
          </div>
          <div className="flex flex-col text-start">
            <span className="text-xs font-extrabold leading-tight">{user.full_name}</span>
            <span className="text-[11px] font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
              {t(`roles.${primaryRole}`)}
            </span>
          </div>
        </div>

        {/* Logout */}
        <button
          id="topbar-logout-btn"
          type="button"
          onClick={onLogout}
          title={t('auth.logout')}
          className="sg-btn-secondary !px-3 !min-h-10 text-xs"
        >
          <LogOut className="w-4 h-4" />
          <span className="hidden md:inline">{t('auth.logout')}</span>
        </button>
      </div>
    </header>
  );
};
