import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from '@tanstack/react-router';
import {
  Search,
  Plus,
  Download,
  RefreshCw,
  CheckCircle2,
  PauseCircle,
  XCircle,
  Building2,
  Eye,
  FileText,
  Ticket,
  Filter,
} from 'lucide-react';
import type {
  AdminBookingAssignmentOptions,
  AdminBookingListResponse,
  AdminBookingSummary,
} from '@shopnojatra/api-client';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';

const VERTICAL_TABS = [
  { id: 'all', label: 'All Verticals' },
  { id: 'flight', label: 'Flight' },
  { id: 'hotel', label: 'Hotel' },
  { id: 'tour', label: 'Tour' },
  { id: 'bus', label: 'Bus' },
  { id: 'train', label: 'Train' },
  { id: 'guide', label: 'Guide' },
  { id: 'vehicle', label: 'Vehicle' },
  { id: 'insurance', label: 'Insurance' },
  { id: 'visa', label: 'Visa' },
];

const ALL_STATUS_OPTIONS = [
  'all',
  'draft',
  'pending',
  'awaiting_payment',
  'payment_processing',
  'paid',
  'processing',
  'confirmed',
  'ticketed',
  'completed',
  'cancellation_requested',
  'cancelled',
  'refund_requested',
  'partially_refunded',
  'refunded',
  'failed',
  'on_hold',
];

export function statusBadgeVariant(status: string): 'emerald' | 'rose' | 'amber' | 'blue' | 'purple' | 'slate' {
  switch (status) {
    case 'confirmed':
    case 'ticketed':
    case 'paid':
    case 'completed':
      return 'emerald';
    case 'cancelled':
    case 'failed':
    case 'cancellation_requested':
      return 'rose';
    case 'refunded':
    case 'partially_refunded':
    case 'refund_requested':
      return 'purple';
    case 'awaiting_payment':
    case 'payment_pending':
    case 'payment_processing':
    case 'processing':
    case 'pending':
    case 'on_hold':
      return 'amber';
    default:
      return 'slate';
  }
}

export const BookingsView: React.FC = () => {
  const navigate = useNavigate();
  const { hasPermission } = useAuth();
  const { addToast } = useToast();

  const [data, setData] = useState<AdminBookingListResponse | null>(null);
  const [options, setOptions] = useState<AdminBookingAssignmentOptions>({
    agencies: [],
    agents: [],
    guides: [],
    vehicles: [],
  });
  const [loading, setLoading] = useState(true);

  // Filters
  const [vertical, setVertical] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [paymentStatus, setPaymentStatus] = useState('all');
  const [agencyId, setAgencyId] = useState('');
  const [country, setCountry] = useState('');
  const [destination, setDestination] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);

  // Bulk selection & modals
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkModal, setBulkModal] = useState<{
    open: boolean;
    action: 'confirm' | 'hold' | 'cancel' | 'reject' | 'mark_ticketed' | 'assign_agency';
  }>({ open: false, action: 'confirm' });
  const [bulkReason, setBulkReason] = useState('');
  const [bulkAgencyId, setBulkAgencyId] = useState('');
  const [submittingBulk, setSubmittingBulk] = useState(false);

  // Create Manual Booking modal
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [manualForm, setManualForm] = useState({
    customer_name: '',
    customer_email: '',
    customer_phone: '',
    product_type: 'flight',
    status: 'confirmed',
    origin_city: 'Dhaka',
    destination_city: "Cox's Bazar",
    destination_country: 'Bangladesh',
    start_date: '',
    end_date: '',
    number_of_guests: 1,
    total_price: 5000,
    discount_amount: 0,
    tax_amount: 250,
    service_fee: 50,
    commission_amount: 250,
    currency: 'BDT',
    agency_id: '',
    payment_method: 'cash',
    notes: '',
  });

  const canModify = hasPermission('bookings.modify') || hasPermission('bookings.edit');
  const canCreate = hasPermission('bookings.create') || canModify;

  const fetchBookings = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.listBookings({
        vertical: vertical !== 'all' ? vertical : undefined,
        status: statusFilter !== 'all' ? statusFilter : undefined,
        payment_status: paymentStatus !== 'all' ? paymentStatus : undefined,
        agency_id: agencyId || undefined,
        country: country || undefined,
        destination: destination || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        search: search.trim() || undefined,
        page,
        page_size: 20,
      });
      setData(res);
      setSelectedIds([]);
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Failed to load bookings',
        message: err instanceof Error ? err.message : 'Unable to fetch bookings.',
      });
    } finally {
      setLoading(false);
    }
  }, [vertical, statusFilter, paymentStatus, agencyId, country, destination, dateFrom, dateTo, search, page, addToast]);

  useEffect(() => {
    fetchBookings();
  }, [fetchBookings]);

  useEffect(() => {
    adminService
      .getBookingAssignmentOptions()
      .then(setOptions)
      .catch(() => {});
  }, []);

  const items: AdminBookingSummary[] = data?.items || [];
  const summary = data?.summary || { total: 0, confirmed: 0, pending: 0, cancelled: 0, refunded: 0, total_gmv_bdt: 0 };

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const toggleSelectAll = () => {
    if (selectedIds.length === items.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(items.map((b) => b.id));
    }
  };

  const handleBulkSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!bulkReason.trim()) return;
    setSubmittingBulk(true);
    try {
      const res = await adminService.bulkBookingAction({
        booking_ids: selectedIds,
        action: bulkModal.action,
        reason: bulkReason.trim(),
        agency_id: bulkModal.action === 'assign_agency' ? bulkAgencyId : undefined,
      });
      addToast({
        type: 'success',
        title: 'Bulk Action Completed',
        message: `Updated ${res?.updated_count ?? selectedIds.length} booking(s).`,
      });
      setBulkModal({ open: false, action: 'confirm' });
      setBulkReason('');
      await fetchBookings();
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Bulk Action Failed',
        message: err instanceof Error ? err.message : 'Operation failed',
      });
    } finally {
      setSubmittingBulk(false);
    }
  };

  const handleCreateManual = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    try {
      const created = await adminService.createManualBooking({
        ...manualForm,
        start_date: manualForm.start_date || undefined,
        end_date: manualForm.end_date || undefined,
        agency_id: manualForm.agency_id || undefined,
        payment_method: manualForm.payment_method || undefined,
      });
      addToast({
        type: 'success',
        title: 'Manual Booking Created',
        message: `Reference ${created.booking_reference} created successfully.`,
      });
      setCreateOpen(false);
      await fetchBookings();
      navigate({ to: `/bookings/${created.id}` });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Creation Failed',
        message: err instanceof Error ? err.message : 'Could not create booking.',
      });
    } finally {
      setCreating(false);
    }
  };

  const exportCsv = () => {
    if (!items.length) return;
    const headers = [
      'Reference',
      'Vertical',
      'Status',
      'Customer',
      'Email',
      'Destination',
      'Country',
      'Travel Start',
      'Final Price',
      'Currency',
      'Payment Status',
      'Agency',
    ];
    const rows = items.map((b) => [
      b.booking_reference,
      b.product_type,
      b.status,
      b.customer_name,
      b.customer_email,
      b.destination_city,
      b.destination_country || '',
      b.start_date || '',
      String(b.final_price),
      b.currency,
      b.payment_status,
      b.agency_name || 'Direct',
    ]);
    const csv = [headers, ...rows].map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `bookings-export-page-${page}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      {/* Header + Summary KPI Strip */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-100">All Bookings & Multi-Vertical Operations</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Manage Flight, Hotel, Tour, Bus, Train, Guide, Vehicle, Insurance & Visa bookings across all 16 lifecycle states.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <Button variant="outline" size="sm" onClick={exportCsv} disabled={!items.length}>
            <Download className="w-4 h-4" /> Export CSV
          </Button>
          <Button variant="secondary" size="sm" onClick={fetchBookings} isLoading={loading}>
            <RefreshCw className="w-4 h-4" /> Refresh
          </Button>
          {canCreate && (
            <Button variant="primary" size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="w-4 h-4" /> Create Manual Booking
            </Button>
          )}
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
        {[
          { label: 'Matching Bookings', value: summary.total, tone: 'text-slate-100' },
          { label: 'Confirmed / Active', value: summary.confirmed, tone: 'text-emerald-400' },
          { label: 'Pending / Hold', value: summary.pending, tone: 'text-amber-400' },
          { label: 'Cancelled / Failed', value: summary.cancelled, tone: 'text-rose-400' },
          { label: 'Refunds', value: summary.refunded, tone: 'text-purple-400' },
          { label: 'Gross Volume (BDT)', value: `৳${Number(summary.total_gmv_bdt || 0).toLocaleString()}`, tone: 'text-emerald-300' },
        ].map((kpi) => (
          <div key={kpi.label} className="bg-navy-900 border border-navy-800 rounded-xl p-3.5">
            <p className="text-[11px] text-slate-400 font-medium">{kpi.label}</p>
            <p className={`text-lg font-bold mt-1 ${kpi.tone}`}>{kpi.value}</p>
          </div>
        ))}
      </div>

      {/* Vertical Filter Tabs */}
      <div className="flex flex-wrap gap-1.5 bg-navy-900 border border-navy-800 rounded-xl p-2">
        {VERTICAL_TABS.map((v) => (
          <button
            key={v.id}
            onClick={() => {
              setVertical(v.id);
              setPage(1);
            }}
            className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
              vertical === v.id
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                : 'text-slate-400 hover:text-slate-200 hover:bg-navy-800'
            }`}
          >
            {v.label}
          </button>
        ))}
      </div>

      {/* Filter Bar */}
      <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-300">
          <Filter className="w-3.5 h-3.5 text-emerald-400" /> Advanced Filters
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="relative">
            <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
            <input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search ref, ID, customer, phone..."
              className="w-full pl-9 pr-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100 focus:outline-none focus:border-emerald-500"
          >
            {ALL_STATUS_OPTIONS.map((st) => (
              <option key={st} value={st}>
                Status: {st === 'all' ? 'All 16 Statuses' : st.replace(/_/g, ' ').toUpperCase()}
              </option>
            ))}
          </select>
          <select
            value={paymentStatus}
            onChange={(e) => {
              setPaymentStatus(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100 focus:outline-none focus:border-emerald-500"
          >
            <option value="all">Payment: All</option>
            <option value="pending">Pending</option>
            <option value="processing">Processing</option>
            <option value="completed">Completed / Paid</option>
            <option value="failed">Failed</option>
            <option value="refunded">Refunded</option>
          </select>
          <select
            value={agencyId}
            onChange={(e) => {
              setAgencyId(e.target.value);
              setPage(1);
            }}
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100 focus:outline-none focus:border-emerald-500"
          >
            <option value="">Agency: All Partners</option>
            {options.agencies.map((ag) => (
              <option key={ag.id} value={ag.id}>
                {ag.name}
              </option>
            ))}
          </select>
          <input
            value={country}
            onChange={(e) => {
              setCountry(e.target.value);
              setPage(1);
            }}
            placeholder="Country (e.g. Bangladesh)"
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100 placeholder-slate-500"
          />
          <input
            value={destination}
            onChange={(e) => {
              setDestination(e.target.value);
              setPage(1);
            }}
            placeholder="Destination city..."
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100 placeholder-slate-500"
          />
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => {
              setDateFrom(e.target.value);
              setPage(1);
            }}
            aria-label="Created From"
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => {
              setDateTo(e.target.value);
              setPage(1);
            }}
            aria-label="Created To"
            className="px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
          />
        </div>
      </div>

      {/* Bulk Action Bar */}
      {selectedIds.length > 0 && canModify && (
        <div className="bg-emerald-950/50 border border-emerald-500/40 rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
          <span className="text-xs font-semibold text-emerald-200">
            {selectedIds.length} booking(s) selected for bulk operation
          </span>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="emerald" onClick={() => setBulkModal({ open: true, action: 'confirm' })}>
              <CheckCircle2 className="w-3.5 h-3.5" /> Confirm Selected
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setBulkModal({ open: true, action: 'hold' })}>
              <PauseCircle className="w-3.5 h-3.5" /> Hold Selected
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setBulkModal({ open: true, action: 'assign_agency' })}>
              <Building2 className="w-3.5 h-3.5" /> Assign Agency
            </Button>
            {hasPermission('bookings.cancel') && (
              <Button size="sm" variant="danger" onClick={() => setBulkModal({ open: true, action: 'cancel' })}>
                <XCircle className="w-3.5 h-3.5" /> Cancel Selected
              </Button>
            )}
          </div>
        </div>
      )}

      {/* Bookings Table */}
      <div className="bg-navy-900 border border-navy-800 rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-navy-800 bg-navy-950/60 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="p-3 w-10">
                  <input
                    type="checkbox"
                    checked={items.length > 0 && selectedIds.length === items.length}
                    onChange={toggleSelectAll}
                  />
                </th>
                <th className="p-3">Booking Ref</th>
                <th className="p-3">Vertical</th>
                <th className="p-3">Customer</th>
                <th className="p-3">Route & Dates</th>
                <th className="p-3">Agency / Resources</th>
                <th className="p-3">Financials</th>
                <th className="p-3">Status</th>
                <th className="p-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800/70 text-xs">
              {loading && items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="p-8 text-center text-slate-400">
                    Loading bookings...
                  </td>
                </tr>
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={9} className="p-8 text-center text-slate-400">
                    No bookings found matching the selected filters.
                  </td>
                </tr>
              ) : (
                items.map((b) => (
                  <tr key={b.id} className="hover:bg-navy-800/40 transition-colors">
                    <td className="p-3">
                      <input
                        type="checkbox"
                        checked={selectedIds.includes(b.id)}
                        onChange={() => toggleSelect(b.id)}
                      />
                    </td>
                    <td className="p-3">
                      <button
                        onClick={() => navigate({ to: `/bookings/${b.id}` })}
                        className="font-mono font-semibold text-emerald-400 hover:underline text-left"
                      >
                        {b.booking_reference}
                      </button>
                      <div className="text-[10px] text-slate-500">
                        {new Date(b.created_at).toLocaleDateString()} • {b.passengers_count || b.number_of_guests} pax
                      </div>
                    </td>
                    <td className="p-3">
                      <Badge variant="blue" size="sm">
                        {b.product_type}
                      </Badge>
                    </td>
                    <td className="p-3">
                      <div className="font-medium text-slate-200">{b.customer_name}</div>
                      <div className="text-[10px] text-slate-400">{b.customer_email}</div>
                    </td>
                    <td className="p-3">
                      <div className="text-slate-200">
                        {b.origin_city ? `${b.origin_city} → ` : ''}
                        {b.destination_city}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        {b.start_date || 'Flexible'} {b.destination_country ? `• ${b.destination_country}` : ''}
                      </div>
                    </td>
                    <td className="p-3">
                      <div className="text-slate-300">{b.agency_name || 'Direct Platform'}</div>
                      <div className="text-[10px] text-slate-500">
                        {b.assigned_guide_name ? `Guide: ${b.assigned_guide_name}` : ''}
                        {b.assigned_vehicle_label ? ` • ${b.assigned_vehicle_label}` : ''}
                      </div>
                    </td>
                    <td className="p-3">
                      <div className="font-semibold text-slate-100">
                        {b.currency} {Number(b.final_price || 0).toLocaleString()}
                      </div>
                      <div className="text-[10px] text-slate-400">
                        Pay: {b.payment_status}
                      </div>
                    </td>
                    <td className="p-3">
                      <Badge variant={statusBadgeVariant(b.status)} size="sm" dot>
                        {b.status.replace(/_/g, ' ')}
                      </Badge>
                    </td>
                    <td className="p-3 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <Button
                          size="sm"
                          variant="ghost"
                          title="Inspect & Manage Booking"
                          onClick={() => navigate({ to: `/bookings/${b.id}` })}
                        >
                          <Eye className="w-3.5 h-3.5" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          title="Download PDF Invoice"
                          onClick={() => adminService.downloadBookingPdf(b.id, 'invoice', b.booking_reference)}
                        >
                          <FileText className="w-3.5 h-3.5" />
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          title="Download PDF E-Ticket/Voucher"
                          onClick={() => adminService.downloadBookingPdf(b.id, 'voucher', b.booking_reference)}
                        >
                          <Ticket className="w-3.5 h-3.5" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        {data && data.total_pages > 1 && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-navy-800 text-xs text-slate-400">
            <span>
              Page {data.page} of {data.total_pages} ({data.total} total bookings)
            </span>
            <div className="flex gap-2">
              <Button size="sm" variant="secondary" disabled={!data.has_prev} onClick={() => setPage((p) => Math.max(1, p - 1))}>
                Previous
              </Button>
              <Button size="sm" variant="secondary" disabled={!data.has_next} onClick={() => setPage((p) => p + 1)}>
                Next
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Bulk Operation Modal */}
      <Modal
        isOpen={bulkModal.open}
        onClose={() => setBulkModal({ open: false, action: 'confirm' })}
        title={`Bulk Action: ${bulkModal.action.replace(/_/g, ' ').toUpperCase()}`}
        subtitle={`Applying to ${selectedIds.length} selected booking(s)`}
        maxWidth="md"
      >
        <form onSubmit={handleBulkSubmit} className="p-6 space-y-4">
          {bulkModal.action === 'assign_agency' && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Select Target Agency</label>
              <select
                required
                value={bulkAgencyId}
                onChange={(e) => setBulkAgencyId(e.target.value)}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="">Choose an agency...</option>
                {options.agencies.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Audit Reason (Mandatory)</label>
            <textarea
              required
              minLength={2}
              rows={3}
              value={bulkReason}
              onChange={(e) => setBulkReason(e.target.value)}
              placeholder="Enter operational reason for audit log..."
              className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setBulkModal({ open: false, action: 'confirm' })}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={submittingBulk}>
              Execute Bulk Action
            </Button>
          </div>
        </form>
      </Modal>

      {/* Create Manual Booking Modal */}
      <Modal
        isOpen={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Create Manual Booking"
        subtitle="Create a multi-vertical administrative booking with immediate audit logging"
        maxWidth="2xl"
      >
        <form onSubmit={handleCreateManual} className="p-6 space-y-4 overflow-y-auto max-h-[75vh]">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Customer Full Name *</label>
              <input
                required
                value={manualForm.customer_name}
                onChange={(e) => setManualForm({ ...manualForm, customer_name: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Customer Email</label>
              <input
                type="email"
                value={manualForm.customer_email}
                onChange={(e) => setManualForm({ ...manualForm, customer_email: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Customer Phone</label>
              <input
                value={manualForm.customer_phone}
                onChange={(e) => setManualForm({ ...manualForm, customer_phone: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Service Vertical *</label>
              <select
                value={manualForm.product_type}
                onChange={(e) => setManualForm({ ...manualForm, product_type: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                {VERTICAL_TABS.filter((v) => v.id !== 'all').map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Initial Status *</label>
              <select
                value={manualForm.status}
                onChange={(e) => setManualForm({ ...manualForm, status: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                {ALL_STATUS_OPTIONS.filter((s) => s !== 'all').map((s) => (
                  <option key={s} value={s}>
                    {s.replace(/_/g, ' ').toUpperCase()}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Assigned Agency</label>
              <select
                value={manualForm.agency_id}
                onChange={(e) => setManualForm({ ...manualForm, agency_id: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="">Direct Platform</option>
                {options.agencies.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Origin City</label>
              <input
                value={manualForm.origin_city}
                onChange={(e) => setManualForm({ ...manualForm, origin_city: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Destination City *</label>
              <input
                required
                value={manualForm.destination_city}
                onChange={(e) => setManualForm({ ...manualForm, destination_city: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Country</label>
              <input
                value={manualForm.destination_country}
                onChange={(e) => setManualForm({ ...manualForm, destination_country: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Travel Start Date</label>
              <input
                type="date"
                value={manualForm.start_date}
                onChange={(e) => setManualForm({ ...manualForm, start_date: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Travel End Date</label>
              <input
                type="date"
                value={manualForm.end_date}
                onChange={(e) => setManualForm({ ...manualForm, end_date: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Passengers / Guests</label>
              <input
                type="number"
                min={1}
                value={manualForm.number_of_guests}
                onChange={(e) => setManualForm({ ...manualForm, number_of_guests: Number(e.target.value) })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Base Amount (BDT)</label>
              <input
                type="number"
                min={0}
                value={manualForm.total_price}
                onChange={(e) => setManualForm({ ...manualForm, total_price: Number(e.target.value) })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Tax + Fee (BDT)</label>
              <input
                type="number"
                min={0}
                value={manualForm.tax_amount}
                onChange={(e) => setManualForm({ ...manualForm, tax_amount: Number(e.target.value) })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-300 mb-1">Payment Method</label>
              <select
                value={manualForm.payment_method}
                onChange={(e) => setManualForm({ ...manualForm, payment_method: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="cash">Cash</option>
                <option value="bkash">bKash</option>
                <option value="nagad">Nagad</option>
                <option value="bank_transfer">Bank Transfer</option>
                <option value="card">Card / SSLCommerz</option>
              </select>
            </div>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-300 mb-1">Operational Notes</label>
            <textarea
              rows={2}
              value={manualForm.notes}
              onChange={(e) => setManualForm({ ...manualForm, notes: e.target.value })}
              className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" isLoading={creating}>
              Create Booking
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
