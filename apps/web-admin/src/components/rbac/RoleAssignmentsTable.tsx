import React, { useState, useEffect, useCallback } from 'react';
import { AdminUser, AdminRole, AdminPermission, ALL_ADMIN_ROLES, ROLE_LABELS, ROLE_COLORS, AdminRoleDefinition } from '@/types';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Modal } from '@/components/ui/Modal';
import { TableSkeleton } from '@/components/ui/Skeleton';
import {
  ShieldAlert,
  UserPlus,
  Key,
  Shield,
  Lock,
  Plus,
  Edit3,
  Trash2,
} from 'lucide-react';

const PERMISSION_GROUPS: Record<string, { label: string; permissions: { key: AdminPermission; label: string }[] }> = {
  users: {
    label: 'Users',
    permissions: [
      { key: 'users.view' as AdminPermission, label: 'View' },
      { key: 'users.create' as AdminPermission, label: 'Create' },
      { key: 'users.edit' as AdminPermission, label: 'Edit' },
      { key: 'users.delete' as AdminPermission, label: 'Delete' },
      { key: 'users.ban' as AdminPermission, label: 'Ban' },
      { key: 'users.suspend' as AdminPermission, label: 'Suspend' },
      { key: 'users.verify_kyc' as AdminPermission, label: 'Verify KYC' },
    ],
  },
  agencies: {
    label: 'Agencies',
    permissions: [
      { key: 'agencies.view' as AdminPermission, label: 'View' },
      { key: 'agencies.create' as AdminPermission, label: 'Create' },
      { key: 'agencies.edit' as AdminPermission, label: 'Edit' },
      { key: 'agencies.delete' as AdminPermission, label: 'Delete' },
      { key: 'agencies.verify' as AdminPermission, label: 'Verify' },
      { key: 'agencies.suspend' as AdminPermission, label: 'Suspend' },
      { key: 'agencies.reject' as AdminPermission, label: 'Reject' },
      { key: 'agencies.reactivate' as AdminPermission, label: 'Reactivate' },
      { key: 'agencies.kyc_review' as AdminPermission, label: 'KYC Review' },
    ],
  },
  hotels: {
    label: 'Hotels',
    permissions: [
      { key: 'hotels.view' as AdminPermission, label: 'View' },
      { key: 'hotels.create' as AdminPermission, label: 'Create' },
      { key: 'hotels.edit' as AdminPermission, label: 'Edit' },
      { key: 'hotels.delete' as AdminPermission, label: 'Delete' },
      { key: 'hotels.verify' as AdminPermission, label: 'Verify' },
      { key: 'hotels.suspend' as AdminPermission, label: 'Suspend' },
      { key: 'hotels.activate' as AdminPermission, label: 'Activate' },
      { key: 'hotels.pricing' as AdminPermission, label: 'Pricing' },
    ],
  },
  bookings: {
    label: 'Bookings',
    permissions: [
      { key: 'bookings.view' as AdminPermission, label: 'View' },
      { key: 'bookings.create' as AdminPermission, label: 'Create' },
      { key: 'bookings.edit' as AdminPermission, label: 'Edit' },
      { key: 'bookings.delete' as AdminPermission, label: 'Delete' },
      { key: 'bookings.modify' as AdminPermission, label: 'Modify' },
      { key: 'bookings.cancel' as AdminPermission, label: 'Cancel' },
    ],
  },
  refunds: {
    label: 'Refunds',
    permissions: [
      { key: 'refunds.view' as AdminPermission, label: 'View' },
      { key: 'refunds.create' as AdminPermission, label: 'Create' },
      { key: 'refunds.edit' as AdminPermission, label: 'Edit' },
      { key: 'refunds.delete' as AdminPermission, label: 'Delete' },
      { key: 'refunds.approve' as AdminPermission, label: 'Approve' },
      { key: 'refunds.reject' as AdminPermission, label: 'Reject' },
      { key: 'refunds.hold' as AdminPermission, label: 'Hold' },
    ],
  },
  payments: {
    label: 'Payments',
    permissions: [
      { key: 'payments.view' as AdminPermission, label: 'View' },
      { key: 'payments.create' as AdminPermission, label: 'Create' },
      { key: 'payments.edit' as AdminPermission, label: 'Edit' },
      { key: 'payments.delete' as AdminPermission, label: 'Delete' },
      { key: 'payments.reconcile' as AdminPermission, label: 'Reconcile' },
      { key: 'payments.settle' as AdminPermission, label: 'Settle' },
    ],
  },
  commissions: {
    label: 'Commissions',
    permissions: [
      { key: 'commissions.view' as AdminPermission, label: 'View' },
      { key: 'commissions.create' as AdminPermission, label: 'Create' },
      { key: 'commissions.edit' as AdminPermission, label: 'Edit' },
      { key: 'commissions.delete' as AdminPermission, label: 'Delete' },
      { key: 'commissions.update' as AdminPermission, label: 'Update' },
      { key: 'commissions.payout' as AdminPermission, label: 'Payout' },
    ],
  },
  reports: {
    label: 'Reports',
    permissions: [
      { key: 'reports.view' as AdminPermission, label: 'View' },
      { key: 'reports.create' as AdminPermission, label: 'Create' },
      { key: 'reports.edit' as AdminPermission, label: 'Edit' },
      { key: 'reports.delete' as AdminPermission, label: 'Delete' },
      { key: 'reports.export' as AdminPermission, label: 'Export' },
    ],
  },
  audit: {
    label: 'Audit',
    permissions: [
      { key: 'audit.view' as AdminPermission, label: 'View' },
      { key: 'audit.create' as AdminPermission, label: 'Create' },
      { key: 'audit.edit' as AdminPermission, label: 'Edit' },
      { key: 'audit.delete' as AdminPermission, label: 'Delete' },
    ],
  },
  settings: {
    label: 'Settings',
    permissions: [
      { key: 'settings.view' as AdminPermission, label: 'View' },
      { key: 'settings.create' as AdminPermission, label: 'Create' },
      { key: 'settings.edit' as AdminPermission, label: 'Edit' },
      { key: 'settings.delete' as AdminPermission, label: 'Delete' },
      { key: 'settings.manage' as AdminPermission, label: 'Manage' },
    ],
  },
  rbac: {
    label: 'RBAC',
    permissions: [
      { key: 'rbac.view' as AdminPermission, label: 'View' },
      { key: 'rbac.create' as AdminPermission, label: 'Create' },
      { key: 'rbac.edit' as AdminPermission, label: 'Edit' },
      { key: 'rbac.delete' as AdminPermission, label: 'Delete' },
      { key: 'rbac.manage' as AdminPermission, label: 'Manage' },
    ],
  },
  monitoring: {
    label: 'Monitoring',
    permissions: [
      { key: 'monitoring.view' as AdminPermission, label: 'View' },
      { key: 'monitoring.create' as AdminPermission, label: 'Create' },
      { key: 'monitoring.edit' as AdminPermission, label: 'Edit' },
      { key: 'monitoring.delete' as AdminPermission, label: 'Delete' },
      { key: 'monitoring.circuit_break' as AdminPermission, label: 'Circuit Break' },
    ],
  },
  marketing: {
    label: 'Marketing',
    permissions: [
      { key: 'marketing.view' as AdminPermission, label: 'View' },
      { key: 'marketing.create' as AdminPermission, label: 'Create' },
      { key: 'marketing.edit' as AdminPermission, label: 'Edit' },
      { key: 'marketing.delete' as AdminPermission, label: 'Delete' },
      { key: 'marketing.campaigns' as AdminPermission, label: 'Campaigns' },
      { key: 'ads.manage' as AdminPermission, label: 'Ads Manage' },
    ],
  },
  support: {
    label: 'Support',
    permissions: [
      { key: 'support.view' as AdminPermission, label: 'View' },
      { key: 'support.create' as AdminPermission, label: 'Create' },
      { key: 'support.edit' as AdminPermission, label: 'Edit' },
      { key: 'support.delete' as AdminPermission, label: 'Delete' },
      { key: 'support.manage' as AdminPermission, label: 'Manage' },
      { key: 'notifications.send' as AdminPermission, label: 'Send Notifications' },
    ],
  },
  destinations: {
    label: 'Destinations',
    permissions: [
      { key: 'destinations.view' as AdminPermission, label: 'View' },
      { key: 'destinations.create' as AdminPermission, label: 'Create' },
      { key: 'destinations.edit' as AdminPermission, label: 'Edit' },
      { key: 'destinations.delete' as AdminPermission, label: 'Delete' },
      { key: 'destinations.manage' as AdminPermission, label: 'Manage' },
    ],
  },
  reviews: {
    label: 'Reviews',
    permissions: [
      { key: 'reviews.view' as AdminPermission, label: 'View' },
      { key: 'reviews.create' as AdminPermission, label: 'Create' },
      { key: 'reviews.edit' as AdminPermission, label: 'Edit' },
      { key: 'reviews.delete' as AdminPermission, label: 'Delete' },
      { key: 'reviews.moderate' as AdminPermission, label: 'Moderate' },
    ],
  },
  flights: {
    label: 'Flights',
    permissions: [
      { key: 'flights.view' as AdminPermission, label: 'View' },
      { key: 'flights.create' as AdminPermission, label: 'Create' },
      { key: 'flights.edit' as AdminPermission, label: 'Edit' },
      { key: 'flights.delete' as AdminPermission, label: 'Delete' },
      { key: 'flights.manage' as AdminPermission, label: 'Manage' },
    ],
  },
  tours: {
    label: 'Tours',
    permissions: [
      { key: 'tours.view' as AdminPermission, label: 'View' },
      { key: 'tours.create' as AdminPermission, label: 'Create' },
      { key: 'tours.edit' as AdminPermission, label: 'Edit' },
      { key: 'tours.delete' as AdminPermission, label: 'Delete' },
      { key: 'tours.manage' as AdminPermission, label: 'Manage' },
    ],
  },
};

export const RoleAssignmentsTable: React.FC = () => {
  const { user, hasPermission, canAccessModule } = useAuth();
  const { addToast } = useToast();

  const [users, setUsers] = useState<AdminUser[]>([]);
  const [roles, setRoles] = useState<AdminRoleDefinition[]>([]);
  const [loading, setLoading] = useState(true);
  const [rolesLoading, setRolesLoading] = useState(true);

  // Add Admin Modal
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newEmail, setNewEmail] = useState('');
  const [newDepartment, setNewDepartment] = useState('');
  const [newRole, setNewRole] = useState<AdminRole>('ops_admin');
  const [submittingAdd, setSubmittingAdd] = useState(false);

  // Role Edit State (modify existing user role)
  const [targetUser, setTargetUser] = useState<AdminUser | null>(null);
  const [updatedRole, setUpdatedRole] = useState<AdminRole>('ops_admin');
  const [submittingRole, setSubmittingRole] = useState(false);

  // Role Definition Edit (CRUD for roles)
  const [editRoleDef, setEditRoleDef] = useState<AdminRoleDefinition | null>(null);
  const [editRoleName, setEditRoleName] = useState('');
  const [editRoleDesc, setEditRoleDesc] = useState('');
  const [rolePermissions, setRolePermissions] = useState<Record<string, boolean>>({});
  const [submittingRoleDef, setSubmittingRoleDef] = useState(false);

  const canManageRbac = hasPermission('rbac.manage');
  const canManageRoles = canAccessModule('rbac');

  const loadUsers = useCallback(async () => {
    setLoading(true);
    try {
      const list = await adminService.getAdminUsers();
      setUsers(list);
    } catch {
      addToast({ type: 'error', title: 'Failed to load admin users' });
    } finally {
      setLoading(false);
    }
  }, [addToast]);

  const loadRoles = useCallback(async () => {
    setRolesLoading(true);
    try {
      const list = await adminService.getAdminRoles();
      setRoles(list);
    } catch {
      addToast({ type: 'error', title: 'Failed to load roles' });
    } finally {
      setRolesLoading(false);
    }
  }, [addToast]);

  useEffect(() => {
    loadUsers();
    loadRoles();
  }, [loadUsers, loadRoles]);

  const handleRoleChange = async () => {
    if (!targetUser || !user) return;
    setSubmittingRole(true);
    try {
      await adminService.updateAdminRole(targetUser.id, updatedRole, {
        id: user.id,
        name: user.name,
        role: user.role,
      });
      addToast({ type: 'success', title: 'Role Updated', message: `${targetUser.name} role changed to ${ROLE_LABELS[updatedRole]}.` });
      setTargetUser(null);
      loadUsers();
    } catch {
      addToast({ type: 'error', title: 'Failed to update role' });
    } finally {
      setSubmittingRole(false);
    }
  };

  const handleAddAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user) return;
    setSubmittingAdd(true);
    try {
      await adminService.createAdminUser(
        { name: newName, email: newEmail, role: newRole, department: newDepartment || 'Operations' },
        { id: user.id, name: user.name, role: user.role }
      );
      addToast({ type: 'success', title: 'Admin User Created', message: `Invited ${newEmail} as ${ROLE_LABELS[newRole]}.` });
      setAddModalOpen(false);
      setNewName('');
      setNewEmail('');
      setNewDepartment('');
      loadUsers();
    } catch {
      addToast({ type: 'error', title: 'Failed to create admin user' });
    } finally {
      setSubmittingAdd(false);
    }
  };

  const openRoleDefEditor = (role: AdminRoleDefinition) => {
    setEditRoleDef(role);
    setEditRoleName(role.name);
    setEditRoleDesc(role.description || '');
    const perms: Record<string, boolean> = {};
    role.permissions.forEach((p) => { perms[p] = true; });
    setRolePermissions(perms);
  };

  const handleSaveRoleDef = async () => {
    if (!editRoleDef) return;
    setSubmittingRoleDef(true);
    try {
      const perms = Object.entries(rolePermissions).filter(([, v]) => v).map(([k]) => k);
      await adminService.updateAdminRoleDefinition(editRoleDef.id, {
        name: editRoleName,
        description: editRoleDesc,
        permissions: perms,
      });
      addToast({ type: 'success', title: 'Role Saved', message: `${editRoleName} permissions updated.` });
      setEditRoleDef(null);
      loadRoles();
    } catch {
      addToast({ type: 'error', title: 'Failed to save role' });
    } finally {
      setSubmittingRoleDef(false);
    }
  };

  const handleDeleteRoleDef = async (role: AdminRoleDefinition) => {
    if (!confirm(`Delete role "${role.name}"? This cannot be undone for custom roles.`)) return;
    try {
      await adminService.deleteAdminRoleDefinition(role.id);
      addToast({ type: 'success', title: 'Role Deleted', message: `${role.name} removed.` });
      loadRoles();
    } catch {
      addToast({ type: 'error', title: 'Failed to delete role' });
    }
  };

  const toggleRolePerm = (key: string) => {
    setRolePermissions((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const roleColorsMap: Record<AdminRole, 'emerald' | 'rose' | 'amber' | 'blue' | 'purple' | 'slate' | 'navy'> = ROLE_COLORS;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h3 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <ShieldAlert className="w-5 h-5 text-emerald-400" /> Enterprise Role-Based Access Control (RBAC)
          </h3>
          <p className="text-xs text-slate-400">Granular role-to-permission mapping and administrative credential provisioning</p>
        </div>

        <div className="flex gap-2">
          {canManageRoles && (
            <Button variant="outline" size="sm" onClick={() => openRoleDefEditor({
              id: '', name: '', slug: '', description: '', isSystem: false, isActive: true,
              permissions: [], basePermissions: [],
            })}>
              <Plus className="w-3.5 h-3.5 mr-1" /> New Role
            </Button>
          )}
          {canManageRbac && (
            <Button variant="primary" size="sm" onClick={() => setAddModalOpen(true)}>
              <UserPlus className="w-3.5 h-3.5 mr-1" /> Add Admin User
            </Button>
          )}
        </div>
      </div>

      {/* Roles Management Panel */}
      {canManageRoles && (
        <Card className="p-4 space-y-4">
          <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-2">
            <Key className="w-4 h-4 text-emerald-400" /> Role Definitions
          </h4>
          {rolesLoading ? (
            <div className="p-4"><TableSkeleton rows={3} cols={4} /></div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-navy-950/80 border-b border-navy-800 text-slate-400 uppercase tracking-wider text-[11px]">
                    <th className="py-3 px-4">Role Name</th>
                    <th className="py-3 px-4">Slug</th>
                    <th className="py-3 px-4">Type</th>
                    <th className="py-3 px-4">Permissions</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-navy-800/80">
                  {roles.map((r) => (
                    <tr key={r.id} className="hover:bg-navy-850/50 transition-colors">
                      <td className="py-3 px-4 font-semibold text-slate-100">{r.name}</td>
                      <td className="py-3 px-4 text-slate-300 font-mono">{r.slug}</td>
                      <td className="py-3 px-4">
                        <Badge variant={r.isSystem ? 'purple' : 'slate'} size="sm">
                          {r.isSystem ? 'System' : 'Custom'}
                        </Badge>
                      </td>
                      <td className="py-3 px-4 text-slate-300">{r.permissions.length} assigned</td>
                      <td className="py-3 px-4 text-right">
                        {!r.isSystem && (
                          <>
                            <Button variant="outline" size="sm" onClick={(e) => { e.stopPropagation(); openRoleDefEditor(r); }}>
                              <Edit3 className="w-3 h-3 mr-1" /> Edit
                            </Button>
                            <Button variant="outline" size="sm" onClick={(e) => { e.stopPropagation(); handleDeleteRoleDef(r); }}>
                              <Trash2 className="w-3 h-3 mr-1" /> Delete
                            </Button>
                          </>
                                                    )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      {/* Permissions Matrix Overview Card */}
      <Card className="space-y-3 bg-navy-900 border-navy-800">
        <h4 className="text-xs font-bold text-slate-200 uppercase tracking-wider flex items-center gap-2">
          <Key className="w-4 h-4 text-emerald-400" /> Active System Role Capabilities
        </h4>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          {ALL_ADMIN_ROLES.filter((r) => r !== 'custom_role').map((roleKey) => {
            return (
              <div key={roleKey} className="p-3 rounded-lg bg-navy-950 border border-navy-800/50 space-y-1">
                <Badge variant={roleColorsMap[roleKey]} size="sm">{ROLE_LABELS[roleKey]}</Badge>
                <p className="text-[11px] text-slate-300 font-medium mt-1">{roles.find((r) => r.slug === roleKey)?.description || ''}</p>
                <p className="text-[10px] text-slate-400">{roles.find((r) => r.slug === roleKey)?.permissions.length || 0} permissions</p>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Admin Users Table */}
      <Card className="p-0 overflow-hidden">
        {loading ? (
          <div className="p-6">
            <TableSkeleton rows={4} cols={6} />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-navy-950/80 border-b border-navy-800 text-slate-400 uppercase tracking-wider text-[11px]">
                  <th className="py-3 px-4">Operator Name</th>
                  <th className="py-3 px-4">Corporate Email</th>
                  <th className="py-3 px-4">Assigned Role</th>
                  <th className="py-3 px-4">Department</th>
                  <th className="py-3 px-4">Last Login</th>
                  <th className="py-3 px-4">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800/80">
                {users.map((u) => (
                  <tr key={u.id} className="hover:bg-navy-850/50 transition-colors">
                    <td className="py-3 px-4 font-semibold text-slate-100 flex items-center gap-2">
                      <div className="w-7 h-7 rounded-full bg-navy-800 border border-navy-700 flex items-center justify-center font-bold text-xs text-slate-300">
                        {u.name[0]}
                      </div>
                      <span>{u.name}</span>
                    </td>
                    <td className="py-3 px-4 text-slate-300 font-mono">{u.email}</td>
                    <td className="py-3 px-4">
                      <Badge variant={roleColorsMap[u.role] || 'slate'}>
                        {ROLE_LABELS[u.role] || u.role.replace('_', ' ')}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 text-slate-300">{u.department}</td>
                    <td className="py-3 px-4 text-slate-400 font-mono text-[11px]">
                      {u.lastLogin !== 'Never' ? new Date(u.lastLogin).toLocaleString() : 'Never'}
                    </td>
                    <td className="py-3 px-4">
                      {canManageRbac ? (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setTargetUser(u);
                            setUpdatedRole(u.role);
                          }}
                        >
                          Modify Role
                        </Button>
                      ) : (
                        <span className="text-slate-400 italic">Protected</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Modify Role Modal */}
      <Modal
        isOpen={!!targetUser}
        onClose={() => setTargetUser(null)}
        title="Modify Administrator Role"
        subtitle={`Target user: ${targetUser?.name} (${targetUser?.email})`}
      >
        <div className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">
              Select New Assigned Role:
            </label>
            <Select
              value={updatedRole}
              onChange={(e) => setUpdatedRole(e.target.value as AdminRole)}
              className="text-xs"
            >
              {ALL_ADMIN_ROLES.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </Select>
          </div>

          <div className="p-3 rounded-lg bg-navy-950 border border-navy-800 text-xs text-slate-300 flex items-center gap-2">
            <Lock className="w-4 h-4 text-amber-400 flex-shrink-0" />
            <span>Role changes take effect instantly on the next authenticated session token check.</span>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-navy-800">
            <Button variant="outline" size="sm" onClick={() => setTargetUser(null)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              isLoading={submittingRole}
              onClick={handleRoleChange}
            >
              Confirm Role Update
            </Button>
          </div>
        </div>
      </Modal>

      {/* Role Definition Editor Modal */}
      <Modal
        isOpen={!!editRoleDef}
        onClose={() => setEditRoleDef(null)}
        title={editRoleDef ? (editRoleDef.id ? 'Edit Role Definition' : 'Create New Role') : ''}
        subtitle={editRoleDef ? editRoleDef.name : ''}
      >
        <div className="space-y-4">
          {editRoleDef && !editRoleDef.isSystem && (
            <>
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">Role Name:</label>
                <Input
                  value={editRoleName}
                  onChange={(e) => setEditRoleName(e.target.value)}
                  required
                  className="text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">Description:</label>
                <Input
                  value={editRoleDesc}
                  onChange={(e) => setEditRoleDesc(e.target.value)}
                  className="text-xs"
                />
              </div>
              <div className="space-y-2">
                <label className="block text-xs font-semibold text-slate-300 mb-1">Permissions:</label>
                <div className="grid grid-cols-3 gap-2">
                  {Object.entries(PERMISSION_GROUPS).map(([groupKey, group]) => (
                    <div key={groupKey} className="p-2 rounded bg-navy-900/50 border border-navy-800/50">
                      <div className="text-[10px] font-bold text-slate-400 uppercase mb-1">{group.label}</div>
                      {group.permissions.map((p) => (
                        <label key={p.key} className="flex items-center gap-1 text-[10px] text-slate-300 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={Boolean(rolePermissions[p.key])}
                            onChange={() => toggleRolePerm(p.key)}
                            className="w-3 h-3 rounded text-emerald-500 bg-navy-900 border-navy-700 focus:ring-emerald-500"
                          />
                          {p.label}
                        </label>
                      ))}
                    </div>
                  ))}
                </div>
              </div>
              <div className="flex justify-end gap-2 pt-2 border-t border-navy-800">
                <Button variant="outline" size="sm" onClick={() => setEditRoleDef(null)}>
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  isLoading={submittingRoleDef}
                  onClick={handleSaveRoleDef}
                  disabled={editRoleDef.isSystem}
                >
                  {editRoleDef.id ? 'Save Changes' : 'Create Role'}
                </Button>
              </div>
            </>
          )}
          {editRoleDef && editRoleDef.isSystem && (
            <>
              <div className="p-4 rounded bg-navy-900 border border-amber-500/30 text-xs text-amber-200">
                <Shield className="w-4 h-4 text-amber-400 mr-2" /> System roles cannot be edited. Create a custom role instead.
              </div>
              <div className="flex justify-end pt-2 border-t border-navy-800">
                <Button variant="outline" size="sm" onClick={() => setEditRoleDef(null)}>Close</Button>
              </div>
            </>
          )}
        </div>
      </Modal>

      {/* Add Admin User Modal */}
      <Modal
        isOpen={addModalOpen}
        onClose={() => setAddModalOpen(false)}
        title="Provision New Admin Operator"
        subtitle="Invite administrative personnel to ShopnoJatra Control Hub"
      >
        <form onSubmit={handleAddAdmin} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Full Name:</label>
            <Input
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. Mahfuzur Rahman"
              required
              className="text-xs"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Corporate Email Address:</label>
            <Input
              type="email"
              value={newEmail}
              onChange={(e) => setNewEmail(e.target.value)}
              placeholder="e.g. mahfuz.ops@shopnojatra.com"
              required
              className="text-xs"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Department / Business Unit:</label>
            <Input
              value={newDepartment}
              onChange={(e) => setNewDepartment(e.target.value)}
              placeholder="e.g. Flight Operations & Supplier Integrations"
              className="text-xs"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Assign Role:</label>
            <Select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value as AdminRole)}
              className="text-xs"
            >
              {ALL_ADMIN_ROLES.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABELS[r]}
                </option>
              ))}
            </Select>
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-navy-800">
            <Button variant="outline" size="sm" type="button" onClick={() => setAddModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" size="sm" type="submit" isLoading={submittingAdd}>
              Provision Operator
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
