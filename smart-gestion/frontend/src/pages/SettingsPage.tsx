import React, { useEffect, useState } from 'react';
import { Building2, CheckCircle2, Globe2, Palette, Save, Sliders, Upload } from 'lucide-react';
import { useI18n, type Language } from '../i18n';
import { updateOrganizationSettings } from '../lib/api';
import { DocumentTemplatesEditor } from './DocumentTemplatesEditor';
import { LicenseActivationPanel } from './LicenseActivationPanel';
import { NetworkSettingsPanel } from './NetworkSettingsPanel';
import { SyncInspectorPanel } from './SyncInspectorPanel';
import type { ModuleToggleItem, OrganizationSettings, UserProfile } from '../types';

interface SettingsPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
  onSettingsUpdated: (updated: OrganizationSettings) => void;
}

const BRAND_PRESETS = [
  '#0f766e', // Emerald Teal (Default)
  '#1d4ed8', // Royal Blue
  '#0369a1', // Ocean Slate
  '#15803d', // Forest Green
  '#b45309', // Warm Amber
  '#334155', // Executive Graphite
];

export const SettingsPage: React.FC<SettingsPageProps> = ({
  user,
  orgSettings,
  onSettingsUpdated,
}) => {
  const { t } = useI18n();
  const isAdmin =
    user.is_superuser ||
    user.roles.includes('super_admin') ||
    user.roles.includes('admin');

  const [nameAr, setNameAr] = useState('');
  const [nameFr, setNameFr] = useState('');
  const [nameEn, setNameEn] = useState('');
  const [taxId, setTaxId] = useState('');
  const [commercialRegister, setCommercialRegister] = useState('');
  const [phone, setPhone] = useState('');
  const [email, setEmail] = useState('');
  const [address, setAddress] = useState('');
  const [logoUrl, setLogoUrl] = useState<string | null>(null);
  const [defaultLanguage, setDefaultLanguage] = useState<Language>('ar');
  const [timezone, setTimezone] = useState('Africa/Algiers');
  const [dateFormat, setDateFormat] = useState('DD/MM/YYYY');
  const [numberFormat, setNumberFormat] = useState('1 234,56');
  const [brandColor, setBrandColor] = useState('#0f766e');
  const [modules, setModules] = useState<ModuleToggleItem[]>([]);

  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    if (!orgSettings) return;
    setNameAr(orgSettings.name_ar);
    setNameFr(orgSettings.name_fr);
    setNameEn(orgSettings.name_en);
    setTaxId(orgSettings.tax_id || '');
    setCommercialRegister(orgSettings.commercial_register || '');
    setPhone(orgSettings.phone || '');
    setEmail(orgSettings.email || '');
    setAddress(orgSettings.address || '');
    setLogoUrl(orgSettings.logo_url);
    setDefaultLanguage(orgSettings.default_language);
    setTimezone(orgSettings.timezone);
    setDateFormat(orgSettings.date_format);
    setNumberFormat(orgSettings.number_format);
    setBrandColor(orgSettings.brand_color);
    setModules(orgSettings.modules);
  }, [orgSettings]);

  const handleLogoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setLogoUrl(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleToggleModule = (moduleKey: string) => {
    if (!isAdmin) return;
    setModules((prev) =>
      prev.map((m) =>
        m.module_key === moduleKey ? { ...m, is_enabled: !m.is_enabled } : m
      )
    );
  };

  const handleBrandColorSelect = (hex: string) => {
    setBrandColor(hex);
    document.documentElement.style.setProperty('--sg-brand', hex);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isAdmin) return;
    setSaving(true);
    setFeedback(null);
    try {
      const updated = await updateOrganizationSettings({
        name_ar: nameAr,
        name_fr: nameFr,
        name_en: nameEn,
        tax_id: taxId || null,
        commercial_register: commercialRegister || null,
        phone: phone || null,
        email: email || null,
        address: address || null,
        logo_url: logoUrl,
        default_language: defaultLanguage,
        timezone,
        date_format: dateFormat,
        number_format: numberFormat,
        brand_color: brandColor,
        modules,
      });
      onSettingsUpdated(updated);
      setFeedback({ type: 'ok', text: t('settings.savedSuccess') });
    } catch {
      setFeedback({ type: 'err', text: t('settings.saveError') });
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-6 max-w-5xl">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">{t('settings.title')}</h1>
          <p className="text-sm mt-0.5" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('settings.subtitle')}
          </p>
        </div>

        {isAdmin && (
          <button
            id="settings-save-btn"
            type="submit"
            disabled={saving}
            className="sg-btn-primary"
          >
            <Save className="w-4 h-4" />
            <span>{saving ? t('settings.saving') : t('settings.saveButton')}</span>
          </button>
        )}
      </div>

      {!isAdmin && (
        <div
          className="p-4 rounded-xl text-sm font-semibold"
          style={{
            backgroundColor: 'var(--sg-warning-soft)',
            color: 'var(--sg-warning)',
          }}
        >
          {t('settings.readOnlyNotice')}
        </div>
      )}

      {feedback && (
        <div
          id="settings-feedback-banner"
          role="status"
          className="p-4 rounded-xl text-sm font-semibold flex items-center gap-2"
          style={{
            backgroundColor:
              feedback.type === 'ok' ? 'var(--sg-success-soft)' : 'var(--sg-danger-soft)',
            color: feedback.type === 'ok' ? 'var(--sg-success)' : 'var(--sg-danger)',
          }}
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{feedback.text}</span>
        </div>
      )}

      {/* 1. Company Identity & Logo */}
      <section className="sg-card p-6 space-y-4">
        <h2 className="text-base font-extrabold flex items-center gap-2">
          <Building2 className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
          <span>{t('settings.companySection')}</span>
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label htmlFor="org-name-ar" className="block text-xs font-bold mb-1">
              {t('settings.nameAr')}
            </label>
            <input
              id="org-name-ar"
              type="text"
              required
              disabled={!isAdmin}
              value={nameAr}
              onChange={(e) => setNameAr(e.target.value)}
              className="sg-input"
            />
          </div>
          <div>
            <label htmlFor="org-name-fr" className="block text-xs font-bold mb-1">
              {t('settings.nameFr')}
            </label>
            <input
              id="org-name-fr"
              type="text"
              required
              disabled={!isAdmin}
              value={nameFr}
              onChange={(e) => setNameFr(e.target.value)}
              className="sg-input"
            />
          </div>
          <div>
            <label htmlFor="org-name-en" className="block text-xs font-bold mb-1">
              {t('settings.nameEn')}
            </label>
            <input
              id="org-name-en"
              type="text"
              required
              disabled={!isAdmin}
              value={nameEn}
              onChange={(e) => setNameEn(e.target.value)}
              className="sg-input"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <div>
            <label htmlFor="org-tax-id" className="block text-xs font-bold mb-1">
              {t('settings.taxId')}
            </label>
            <input
              id="org-tax-id"
              type="text"
              disabled={!isAdmin}
              value={taxId}
              onChange={(e) => setTaxId(e.target.value)}
              className="sg-input sg-num"
            />
          </div>
          <div>
            <label htmlFor="org-rc" className="block text-xs font-bold mb-1">
              {t('settings.commercialRegister')}
            </label>
            <input
              id="org-rc"
              type="text"
              disabled={!isAdmin}
              value={commercialRegister}
              onChange={(e) => setCommercialRegister(e.target.value)}
              className="sg-input sg-num"
            />
          </div>
          <div>
            <label htmlFor="org-phone" className="block text-xs font-bold mb-1">
              {t('settings.phone')}
            </label>
            <input
              id="org-phone"
              type="text"
              disabled={!isAdmin}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="sg-input sg-num"
            />
          </div>
          <div>
            <label htmlFor="org-email" className="block text-xs font-bold mb-1">
              {t('settings.email')}
            </label>
            <input
              id="org-email"
              type="email"
              disabled={!isAdmin}
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="sg-input sg-num"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-center">
          <div>
            <label htmlFor="org-address" className="block text-xs font-bold mb-1">
              {t('settings.address')}
            </label>
            <input
              id="org-address"
              type="text"
              disabled={!isAdmin}
              value={address}
              onChange={(e) => setAddress(e.target.value)}
              className="sg-input"
            />
          </div>

          <div className="flex items-center gap-3 pt-4">
            {logoUrl && (
              <img
                src={logoUrl}
                alt="Logo"
                className="w-12 h-12 rounded-xl object-cover border"
                style={{ borderColor: 'var(--sg-border)' }}
              />
            )}
            <label
              htmlFor="org-logo-input"
              className="sg-btn-secondary cursor-pointer text-xs"
            >
              <Upload className="w-4 h-4" />
              <span>{t('settings.logoUpload')}</span>
              <input
                id="org-logo-input"
                type="file"
                accept="image/*"
                disabled={!isAdmin}
                onChange={handleLogoUpload}
                className="hidden"
              />
            </label>
            {logoUrl && isAdmin && (
              <button
                id="org-logo-remove"
                type="button"
                onClick={() => setLogoUrl(null)}
                className="sg-btn-secondary !text-xs"
              >
                {t('settings.logoRemove')}
              </button>
            )}
          </div>
        </div>
      </section>

      {/* 2. Currency (DZD) & Regional Configuration */}
      <section className="sg-card p-6 space-y-4">
        <h2 className="text-base font-extrabold flex items-center gap-2">
          <Globe2 className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
          <span>{t('settings.regionalSection')}</span>
        </h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          <div>
            <label className="block text-xs font-bold mb-1">
              {t('settings.defaultCurrency')}
            </label>
            <input
              type="text"
              disabled
              value={`${orgSettings?.default_currency_code || 'DZD'} (${orgSettings?.default_currency_symbol || 'دج'})`}
              className="sg-input opacity-80"
            />
          </div>

          <div>
            <label htmlFor="org-timezone" className="block text-xs font-bold mb-1">
              {t('settings.timezone')}
            </label>
            <select
              id="org-timezone"
              disabled={!isAdmin}
              value={timezone}
              onChange={(e) => setTimezone(e.target.value)}
              className="sg-input"
            >
              <option value="Africa/Algiers">Africa/Algiers (UTC+1)</option>
            </select>
          </div>

          <div>
            <label htmlFor="org-date-format" className="block text-xs font-bold mb-1">
              {t('settings.dateFormat')}
            </label>
            <select
              id="org-date-format"
              disabled={!isAdmin}
              value={dateFormat}
              onChange={(e) => setDateFormat(e.target.value)}
              className="sg-input sg-num"
            >
              <option value="DD/MM/YYYY">DD/MM/YYYY</option>
              <option value="YYYY-MM-DD">YYYY-MM-DD</option>
            </select>
          </div>

          <div>
            <label htmlFor="org-number-format" className="block text-xs font-bold mb-1">
              {t('settings.numberFormat')}
            </label>
            <select
              id="org-number-format"
              disabled={!isAdmin}
              value={numberFormat}
              onChange={(e) => setNumberFormat(e.target.value)}
              className="sg-input sg-num"
            >
              <option value="1 234,56">1 234,56 دج</option>
              <option value="1,234.56">1,234.56 DZD</option>
            </select>
          </div>

          <div>
            <label htmlFor="org-default-lang" className="block text-xs font-bold mb-1">
              {t('settings.defaultLanguage')}
            </label>
            <select
              id="org-default-lang"
              disabled={!isAdmin}
              value={defaultLanguage}
              onChange={(e) => setDefaultLanguage(e.target.value as Language)}
              className="sg-input"
            >
              <option value="ar">{t('languages.ar')}</option>
              <option value="fr">{t('languages.fr')}</option>
              <option value="en">{t('languages.en')}</option>
            </select>
          </div>
        </div>
      </section>

      {/* 3. Brand Color Customization */}
      <section className="sg-card p-6 space-y-4">
        <h2 className="text-base font-extrabold flex items-center gap-2">
          <Palette className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
          <span>{t('settings.appearanceSection')}</span>
        </h2>

        <div className="flex flex-wrap items-center gap-3">
          <span className="text-xs font-bold">{t('settings.brandColor')}:</span>
          {BRAND_PRESETS.map((hex) => (
            <button
              key={hex}
              id={`brand-color-${hex.slice(1)}`}
              type="button"
              disabled={!isAdmin}
              onClick={() => handleBrandColorSelect(hex)}
              className="w-8 h-8 rounded-full border-2 cursor-pointer transition-transform hover:scale-110"
              style={{
                backgroundColor: hex,
                borderColor: brandColor === hex ? 'var(--sg-text)' : 'transparent',
              }}
              aria-label={hex}
            />
          ))}
          <input
            id="brand-color-picker"
            type="color"
            disabled={!isAdmin}
            value={brandColor}
            onChange={(e) => handleBrandColorSelect(e.target.value)}
            className="w-9 h-9 rounded-lg cursor-pointer border-0 bg-transparent"
          />
          <span className="text-xs sg-num" style={{ color: 'var(--sg-text-muted)' }}>
            {brandColor}
          </span>
        </div>
      </section>

      {/* 4. Modular Business Activity Activation */}
      <section className="sg-card p-6 space-y-4">
        <div>
          <h2 className="text-base font-extrabold flex items-center gap-2">
            <Sliders className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
            <span>{t('settings.modulesSection')}</span>
          </h2>
          <p className="text-xs mt-1" style={{ color: 'var(--sg-text-muted)' }}>
            {t('settings.modulesHint')}
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {modules.map((mod) => (
            <label
              key={mod.module_key}
              htmlFor={`toggle-mod-${mod.module_key}`}
              className="sg-surface-muted rounded-xl p-3.5 flex items-center justify-between gap-3 cursor-pointer"
            >
              <span className="text-sm font-bold">{t(`nav.${mod.module_key}`)}</span>
              <input
                id={`toggle-mod-${mod.module_key}`}
                type="checkbox"
                disabled={!isAdmin}
                checked={mod.is_enabled}
                onChange={() => handleToggleModule(mod.module_key)}
                className="w-4.5 h-4.5 accent-[var(--sg-brand)] cursor-pointer"
              />
            </label>
          ))}
        </div>
      </section>

      {/* 5. Custom Document Templates */}
      <DocumentTemplatesEditor canEdit={isAdmin} />

      {/* 6. Offline Sync & Conflict Inspector */}
      <SyncInspectorPanel canManage={isAdmin} />

      {/* 7. Multi-Network Connectivity */}
      <NetworkSettingsPanel />

      {/* 8. Offline License & 3-Device Authorization */}
      <LicenseActivationPanel canManage={isAdmin} />
    </form>
  );
};
