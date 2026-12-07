import React, { useState, useEffect, useMemo } from 'react';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  flexRender,
  ColumnDef,
  SortingState
} from '@tanstack/react-table';
import { TenantAgency, AgencyVerificationStatus } from '@/types';
import type { AdminAgencyWalletStatement } from '@shopnojatra/api-client';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Card } from '@/components/ui/Card';
import { Modal } from '@/components/ui/Modal';
import { TableSkeleton } from '@/components/ui/Skeleton';
import { EmptyState } from '@/components/ui/EmptyState';
import {
  Search,
  Building2,
  CheckCircle,
  Ban,
  RotateCcw,
  ShieldAlert,
  ArrowUpDown,
  ChevronLeft,
  ChevronRight,
  Plus,
  Eye,
  Users,
  Wallet,
  TrendingUp,
  Save
} from 'lucide-react';

export const AgencyManagementTable: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const { addToast } = useToast();

  const [data, setData] = useState<TenantAgency[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sorting, setSorting] = useState<SortingState>([]);

  // Action Confirmation Modal
  const [targetAgency, setTargetAgency] = useState<TenantAgency | null>(null);
  const [actionType, setActionType] = useState<AgencyVerificationStatus | null>(null);
  const [reason, setReason] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Create Agency Modal
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createForm, setCreateForm] = useState({
    name: '',
    owner_name: '',
    email: '',
    phone: '',
    trade_license_number: '',
    city: 'Dhaka',
    country: 'Bangladesh',
    tier: 'Standard',
    commission_rate: 5,
    verification_status: 'verified',
  });

  // Agency 360 Detail Drawer (Profile/Branches, Staff, Performance, Wallet & Statement)
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerTab, setDrawerTab] = useState<'profile' | 'staff' | 'performance' | 'wallet'>('profile');
  const [drawerData, setDrawerData] = useState<AdminAgencyWalletStatement | null>(null);
  const [editProfile, setEditProfile] = useState({
    name: '',
    email: '',
    phone: '',
    trade_license_number: '',
    city: 'Dhaka',
    country: 'Bangladesh',
    website_url: '',
    description: '',
    tier: 'Standard',
    commission_rate: 5,
    branches_text: '',
  });
  const [savingProfile, setSavingProfile] = useState(false);

  const canManage = hasPermission('agencies.manage');

  const loadAgencies = async () => {
    setLoading(true);
    try {
      const agencies = await adminService.getAgencies(statusFilter, search);
      setData(agencies);
    } catch {
      addToast({ type: 'error', title: 'Failed to load agencies' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAgencies();
  }, [statusFilter]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    loadAgencies();
  };

  const openAgencyDrawer = async (agencyId: string) => {
    setDrawerOpen(true);
    setDrawerLoading(true);
    setDrawerTab('profile');
    try {
      const st = await adminService.getAgencyWalletStatement(agencyId);
      setDrawerData(st);
      setEditProfile({
        name: st.agency.name,
        email: st.agency.email || '',
        phone: st.agency.phone || '',
        trade_license_number: st.agency.trade_license_number || '',
        city: st.agency.city || 'Dhaka',
        country: st.agency.country || 'Bangladesh',
        website_url: st.agency.website_url || '',
        description: st.agency.description || '',
        tier: st.agency.tier || 'Standard',
        commission_rate: st.agency.commission_rate ?? 5,
        branches_text: (st.agency.branches || [])
          .map((b: Record<string, unknown>) => `${b.city || ''}:${b.address || ''}`)
          .filter(Boolean)
          .join('\n'),
      });
    } catch {
      addToast({ type: 'error', title: 'Failed to load agency 360 profile' });
      setDrawerOpen(false);
    } finally {
      setDrawerLoading(false);
    }
  };

  const handleSaveAgencyProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!drawerData) return;
    setSavingProfile(true);
    try {
      const branches = editProfile.branches_text
        .split('\n')
        .map((line) => line.trim())
        .filter(Boolean)
        .map((line) => {
          const [city, address] = line.split(':');
          return { city: (city || '').trim(), address: (address || city || '').trim() };
        });

      await adminService.updateAgencyProfile(drawerData.agency.id, {
        name: editProfile.name,
        email: editProfile.email,
        phone: editProfile.phone,
        trade_license_number: editProfile.trade_license_number,
        city: editProfile.city,
        country: editProfile.country,
        website_url: editProfile.website_url || null,
        description: editProfile.description || null,
        tier: editProfile.tier,
        commission_rate: Number(editProfile.commission_rate),
        branches,
      });
      addToast({ type: 'success', title: 'Agency Profile Updated' });
      await Promise.all([loadAgencies(), openAgencyDrawer(drawerData.agency.id)]);
    } catch {
      addToast({ type: 'error', title: 'Failed to update agency profile' });
    } finally {
      setSavingProfile(false);
    }
  };

  const handleCreateAgency = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      await adminService.createAgency(createForm);
      addToast({ type: 'success', title: 'Agency Created', message: `${createForm.name} added to partner directory.` });
      setCreateOpen(false);
      setCreateForm({
        name: '',
        owner_name: '',
        email: '',
        phone: '',
        trade_license_number: '',
        city: 'Dhaka',
        country: 'Bangladesh',
        tier: 'Standard',
        commission_rate: 5,
        verification_status: 'verified',
      });
      loadAgencies();
    } catch {
      addToast({ type: 'error', title: 'Failed to create agency' });
    } finally {
      setCreating(false);
    }
  };

  const handleConfirmStatusChange = async () => {
    if (!targetAgency || !actionType || !user) return;
    setSubmitting(true);
    try {
      await adminService.updateAgencyStatus(
        targetAgency.id,
        actionType,
        { id: user.id, name: user.name, role: user.role },
        reason || 'Administrative status change executed via Web Admin'
      );
      addToast({
        type: 'success',
        title: `Agency ${actionType.toUpperCase()}`,
        message: `${targetAgency.name} is now marked as ${actionType}.`
      });
      setTargetAgency(null);
      setActionType(null);
      setReason('');
      loadAgencies();
    } catch {
      addToast({ type: 'error', title: 'Failed to update agency status' });
    } finally {
      setSubmitting(false);
    }
  };

  const columns = useMemo<ColumnDef<TenantAgency>[]>(
    () => [
      {
        accessorKey: 'name',
        header: ({ column }) => (
          <button
            onClick={() => column.toggleSorting(column.getIsSorted() === 'asc')}
            className="flex items-center gap-1 hover:text-slate-200"
          >
            Agency Name <ArrowUpDown className="w-3.5 h-3.5" />
          </button>
        ),
        cell: ({ row }) => (
          <div>
            <p className="font-semibold text-slate-100">{row.original.name}</p>
            <p className="text-[11px] text-slate-400 font-mono">{row.original.tradeLicenseNumber}</p>
          </div>
        )
      },
      {
        accessorKey: 'city',
        header: 'Location & Contact',
        cell: ({ row }) => (
          <div className="text-xs">
            <p className="text-slate-200 font-medium">{row.original.city}, Bangladesh</p>
            <p className="text-slate-400 text-[11px]">{row.original.phone}</p>
          </div>
        )
      },
      {
        accessorKey: 'tier',
        header: 'Tier',
        cell: ({ row }) => {
          const colors = {
            Platinum: 'purple',
            Gold: 'amber',
            Silver: 'slate',
            Standard: 'navy'
          } as const;
          return <Badge variant={colors[row.original.tier] || 'slate'}>{row.original.tier}</Badge>;
        }
      },
      {
        accessorKey: 'commissionRate',
        header: 'Commission',
        cell: ({ row }) => (
          <span className="font-mono text-xs font-semibold text-emerald-400">
            {row.original.commissionRate}%
          </span>
        )
      },
      {
        accessorKey: 'totalGmvBDT',
        header: 'Lifetime GMV',
        cell: ({ row }) => (
          <div className="font-mono text-xs">
            <p className="text-slate-200 font-bold">৳{(row.original.totalGmvBDT / 100000).toFixed(1)} Lakh</p>
            <p className="text-[10px] text-slate-400">{row.original.totalBookings} bookings</p>
          </div>
        )
      },
      {
        accessorKey: 'status',
        header: 'KYC Status',
        cell: ({ row }) => {
          const status = row.original.status;
          const variants = {
            verified: 'emerald',
            pending: 'amber',
            suspended: 'rose',
            rejected: 'rose'
          } as const;
          return (
            <Badge variant={variants[status] || 'slate'} dot>
              {status}
            </Badge>
          );
        }
      },
      {
        id: 'actions',
        header: 'Governance Controls',
        cell: ({ row }) => {
          const a = row.original;
          if (!canManage) {
            return <span className="text-xs text-slate-400 italic">Read-only view</span>;
          }

          return (
            <div className="flex items-center gap-1.5">
              <Button size="sm" variant="ghost" title="Inspect & Edit Agency" onClick={() => openAgencyDrawer(a.id)}>
                <Eye className="w-3.5 h-3.5" />
              </Button>
              {a.status === 'pending' && (
                <Button
                  size="sm"
                  variant="emerald"
                  onClick={() => {
                    setTargetAgency(a);
                    setActionType('verified');
                  }}
                >
                  <CheckCircle className="w-3.5 h-3.5" /> Approve
                </Button>
              )}

              {a.status === 'verified' && (
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => {
                    setTargetAgency(a);
                    setActionType('suspended');
                  }}
                >
                  <Ban className="w-3.5 h-3.5" /> Suspend
                </Button>
              )}

              {a.status === 'suspended' && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setTargetAgency(a);
                    setActionType('verified');
                  }}
                >
                  <RotateCcw className="w-3.5 h-3.5" /> Reactivate
                </Button>
              )}
            </div>
          );
        }
      }
    ],
    [canManage]
  );

  const table = useReactTable({
    data,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: {
      pagination: { pageSize: 8 }
    }
  });

  return (
    <div className="space-y-4">
      {/* Header & Filters */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold text-slate-100 flex items-center gap-2">
            <Building2 className="w-5 h-5 text-emerald-400" /> B2B Agency Partners Directory
          </h3>
          <p className="text-xs text-slate-400">Direct control of agency tenant status, commission rates, and compliance state</p>
        </div>

        <div className="flex items-center gap-3">
          <form onSubmit={handleSearchSubmit} className="relative w-64">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter by name, trade license..."
              className="pl-9 text-xs"
            />
          </form>

          <Select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-36 text-xs"
          >
            <option value="all">All Statuses</option>
            <option value="verified">Verified Only</option>
            <option value="pending">Pending KYC</option>
            <option value="suspended">Suspended</option>
          </Select>

          {canManage && (
            <Button size="sm" variant="primary" onClick={() => setCreateOpen(true)}>
              <Plus className="w-4 h-4" /> Add Agency
            </Button>
          )}
        </div>
      </div>

      {/* Table Content */}
      <Card className="p-0 overflow-hidden">
        {loading ? (
          <div className="p-6">
            <TableSkeleton rows={5} cols={6} />
          </div>
        ) : data.length === 0 ? (
          <EmptyState
            title="No Agency Tenants Found"
            description="There are currently no agencies matching your filter criteria."
            actionText="Reset Filters"
            onAction={() => {
              setSearch('');
              setStatusFilter('all');
            }}
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                {table.getHeaderGroups().map((headerGroup) => (
                  <tr key={headerGroup.id} className="bg-navy-950/80 border-b border-navy-800 text-slate-400 uppercase tracking-wider text-[11px]">
                    {headerGroup.headers.map((header) => (
                      <th key={header.id} className="py-3 px-4 font-semibold">
                        {header.isPlaceholder
                          ? null
                          : flexRender(header.column.columnDef.header, header.getContext())}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-navy-800/80">
                {table.getRowModel().rows.map((row) => (
                  <tr key={row.id} className="hover:bg-navy-850/50 transition-colors">
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="py-3 px-4 text-slate-300">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination controls */}
        {!loading && data.length > 0 && (
          <div className="p-3 border-t border-navy-800 flex items-center justify-between text-xs text-slate-400">
            <div>
              Showing {table.getRowModel().rows.length} of {data.length} registered agencies
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => table.previousPage()}
                disabled={!table.getCanPreviousPage()}
              >
                <ChevronLeft className="w-3.5 h-3.5" /> Previous
              </Button>
              <span className="font-mono text-slate-300">
                Page {table.getState().pagination.pageIndex + 1} of {table.getPageCount()}
              </span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => table.nextPage()}
                disabled={!table.getCanNextPage()}
              >
                Next <ChevronRight className="w-3.5 h-3.5" />
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Confirmation Modal */}
      <Modal
        isOpen={!!targetAgency && !!actionType}
        onClose={() => {
          setTargetAgency(null);
          setActionType(null);
        }}
        title={`Confirm Agency ${actionType?.toUpperCase()}`}
        subtitle={`Action target: ${targetAgency?.name}`}
      >
        <div className="space-y-4">
          <div className="p-3 rounded-lg bg-navy-950 border border-navy-800 text-xs text-slate-300 space-y-1">
            <p><strong>License:</strong> {targetAgency?.tradeLicenseNumber}</p>
            <p><strong>Current Status:</strong> {targetAgency?.status}</p>
            <p><strong>Target Status:</strong> <span className="text-emerald-400 font-bold">{actionType}</span></p>
          </div>

          {actionType === 'suspended' && (
            <div className="p-3 rounded-lg bg-rose-950/40 border border-rose-500/30 text-rose-200 text-xs flex items-center gap-2">
              <ShieldAlert className="w-4 h-4 text-rose-400 flex-shrink-0" />
              <span>Suspending this agency immediately disables all B2B booking access and holds wallet payouts.</span>
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">
              Audit Note / Mandatory Reason:
            </label>
            <textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="State the administrative justification for this status modification..."
              rows={3}
              className="w-full bg-navy-950 border border-navy-800 rounded-lg p-2.5 text-xs text-slate-200 placeholder-slate-400 focus:outline-none focus:border-emerald-500"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-navy-800">
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setTargetAgency(null);
                setActionType(null);
              }}
            >
              Cancel
            </Button>
            <Button
              variant={actionType === 'suspended' ? 'danger' : 'primary'}
              size="sm"
              isLoading={submitting}
              onClick={handleConfirmStatusChange}
            >
              Confirm Status Change
            </Button>
          </div>
        </div>
      </Modal>

      {/* Create Agency Modal */}
      <Modal isOpen={createOpen} onClose={() => setCreateOpen(false)} title="Create B2B Agency Partner" maxWidth="xl">
        <form onSubmit={handleCreateAgency} className="p-6 space-y-3 text-xs">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-300 mb-1">Agency Name *</label>
              <input
                required
                value={createForm.name}
                onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Owner Name</label>
              <input
                value={createForm.owner_name}
                onChange={(e) => setCreateForm({ ...createForm, owner_name: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Business Email</label>
              <input
                type="email"
                value={createForm.email}
                onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Phone</label>
              <input
                value={createForm.phone}
                onChange={(e) => setCreateForm({ ...createForm, phone: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Trade License #</label>
              <input
                value={createForm.trade_license_number}
                onChange={(e) => setCreateForm({ ...createForm, trade_license_number: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-300 mb-1">City</label>
              <input
                value={createForm.city}
                onChange={(e) => setCreateForm({ ...createForm, city: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Tier</label>
              <select
                value={createForm.tier}
                onChange={(e) => setCreateForm({ ...createForm, tier: e.target.value })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="Standard">Standard</option>
                <option value="Silver">Silver</option>
                <option value="Gold">Gold</option>
                <option value="Platinum">Platinum</option>
              </select>
            </div>
            <div>
              <label className="block text-slate-300 mb-1">Commission Rate (%)</label>
              <input
                type="number"
                step="0.1"
                value={createForm.commission_rate}
                onChange={(e) => setCreateForm({ ...createForm, commission_rate: Number(e.target.value) })}
                className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" size="sm" isLoading={creating}>Create Agency</Button>
          </div>
        </form>
      </Modal>

      {/* Agency 360 Detail Drawer */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-navy-950/70 backdrop-blur-sm">
          <div className="flex-1" onClick={() => setDrawerOpen(false)} />
          <div className="w-full max-w-2xl bg-navy-900 border-l border-navy-800 h-full overflow-y-auto p-6 space-y-5 shadow-2xl">
            <div className="flex items-start justify-between border-b border-navy-800 pb-4">
              <div>
                <h3 className="text-lg font-bold text-slate-100">{drawerData?.agency.name || 'Agency 360° Workspace'}</h3>
                <p className="text-xs text-slate-400">
                  {drawerData ? `${drawerData.agency.city}, ${drawerData.agency.country} • ${drawerData.agency.trade_license_number}` : 'Loading...'}
                </p>
              </div>
              <Button size="sm" variant="ghost" onClick={() => setDrawerOpen(false)}>Close</Button>
            </div>

            {/* Drawer Tabs */}
            <div className="flex flex-wrap gap-2">
              {[
                { id: 'profile', label: 'Profile & Branches', icon: Building2 },
                { id: 'staff', label: `Staff (${drawerData?.staff.length || 0})`, icon: Users },
                { id: 'performance', label: 'Performance', icon: TrendingUp },
                { id: 'wallet', label: 'Wallet & Statement', icon: Wallet },
              ].map((t) => {
                const Icon = t.icon;
                return (
                  <button
                    key={t.id}
                    onClick={() => setDrawerTab(t.id as typeof drawerTab)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold ${
                      drawerTab === t.id
                        ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                        : 'bg-navy-950 text-slate-400 border border-navy-800'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" /> {t.label}
                  </button>
                );
              })}
            </div>

            {drawerLoading || !drawerData ? (
              <div className="p-8 text-center text-xs text-slate-400">Loading agency details...</div>
            ) : (
              <>
                {drawerTab === 'profile' && (
                  <form onSubmit={handleSaveAgencyProfile} className="space-y-3 text-xs">
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="block text-slate-400 mb-1">Agency Name</label>
                        <input
                          value={editProfile.name}
                          onChange={(e) => setEditProfile({ ...editProfile, name: e.target.value })}
                          className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="block text-slate-400 mb-1">Trade License</label>
                        <input
                          value={editProfile.trade_license_number}
                          onChange={(e) => setEditProfile({ ...editProfile, trade_license_number: e.target.value })}
                          className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="block text-slate-400 mb-1">Email</label>
                        <input
                          value={editProfile.email}
                          onChange={(e) => setEditProfile({ ...editProfile, email: e.target.value })}
                          className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="block text-slate-400 mb-1">Phone</label>
                        <input
                          value={editProfile.phone}
                          onChange={(e) => setEditProfile({ ...editProfile, phone: e.target.value })}
                          className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="block text-slate-400 mb-1">Tier</label>
                        <select
                          value={editProfile.tier}
                          onChange={(e) => setEditProfile({ ...editProfile, tier: e.target.value })}
                          className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                        >
                          <option value="Standard">Standard</option>
                          <option value="Silver">Silver</option>
                          <option value="Gold">Gold</option>
                          <option value="Platinum">Platinum</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-slate-400 mb-1">Default Commission Rate (%)</label>
                        <input
                          type="number"
                          step="0.1"
                          value={editProfile.commission_rate}
                          onChange={(e) => setEditProfile({ ...editProfile, commission_rate: Number(e.target.value) })}
                          className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                        />
                      </div>
                    </div>
                    <div>
                      <label className="block text-slate-400 mb-1">Branches (one per line: City:Address)</label>
                      <textarea
                        rows={3}
                        value={editProfile.branches_text}
                        onChange={(e) => setEditProfile({ ...editProfile, branches_text: e.target.value })}
                        placeholder="Dhaka:Banani Road 11&#10;Sylhet:Zindabazar"
                        className="w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
                      />
                    </div>
                    {canManage && (
                      <Button type="submit" size="sm" variant="primary" isLoading={savingProfile}>
                        <Save className="w-3.5 h-3.5" /> Save Agency Profile & Commission
                      </Button>
                    )}
                  </form>
                )}

                {drawerTab === 'staff' && (
                  <div className="space-y-2 text-xs">
                    {drawerData.staff.map((st) => (
                      <div key={st.user_id} className="flex justify-between items-center p-3 rounded-lg bg-navy-950 border border-navy-800">
                        <div>
                          <div className="font-semibold text-slate-100">{st.name}</div>
                          <div className="text-slate-400">{st.email || st.user_id}</div>
                        </div>
                        <Badge variant="blue" size="sm">{st.role}</Badge>
                      </div>
                    ))}
                  </div>
                )}

                {drawerTab === 'performance' && (
                  <div className="grid grid-cols-2 gap-3 text-xs">
                    {[
                      { label: 'Total Bookings', value: drawerData.performance.total_bookings },
                      { label: 'Active Bookings', value: drawerData.performance.active_bookings },
                      { label: 'Confirmed / Completed', value: drawerData.performance.confirmed_bookings },
                      { label: 'Cancelled Bookings', value: drawerData.performance.cancelled_bookings },
                      { label: 'Lifetime GMV', value: `৳${drawerData.performance.total_gmv_bdt.toLocaleString()}` },
                      { label: 'Conversion Rate', value: `${drawerData.performance.conversion_rate}%` },
                      { label: 'Cancellation Rate', value: `${drawerData.performance.cancellation_rate}%` },
                      { label: 'Agency Rating', value: `${drawerData.performance.rating.toFixed(1)} ★` },
                    ].map((m) => (
                      <div key={m.label} className="p-3 rounded-lg bg-navy-950 border border-navy-800">
                        <div className="text-slate-400">{m.label}</div>
                        <div className="text-base font-bold text-slate-100 mt-1">{m.value}</div>
                      </div>
                    ))}
                  </div>
                )}

                {drawerTab === 'wallet' && (
                  <div className="space-y-4 text-xs">
                    <div className="grid grid-cols-2 gap-3">
                      <div className="p-3 rounded-lg bg-emerald-950/30 border border-emerald-500/30">
                        <div className="text-slate-400">Available Wallet Balance</div>
                        <div className="text-lg font-bold text-emerald-400">৳{drawerData.wallet.available_bdt.toLocaleString()}</div>
                      </div>
                      <div className="p-3 rounded-lg bg-amber-950/30 border border-amber-500/30">
                        <div className="text-slate-400">Pending Escrow</div>
                        <div className="text-lg font-bold text-amber-300">৳{drawerData.wallet.pending_escrow_bdt.toLocaleString()}</div>
                      </div>
                      <div className="p-3 rounded-lg bg-navy-950 border border-navy-800">
                        <div className="text-slate-400">Total Commission Earned</div>
                        <div className="text-base font-bold text-slate-100">৳{drawerData.wallet.commission_earned_bdt.toLocaleString()}</div>
                      </div>
                      <div className="p-3 rounded-lg bg-navy-950 border border-navy-800">
                        <div className="text-slate-400">Total Paid Out</div>
                        <div className="text-base font-bold text-slate-100">৳{drawerData.wallet.total_paid_out_bdt.toLocaleString()}</div>
                      </div>
                    </div>

                    <div className="space-y-2">
                      <h4 className="font-semibold text-slate-200">Wallet & Ledger Statement</h4>
                      {drawerData.statement.length === 0 ? (
                        <p className="text-slate-400">No ledger or commission entries recorded yet.</p>
                      ) : (
                        drawerData.statement.map((row) => (
                          <div key={row.id} className="flex justify-between items-center p-2.5 rounded-lg bg-navy-950 border border-navy-800">
                            <div>
                              <div className="font-medium text-slate-200">{row.memo}</div>
                              <div className="text-[10px] text-slate-400">
                                {row.source.toUpperCase()} • {row.reference} • {new Date(row.created_at).toLocaleString()}
                              </div>
                            </div>
                            <span className={`font-mono font-bold ${row.direction === 'credit' ? 'text-emerald-400' : 'text-rose-400'}`}>
                              {row.direction === 'credit' ? '+' : '-'}৳{row.amount_bdt.toLocaleString()}
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
