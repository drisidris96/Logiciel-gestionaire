import React, { useEffect, useState } from 'react';
import { Database, Globe, Lock, Moon, Server, ShieldCheck, Sun, User } from 'lucide-react';
import { useI18n, type Language } from '../i18n';
import { fetchHealth, loginApi } from '../lib/api';
import type { HealthStatus, UserProfile } from '../types';

interface LoginPageProps {
  theme: 'light' | 'dark';
  onToggleTheme: () => void;
  onLoginSuccess: (user: UserProfile) => void;
}

export const LoginPage: React.FC<LoginPageProps> = ({
  theme,
  onToggleTheme,
  onLoginSuccess,
}) => {
  const { language, setLanguage, t } = useI18n();
  const [usernameOrEmail, setUsernameOrEmail] = useState('admin');
  const [password, setPassword] = useState('SmartGestion@2026');
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [health, setHealth] = useState<HealthStatus | null>(null);

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((res) => {
        if (active) setHealth(res);
      })
      .catch(() => {
        if (active) setHealth(null);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const res = await loginApi(usernameOrEmail, password);
      onLoginSuccess(res.user);
    } catch {
      setErrorMsg(t('auth.invalidCredentials'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="min-h-screen flex flex-col justify-between p-4 sm:p-8"
      style={{ backgroundColor: 'var(--sg-bg)' }}
    >
      {/* Top Language & Theme Bar */}
      <div className="max-w-5xl w-full mx-auto flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div
            className="w-9 h-9 rounded-xl flex items-center justify-center font-extrabold text-white text-sm"
            style={{ backgroundColor: 'var(--sg-brand)' }}
          >
            SG
          </div>
          <span className="font-extrabold tracking-tight text-base">{t('app.name')}</span>
        </div>

        <div className="flex items-center gap-2">
          <div
            className="inline-flex items-center rounded-xl p-1 gap-1"
            style={{
              backgroundColor: 'var(--sg-surface)',
              border: '1px solid var(--sg-border)',
            }}
          >
            <Globe className="w-3.5 h-3.5 mx-1.5" style={{ color: 'var(--sg-text-muted)' }} />
            {(['ar', 'fr', 'en'] as Language[]).map((code) => (
              <button
                key={code}
                id={`login-lang-${code}`}
                type="button"
                onClick={() => setLanguage(code)}
                className="px-2.5 py-1 rounded-lg text-xs font-bold cursor-pointer"
                style={{
                  backgroundColor: language === code ? 'var(--sg-brand)' : 'transparent',
                  color: language === code ? '#ffffff' : 'var(--sg-text-secondary)',
                }}
              >
                {t(`languages.${code}`)}
              </button>
            ))}
          </div>

          <button
            id="login-theme-toggle"
            type="button"
            onClick={onToggleTheme}
            aria-label={t('theme.toggle')}
            className="sg-btn-secondary !px-2.5 !min-h-9"
          >
            {theme === 'dark' ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
          </button>
        </div>
      </div>

      {/* Center Login Card */}
      <main className="max-w-md w-full mx-auto my-8">
        <div className="sg-card p-6 sm:p-8">
          <div className="mb-6">
            <span
              className="sg-badge mb-3"
              style={{
                backgroundColor: 'var(--sg-brand-soft)',
                color: 'var(--sg-brand)',
              }}
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>{t('auth.platformsBadge')}</span>
            </span>
            <h1 className="text-2xl font-extrabold tracking-tight mb-1.5">
              {t('auth.welcomeTitle')}
            </h1>
            <p className="text-sm" style={{ color: 'var(--sg-text-secondary)' }}>
              {t('auth.welcomeSubtitle')}
            </p>
          </div>

          {errorMsg && (
            <div
              id="login-error-alert"
              role="alert"
              className="mb-4 p-3 rounded-xl text-sm font-semibold"
              style={{
                backgroundColor: 'var(--sg-danger-soft)',
                color: 'var(--sg-danger)',
              }}
            >
              {errorMsg}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="login-username"
                className="block text-sm font-bold mb-1.5"
              >
                {t('auth.usernameOrEmail')}
              </label>
              <div className="relative">
                <input
                  id="login-username"
                  type="text"
                  required
                  autoComplete="username"
                  value={usernameOrEmail}
                  onChange={(e) => setUsernameOrEmail(e.target.value)}
                  placeholder={t('auth.usernamePlaceholder')}
                  className="sg-input"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="block text-sm font-bold mb-1.5"
              >
                {t('auth.password')}
              </label>
              <input
                id="login-password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={t('auth.passwordPlaceholder')}
                className="sg-input"
              />
            </div>

            <button
              id="login-submit"
              type="submit"
              disabled={submitting}
              className="sg-btn-primary w-full mt-2"
            >
              <Lock className="w-4 h-4" />
              <span>{submitting ? t('auth.signingIn') : t('auth.signIn')}</span>
            </button>
          </form>

          {/* Quick Account Fillers for Phase 1 Verification */}
          <div
            className="mt-6 pt-5"
            style={{ borderTop: '1px solid var(--sg-border)' }}
          >
            <div
              className="text-xs font-bold mb-2.5"
              style={{ color: 'var(--sg-text-muted)' }}
            >
              {t('auth.quickAccounts')}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                id="fill-admin-btn"
                type="button"
                onClick={() => {
                  setUsernameOrEmail('admin');
                  setPassword('SmartGestion@2026');
                }}
                className="sg-btn-secondary !text-xs !justify-start"
              >
                <User className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{t('auth.fillAdmin')}</span>
              </button>
              <button
                id="fill-cashier-btn"
                type="button"
                onClick={() => {
                  setUsernameOrEmail('cashier');
                  setPassword('Cashier@2026');
                }}
                className="sg-btn-secondary !text-xs !justify-start"
              >
                <User className="w-3.5 h-3.5 shrink-0" />
                <span className="truncate">{t('auth.fillCashier')}</span>
              </button>
            </div>
          </div>
        </div>

        {/* Live Local Server & PostgreSQL Status Bar */}
        <div
          id="login-server-health"
          className="mt-4 sg-card px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs"
        >
          <div className="flex items-center gap-2 font-semibold">
            <Server
              className="w-4 h-4"
              style={{
                color: health?.status === 'ok' ? 'var(--sg-success)' : 'var(--sg-warning)',
              }}
            />
            <span>{t('auth.serverStatus')}</span>
          </div>

          <div className="flex items-center gap-3">
            <span
              className="inline-flex items-center gap-1.5 font-semibold"
              style={{
                color:
                  health?.database_status === 'connected'
                    ? 'var(--sg-success)'
                    : 'var(--sg-text-muted)',
              }}
            >
              <Database className="w-3.5 h-3.5" />
              <span>
                {health?.database_status === 'connected'
                  ? `${t('app.dbConnected')} (${health.database_engine})`
                  : t('app.dbDegraded')}
              </span>
            </span>
          </div>
        </div>
      </main>

      {/* Footer Regional Summary */}
      <footer
        className="max-w-5xl w-full mx-auto text-center text-xs"
        style={{ color: 'var(--sg-text-muted)' }}
      >
        {t('app.subtitle')} — {t('app.currencyCode')} ({t('app.currencySymbol')}) •{' '}
        {t('app.timezoneLabel')}
      </footer>
    </div>
  );
};
