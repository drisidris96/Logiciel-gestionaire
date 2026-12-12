import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  Edit3,
  History,
  KeyRound,
  Lock,
  Plus,
  Save,
  Search,
  Shield,
  ShieldAlert,
  UserCheck,
  UserPlus,
  UserX,
  X,
} from 'lucide-react';
import { useI18n, type Language } from '../i18n';
import {
  changePasswordApi,
  createCustomRoleApi,
  createEmployeeApi,
  fetchAuditLogs,
  fetchBranches,
  fetchEmployees,
  fetchPermissions,
  fetchRoles,
  updateEmployeeApi,
  updateRolePermissionsApi,
} from '../lib/api';
import { formatAlgiersDate } from '../lib/format';
import type {
  AuditLogRecord,
  BranchDetail,
  EmployeeRecord,
  OrganizationSettings,
  PermissionRecord,
  RoleDetail,
  UserProfile,
} from '../types';

interface UsersAndRolesPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

type ActiveTab = 'employees' | 'roles' | 'audit';

export const UsersAndRolesPage: React.FC<UsersAndRolesPageProps> = ({
  user,
  orgSettings,
}) => {
  const { t, pickLocalized } = useI18n();
  const dateFmt = orgSettings?.date_format || 'DD/MM/YYYY';

  const canViewUsers =
    user.is_superuser || user.permissions.includes('users.view');
  const canManageUsers =
    user.is_superuser || user.permissions.includes('users.manage');
  const canManageRoles =
    user.is_superuser || user.permissions.includes('roles.manage');
  const canViewAudit =
    user.is_superuser || user.permissions.includes('audit.view');

  const [activeTab, setActiveTab] = useState<ActiveTab>('employees');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Employees state
  const [employees, setEmployees] = useState<EmployeeRecord[]>([]);
  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [roles, setRoles] = useState<RoleDetail[]>([]);
  const [permissions, setPermissions] = useState<PermissionRecord[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all');

  // Employee modal state
  const [empModalOpen, setEmpModalOpen] = useState(false);
  const [editingEmp, setEditingEmp] = useState<EmployeeRecord | null>(null);
  const [empFullName, setEmpFullName] = useState('');
  const [empUsername, setEmpUsername] = useState('');
  const [empEmail, setEmpEmail] = useState('');
  const [empPassword, setEmpPassword] = useState('');
  const [empLanguage, setEmpLanguage] = useState<Language>('ar');
  const [empDefaultBranchId, setEmpDefaultBranchId] = useState<string>('');
  const [empRoleId, setEmpRoleId] = useState<string>('');
  const [empBranchScopeId, setEmpBranchScopeId] = useState<string>('');
  const [empIsActive, setEmpIsActive] = useState<boolean>(true);
  const [empSubmitting, setEmpSubmitting] = useState(false);

  // Personal password modal state
  const [pwdModalOpen, setPwdModalOpen] = useState(false);
  const [curPwd, setCurPwd] = useState('');
  const [newPwd, setNewPwd] = useState('');
  const [pwdSaving, setPwdSaving] = useState(false);

  // Roles & Permissions matrix state
  const [selectedRoleId, setSelectedRoleId] = useState<string>('');
  const [draftPermCodes, setDraftPermCodes] = useState<string[]>([]);
  const [roleSaving, setRoleSaving] = useState(false);
  const [newRoleModalOpen, setNewRoleModalOpen] = useState(false);
  const [newRoleCode, setNewRoleCode] = useState('');
  const [newRoleAr, setNewRoleAr] = useState('');
  const [newRoleFr, setNewRoleFr] = useState('');
  const [newRoleEn, setNewRoleEn] = useState('');

  // Audit logs state
  const [auditLogs, setAuditLogs] = useState<AuditLogRecord[]>([]);
  const [auditPrefix, setAuditPrefix] = useState<string>('');

  const loadUsersAndRoles = useCallback(async () => {
    if (!canViewUsers) return;
    try {
      const [empList, roleList, permList, branchList] = await Promise.all([
        fetchEmployees({
          search: searchQuery || undefined,
          is_active:
            statusFilter === 'all' ? undefined : statusFilter === 'active',
        }),
        fetchRoles(),
        fetchPermissions(),
        fetchBranches(),
      ]);
      setEmployees(empList);
      setRoles(roleList);
      setPermissions(permList);
      setBranches(branchList);

      if (roleList.length > 0 && !selectedRoleId) {
        const firstEditable =
          roleList.find((r) => r.code !== 'super_admin') || roleList[0];
        setSelectedRoleId(firstEditable.id);
        setDraftPermCodes(firstEditable.permission_codes);
      }
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error loading users',
      });
    }
  }, [canViewUsers, searchQuery, statusFilter, selectedRoleId]);

  const loadAudit = useCallback(async () => {
    if (!canViewAudit) return;
    try {
      const logs = await fetchAuditLogs({
        action_prefix: auditPrefix || undefined,
        limit: 80,
      });
      setAuditLogs(logs);
    } catch {
      // Ignore if lacked permission
    }
  }, [canViewAudit, auditPrefix]);

  useEffect(() => {
    loadUsersAndRoles();
  }, [loadUsersAndRoles]);

  useEffect(() => {
    if (activeTab === 'audit') {
      loadAudit();
    }
  }, [activeTab, loadAudit]);

  const selectedRole = useMemo(
    () => roles.find((r) => r.id === selectedRoleId) || null,
    [roles, selectedRoleId]
  );

  const permissionsByModule = useMemo(() => {
    const grouped: Record<string, PermissionRecord[]> = {};
    for (const p of permissions) {
      if (!grouped[p.module_key]) grouped[p.module_key] = [];
      grouped[p.module_key].push(p);
    }
    return grouped;
  }, [permissions]);

  const openCreateEmployeeModal = () => {
    setEditingEmp(null);
    setEmpFullName('');
    setEmpUsername('');
    setEmpEmail('');
    setEmpPassword('');
    setEmpLanguage('ar');
    setEmpDefaultBranchId(branches[0]?.id || '');
    const defaultRole = roles.find((r) => r.code === 'cashier') || roles[0];
    setEmpRoleId(defaultRole?.id || '');
    setEmpBranchScopeId('');
    setEmpIsActive(true);
    setEmpModalOpen(true);
  };

  const openEditEmployeeModal = (emp: EmployeeRecord) => {
    setEditingEmp(emp);
    setEmpFullName(emp.full_name);
    setEmpUsername(emp.username);
    setEmpEmail(emp.email);
    setEmpPassword('');
    setEmpLanguage(emp.preferred_language);
    setEmpDefaultBranchId(emp.default_branch_id || '');
    const primaryAssignment = emp.assignments[0];
    setEmpRoleId(primaryAssignment?.role_id || roles[0]?.id || '');
    setEmpBranchScopeId(primaryAssignment?.branch_id || '');
    setEmpIsActive(emp.is_active);
    setEmpModalOpen(true);
  };

  const handleSaveEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!empRoleId) return;
    setEmpSubmitting(true);
    setBanner(null);

    try {
      const assignments = [
        { role_id: empRoleId, branch_id: empBranchScopeId || null },
      ];
      if (editingEmp) {
        await updateEmployeeApi(editingEmp.id, {
          email: empEmail,
          full_name: empFullName,
          new_password: empPassword || undefined,
          preferred_language: empLanguage,
          default_branch_id: empDefaultBranchId || null,
          is_active: empIsActive,
          assignments,
        });
      } else {
        await createEmployeeApi({
          username: empUsername,
          email: empEmail,
          full_name: empFullName,
          password: empPassword,
          preferred_language: empLanguage,
          default_branch_id: empDefaultBranchId || null,
          is_active: empIsActive,
          assignments,
        });
      }
      setEmpModalOpen(false);
      await loadUsersAndRoles();
      setBanner({ type: 'ok', text: t('settings.savedSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Operation failed',
      });
    } finally {
      setEmpSubmitting(false);
    }
  };

  const handleQuickToggleEmployeeStatus = async (emp: EmployeeRecord) => {
    if (!canManageUsers || emp.id === user.id) return;
    setBanner(null);
    try {
      const assignments = emp.assignments.map((a) => ({
        role_id: a.role_id,
        branch_id: a.branch_id,
      }));
      await updateEmployeeApi(emp.id, {
        email: emp.email,
        full_name: emp.full_name,
        preferred_language: emp.preferred_language,
        default_branch_id: emp.default_branch_id,
        is_active: !emp.is_active,
        assignments,
      });
      await loadUsersAndRoles();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to toggle status',
      });
    }
  };

  const handleSelectRole = (role: RoleDetail) => {
    setSelectedRoleId(role.id);
    setDraftPermCodes(role.permission_codes);
  };

  const handleTogglePermCode = (code: string) => {
    if (!canManageRoles || selectedRole?.code === 'super_admin') return;
    setDraftPermCodes((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleSaveRolePermissions = async () => {
    if (!selectedRole || selectedRole.code === 'super_admin') return;
    setRoleSaving(true);
    setBanner(null);
    try {
      const updated = await updateRolePermissionsApi(selectedRole.id, {
        permission_codes: draftPermCodes,
      });
      setRoles((prev) => prev.map((r) => (r.id === updated.id ? updated : r)));
      setBanner({ type: 'ok', text: t('usersPage.rolesTab.savedSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to update permissions',
      });
    } finally {
      setRoleSaving(false);
    }
  };

  const handleCreateCustomRole = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    try {
      const created = await createCustomRoleApi({
        code: newRoleCode.trim().toLowerCase(),
        name_ar: newRoleAr,
        name_fr: newRoleFr,
        name_en: newRoleEn,
        permission_codes: ['dashboard.view'],
      });
      setNewRoleModalOpen(false);
      setNewRoleCode('');
      setNewRoleAr('');
      setNewRoleFr('');
      setNewRoleEn('');
      setRoles((prev) => [...prev, created]);
      handleSelectRole(created);
      setBanner({ type: 'ok', text: t('usersPage.rolesTab.savedSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Failed to create role',
      });
    }
  };

  const handleChangeMyPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setPwdSaving(true);
    setBanner(null);
    try {
      await changePasswordApi(curPwd, newPwd);
      setPwdModalOpen(false);
      setCurPwd('');
      setNewPwd('');
      setBanner({ type: 'ok', text: t('usersPage.passwordDialog.success') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Password change failed',
      });
    } finally {
      setPwdSaving(false);
    }
  };

  if (!canViewUsers) {
    return (
      <div className="space-y-4 max-w-2xl">
        <div className="sg-card p-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <ShieldAlert className="w-6 h-6" style={{ color: 'var(--sg-warning)' }} />
            <span className="font-bold text-sm">{t('usersPage.noPermission')}</span>
          </div>
          <button
            id="open-change-password-btn"
            type="button"
            onClick={() => setPwdModalOpen(true)}
            className="sg-btn-secondary"
          >
            <KeyRound className="w-4 h-4" />
            <span>{t('usersPage.changeMyPassword')}</span>
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">
            {t('usersPage.title')}
          </h1>
          <p className="text-sm mt-0.5" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('usersPage.subtitle')}
          </p>
        </div>

        <div className="flex items-center gap-2.5 flex-wrap">
          <button
            id="open-change-password-btn"
            type="button"
            onClick={() => setPwdModalOpen(true)}
            className="sg-btn-secondary"
          >
            <KeyRound className="w-4 h-4" />
            <span>{t('usersPage.changeMyPassword')}</span>
          </button>

          {canManageUsers && activeTab === 'employees' && (
            <button
              id="add-employee-btn"
              type="button"
              onClick={openCreateEmployeeModal}
              className="sg-btn-primary"
            >
              <UserPlus className="w-4 h-4" />
              <span>{t('usersPage.addEmployee')}</span>
            </button>
          )}
        </div>
      </div>

      {banner && (
        <div
          id="users-feedback-banner"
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
            { key: 'employees', icon: UserCheck },
            { key: 'roles', icon: Shield },
            ...(canViewAudit ? [{ key: 'audit' as const, icon: History }] : []),
          ] as { key: ActiveTab; icon: React.FC<{ className?: string }> }[]
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              id={`users-tab-${tab.key}`}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-xs sm:text-sm font-bold transition-colors cursor-pointer"
              style={{
                backgroundColor: active ? 'var(--sg-brand)' : 'transparent',
                color: active ? '#ffffff' : 'var(--sg-text-secondary)',
              }}
            >
              <Icon className="w-4 h-4" />
              <span>{t(`usersPage.tabs.${tab.key}`)}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: EMPLOYEES */}
      {activeTab === 'employees' && (
        <section className="sg-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="relative w-full sm:w-80">
              <Search
                className="w-4 h-4 absolute top-3 start-3 pointer-events-none"
                style={{ color: 'var(--sg-text-muted)' }}
              />
              <input
                id="employees-search-input"
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={t('usersPage.searchPlaceholder')}
                className="sg-input !min-h-10 !ps-9 !text-xs"
              />
            </div>

            <select
              id="employees-status-filter"
              value={statusFilter}
              onChange={(e) =>
                setStatusFilter(e.target.value as 'all' | 'active' | 'inactive')
              }
              className="sg-input !w-auto !min-h-10 !text-xs"
            >
              <option value="all">{t('usersPage.statusAll')}</option>
              <option value="active">{t('usersPage.statusActive')}</option>
              <option value="inactive">{t('usersPage.statusInactive')}</option>
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr
                  className="text-xs uppercase"
                  style={{
                    borderBottom: '1px solid var(--sg-border)',
                    color: 'var(--sg-text-muted)',
                  }}
                >
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.columns.employee')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.columns.username')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.columns.rolesScope')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.columns.language')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.columns.lastLogin')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.columns.status')}
                  </th>
                  {canManageUsers && (
                    <th className="py-2.5 px-3 text-end font-bold">
                      {t('usersPage.columns.actions')}
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {employees.map((emp) => (
                  <tr
                    key={emp.id}
                    style={{ borderBottom: '1px solid var(--sg-border)' }}
                  >
                    <td className="py-3 px-3">
                      <div className="font-bold">{emp.full_name}</div>
                      <div
                        className="text-xs sg-num"
                        style={{ color: 'var(--sg-text-muted)' }}
                      >
                        {emp.email}
                      </div>
                    </td>
                    <td className="py-3 px-3 font-bold sg-num">{emp.username}</td>
                    <td className="py-3 px-3">
                      <div className="flex flex-wrap gap-1.5">
                        {emp.assignments.map((asgn) => (
                          <span
                            key={asgn.id}
                            className="sg-badge"
                            style={{
                              backgroundColor: 'var(--sg-brand-soft)',
                              color: 'var(--sg-brand)',
                            }}
                          >
                            <span>
                              {pickLocalized({
                                name_ar: asgn.role_name_ar,
                                name_fr: asgn.role_name_fr,
                                name_en: asgn.role_name_en,
                              })}
                            </span>
                            <span className="opacity-75">
                              •{' '}
                              {asgn.branch_id
                                ? pickLocalized({
                                    name_ar: asgn.branch_name_ar || '',
                                    name_fr: asgn.branch_name_fr || '',
                                    name_en: asgn.branch_name_en || '',
                                  })
                                : t('usersPage.allBranchesScope')}
                            </span>
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-xs font-semibold">
                      {t(`languages.${emp.preferred_language}`)}
                    </td>
                    <td
                      className="py-3 px-3 text-xs sg-num"
                      style={{ color: 'var(--sg-text-secondary)' }}
                    >
                      {emp.last_login_at
                        ? formatAlgiersDate(emp.last_login_at, dateFmt)
                        : t('usersPage.neverLoggedIn')}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className="sg-badge"
                        style={{
                          backgroundColor: emp.is_active
                            ? 'var(--sg-success-soft)'
                            : 'var(--sg-danger-soft)',
                          color: emp.is_active
                            ? 'var(--sg-success)'
                            : 'var(--sg-danger)',
                        }}
                      >
                        {emp.is_active
                          ? t('usersPage.statusActive')
                          : t('usersPage.statusInactive')}
                      </span>
                    </td>
                    {canManageUsers && (
                      <td className="py-3 px-3 text-end">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            id={`edit-emp-${emp.username}`}
                            type="button"
                            onClick={() => openEditEmployeeModal(emp)}
                            className="sg-btn-secondary !min-h-8 !px-2.5 !text-xs"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                          </button>
                          {emp.id !== user.id && (
                            <button
                              id={`toggle-emp-${emp.username}`}
                              type="button"
                              onClick={() => handleQuickToggleEmployeeStatus(emp)}
                              className="sg-btn-secondary !min-h-8 !px-2.5 !text-xs"
                              title={
                                emp.is_active
                                  ? t('usersPage.statusInactive')
                                  : t('usersPage.statusActive')
                              }
                            >
                              {emp.is_active ? (
                                <UserX className="w-3.5 h-3.5" />
                              ) : (
                                <UserCheck className="w-3.5 h-3.5" />
                              )}
                            </button>
                          )}
                        </div>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* TAB 2: ROLES & GRANULAR PERMISSIONS MATRIX */}
      {activeTab === 'roles' && (
        <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Left/Start column: Roles List */}
          <div className="sg-card p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-extrabold">{t('usersPage.tabs.roles')}</h2>
              {canManageRoles && (
                <button
                  id="open-new-role-btn"
                  type="button"
                  onClick={() => setNewRoleModalOpen(true)}
                  className="sg-btn-secondary !min-h-8 !px-2.5 !text-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{t('usersPage.rolesTab.newRoleBtn')}</span>
                </button>
              )}
            </div>

            <ul className="space-y-2">
              {roles.map((r) => {
                const isSelected = r.id === selectedRoleId;
                return (
                  <li key={r.id}>
                    <button
                      id={`select-role-${r.code}`}
                      type="button"
                      onClick={() => handleSelectRole(r)}
                      className="w-full text-start p-3 rounded-xl transition-colors cursor-pointer border"
                      style={{
                        backgroundColor: isSelected
                          ? 'var(--sg-brand-soft)'
                          : 'var(--sg-surface-muted)',
                        borderColor: isSelected
                          ? 'var(--sg-brand)'
                          : 'var(--sg-border)',
                      }}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-bold text-sm">{pickLocalized(r)}</span>
                        <span
                          className="text-[11px] px-2 py-0.5 rounded-full font-semibold"
                          style={{
                            backgroundColor: 'var(--sg-surface)',
                            color: 'var(--sg-text-muted)',
                          }}
                        >
                          {r.is_system
                            ? t('usersPage.rolesTab.systemBadge')
                            : t('usersPage.rolesTab.customBadge')}
                        </span>
                      </div>
                      <div
                        className="mt-1 flex items-center justify-between text-xs"
                        style={{ color: 'var(--sg-text-muted)' }}
                      >
                        <span className="sg-num">{r.code}</span>
                        <span>
                          {t('usersPage.rolesTab.usersAssigned', {
                            count: r.user_count,
                          })}
                        </span>
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* Right/End column: Permission Matrix */}
          <div className="sg-card p-5 lg:col-span-2 space-y-5">
            {selectedRole && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-extrabold">
                      {pickLocalized(selectedRole)}
                    </h2>
                    <p
                      className="text-xs sg-num"
                      style={{ color: 'var(--sg-text-muted)' }}
                    >
                      {selectedRole.code}
                    </p>
                  </div>

                  {canManageRoles && selectedRole.code !== 'super_admin' && (
                    <button
                      id="save-role-permissions-btn"
                      type="button"
                      disabled={roleSaving}
                      onClick={handleSaveRolePermissions}
                      className="sg-btn-primary"
                    >
                      <Save className="w-4 h-4" />
                      <span>{t('usersPage.rolesTab.savePermissions')}</span>
                    </button>
                  )}
                </div>

                {selectedRole.code === 'super_admin' && (
                  <div
                    className="p-3.5 rounded-xl text-xs font-semibold"
                    style={{
                      backgroundColor: 'var(--sg-brand-soft)',
                      color: 'var(--sg-brand)',
                    }}
                  >
                    {t('usersPage.rolesTab.superAdminNotice')}
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {Object.entries(permissionsByModule).map(([modKey, modPerms]) => (
                    <div
                      key={modKey}
                      className="sg-surface-muted rounded-xl p-4 space-y-2.5"
                    >
                      <div className="text-xs font-extrabold uppercase tracking-wider">
                        {t(`nav.${modKey}`)}
                      </div>
                      <div className="space-y-2">
                        {modPerms.map((perm) => {
                          const checked =
                            selectedRole.code === 'super_admin' ||
                            draftPermCodes.includes(perm.code);
                          const disabled =
                            !canManageRoles || selectedRole.code === 'super_admin';
                          return (
                            <label
                              key={perm.id}
                              htmlFor={`perm-chk-${perm.code}`}
                              className="flex items-start gap-2.5 text-xs font-semibold cursor-pointer"
                            >
                              <input
                                id={`perm-chk-${perm.code}`}
                                type="checkbox"
                                checked={checked}
                                disabled={disabled}
                                onChange={() => handleTogglePermCode(perm.code)}
                                className="mt-0.5 w-4 h-4 accent-[var(--sg-brand)]"
                              />
                              <div>
                                <div>{t(`permissions.${perm.code}`)}</div>
                                <div
                                  className="text-[11px] sg-num"
                                  style={{ color: 'var(--sg-text-muted)' }}
                                >
                                  {perm.code}
                                </div>
                              </div>
                            </label>
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        </section>
      )}

      {/* TAB 3: AUDIT LOGS & LOGIN HISTORY */}
      {activeTab === 'audit' && canViewAudit && (
        <section className="sg-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-base font-extrabold">{t('usersPage.tabs.audit')}</h2>
            <select
              id="audit-prefix-filter"
              value={auditPrefix}
              onChange={(e) => setAuditPrefix(e.target.value)}
              className="sg-input !w-auto !min-h-10 !text-xs"
            >
              <option value="">{t('usersPage.auditTab.filterAll')}</option>
              <option value="auth.">{t('usersPage.auditTab.filterAuth')}</option>
              <option value="users.">{t('usersPage.auditTab.filterUsers')}</option>
              <option value="branches.">{t('usersPage.auditTab.filterOrg')}</option>
            </select>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr
                  className="text-xs uppercase"
                  style={{
                    borderBottom: '1px solid var(--sg-border)',
                    color: 'var(--sg-text-muted)',
                  }}
                >
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.auditTab.timestamp')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.auditTab.actor')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.auditTab.action')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.auditTab.entity')}
                  </th>
                  <th className="py-2.5 px-3 text-start font-bold">
                    {t('usersPage.auditTab.details')}
                  </th>
                </tr>
              </thead>
              <tbody>
                {auditLogs.map((log) => (
                  <tr
                    key={log.id}
                    style={{ borderBottom: '1px solid var(--sg-border)' }}
                  >
                    <td className="py-3 px-3 text-xs sg-num whitespace-nowrap">
                      {formatAlgiersDate(log.created_at, dateFmt)}
                    </td>
                    <td className="py-3 px-3 text-xs font-bold">
                      {log.actor_full_name || log.actor_username || '—'}
                    </td>
                    <td className="py-3 px-3">
                      <span
                        className="sg-badge sg-num"
                        style={{
                          backgroundColor: 'var(--sg-brand-soft)',
                          color: 'var(--sg-brand)',
                        }}
                      >
                        {log.action}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-xs sg-num">{log.entity_type}</td>
                    <td
                      className="py-3 px-3 text-xs sg-num max-w-md truncate"
                      style={{ color: 'var(--sg-text-secondary)' }}
                      title={JSON.stringify(log.after_json || log.before_json || {})}
                    >
                      {JSON.stringify(log.after_json || log.before_json || {})}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* MODAL: ADD / EDIT EMPLOYEE */}
      {empModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55">
          <div className="sg-card w-full max-w-lg p-6 space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold">
                {editingEmp ? t('usersPage.editEmployee') : t('usersPage.addEmployee')}
              </h2>
              <button
                type="button"
                onClick={() => setEmpModalOpen(false)}
                className="p-1.5 rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveEmployee} className="space-y-3.5">
              <div>
                <label htmlFor="emp-fullname" className="block text-xs font-bold mb-1">
                  {t('usersPage.form.fullName')}
                </label>
                <input
                  id="emp-fullname"
                  type="text"
                  required
                  value={empFullName}
                  onChange={(e) => setEmpFullName(e.target.value)}
                  className="sg-input"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="emp-username" className="block text-xs font-bold mb-1">
                    {t('usersPage.form.username')}
                  </label>
                  <input
                    id="emp-username"
                    type="text"
                    required
                    disabled={Boolean(editingEmp)}
                    value={empUsername}
                    onChange={(e) => setEmpUsername(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
                <div>
                  <label htmlFor="emp-email" className="block text-xs font-bold mb-1">
                    {t('usersPage.form.email')}
                  </label>
                  <input
                    id="emp-email"
                    type="email"
                    required
                    value={empEmail}
                    onChange={(e) => setEmpEmail(e.target.value)}
                    className="sg-input sg-num"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="emp-password" className="block text-xs font-bold mb-1">
                  {editingEmp
                    ? t('usersPage.form.newPasswordOptional')
                    : t('usersPage.form.password')}
                </label>
                <input
                  id="emp-password"
                  type="password"
                  required={!editingEmp}
                  minLength={8}
                  value={empPassword}
                  onChange={(e) => setEmpPassword(e.target.value)}
                  className="sg-input"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="emp-role" className="block text-xs font-bold mb-1">
                    {t('usersPage.form.role')}
                  </label>
                  <select
                    id="emp-role"
                    value={empRoleId}
                    onChange={(e) => setEmpRoleId(e.target.value)}
                    className="sg-input"
                  >
                    {roles.map((r) => (
                      <option key={r.id} value={r.id}>
                        {pickLocalized(r)}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="emp-branch-scope"
                    className="block text-xs font-bold mb-1"
                  >
                    {t('usersPage.form.branchScope')}
                  </label>
                  <select
                    id="emp-branch-scope"
                    value={empBranchScopeId}
                    onChange={(e) => setEmpBranchScopeId(e.target.value)}
                    className="sg-input"
                  >
                    <option value="">{t('usersPage.allBranchesScope')}</option>
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>
                        {pickLocalized(b)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="emp-lang" className="block text-xs font-bold mb-1">
                    {t('usersPage.form.preferredLanguage')}
                  </label>
                  <select
                    id="emp-lang"
                    value={empLanguage}
                    onChange={(e) => setEmpLanguage(e.target.value as Language)}
                    className="sg-input"
                  >
                    <option value="ar">{t('languages.ar')}</option>
                    <option value="fr">{t('languages.fr')}</option>
                    <option value="en">{t('languages.en')}</option>
                  </select>
                </div>

                <div>
                  <label
                    htmlFor="emp-default-branch"
                    className="block text-xs font-bold mb-1"
                  >
                    {t('usersPage.form.defaultBranch')}
                  </label>
                  <select
                    id="emp-default-branch"
                    value={empDefaultBranchId}
                    onChange={(e) => setEmpDefaultBranchId(e.target.value)}
                    className="sg-input"
                  >
                    <option value="">—</option>
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>
                        {pickLocalized(b)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {editingEmp?.id !== user.id && (
                <label className="flex items-center gap-2.5 text-xs font-bold pt-1 cursor-pointer">
                  <input
                    id="emp-is-active"
                    type="checkbox"
                    checked={empIsActive}
                    onChange={(e) => setEmpIsActive(e.target.checked)}
                    className="w-4 h-4 accent-[var(--sg-brand)]"
                  />
                  <span>{t('usersPage.form.isActive')}</span>
                </label>
              )}

              <div className="flex items-center justify-end gap-2 pt-3">
                <button
                  type="button"
                  onClick={() => setEmpModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('usersPage.form.cancel')}
                </button>
                <button
                  id="emp-save-submit"
                  type="submit"
                  disabled={empSubmitting}
                  className="sg-btn-primary"
                >
                  <Save className="w-4 h-4" />
                  <span>
                    {empSubmitting
                      ? t('usersPage.form.saving')
                      : t('usersPage.form.save')}
                  </span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: CREATE CUSTOM ROLE */}
      {newRoleModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55">
          <div className="sg-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold">
                {t('usersPage.rolesTab.newRoleBtn')}
              </h2>
              <button
                type="button"
                onClick={() => setNewRoleModalOpen(false)}
                className="p-1.5 rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleCreateCustomRole} className="space-y-3">
              <div>
                <label htmlFor="new-role-code" className="block text-xs font-bold mb-1">
                  {t('usersPage.rolesTab.roleCode')}
                </label>
                <input
                  id="new-role-code"
                  type="text"
                  required
                  pattern="^[a-z0-9_]+$"
                  value={newRoleCode}
                  onChange={(e) => setNewRoleCode(e.target.value)}
                  className="sg-input sg-num"
                />
              </div>
              <div>
                <label htmlFor="new-role-ar" className="block text-xs font-bold mb-1">
                  {t('usersPage.rolesTab.roleNameAr')}
                </label>
                <input
                  id="new-role-ar"
                  type="text"
                  required
                  value={newRoleAr}
                  onChange={(e) => setNewRoleAr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="new-role-fr" className="block text-xs font-bold mb-1">
                  {t('usersPage.rolesTab.roleNameFr')}
                </label>
                <input
                  id="new-role-fr"
                  type="text"
                  required
                  value={newRoleFr}
                  onChange={(e) => setNewRoleFr(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="new-role-en" className="block text-xs font-bold mb-1">
                  {t('usersPage.rolesTab.roleNameEn')}
                </label>
                <input
                  id="new-role-en"
                  type="text"
                  required
                  value={newRoleEn}
                  onChange={(e) => setNewRoleEn(e.target.value)}
                  className="sg-input"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setNewRoleModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('usersPage.form.cancel')}
                </button>
                <button
                  id="create-custom-role-submit"
                  type="submit"
                  className="sg-btn-primary"
                >
                  {t('usersPage.rolesTab.createSubmit')}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: CHANGE PERSONAL PASSWORD */}
      {pwdModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/55">
          <div className="sg-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-extrabold">
                {t('usersPage.passwordDialog.title')}
              </h2>
              <button
                type="button"
                onClick={() => setPwdModalOpen(false)}
                className="p-1.5 rounded-lg cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleChangeMyPassword} className="space-y-3.5">
              <div>
                <label htmlFor="my-cur-pwd" className="block text-xs font-bold mb-1">
                  {t('usersPage.passwordDialog.currentPassword')}
                </label>
                <input
                  id="my-cur-pwd"
                  type="password"
                  required
                  value={curPwd}
                  onChange={(e) => setCurPwd(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div>
                <label htmlFor="my-new-pwd" className="block text-xs font-bold mb-1">
                  {t('usersPage.passwordDialog.newPassword')}
                </label>
                <input
                  id="my-new-pwd"
                  type="password"
                  required
                  minLength={8}
                  value={newPwd}
                  onChange={(e) => setNewPwd(e.target.value)}
                  className="sg-input"
                />
              </div>
              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setPwdModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('usersPage.form.cancel')}
                </button>
                <button
                  id="change-pwd-submit"
                  type="submit"
                  disabled={pwdSaving}
                  className="sg-btn-primary"
                >
                  <Lock className="w-4 h-4" />
                  <span>{t('usersPage.passwordDialog.submit')}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
