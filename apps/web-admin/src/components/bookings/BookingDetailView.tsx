import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from '@tanstack/react-router';
import {
  ArrowLeft,
  CheckCircle2,
  XCircle,
  PauseCircle,
  CalendarClock,
  FileText,
  Ticket,
  Mail,
  Upload,
  Edit3,
  UserPlus,
  MessageSquarePlus,
} from 'lucide-react';
import type { AdminBookingAssignmentOptions, AdminBookingDetail } from '@shopnojatra/api-client';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';
import { statusBadgeVariant } from './BookingsView';

interface BookingDetailViewProps {
  bookingId: string;
}

export const BookingDetailView: React.FC<BookingDetailViewProps> = ({ bookingId }) => {
  const navigate = useNavigate();
  const { hasPermission } = useAuth();
  const { addToast } = useToast();

  const [booking, setBooking] = useState<AdminBookingDetail | null>(null);
  const [options, setOptions] = useState<AdminBookingAssignmentOptions>({
    agencies: [],
    agents: [],
    guides: [],
    vehicles: [],
  });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  // Action modals
  const [actionModal, setActionModal] = useState<'confirm' | 'reject' | 'hold' | 'cancel' | null>(null);
  const [actionReason, setActionReason] = useState('');

  const [rescheduleOpen, setRescheduleOpen] = useState(false);
  const [rescheduleForm, setRescheduleForm] = useState({ start_date: '', end_date: '', reason: '' });

  const [editOpen, setEditOpen] = useState(false);
  const [editForm, setEditForm] = useState({
    origin_city: '',
    destination_city: '',
    destination_country: '',
    number_of_guests: 1,
    total_price: 0,
    discount_amount: 0,
    tax_amount: 0,
    service_fee: 0,
    commission_amount: 0,
    notes: '',
    edit_reason: '',
  });

  // Assignments
  const [assignForm, setAssignForm] = useState({
    agency_id: '',
    assigned_agent_id: '',
    assigned_guide_id: '',
    assigned_vehicle_id: '',
    note: '',
  });

  // Notes & Docs
  const [noteInput, setNoteInput] = useState('');
  const [docForm, setDocForm] = useState<{
    document_type: string;
    title: string;
    document_url: string;
    notes: string;
    file?: File;
  }>({ document_type: 'voucher', title: '', document_url: '', notes: '' });

  const canModify = hasPermission('bookings.modify') || hasPermission('bookings.edit');
  const canCancel = hasPermission('bookings.cancel');

  const loadDetail = useCallback(async () => {
    setLoading(true);
    try {
      const [detail, opts] = await Promise.all([
        adminService.getBookingDetail(bookingId),
        adminService.getBookingAssignmentOptions().catch(() => ({
          agencies: [],
          agents: [],
          guides: [],
          vehicles: [],
        })),
      ]);
      setBooking(detail);
      setOptions(opts);
      setAssignForm({
        agency_id: detail.agency_id || '',
        assigned_agent_id: detail.assigned_agent_id || '',
        assigned_guide_id: detail.assigned_guide_id || '',
        assigned_vehicle_id: detail.assigned_vehicle_id || '',
        note: '',
      });
      setRescheduleForm({
        start_date: detail.start_date || '',
        end_date: detail.end_date || '',
        reason: '',
      });
      setEditForm({
        origin_city: detail.origin_city || '',
        destination_city: detail.destination_city || '',
        destination_country: detail.destination_country || 'Bangladesh',
        number_of_guests: detail.number_of_guests || 1,
        total_price: detail.total_price || 0,
        discount_amount: detail.discount_amount || 0,
        tax_amount: detail.tax_amount || 0,
        service_fee: detail.service_fee || 0,
        commission_amount: detail.commission_amount || 0,
        notes: detail.notes || '',
        edit_reason: '',
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Failed to load booking',
        message: err instanceof Error ? err.message : 'Unable to fetch booking detail.',
      });
    } finally {
      setLoading(false);
    }
  }, [bookingId, addToast]);

  useEffect(() => {
    loadDetail();
  }, [loadDetail]);

  const handleStatusAction = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!actionModal || !actionReason.trim()) return;
    setBusy(true);
    try {
      const updated = await adminService.transitionBookingAction(bookingId, actionModal, actionReason.trim());
      setBooking(updated);
      setActionModal(null);
      setActionReason('');
      addToast({ type: 'success', title: `Booking ${actionModal}ed`, message: `Status updated to ${updated.status}` });
    } catch (err) {
      addToast({ type: 'error', title: 'Action Failed', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setBusy(false);
    }
  };

  const handleReschedule = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const updated = await adminService.rescheduleBooking(bookingId, {
        start_date: rescheduleForm.start_date,
        end_date: rescheduleForm.end_date || undefined,
        reason: rescheduleForm.reason,
      });
      setBooking(updated);
      setRescheduleOpen(false);
      addToast({ type: 'success', title: 'Booking Rescheduled', message: 'Updated travel dates recorded.' });
    } catch (err) {
      addToast({ type: 'error', title: 'Reschedule Failed', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setBusy(false);
    }
  };

  const handleEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const updated = await adminService.editBooking(bookingId, editForm);
      setBooking(updated);
      setEditOpen(false);
      addToast({ type: 'success', title: 'Booking Updated', message: 'Controlled edits saved to audit log.' });
    } catch (err) {
      addToast({ type: 'error', title: 'Edit Failed', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setBusy(false);
    }
  };

  const handleAssign = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const updated = await adminService.assignBookingResources(bookingId, {
        agency_id: assignForm.agency_id || null,
        assigned_agent_id: assignForm.assigned_agent_id || null,
        assigned_guide_id: assignForm.assigned_guide_id || null,
        assigned_vehicle_id: assignForm.assigned_vehicle_id || null,
        note: assignForm.note || undefined,
      });
      setBooking(updated);
      setAssignForm((prev) => ({ ...prev, note: '' }));
      addToast({ type: 'success', title: 'Resources Assigned', message: 'Agency/Agent/Guide/Vehicle updated.' });
    } catch (err) {
      addToast({ type: 'error', title: 'Assignment Failed', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setBusy(false);
    }
  };

  const handleAddNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noteInput.trim()) return;
    setBusy(true);
    try {
      const updated = await adminService.addBookingNote(bookingId, noteInput.trim());
      setBooking(updated);
      setNoteInput('');
      addToast({ type: 'success', title: 'Internal Note Added' });
    } catch (err) {
      addToast({ type: 'error', title: 'Failed to add note', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setBusy(false);
    }
  };

  const handleUploadDoc = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!docForm.title.trim()) return;
    setBusy(true);
    try {
      const updated = await adminService.uploadAndAttachBookingDocument(bookingId, {
        file: docForm.file,
        document_type: docForm.document_type,
        title: docForm.title.trim(),
        document_url: docForm.document_url.trim() || undefined,
        notes: docForm.notes.trim() || undefined,
      });
      setBooking(updated);
      setDocForm({ document_type: 'voucher', title: '', document_url: '', notes: '' });
      addToast({ type: 'success', title: 'Document Attached' });
    } catch (err) {
      addToast({ type: 'error', title: 'Upload Failed', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setBusy(false);
    }
  };

  const handleResend = async (channel: 'email' | 'sms' | 'both') => {
    setBusy(true);
    try {
      await adminService.resendBookingConfirmation(bookingId, channel, booking?.customer_email);
      addToast({ type: 'success', title: 'Confirmation Dispatched', message: `Queued via ${channel.toUpperCase()}` });
      await loadDetail();
    } catch (err) {
      addToast({ type: 'error', title: 'Dispatch Failed', message: err instanceof Error ? err.message : 'Error' });
    } finally {
      setBusy(false);
    }
  };

  if (loading && !booking) {
    return <div className="p-8 text-sm text-slate-400">Loading booking operations workspace...</div>;
  }
  if (!booking) {
    return <div className="p-8 text-sm text-rose-400">Booking not found.</div>;
  }

  return (
    <div className="space-y-6">
      {/* Top Action Header */}
      <div className="flex flex-wrap items-start justify-between gap-4 bg-navy-900 border border-navy-800 rounded-xl p-5">
        <div className="space-y-1.5">
          <button
            onClick={() => navigate({ to: '/bookings' })}
            className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-emerald-400"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back to All Bookings
          </button>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-bold font-mono text-slate-100">{booking.booking_reference}</h1>
            <Badge variant="blue">{booking.product_type}</Badge>
            <Badge variant={statusBadgeVariant(booking.status)} dot>
              {booking.status.replace(/_/g, ' ')}
            </Badge>
          </div>
          <p className="text-xs text-slate-400">
            {booking.origin_city ? `${booking.origin_city} → ` : ''}
            {booking.destination_city} ({booking.destination_country || 'Bangladesh'}) • Travel:{' '}
            {booking.start_date || 'Flexible'} → {booking.end_date || 'Flexible'} • {booking.number_of_guests} Guest(s)
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => adminService.downloadBookingPdf(booking.id, 'invoice', booking.booking_reference)}
          >
            <FileText className="w-3.5 h-3.5" /> Invoice PDF
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={() => adminService.downloadBookingPdf(booking.id, 'voucher', booking.booking_reference)}
          >
            <Ticket className="w-3.5 h-3.5" /> Voucher / Ticket PDF
          </Button>
          <Button size="sm" variant="secondary" onClick={() => handleResend('both')} disabled={busy}>
            <Mail className="w-3.5 h-3.5" /> Resend Confirmation
          </Button>
          {canModify && (
            <>
              <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
                <Edit3 className="w-3.5 h-3.5" /> Edit
              </Button>
              <Button size="sm" variant="secondary" onClick={() => setRescheduleOpen(true)}>
                <CalendarClock className="w-3.5 h-3.5" /> Reschedule
              </Button>
              <Button size="sm" variant="primary" onClick={() => setActionModal('confirm')}>
                <CheckCircle2 className="w-3.5 h-3.5" /> Confirm
              </Button>
              <Button size="sm" variant="secondary" onClick={() => setActionModal('hold')}>
                <PauseCircle className="w-3.5 h-3.5" /> Hold
              </Button>
              <Button size="sm" variant="secondary" onClick={() => setActionModal('reject')}>
                <XCircle className="w-3.5 h-3.5" /> Reject
              </Button>
            </>
          )}
          {canCancel && (
            <Button size="sm" variant="danger" onClick={() => setActionModal('cancel')}>
              Cancel Booking
            </Button>
          )}
        </div>
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Columns */}
        <div className="lg:col-span-2 space-y-6">
          {/* Customer & Financials */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-2 text-xs">
              <h3 className="text-sm font-semibold text-slate-100">Customer & Contact</h3>
              <p className="text-slate-300">Name: <span className="font-semibold text-white">{booking.customer_name}</span></p>
              <p className="text-slate-300">Email: <span className="text-slate-200">{booking.customer_email}</span></p>
              <p className="text-slate-300">Phone: <span className="text-slate-200">{booking.customer_phone}</span></p>
              <p className="text-slate-400">Customer ID: <span className="font-mono">{booking.customer_id}</span></p>
            </div>

            <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-1.5 text-xs">
              <h3 className="text-sm font-semibold text-slate-100 mb-2">Financial Breakdown ({booking.currency})</h3>
              <div className="flex justify-between text-slate-300"><span>Base Amount</span><span>{booking.total_price.toLocaleString()}</span></div>
              <div className="flex justify-between text-emerald-400"><span>Discount</span><span>- {booking.discount_amount.toLocaleString()}</span></div>
              <div className="flex justify-between text-slate-300"><span>Tax / VAT</span><span>+ {booking.tax_amount.toLocaleString()}</span></div>
              <div className="flex justify-between text-slate-300"><span>Service Fee</span><span>+ {booking.service_fee.toLocaleString()}</span></div>
              <div className="flex justify-between text-amber-300"><span>Agency Commission</span><span>{booking.commission_amount.toLocaleString()}</span></div>
              <div className="flex justify-between font-bold text-sm text-white pt-1.5 border-t border-navy-800">
                <span>Final Amount</span>
                <span>{booking.currency} {booking.final_price.toLocaleString()}</span>
              </div>
            </div>
          </div>

          {/* Passengers */}
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
            <h3 className="text-sm font-semibold text-slate-100 mb-3">Passenger Manifest ({booking.passengers.length})</h3>
            {booking.passengers.length === 0 ? (
              <p className="text-xs text-slate-400">No passenger records attached.</p>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {booking.passengers.map((p) => (
                  <div key={p.id} className="p-3 rounded-lg bg-navy-950 border border-navy-800 text-xs space-y-1">
                    <div className="font-semibold text-slate-100">{p.first_name} {p.last_name}</div>
                    <div className="text-slate-400">Type: {p.passenger_type.toUpperCase()} • Seat: {p.seat_preference || 'Any'}</div>
                    <div className="text-slate-400">Passport/ID: {p.passport_number || 'N/A'}</div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Items & Payments */}
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-slate-100 mb-2">Service Line Items ({booking.items.length})</h3>
              <div className="space-y-2">
                {booking.items.map((it) => (
                  <div key={it.id} className="flex justify-between items-center p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-xs">
                    <div>
                      <div className="font-medium text-slate-200">{it.product_name}</div>
                      <div className="text-[11px] text-slate-400">{it.product_type.toUpperCase()} • Qty {it.quantity}</div>
                    </div>
                    <div className="font-semibold text-slate-100">{booking.currency} {it.line_total.toLocaleString()}</div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h3 className="text-sm font-semibold text-slate-100 mb-2">Payments ({booking.payments.length})</h3>
              {booking.payments.length === 0 ? (
                <p className="text-xs text-slate-400">No payment transactions recorded yet.</p>
              ) : (
                <div className="space-y-2">
                  {booking.payments.map((pm) => (
                    <div key={pm.id} className="flex justify-between items-center p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-xs">
                      <div>
                        <div className="font-medium text-slate-200">{pm.payment_method.toUpperCase()} ({pm.payment_gateway || 'gateway'})</div>
                        <div className="text-[11px] font-mono text-slate-400">{pm.transaction_id || 'Pending ref'}</div>
                      </div>
                      <div className="text-right">
                        <div className="font-semibold text-slate-100">{pm.currency} {pm.amount.toLocaleString()}</div>
                        <Badge variant={pm.payment_status === 'completed' ? 'emerald' : 'amber'} size="sm">{pm.payment_status}</Badge>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Documents Upload & List */}
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-4">
            <h3 className="text-sm font-semibold text-slate-100">Booking Documents & Attachments ({booking.documents.length})</h3>
            {canModify && (
              <form onSubmit={handleUploadDoc} className="grid grid-cols-1 md:grid-cols-4 gap-2.5 items-end bg-navy-950 p-3 rounded-lg border border-navy-800">
                <div>
                  <label className="block text-[10px] text-slate-400 mb-1">Type</label>
                  <select
                    value={docForm.document_type}
                    onChange={(e) => setDocForm({ ...docForm, document_type: e.target.value })}
                    className="w-full px-2.5 py-1.5 text-xs rounded bg-navy-900 border border-navy-700 text-slate-100"
                  >
                    <option value="voucher">Voucher / E-Ticket</option>
                    <option value="invoice">Invoice</option>
                    <option value="passport">Passport / ID</option>
                    <option value="visa">Visa Copy</option>
                    <option value="insurance">Insurance Policy</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[10px] text-slate-400 mb-1">Document Title *</label>
                  <input
                    required
                    value={docForm.title}
                    onChange={(e) => setDocForm({ ...docForm, title: e.target.value })}
                    placeholder="e.g. Visa Approval PDF"
                    className="w-full px-2.5 py-1.5 text-xs rounded bg-navy-900 border border-navy-700 text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-[10px] text-slate-400 mb-1">File (or URL below)</label>
                  <input
                    type="file"
                    accept=".pdf,.png,.jpg,.jpeg"
                    onChange={(e) => setDocForm({ ...docForm, file: e.target.files?.[0] })}
                    className="w-full text-[11px] text-slate-300"
                  />
                </div>
                <Button type="submit" size="sm" variant="primary" isLoading={busy}>
                  <Upload className="w-3.5 h-3.5" /> Attach Document
                </Button>
              </form>
            )}
            <div className="space-y-2">
              {booking.documents.map((d) => (
                <div key={d.id} className="flex justify-between items-center p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-xs">
                  <div>
                    <div className="font-medium text-slate-200">{d.title}</div>
                    <div className="text-[11px] text-slate-400">{d.document_type} • {new Date(d.created_at).toLocaleString()}</div>
                  </div>
                  {d.document_url && (
                    <a href={d.document_url} target="_blank" rel="noreferrer" className="text-emerald-400 hover:underline text-xs">
                      Open
                    </a>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Column: Resource Assignment, Notes & Activity Timeline */}
        <div className="space-y-6">
          {/* Operational Resource Assignments */}
          <form onSubmit={handleAssign} className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
              <UserPlus className="w-4 h-4 text-emerald-400" /> Operational Assignments
            </h3>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Agency Partner</label>
              <select
                value={assignForm.agency_id}
                onChange={(e) => setAssignForm({ ...assignForm, agency_id: e.target.value })}
                className="w-full px-2.5 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="">Direct Platform</option>
                {options.agencies.map((a) => (
                  <option key={a.id} value={a.id}>{a.name}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Assigned Admin Agent</label>
              <select
                value={assignForm.assigned_agent_id}
                onChange={(e) => setAssignForm({ ...assignForm, assigned_agent_id: e.target.value })}
                className="w-full px-2.5 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="">Unassigned</option>
                {options.agents.map((ag) => (
                  <option key={ag.id} value={ag.id}>{ag.name} ({ag.role})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Assigned Tour Guide</label>
              <select
                value={assignForm.assigned_guide_id}
                onChange={(e) => setAssignForm({ ...assignForm, assigned_guide_id: e.target.value })}
                className="w-full px-2.5 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="">Unassigned</option>
                {options.guides.map((g) => (
                  <option key={g.id} value={g.id}>{g.name} ({g.destination})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Assigned Vehicle / Driver</label>
              <select
                value={assignForm.assigned_vehicle_id}
                onChange={(e) => setAssignForm({ ...assignForm, assigned_vehicle_id: e.target.value })}
                className="w-full px-2.5 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              >
                <option value="">Unassigned</option>
                {options.vehicles.map((v) => (
                  <option key={v.id} value={v.id}>{v.label}</option>
                ))}
              </select>
            </div>
            <input
              value={assignForm.note}
              onChange={(e) => setAssignForm({ ...assignForm, note: e.target.value })}
              placeholder="Assignment handoff note..."
              className="w-full px-2.5 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
            {canModify && (
              <Button type="submit" size="sm" variant="primary" className="w-full" isLoading={busy}>
                Save Assignments
              </Button>
            )}
          </form>

          {/* Internal Notes */}
          <form onSubmit={handleAddNote} className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
              <MessageSquarePlus className="w-4 h-4 text-emerald-400" /> Internal Operational Notes
            </h3>
            <textarea
              rows={3}
              value={noteInput}
              onChange={(e) => setNoteInput(e.target.value)}
              placeholder="Add VIP request, supplier reference, or internal remark..."
              className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
            {canModify && (
              <Button type="submit" size="sm" variant="secondary" className="w-full" isLoading={busy}>
                Record Internal Note
              </Button>
            )}
          </form>

          {/* Timeline */}
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-semibold text-slate-100">Activity & Audit Timeline ({booking.timeline.length})</h3>
            <div className="space-y-2.5 max-h-96 overflow-y-auto pr-1">
              {booking.timeline.map((ev) => (
                <div key={ev.id} className="p-2.5 rounded-lg bg-navy-950 border border-navy-800 text-xs">
                  <div className="font-semibold text-emerald-400 uppercase text-[10px]">{ev.type.replace(/_/g, ' ')}</div>
                  <div className="text-slate-300 mt-0.5 break-words">{JSON.stringify(ev.payload)}</div>
                  <div className="text-[10px] text-slate-500 mt-1">{new Date(ev.created_at).toLocaleString()}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Confirm / Reject / Hold / Cancel Modal */}
      <Modal
        isOpen={Boolean(actionModal)}
        onClose={() => setActionModal(null)}
        title={`Booking Action: ${actionModal?.toUpperCase()}`}
        subtitle={`Reference: ${booking.booking_reference}`}
        maxWidth="md"
      >
        <form onSubmit={handleStatusAction} className="p-6 space-y-4">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Reason / Audit Note *</label>
            <textarea
              required
              minLength={2}
              rows={3}
              value={actionReason}
              onChange={(e) => setActionReason(e.target.value)}
              placeholder="Enter mandatory operational reason..."
              className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setActionModal(null)}>Close</Button>
            <Button type="submit" variant={actionModal === 'cancel' ? 'danger' : 'primary'} isLoading={busy}>
              Confirm {actionModal}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Reschedule Modal */}
      <Modal
        isOpen={rescheduleOpen}
        onClose={() => setRescheduleOpen(false)}
        title="Reschedule Travel Dates"
        subtitle={`Booking ${booking.booking_reference}`}
        maxWidth="md"
      >
        <form onSubmit={handleReschedule} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">New Start Date *</label>
              <input
                type="date"
                required
                value={rescheduleForm.start_date}
                onChange={(e) => setRescheduleForm({ ...rescheduleForm, start_date: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">New End Date</label>
              <input
                type="date"
                value={rescheduleForm.end_date}
                onChange={(e) => setRescheduleForm({ ...rescheduleForm, end_date: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Reschedule Reason *</label>
            <input
              required
              minLength={2}
              value={rescheduleForm.reason}
              onChange={(e) => setRescheduleForm({ ...rescheduleForm, reason: e.target.value })}
              className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setRescheduleOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" isLoading={busy}>Apply New Dates</Button>
          </div>
        </form>
      </Modal>

      {/* Controlled Edit Modal */}
      <Modal
        isOpen={editOpen}
        onClose={() => setEditOpen(false)}
        title="Controlled Booking Edit"
        subtitle="All financial and itinerary field edits are SHA-256 audit logged"
        maxWidth="lg"
      >
        <form onSubmit={handleEdit} className="p-6 space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Origin City</label>
              <input
                value={editForm.origin_city}
                onChange={(e) => setEditForm({ ...editForm, origin_city: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Destination City</label>
              <input
                value={editForm.destination_city}
                onChange={(e) => setEditForm({ ...editForm, destination_city: e.target.value })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Base Total</label>
              <input
                type="number"
                value={editForm.total_price}
                onChange={(e) => setEditForm({ ...editForm, total_price: Number(e.target.value) })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Discount</label>
              <input
                type="number"
                value={editForm.discount_amount}
                onChange={(e) => setEditForm({ ...editForm, discount_amount: Number(e.target.value) })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Tax Amount</label>
              <input
                type="number"
                value={editForm.tax_amount}
                onChange={(e) => setEditForm({ ...editForm, tax_amount: Number(e.target.value) })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
            <div>
              <label className="block text-[11px] text-slate-400 mb-1">Agency Commission</label>
              <input
                type="number"
                value={editForm.commission_amount}
                onChange={(e) => setEditForm({ ...editForm, commission_amount: Number(e.target.value) })}
                className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
              />
            </div>
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Reason for Edit *</label>
            <input
              required
              minLength={2}
              value={editForm.edit_reason}
              onChange={(e) => setEditForm({ ...editForm, edit_reason: e.target.value })}
              className="w-full px-3 py-2 text-xs rounded-lg bg-navy-950 border border-navy-800 text-slate-100"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setEditOpen(false)}>Cancel</Button>
            <Button type="submit" variant="primary" isLoading={busy}>Save Changes</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
