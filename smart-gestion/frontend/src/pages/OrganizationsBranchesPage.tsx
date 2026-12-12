import React, { useCallback, useEffect, useState } from 'react';
import {
  ArrowLeftRight,
  Briefcase,
  Building,
  Building2,
  CheckCircle2,
  Edit3,
  Plus,
  Save,
  Vault,
  Warehouse,
  X,
} from 'lucide-react';
import { useI18n, type Language } from '../i18n';
import {
  createBranchApi,
  createBusinessActivityApi,
  createOrganizationApi,
  fetchBranches,
  fetchBusinessActivities,
  fetchOrganizations,
  switchOrganizationApi,
  updateBranchApi,
} from '../lib/api';
import type {
  BranchDetail,
  BusinessActivityRecord,
  OrganizationListItem,
  UserProfile,
} from '../types';

interface OrganizationsBranchesPageProps {
  user: UserProfile;
  onOrganizationSwitched: (updatedUser: UserProfile) => Promise<void>;
}

type OrgTab = 'branches' | 'activities' | 'organizations';

export const OrganizationsBranchesPage: React.FC<OrganizationsBranchesPageProps> = ({
  user,
  onOrganizationSwitched,
}) => {
  const { t, pickLocalized } = useI18n();

  const canManageBranches =
    user.is_superuser || user.permissions.includes('branches.manage');
  const canManageOrganizations = user.is_superuser;

  const [activeTab, setActiveTab] = useState<OrgTab>('branches');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [activities, setActivities] = useState<BusinessActivityRecord[]>([]);
  const [organizations, setOrganizations] = useState<OrganizationListItem[]>([]);

  // Branch Modal State
  const [branchModalOpen, setBranchModalOpen] = useState(false);
  const [editingBranch, setEditingBranch] = useState<BranchDetail | null>(null);
  const [brCode, setBrCode] = useState('');
  const [brNameAr, setBrNameAr] = useState('');
  const [brNameFr, setBrNameFr] = useState('');
  const [brNameEn, setBrNameEn] = useState('');
  const [brActivityId, setBrActivityId] = useState('');
  const [brPhone, setBrPhone] = useState('');
  const [brAddress, setBrAddress] = useState('');
  const [brIsMain, setBrIsMain] = useState(false);
  const [brIsActive, setBrIsActive] = useState(true);
  const [brAutoProvision, setBrAutoProvision] = useState(true);

  // Activity Form State
  const [actCode, setActCode] = useState('');
  const [actAr, setActAr] = useState('');
  const [actFr, setActFr] = useState('');
  const [actEn, setActEn] = useState('');

  // New Organization Modal State
  const [orgModalOpen, setOrgModalOpen] = useState(false);
  const [orgCode, setOrgCode] = useState('');
  const [orgAr, setOrgAr] = useState('');
  const [orgFr, setOrgFr] = useState('');
  const [orgEn, setOrgEn] = useState('');
  const [orgLang, setOrgLang] = useState<Language>('ar');
  const [orgColor, setOrgColor] = useState('#0f766e');

  const loadData = useCallback(async () => {
    try {
      const [brList, actList, orgList] = await Promise.all([
        fetchBranches(),
        fetchBusinessActivities(),
        fetchOrganizations(),
      ]);
      setBranches(brList);
      setActivities(actList);
      setOrganizations(orgList);
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to load organization structure',
      });
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData, user.active_organization_id]);

  const openCreateBranchModal = () => {
    setEditingBranch(null);
    setBrCode('');
    setBrNameAr('');
    setBrNameFr('');
    setBrNameEn('');
    setBrActivityId(activities[0]?.id || '');
    setBrPhone('');
    setBrAddress('');
    setBrIsMain(false);
    setBrIsActive(true);
    setBrAutoProvision(true);
    setBranchModalOpen(true);
  };

  const openEditBranchModal = (b: BranchDetail) => {
    setEditingBranch(b);
    setBrCode(b.code);
    setBrNameAr(b.name_ar);
    setBrNameFr(b.name_fr);
    setBrNameEn(b.name_en);
    setBrActivityId(b.business_activity_id || '');
    setBrPhone(b.phone || '');
    setBrAddress(b.address || '');
    setBrIsMain(b.is_main);
    setBrIsActive(b.is_active);
    setBranchModalOpen(true);
  };

  const handleSaveBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    try {
      if (editingBranch) {
        await updateBranchApi(editingBranch.id, {
          name_ar: brNameAr,
          name_fr: brNameFr,
          name_en: brNameEn,
          business_activity_id: brActivityId || null,
          phone: brPhone || null,
          address: brAddress || null,
          is_main: brIsMain,
          is_active: brIsActive,
        });
      } else {
        await createBranchApi({
          code: brCode,
          name_ar: brNameAr,
          name_fr: brNameFr,
          name_en: brNameEn,
          business_activity_id: brActivityId || null,
          phone: brPhone || null,
          address: brAddress || null,
          is_main: brIsMain,
          auto_create_warehouse_and_register: brAutoProvision,
        });
      }
      setBranchModalOpen(false);
      await loadData();
      setBanner({ type: 'ok', text: t('orgsPage.branches.savedSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to save branch',
      });
    }
  };

  const handleAddActivity = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    try {
      await createBusinessActivityApi({
        code: actCode.trim().toLowerCase(),
        name_ar: actAr,
        name_fr: actFr,
        name_en: actEn,
      });
      setActCode('');
      setActAr('');
      setActFr('');
      setActEn('');
      await loadData();
      setBanner({ type: 'ok', text: t('orgsPage.activities.addedSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to add activity',
      });
    }
  };

  const handleCreateOrganization = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    try {
      await createOrganizationApi({
        code: orgCode,
        name_ar: orgAr,
        name_fr: orgFr,
        name_en: orgEn,
        default_language: orgLang,
        brand_color: orgColor,
        business_activity_id: activities[0]?.id || null,
      });
      setOrgModalOpen(false);
      setOrgCode('');
      setOrgAr('');
      setOrgFr('');
      setOrgEn('');
      await loadData();
      setBanner({ type: 'ok', text: t('settings.savedSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to create organization',
      });
    }
  };

  const handleSwitchOrg = async (orgId: string) => {
    setBanner(null);
    try {
      const res = await switchOrganizationApi(orgId);
      await onOrganizationSwitched(res.user);
      setBanner({ type: 'ok', text: t('orgsPage.organizations.switchedSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to switch organization',
      });
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">
            {t('orgsPage.title')}
          </h1>
          <p className="text-sm mt-0.5" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('orgsPage.subtitle')}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {activeTab === 'branches' && canManageBranches && (
            <button
              id="add-branch-btn"
              type="button"
              onClick={openCreateBranchModal}
              className="sg-btn-primary"
            >
              <Plus className="w-4 h-4" />
              <span>{t('orgsPage.branches.addBranch')}</span>
            </button>
          )}
          {activeTab === 'organizations' && canManageOrganizations && (
            <button
              id="add-organization-btn"
              type="button"
              onClick={() => setOrgModalOpen(true)}
              className="sg-btn-primary"
            >
              <Plus className="w-4 h-4" />
              <span>{t('orgsPage.organizations.addOrg')}</span>
            </button>
          )}
        </div>
      </div>

      {banner && (
        <div
          id="orgs-feedback-banner"
          role="status"
          className="p-4 rounded-xl text-sm font-semibold flex items-center gap-2"
          style={{
            backgroundColor:
              banner.type === 'ok' ? 'var(--sg-success-soft)' : 'var(--sg-danger-soft)',
            color: banner.type === 'ok' ? 'var(--sg-success)' : 'var(--sg-danger)',
          }}
        >
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{banner.text}</span>
        </div>
      )}

      {/* Sub-Navigation Tabs */}
      <div
        className="inline-flex flex-wrap rounded-xl p-1 gap-1"
        style={{
          backgroundColor: 'var(--sg-surface)',
          border: '1px solid var(--sg-border)',
        }}
      >
        {(
          [
            { key: 'branches', icon: Building2 },
            { key: 'activities', icon: Briefcase },
            { key: 'organizations', icon: Building },
          ] as { key: OrgTab; icon: React.FC<{ className?: string }> }[]
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              id={`orgs-tab-${tab.key}`}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition-colors cursor-pointer"
              style={{
                backgroundColor: active ? 'var(--sg-brand)' : 'transparent',
                color: active ? '#ffffff' : 'var(--sg-text-secondary)',
              }}
            >
              <Icon className="w-4 h-4" />
              <span>{t(`orgsPage.tabs.${tab.key}`)}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: BRANCHES */}
      {activeTab === 'branches' && (
        <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {branches.map((br) => (
            <div
              key={br.id}
              id={`branch-card-${br.code}`}
              className="sg-card sg-card-interactive p-5 flex flex-col justify-between gap-4"
            >
              <div className="space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-extrabold sg-num">{br.code}</span>
                  <div className="flex items-center gap-1.5">
                    {br.is_main && (
                      <span
                        className="sg-badge"
                        style={{
                          backgroundColor: 'var(--sg-brand-soft)',
                          color: 'var(--sg-brand)',
                        }}
                      >
                        {t('orgsPage.branches.mainBadge')}
                      </span>
                    )}
                    <span
                      className="sg-badge"
                      style={{
                        backgroundColor: br.is_active
                          ? 'var(--sg-success-soft)'
                          : 'var(--sg-danger-soft)',
                        color: br.is_active ? 'var(--sg-success)' : 'var(--sg-danger)',
                      }}
                    >
                      {br.is_active
                        ? t('orgsPage.branches.activeBadge')
                        : t('orgsPage.branches.inactiveBadge')}
                    </span>
                  </div>
                </div>

                <h2 className="text-base font-extrabold">{pickLocalized(br)}</h2>

                {br.business_activity_id && (
                  <div
                    className="text-xs font-semibold"
                    style={{ color: 'var(--sg-text-secondary)' }}
                  >
                    {pickLocalized({
                      name_ar: br.activity_name_ar || '',
                      name_fr: br.activity_name_fr || '',
                      name_en: br.activity_name_en || '',
                    })}
                  </div>
                )}

                {(br.address || br.phone) && (
                  <div
                    className="text-xs space-y-0.5"
                    style={{ color: 'var(--sg-text-muted)' }}
                  >
                    {br.address && <div>{br.address}</div>}
                    {br.phone && <div className="sg-num">{br.phone}</div>}
                  </div>
                )}
              </div>

              <div
                className="pt-3 flex items-center justify-between gap-2 text-xs font-bold"
                style={{ borderTop: '1px solid var(--sg-border)' }}
              >
                <div className="flex items-center gap-3">
                  <span className="inline-flex items-center gap-1">
                    <Warehouse className="w-3.5 h-3.5" style={{ color: 'var(--sg-brand)' }} />
                    {t('orgsPage.branches.warehousesCount', {
                      count: br.warehouse_count,
                    })}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Vault className="w-3.5 h-3.5" style={{ color: 'var(--sg-brand)' }} />
                    {t('orgsPage.branches.registersCount', {
                      count: br.cash_register_count,
                    })}
                  </span>
                </div>

                {canManageBranches && (
                  <button
                    id={`edit-branch-${br.code}`}
                    type="button"
                    onClick={() => openEditBranchModal(br)}
                    className="sg-btn-secondary !min-h-8 !px-2.5 !text-xs"
                  >
                    <Edit3 className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </section>
      )}

      {/* TAB 2: BUSINESS ACTIVITIES */}
      {activeTab === 'activities' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 grid grid-cols-1 sm:grid-cols-2 gap-3">
            {activities.map((act) => (
              <div
                key={act.id}
                className="sg-card p-4 flex flex-col justify-between gap-2"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold sg-num" style={{ color: 'var(--sg-text-muted)' }}>
                    {act.code}
                  </span>
                  <span
                    className="sg-badge"
                    style={{
                      backgroundColor: act.is_system
                        ? 'var(--sg-surface-muted)'
                        : 'var(--sg-brand-soft)',
                      color: act.is_system
                        ? 'var(--sg-text-secondary)'
                        : 'var(--sg-brand)',
                    }}
                  >
                    {act.is_system
                      ? t('orgsPage.activities.systemBadge')
                      : t('orgsPage.activities.customBadge')}
                  </span>
                </div>
                <div className="font-extrabold text-sm">{pickLocalized(act)}</div>
                <div className="text-xs" style={{ color: 'var(--sg-text-muted)' }}>
                  {act.name_ar} • {act.name_fr} • {act.name_en}
                </div>
              </div>
            ))}
          </div>

          {canManageBranches && (
            <form onSubmit={handleAddActivity} className="sg-card p-5 space-y-3 h-fit">
              <h2 className="text-base font-extrabold">
                {t('orgsPage.activities.addTitle')}
              </h2>
              <div>
                <label htmlFor="act-code" className="block text-xs font-bold mb-1">
                  {t('orgsPage.activities.code')}
                </label>
                <input
                  id="act-code"
                  type="text"
                  required
                  pattern="^[a-z0-9_]+$"
                  value={actCode}
                  onChange={(e) => setActCode(e.target.value)}
                  className="sg-input sg-num"
                />
              </div>
              <div>
                <label htmlFor="act-ar" className="block text-xs font-bold mb-1">
                  {t('orgsPage.activities.nameAr')}
                </label>
                <input
                  id="act-ar"
                  type="text"
                  required
                  value={actAr}
                  onChange={(e) => setActAr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="act-fr" className="block text-xs font-bold mb-1">
                  {t('orgsPage.activities.nameFr')}
                </label>
                <input
                  id="act-fr"
                  type="text"
                  required
                  value={actFr}
                  onChange={(e) => setActFr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="act-en" className="block text-xs font-bold mb-1">
                  {t('orgsPage.activities.nameEn')}
                </label>
                <input
                  id="act-en"
                  type="text"
                  required
                  value={actEn}
                  onChange={(e) => setActEn(e.target.value)}
                  className="sg-input"
                />
              </div>
              <button id="add-activity-submit" type="submit" className="sg-btn-primary w-full">
                <Plus className="w-4 h-4" />
                <span>{t('orgsPage.activities.addBtn')}</span>
              </button>
            </form>
          )}
        </div>
      )}

      {/* TAB 3: MULTI-ORGANIZATION & TENANT ISOLATION */}
      {activeTab === 'organizations' && (
        <div className="space-y-4">
          <div
            className="sg-card p-4 text-xs font-semibold"
            style={{ color: 'var(--sg-text-secondary)' }}
          >
            {t('orgsPage.organizations.isolationNotice')}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {organizations.map((org) => {
              const isCurrent = org.id === user.active_organization_id;
              return (
                <div
                  key={org.id}
                  id={`org-card-${org.code}`}
                  className="sg-card p-5 flex flex-col justify-between gap-4"
                  style={{
                    borderColor: isCurrent ? 'var(--sg-brand)' : 'var(--sg-border)',
                  }}
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-extrabold sg-num">{org.code}</span>
                      {isCurrent && (
                        <span
                          className="sg-badge"
                          style={{
                            backgroundColor: 'var(--sg-brand-soft)',
                            color: 'var(--sg-brand)',
                          }}
                        >
                          {t('orgsPage.organizations.currentActive')}
                        </span>
                      )}
                    </div>
                    <h2 className="text-lg font-extrabold">{pickLocalized(org)}</h2>
                    <div
                      className="flex items-center gap-4 text-xs font-semibold"
                      style={{ color: 'var(--sg-text-muted)' }}
                    >
                      <span>
                        {t('orgsPage.organizations.branchesCount', {
                          count: org.branch_count,
                        })}
                      </span>
                      <span>
                        {t('orgsPage.organizations.usersCount', {
                          count: org.user_count,
                        })}
                      </span>
                      <span className="sg-num">{org.default_currency_code}</span>
                    </div>
                  </div>

                  {!isCurrent && user.is_superuser && (
                    <div>
                      <button
                        id={`switch-org-${org.code}`}
                        type="button"
                        onClick={() => handleSwitchOrg(org.id)}
                        className="sg-btn-secondary w-full"
                      >
                        <ArrowLeftRight className="w-4 h-4" />
                        <span>{t('orgsPage.organizations.switchBtn')}</span>
                      </button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* MODAL: ADD / EDIT BRANCH */}
      {branchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55">
          <div className="sg-card w-full max-w-lg p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold">
                {editingBranch
                  ? t('orgsPage.branches.editBranch')
                  : t('orgsPage.branches.addBranch')}
              </h2>
              <button
                type="button"
                onClick={() => setBranchModalOpen(false)}
                className="p-1.5 rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveBranch} className="space-y-3.5">
              {!editingBranch && (
                <div>
                  <label htmlFor="br-code" className="block text-xs font-bold mb-1">
                    {t('orgsPage.branches.code')}
                  </label>
                  <input
                    id="br-code"
                    type="text"
                    required
                    value={brCode}
                    onChange={(e) => setBrCode(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
              )}

              <div>
                <label htmlFor="br-name-ar" className="block text-xs font-bold mb-1">
                  {t('orgsPage.branches.nameAr')}
                </label>
                <input
                  id="br-name-ar"
                  type="text"
                  required
                  value={brNameAr}
                  onChange={(e) => setBrNameAr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="br-name-fr" className="block text-xs font-bold mb-1">
                  {t('orgsPage.branches.nameFr')}
                </label>
                <input
                  id="br-name-fr"
                  type="text"
                  required
                  value={brNameFr}
                  onChange={(e) => setBrNameFr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="br-name-en" className="block text-xs font-bold mb-1">
                  {t('orgsPage.branches.nameEn')}
                </label>
                <input
                  id="br-name-en"
                  type="text"
                  required
                  value={brNameEn}
                  onChange={(e) => setBrNameEn(e.target.value)}
                  className="sg-input"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="br-activity" className="block text-xs font-bold mb-1">
                    {t('orgsPage.branches.activity')}
                  </label>
                  <select
                    id="br-activity"
                    value={brActivityId}
                    onChange={(e) => setBrActivityId(e.target.value)}
                    className="sg-input"
                  >
                    <option value="">—</option>
                    {activities.map((a) => (
                      <option key={a.id} value={a.id}>
                        {pickLocalized(a)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="br-phone" className="block text-xs font-bold mb-1">
                    {t('orgsPage.branches.phone')}
                  </label>
                  <input
                    id="br-phone"
                    type="text"
                    value={brPhone}
                    onChange={(e) => setBrPhone(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="br-address" className="block text-xs font-bold mb-1">
                  {t('orgsPage.branches.address')}
                </label>
                <input
                  id="br-address"
                  type="text"
                  value={brAddress}
                  onChange={(e) => setBrAddress(e.target.value)}
                  className="sg-input"
                />
              </div>

              <div className="space-y-2 pt-1">
                <label className="flex items-center gap-2.5 text-xs font-bold cursor-pointer">
                  <input
                    id="br-is-main"
                    type="checkbox"
                    checked={brIsMain}
                    onChange={(e) => setBrIsMain(e.target.checked)}
                    className="w-4 h-4 accent-[var(--sg-brand)]"
                  />
                  <span>{t('orgsPage.branches.isMain')}</span>
                </label>

                {editingBranch ? (
                  <label className="flex items-center gap-2.5 text-xs font-bold cursor-pointer">
                    <input
                      id="br-is-active"
                      type="checkbox"
                      checked={brIsActive}
                      onChange={(e) => setBrIsActive(e.target.checked)}
                      className="w-4 h-4 accent-[var(--sg-brand)]"
                    />
                    <span>{t('orgsPage.branches.isActive')}</span>
                  </label>
                ) : (
                  <label className="flex items-center gap-2.5 text-xs font-bold cursor-pointer">
                    <input
                      id="br-auto-provision"
                      type="checkbox"
                      checked={brAutoProvision}
                      onChange={(e) => setBrAutoProvision(e.target.checked)}
                      className="w-4 h-4 accent-[var(--sg-brand)]"
                    />
                    <span>{t('orgsPage.branches.autoProvision')}</span>
                  </label>
                )}
              </div>

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setBranchModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('usersPage.form.cancel')}
                </button>
                <button id="br-save-submit" type="submit" className="sg-btn-primary">
                  <Save className="w-4 h-4" />
                  <span>{t('orgsPage.branches.save')}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: CREATE NEW ORGANIZATION */}
      {orgModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55">
          <div className="sg-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold">
                {t('orgsPage.organizations.addOrg')}
              </h2>
              <button
                type="button"
                onClick={() => setOrgModalOpen(false)}
                className="p-1.5 rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateOrganization} className="space-y-3">
              <div>
                <label htmlFor="new-org-code" className="block text-xs font-bold mb-1">
                  {t('orgsPage.organizations.code')}
                </label>
                <input
                  id="new-org-code"
                  type="text"
                  required
                  value={orgCode}
                  onChange={(e) => setOrgCode(e.target.value)}
                  className="sg-input sg-num"
                />
              </div>
              <div>
                <label htmlFor="new-org-ar" className="block text-xs font-bold mb-1">
                  {t('settings.nameAr')}
                </label>
                <input
                  id="new-org-ar"
                  type="text"
                  required
                  value={orgAr}
                  onChange={(e) => setOrgAr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="new-org-fr" className="block text-xs font-bold mb-1">
                  {t('settings.nameFr')}
                </label>
                <input
                  id="new-org-fr"
                  type="text"
                  required
                  value={orgFr}
                  onChange={(e) => setOrgFr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="new-org-en" className="block text-xs font-bold mb-1">
                  {t('settings.nameEn')}
                </label>
                <input
                  id="new-org-en"
                  type="text"
                  required
                  value={orgEn}
                  onChange={(e) => setOrgEn(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('settings.defaultLanguage')}
                  </label>
                  <select
                    value={orgLang}
                    onChange={(e) => setOrgLang(e.target.value as Language)}
                    className="sg-input"
                  >
                    <option value="ar">{t('languages.ar')}</option>
                    <option value="fr">{t('languages.fr')}</option>
                    <option value="en">{t('languages.en')}</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('settings.brandColor')}
                  </label>
                  <input
                    type="color"
                    value={orgColor}
                    onChange={(e) => setOrgColor(e.target.value)}
                    className="w-full h-10 rounded-lg cursor-pointer"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setOrgModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('usersPage.form.cancel')}
                </button>
                <button
                  id="create-org-submit"
                  type="submit"
                  className="sg-btn-primary"
                >
                  {t('orgsPage.organizations.createBtn')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
