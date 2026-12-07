import React, { useCallback, useEffect, useState } from 'react';
import {
  Users,
  UserCheck,
  ShieldCheck,
  ShieldBan,
  Search,
  Download,
  Plus,
  RefreshCw,
  CheckCircle2,
  Ban,
  PauseCircle,
  Plane,
  MessageSquarePlus,
  Eye,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { StatCard } from '@/components/ui/StatCard';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Modal } from '@/components/ui/Modal';

export const UsersDirectoryView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();

  const canManage = hasPermission('users.suspend') || hasPermission('users.verify_kyc');

  const [loading, setLoading] = useState(true);
  const [items, setItems] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const [summary, setSummary] = useState({
    total_customers: 0,
    active_customers: 0,
    verified_customers: 0,
    restricted_customers: 0,
  });

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [countryFilter, setCountryFilter] = useState('');
  const [verifiedFilter, setVerifiedFilter] = useState<'all' | 'true' | 'false'>('all');
  const [sort, setSort] = useState<'newest' | 'oldest' | 'name'>('newest');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  // Detail modal
  const [detailOpen, setDetailOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailCustomer, setDetailCustomer] = useState<any | null>(null);
  const [crmNoteText, setCrmNoteText] = useState('');
  const [vipTierEdit, setVipTierEdit] = useState('bronze');

  // Create customer modal
  const [createOpen, setCreateOpen] = useState(false);
  const [createForm, setCreateForm] = useState({
    email: '',
    first_name: '',
    last_name: '',
    phone: '',
    nationality: 'Bangladesh',
    vip_tier: 'bronze',
    is_verified: false,
  });

  const loadCustomers = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.listCustomers({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        country: countryFilter.trim() || undefined,
        is_verified:
          verifiedFilter === 'all' ? undefined : verifiedFilter === 'true',
        sort,
        page,
        page_size: pageSize,
      });
      setItems(res.items || []);
      setTotal(res.total || 0);
      if (res.summary) setSummary(res.summary);
      setSelectedIds([]);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load customers' });
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, countryFilter, verifiedFilter, sort, page, addToast]);

  useEffect(() => {
    loadCustomers();
  }, [loadCustomers]);

  const openCustomerDetail = async (userId: string) => {
    setDetailOpen(true);
    setDetailLoading(true);
    try {
      const data = await adminService.getCustomerDetail(userId);
      setDetailCustomer(data);
      setVipTierEdit(data?.vip_tier || 'bronze');
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load customer 360 profile' });
    } finally {
      setDetailLoading(false);
    }
  };

  const handleLifecycleAction = async (
    userId: string,
    action: 'activate' | 'suspend' | 'block' | 'unblock' | 'verify' | 'unverify'
  ) => {
    try {
      await adminService.updateCustomer(userId, { action });
      addToast({ type: 'success', title: `Customer ${action} completed` });
      await loadCustomers();
      if (detailCustomer?.id === userId) {
        const refreshed = await adminService.getCustomerDetail(userId);
        setDetailCustomer(refreshed);
      }
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Customer update failed' });
    }
  };

  const handleSaveCrmUpdate = async () => {
    if (!detailCustomer) return;
    try {
      await adminService.updateCustomer(detailCustomer.id, {
        vip_tier: vipTierEdit,
        crm_note: crmNoteText.trim() || undefined,
      });
      setCrmNoteText('');
      addToast({ type: 'success', title: 'CRM note & VIP tier updated' });
      const refreshed = await adminService.getCustomerDetail(detailCustomer.id);
      setDetailCustomer(refreshed);
      await loadCustomers();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to update CRM profile' });
    }
  };

  const handleCreateCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createForm.email.trim()) return;
    try {
      await adminService.createCustomer(createForm);
      addToast({ type: 'success', title: 'Customer created' });
      setCreateOpen(false);
      setCreateForm({
        email: '',
        first_name: '',
        last_name: '',
        phone: '',
        nationality: 'Bangladesh',
        vip_tier: 'bronze',
        is_verified: false,
      });
      await loadCustomers();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to create customer' });
    }
  };

  const handleBulkAction = async (action: 'activate' | 'suspend' | 'block' | 'verify') => {
    if (selectedIds.length === 0) return;
    try {
      const res = await adminService.bulkCustomerAction(selectedIds, action);
      addToast({
        type: 'success',
        title: `Bulk ${action} applied to ${res.updated_count} customer(s)`,
      });
      await loadCustomers();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Bulk action failed' });
    }
  };

  const handleExportCsv = async () => {
    try {
      await adminService.exportCustomersCsv({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        country: countryFilter.trim() || undefined,
        is_verified:
          verifiedFilter === 'all' ? undefined : verifiedFilter === 'true',
      });
      addToast({ type: 'success', title: 'Exported customers-export.csv' });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'CSV export failed' });
    }
  };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const toggleSelectAll = () => {
    if (selectedIds.length === items.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(items.map((item) => item.id));
    }
  };

  const statusBadgeVariant = (statusVal: string) => {
    switch (statusVal) {
      case 'active':
        return 'emerald';
      case 'suspended':
        return 'amber';
      case 'blocked':
        return 'rose';
      default:
        return 'slate';
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Customer Directory & Travel CRM</h2>
          <p className="text-sm text-slate-400">
            Search travelers, review passport & travel profiles, booking history, CRM notes, and lifecycle safeguards.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={handleExportCsv}>
            <Download className="w-4 h-4 mr-1.5" /> Export CSV
          </Button>
          {canManage && (
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="w-4 h-4 mr-1.5" /> Add Customer
            </Button>
          )}
          <Button variant="outline" size="sm" onClick={loadCustomers}>
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          title="Total Customers"
          value={summary.total_customers}
          icon={<Users className="w-5 h-5" />}
          highlightColor="blue"
          subtitle="Registered traveler profiles"
        />
        <StatCard
          title="Active Accounts"
          value={summary.active_customers}
          icon={<UserCheck className="w-5 h-5" />}
          highlightColor="emerald"
          subtitle="Eligible for booking"
        />
        <StatCard
          title="KYC / Email Verified"
          value={summary.verified_customers}
          icon={<ShieldCheck className="w-5 h-5" />}
          highlightColor="purple"
          subtitle="Verified traveler identities"
        />
        <StatCard
          title="Suspended / Blocked"
          value={summary.restricted_customers}
          icon={<ShieldBan className="w-5 h-5" />}
          highlightColor="amber"
          subtitle="Restricted by trust & safety"
        />
      </div>

      {/* Filters + Bulk Toolbar */}
      <Card className="p-4 space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
          <div className="md:col-span-2 relative">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <Input
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
              placeholder="Search name, email, phone..."
              className="pl-9"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
            className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-sm text-slate-200"
          >
            <option value="">All Account Statuses</option>
            <option value="active">Active</option>
            <option value="suspended">Suspended</option>
            <option value="blocked">Blocked</option>
          </select>
          <select
            value={verifiedFilter}
            onChange={(e) => {
              setPage(1);
              setVerifiedFilter(e.target.value as 'all' | 'true' | 'false');
            }}
            className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-sm text-slate-200"
          >
            <option value="all">Verification: All</option>
            <option value="true">Verified Only</option>
            <option value="false">Unverified Only</option>
          </select>
          <div className="flex gap-2">
            <Input
              value={countryFilter}
              onChange={(e) => {
                setPage(1);
                setCountryFilter(e.target.value);
              }}
              placeholder="Country / Nationality"
            />
            <select
              value={sort}
              onChange={(e) => setSort(e.target.value as 'newest' | 'oldest' | 'name')}
              className="bg-navy-950 border border-navy-800 rounded-lg px-2.5 py-2 text-sm text-slate-200"
            >
              <option value="newest">Newest</option>
              <option value="oldest">Oldest</option>
              <option value="name">Name</option>
            </select>
          </div>
        </div>

        {canManage && selectedIds.length > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-navy-800 text-xs">
            <span className="text-slate-300 font-medium">
              {selectedIds.length} customer(s) selected
            </span>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={() => handleBulkAction('verify')}>
                <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Verify
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleBulkAction('activate')}>
                Activate
              </Button>
              <Button size="sm" variant="outline" onClick={() => handleBulkAction('suspend')}>
                <PauseCircle className="w-3.5 h-3.5 mr-1" /> Suspend
              </Button>
              <Button size="sm" variant="danger" onClick={() => handleBulkAction('block')}>
                <Ban className="w-3.5 h-3.5 mr-1" /> Block
              </Button>
            </div>
          </div>
        )}
      </Card>

      {/* Customer Directory Table */}
      <Card className="p-0">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-navy-800 text-xs text-slate-400 uppercase">
                <th className="p-3 w-10">
                  <input
                    type="checkbox"
                    checked={items.length > 0 && selectedIds.length === items.length}
                    onChange={toggleSelectAll}
                  />
                </th>
                <th className="p-3">Customer</th>
                <th className="p-3">Contact & Country</th>
                <th className="p-3">Bookings & Spend</th>
                <th className="p-3">VIP / Loyalty</th>
                <th className="p-3">Status</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center text-slate-400">
                    Loading customer directory...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center text-slate-400">
                    No customers matched the current filters.
                  </td>
                </tr>
              ) : (
                items.map((c) => (
                  <tr
                    key={c.id}
                    className="border-b border-navy-800/60 hover:bg-navy-850/40 transition-colors"
                  >
                    <td className="p-3">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(c.id)}
                        onChange={() => toggleSelect(c.id)}
                      />
                    </td>
                    <td className="p-3">
                      <div className="font-semibold text-slate-100">{c.full_name}</div>
                      <div className="text-xs text-slate-400 font-mono">{c.id.slice(0, 8)}...</div>
                    </td>
                    <td className="p-3">
                      <div className="text-slate-200">{c.email || '—'}</div>
                      <div className="text-xs text-slate-400">
                        {c.phone || 'No phone'} • {c.nationality || 'Unknown'}
                      </div>
                    </td>
                    <td className="p-3">
                      <div className="font-mono text-slate-200">
                        {c.total_bookings} booking(s)
                      </div>
                      <div className="text-xs text-emerald-400 font-mono">
                        ৳{Number(c.total_spend_bdt || 0).toLocaleString()}
                      </div>
                    </td>
                    <td className="p-3">
                      <Badge variant="purple" size="sm">
                        {String(c.vip_tier || 'bronze').toUpperCase()}
                      </Badge>
                      <div className="text-xs text-slate-400 mt-1">
                        {Number(c.loyalty_points || 0).toLocaleString()} pts
                      </div>
                    </td>
                    <td className="p-3 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge variant={statusBadgeVariant(c.status)} size="sm">
                          {c.status}
                        </Badge>
                        {c.is_verified ? (
                          <Badge variant="emerald" size="sm">Verified</Badge>
                        ) : (
                          <Badge variant="slate" size="sm">Unverified</Badge>
                        )}
                      </div>
                    </td>
                    <td className="p-3 text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => openCustomerDetail(c.id)}
                        >
                          <Eye className="w-3.5 h-3.5 mr-1" /> 360 View
                        </Button>
                        {canManage && !c.is_verified && (
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => handleLifecycleAction(c.id, 'verify')}
                            title="Verify Customer"
                          >
                            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
        <div className="border-t border-navy-800 px-4 py-3 flex items-center justify-between text-xs text-slate-400">
          <div>
            Showing <b>{items.length}</b> of <b>{total}</b> customers
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Prev
            </Button>
            <span>Page {page}</span>
            <Button
              variant="outline"
              size="sm"
              disabled={page * pageSize >= total}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Button>
          </div>
        </div>
      </Card>

      {/* Customer 360 Detail Modal */}
      <Modal
        isOpen={detailOpen}
        onClose={() => setDetailOpen(false)}
        title={detailCustomer?.full_name || 'Customer 360 Profile'}
        subtitle={detailCustomer?.email || undefined}
        maxWidth="4xl"
      >
        {detailLoading || !detailCustomer ? (
          <div className="p-6 text-center text-slate-400 text-sm">Loading profile...</div>
        ) : (
          <div className="space-y-5 text-sm">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <div className="bg-navy-950 border border-navy-800 rounded-lg p-3 space-y-1">
                <div className="text-xs text-slate-400 uppercase font-semibold">Identity & Status</div>
                <div className="text-slate-100 font-semibold">{detailCustomer.full_name}</div>
                <div className="text-xs text-slate-400">{detailCustomer.email}</div>
                <div className="text-xs text-slate-400">{detailCustomer.phone || 'No phone'}</div>
                <div className="pt-2 flex flex-wrap gap-1.5">
                  <Badge variant={statusBadgeVariant(detailCustomer.status)}>{detailCustomer.status}</Badge>
                  <Badge variant={detailCustomer.is_verified ? 'emerald' : 'slate'}>
                    {detailCustomer.is_verified ? 'KYC Verified' : 'Unverified'}
                  </Badge>
                </div>
              </div>

              <div className="bg-navy-950 border border-navy-800 rounded-lg p-3 space-y-1">
                <div className="text-xs text-slate-400 uppercase font-semibold flex items-center gap-1">
                  <Plane className="w-3.5 h-3.5 text-emerald-400" /> Travel Profile
                </div>
                <div className="text-xs text-slate-300">
                  Nationality: <span className="text-slate-100">{detailCustomer.nationality || '—'}</span>
                </div>
                <div className="text-xs text-slate-300">
                  Passport: <span className="font-mono text-slate-100">{detailCustomer.passport_masked || 'Not stored'}</span>
                </div>
                <div className="text-xs text-slate-300">
                  Expiry: <span className="text-slate-100">{detailCustomer.passport_expiry || '—'}</span>
                </div>
                <div className="text-xs text-slate-300">
                  Loyalty Points: <span className="text-emerald-400 font-mono">{detailCustomer.loyalty_points}</span>
                </div>
              </div>

              <div className="bg-navy-950 border border-navy-800 rounded-lg p-3 space-y-2">
                <div className="text-xs text-slate-400 uppercase font-semibold">Lifecycle Safeguards</div>
                {canManage && (
                  <div className="flex flex-wrap gap-1.5">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() =>
                        handleLifecycleAction(
                          detailCustomer.id,
                          detailCustomer.is_verified ? 'unverify' : 'verify'
                        )
                      }
                    >
                      {detailCustomer.is_verified ? 'Revoke Verify' : 'Verify KYC'}
                    </Button>
                    {detailCustomer.status !== 'active' ? (
                      <Button
                        size="sm"
                        onClick={() => handleLifecycleAction(detailCustomer.id, 'activate')}
                      >
                        Activate
                      </Button>
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => handleLifecycleAction(detailCustomer.id, 'suspend')}
                      >
                        Suspend
                      </Button>
                    )}
                    {detailCustomer.status !== 'blocked' && (
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => handleLifecycleAction(detailCustomer.id, 'block')}
                      >
                        Block
                      </Button>
                    )}
                  </div>
                )}
              </div>
            </div>

            {/* CRM Note + VIP Tier */}
            {canManage && (
              <div className="bg-navy-950 border border-navy-800 rounded-lg p-3 space-y-2">
                <div className="text-xs text-slate-400 uppercase font-semibold flex items-center gap-1">
                  <MessageSquarePlus className="w-3.5 h-3.5 text-emerald-400" /> CRM Segmentation & Internal Note
                </div>
                <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
                  <select
                    value={vipTierEdit}
                    onChange={(e) => setVipTierEdit(e.target.value)}
                    className="bg-navy-900 border border-navy-800 rounded-lg px-3 py-2 text-xs text-slate-200"
                  >
                    <option value="bronze">Bronze Tier</option>
                    <option value="silver">Silver Tier</option>
                    <option value="gold">Gold Tier</option>
                    <option value="diamond">Diamond VIP</option>
                  </select>
                  <div className="md:col-span-2">
                    <Input
                      value={crmNoteText}
                      onChange={(e) => setCrmNoteText(e.target.value)}
                      placeholder="Add internal CRM note or preference tag..."
                    />
                  </div>
                  <Button size="sm" onClick={handleSaveCrmUpdate}>
                    Save CRM Update
                  </Button>
                </div>
                {Array.isArray(detailCustomer.crm_notes) && detailCustomer.crm_notes.length > 0 && (
                  <div className="space-y-1.5 pt-2 max-h-32 overflow-y-auto">
                    {detailCustomer.crm_notes.map((n: any) => (
                      <div key={n.id} className="text-xs bg-navy-900 rounded px-2.5 py-1.5 text-slate-300 flex justify-between gap-2">
                        <span>{n.note}</span>
                        <span className="text-slate-500 shrink-0">{n.author}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Booking History */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-semibold uppercase text-slate-400">
                  Booking History ({detailCustomer.booking_summary?.total ?? 0})
                </h4>
                <span className="text-xs text-emerald-400 font-mono">
                  Total Spend: ৳{Number(detailCustomer.booking_summary?.total_spend_bdt || 0).toLocaleString()}
                </span>
              </div>
              {!detailCustomer.booking_history || detailCustomer.booking_history.length === 0 ? (
                <div className="p-4 text-center text-xs text-slate-400 bg-navy-950 rounded-lg border border-navy-800">
                  No bookings recorded for this customer yet.
                </div>
              ) : (
                <div className="max-h-56 overflow-y-auto border border-navy-800 rounded-lg">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-navy-950 text-slate-400">
                      <tr>
                        <th className="p-2.5">Reference</th>
                        <th className="p-2.5">Vertical</th>
                        <th className="p-2.5">Destination</th>
                        <th className="p-2.5">Price</th>
                        <th className="p-2.5">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detailCustomer.booking_history.map((b: any) => (
                        <tr key={b.id} className="border-t border-navy-800/60">
                          <td className="p-2.5 font-mono text-emerald-400">{b.booking_reference}</td>
                          <td className="p-2.5 uppercase text-slate-300">{b.product_type}</td>
                          <td className="p-2.5 text-slate-200">{b.destination_city}</td>
                          <td className="p-2.5 font-mono text-slate-200">
                            ৳{Number(b.final_price || 0).toLocaleString()}
                          </td>
                          <td className="p-2.5">
                            <Badge variant="blue" size="sm">{b.status}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>

      {/* Add Customer Modal */}
      <Modal
        isOpen={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Register Customer"
        subtitle="Create a new traveler CRM profile"
      >
        <form onSubmit={handleCreateCustomer} className="space-y-3">
          <div className="space-y-1">
            <label className="text-xs text-slate-400">Email *</label>
            <Input
              type="email"
              required
              value={createForm.email}
              onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })}
              placeholder="traveler@example.com"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs text-slate-400">First Name</label>
              <Input
                value={createForm.first_name}
                onChange={(e) => setCreateForm({ ...createForm, first_name: e.target.value })}
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400">Last Name</label>
              <Input
                value={createForm.last_name}
                onChange={(e) => setCreateForm({ ...createForm, last_name: e.target.value })}
              />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs text-slate-400">Phone</label>
              <Input
                value={createForm.phone}
                onChange={(e) => setCreateForm({ ...createForm, phone: e.target.value })}
              />
            </div>
            <div className="space-y-1">
              <label className="text-xs text-slate-400">Nationality</label>
              <Input
                value={createForm.nationality}
                onChange={(e) => setCreateForm({ ...createForm, nationality: e.target.value })}
              />
            </div>
          </div>
          <div className="flex items-center justify-between pt-2">
            <label className="flex items-center gap-2 text-xs text-slate-300">
              <input
                type="checkbox"
                checked={createForm.is_verified}
                onChange={(e) =>
                  setCreateForm({ ...createForm, is_verified: e.target.checked })
                }
              />
              Mark KYC / Email Verified
            </label>
            <div className="flex gap-2">
              <Button type="button" variant="outline" size="sm" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" size="sm">Create Customer</Button>
            </div>
          </div>
        </form>
      </Modal>
    </div>
  );
};
