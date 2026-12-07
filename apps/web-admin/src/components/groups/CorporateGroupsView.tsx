import React, { useCallback, useEffect, useState } from 'react';
import {
  Users,
  Building2,
  GraduationCap,
  Home,
  Plus,
  RefreshCw,
  Check,
  X,
  Ban,
  Receipt,
  CreditCard,
  UserPlus,
  Plane,
} from 'lucide-react';
import { adminService } from '@/services/adminService';
import { useToast } from '@/context/ToastContext';
import { Card } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import type {
  CorporateGroup,
  CorporateGroupDetail,
} from '@shopnojatra/api-client';

const STATUS_LABEL: Record<string, string> = {
  requested: 'Requested',
  manager_approved: 'Manager approved',
  agency_approved: 'Agency approved',
  confirmed: 'Confirmed',
  rejected: 'Rejected',
  cancelled: 'Cancelled',
};

const STATUS_VARIANT: Record<string, 'emerald' | 'rose' | 'amber' | 'blue' | 'slate'> = {
  requested: 'amber',
  manager_approved: 'blue',
  agency_approved: 'blue',
  confirmed: 'emerald',
  rejected: 'rose',
  cancelled: 'slate',
};

const GROUP_TYPE_ICON: Record<string, React.ElementType> = {
  office: Building2,
  school: GraduationCap,
  family: Home,
  other: Users,
};

const inputCls =
  'w-full px-3 py-2 rounded-lg bg-navy-950 border border-navy-800 text-sm text-slate-200 placeholder:text-slate-500';
const labelCls = 'block text-xs font-medium text-slate-400 mb-1';

export const CorporateGroupsView: React.FC = () => {
  const { addToast } = useToast();
  const [groups, setGroups] = useState<CorporateGroup[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<CorporateGroupDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [tab, setTab] = useState<'members' | 'bookings' | 'approvals' | 'billing'>('members');
  const [showCreate, setShowCreate] = useState(false);
  const [saving, setSaving] = useState(false);
  const [approvalNote, setApprovalNote] = useState('');

  const [createForm, setCreateForm] = useState({
    name: '',
    group_type: 'office',
    organisation_name: '',
    contact_name: '',
    contact_email: '',
    contact_phone: '',
    destination: '',
    start_date: '',
    end_date: '',
    expected_members: 10,
    notes: '',
  });
  const [memberForm, setMemberForm] = useState({
    full_name: '',
    age: '',
    role: 'member',
    passport_number: '',
    nid_number: '',
    meal_preference: '',
    special_needs: '',
    phone: '',
    email: '',
  });
  const [bookingForm, setBookingForm] = useState({
    product_type: 'hotel',
    product_name: '',
    provider_name: '',
    per_member_price_bdt: '',
  });
  const [paymentForm, setPaymentForm] = useState({
    amount_bdt: '',
    payment_method: 'bkash',
    paid_by_member_id: '',
    transaction_reference: '',
  });

  const loadGroups = useCallback(async () => {
    setLoading(true);
    try {
      const res = await adminService.listCorporateGroups({
        status: statusFilter || undefined,
        search: search || undefined,
        page: 1,
        page_size: 50,
      });
      setGroups(res.items);
      setTotal(res.total);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load corporate groups' });
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search, addToast]);

  useEffect(() => {
    loadGroups();
  }, [loadGroups]);

  const loadDetail = useCallback(
    async (groupId: string) => {
      setDetailLoading(true);
      try {
        const detail = await adminService.getCorporateGroup(groupId);
        setSelected(detail);
      } catch (err: any) {
        addToast({ type: 'error', title: err?.message || 'Failed to load group detail' });
      } finally {
        setDetailLoading(false);
      }
    },
    [addToast]
  );

  const refreshSelected = useCallback(async () => {
    if (selected) await loadDetail(selected.id);
  }, [selected, loadDetail]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const created = await adminService.createCorporateGroup({
        ...createForm,
        group_type: createForm.group_type as 'office' | 'school' | 'family' | 'other',
        expected_members: Number(createForm.expected_members) || 1,
      });
      addToast({ type: 'success', title: `Group "${created.name}" created` });
      setShowCreate(false);
      setCreateForm({ ...createForm, name: '', destination: '', start_date: '', end_date: '' });
      await loadGroups();
      await loadDetail(created.id);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to create group' });
    } finally {
      setSaving(false);
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSaving(true);
    try {
      await adminService.addCorporateGroupMember(selected.id, {
        ...memberForm,
        role: memberForm.role as 'member' | 'lead',
        age: memberForm.age ? Number(memberForm.age) : undefined,
      });
      addToast({ type: 'success', title: 'Member added' });
      setMemberForm({
        full_name: '',
        age: '',
        role: 'member',
        passport_number: '',
        nid_number: '',
        meal_preference: '',
        special_needs: '',
        phone: '',
        email: '',
      });
      await refreshSelected();
      await loadGroups();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to add member' });
    } finally {
      setSaving(false);
    }
  };

  const handleBooking = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSaving(true);
    try {
      await adminService.createCorporateGroupBooking(selected.id, {
        product_type: bookingForm.product_type as 'flight' | 'hotel' | 'package' | 'tour' | 'train',
        product_name: bookingForm.product_name,
        provider_name: bookingForm.provider_name || undefined,
        per_member_price_bdt: Number(bookingForm.per_member_price_bdt),
      });
      addToast({ type: 'success', title: 'Group booking created' });
      setBookingForm({ product_type: 'hotel', product_name: '', provider_name: '', per_member_price_bdt: '' });
      await refreshSelected();
      await loadGroups();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to create booking' });
    } finally {
      setSaving(false);
    }
  };

  const handleDecision = async (
    decision: 'approve_manager' | 'approve_agency' | 'confirm' | 'reject' | 'cancel'
  ) => {
    if (!selected) return;
    setSaving(true);
    try {
      const updated = await adminService.decideCorporateGroupApproval(selected.id, decision, approvalNote || undefined);
      setSelected(updated);
      setApprovalNote('');
      addToast({ type: 'success', title: `Status is now ${STATUS_LABEL[updated.status] || updated.status}` });
      await loadGroups();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Approval decision failed' });
    } finally {
      setSaving(false);
    }
  };

  const handlePayment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    setSaving(true);
    try {
      const amount = Number(paymentForm.amount_bdt);
      const activeMembers = (selected.members || []).filter((m) => m.is_active);
      const split: Record<string, number> = {};
      if (activeMembers.length > 0) {
        // Equal split across active members, largest-remainder in paisa.
        const totalPaisa = Math.round(amount * 100);
        const share = Math.floor(totalPaisa / activeMembers.length);
        let remainder = totalPaisa - share * activeMembers.length;
        activeMembers.forEach((m) => {
          const extra = remainder > 0 ? 1 : 0;
          remainder -= extra;
          split[m.id] = (share + extra) / 100;
        });
      }
      await adminService.recordCorporateGroupPayment(selected.id, {
        amount_bdt: amount,
        payment_method: paymentForm.payment_method,
        paid_by_member_id: paymentForm.paid_by_member_id || undefined,
        transaction_reference: paymentForm.transaction_reference || undefined,
        split_shares_bdt: split,
      });
      addToast({ type: 'success', title: 'Payment recorded' });
      setPaymentForm({ amount_bdt: '', payment_method: 'bkash', paid_by_member_id: '', transaction_reference: '' });
      await refreshSelected();
      await loadGroups();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to record payment' });
    } finally {
      setSaving(false);
    }
  };

  const invoice = selected?.invoices?.[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Group &amp; Corporate Travel</h2>
          <p className="text-xs text-slate-400">
            Office tours, school trips and large family groups — members, group bookings, approvals and one invoice.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          >
            <option value="">All statuses</option>
            {Object.keys(STATUS_LABEL).map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>
          <input
            type="search"
            aria-label="Search groups"
            placeholder="Search name or destination"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-slate-200"
          />
          <Button size="sm" variant="outline" onClick={loadGroups}>
            <RefreshCw className="w-3.5 h-3.5 mr-1" /> Refresh
          </Button>
          <Button size="sm" onClick={() => setShowCreate((v) => !v)}>
            <Plus className="w-3.5 h-3.5 mr-1" /> New group
          </Button>
        </div>
      </div>

      {showCreate && (
        <Card className="p-4">
          <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label htmlFor="cg-name" className={labelCls}>Group name</label>
              <input id="cg-name" required value={createForm.name} onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })} className={inputCls} placeholder="ABC Garments Annual Tour" />
            </div>
            <div>
              <label htmlFor="cg-type" className={labelCls}>Group type</label>
              <select id="cg-type" value={createForm.group_type} onChange={(e) => setCreateForm({ ...createForm, group_type: e.target.value })} className={inputCls}>
                <option value="office">Office</option>
                <option value="school">School</option>
                <option value="family">Family</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label htmlFor="cg-org" className={labelCls}>Organisation</label>
              <input id="cg-org" value={createForm.organisation_name} onChange={(e) => setCreateForm({ ...createForm, organisation_name: e.target.value })} className={inputCls} />
            </div>
            <div>
              <label htmlFor="cg-dest" className={labelCls}>Destination</label>
              <input id="cg-dest" required value={createForm.destination} onChange={(e) => setCreateForm({ ...createForm, destination: e.target.value })} className={inputCls} placeholder="Cox's Bazar" />
            </div>
            <div>
              <label htmlFor="cg-start" className={labelCls}>Start date</label>
              <input id="cg-start" type="date" required value={createForm.start_date} onChange={(e) => setCreateForm({ ...createForm, start_date: e.target.value })} className={inputCls} />
            </div>
            <div>
              <label htmlFor="cg-end" className={labelCls}>End date</label>
              <input id="cg-end" type="date" required value={createForm.end_date} onChange={(e) => setCreateForm({ ...createForm, end_date: e.target.value })} className={inputCls} />
            </div>
            <div>
              <label htmlFor="cg-members" className={labelCls}>Expected members</label>
              <input id="cg-members" type="number" min={1} max={500} value={createForm.expected_members} onChange={(e) => setCreateForm({ ...createForm, expected_members: Number(e.target.value) })} className={inputCls} />
            </div>
            <div>
              <label htmlFor="cg-contact" className={labelCls}>Contact name</label>
              <input id="cg-contact" value={createForm.contact_name} onChange={(e) => setCreateForm({ ...createForm, contact_name: e.target.value })} className={inputCls} />
            </div>
            <div>
              <label htmlFor="cg-email" className={labelCls}>Contact email</label>
              <input id="cg-email" type="email" value={createForm.contact_email} onChange={(e) => setCreateForm({ ...createForm, contact_email: e.target.value })} className={inputCls} />
            </div>
            <div className="md:col-span-3 flex justify-end gap-2">
              <Button type="button" size="sm" variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
              <Button type="submit" size="sm" disabled={saving}>{saving ? 'Saving…' : 'Create group'}</Button>
            </div>
          </form>
        </Card>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <Card className="p-4 lg:col-span-2">
          <h3 className="text-sm font-bold text-slate-100 mb-3">Groups ({total})</h3>
          {loading ? (
            <p className="text-xs text-slate-400">Loading groups…</p>
          ) : groups.length === 0 ? (
            <p className="text-xs text-slate-400">No groups yet. Create the first group above.</p>
          ) : (
            <ul className="space-y-2">
              {groups.map((g) => {
                const Icon = GROUP_TYPE_ICON[g.group_type] || Users;
                const active = selected?.id === g.id;
                return (
                  <li key={g.id}>
                    <button
                      type="button"
                      onClick={() => loadDetail(g.id)}
                      aria-pressed={active}
                      className={`w-full text-left rounded-lg border p-3 transition-colors ${
                        active ? 'border-emerald-600 bg-emerald-600/10' : 'border-navy-800 bg-navy-950 hover:border-navy-700'
                      }`}
                    >
                      <span className="flex items-center gap-2">
                        <Icon className="w-4 h-4 text-slate-300" />
                        <span className="text-sm font-semibold text-slate-100 truncate">{g.name}</span>
                      </span>
                      <span className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                        <span>{g.destination}</span>
                        <span>·</span>
                        <span>{g.start_date} → {g.end_date}</span>
                        <span>·</span>
                        <span>{g.members_count} members</span>
                      </span>
                      <span className="mt-2 flex items-center gap-2">
                        <Badge variant={STATUS_VARIANT[g.status] || 'slate'}>{STATUS_LABEL[g.status] || g.status}</Badge>
                        <span className="text-xs text-slate-400">৳{Number(g.total_booked_bdt || 0).toLocaleString()} booked</span>
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card className="p-4 lg:col-span-3">
          {!selected ? (
            <p className="text-xs text-slate-400">Select a group to see members, bookings, approvals and billing.</p>
          ) : detailLoading ? (
            <p className="text-xs text-slate-400">Loading group detail…</p>
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h3 className="text-base font-bold text-slate-100">{selected.name}</h3>
                  <p className="text-xs text-slate-400">
                    {selected.organisation_name || '—'} · {selected.destination} · {selected.start_date} → {selected.end_date} · {selected.members_count} / {selected.expected_members} members
                  </p>
                </div>
                <Badge variant={STATUS_VARIANT[selected.status] || 'slate'}>{STATUS_LABEL[selected.status] || selected.status}</Badge>
              </div>

              <div className="grid grid-cols-3 gap-3 text-center">
                <div className="rounded-lg bg-navy-950 border border-navy-800 p-3">
                  <p className="text-[11px] text-slate-400">Booked</p>
                  <p className="text-base font-bold text-slate-100">৳{Number(selected.total_booked_bdt || 0).toLocaleString()}</p>
                </div>
                <div className="rounded-lg bg-navy-950 border border-navy-800 p-3">
                  <p className="text-[11px] text-slate-400">Paid</p>
                  <p className="text-base font-bold text-emerald-400">৳{Number(selected.paid_bdt || 0).toLocaleString()}</p>
                </div>
                <div className="rounded-lg bg-navy-950 border border-navy-800 p-3">
                  <p className="text-[11px] text-slate-400">Balance</p>
                  <p className="text-base font-bold text-amber-400">৳{Number(selected.balance_bdt || 0).toLocaleString()}</p>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  aria-label="Approval note"
                  placeholder="Approval note (optional)"
                  value={approvalNote}
                  onChange={(e) => setApprovalNote(e.target.value)}
                  className="flex-1 min-w-[180px] px-2.5 py-1.5 rounded-lg bg-navy-950 border border-navy-800 text-xs text-slate-200"
                />
                <Button size="sm" variant="outline" disabled={saving || selected.status !== 'requested'} onClick={() => handleDecision('approve_manager')}>
                  <Check className="w-3.5 h-3.5 mr-1" /> Manager approve
                </Button>
                <Button size="sm" variant="outline" disabled={saving || selected.status !== 'manager_approved'} onClick={() => handleDecision('approve_agency')}>
                  <Check className="w-3.5 h-3.5 mr-1" /> Agency approve
                </Button>
                <Button size="sm" disabled={saving || selected.status !== 'agency_approved'} onClick={() => handleDecision('confirm')}>
                  <Check className="w-3.5 h-3.5 mr-1" /> Confirm
                </Button>
                <Button size="sm" variant="danger" disabled={saving || selected.status === 'confirmed' || selected.status === 'rejected' || selected.status === 'cancelled'} onClick={() => handleDecision('reject')}>
                  <X className="w-3.5 h-3.5 mr-1" /> Reject
                </Button>
                <Button size="sm" variant="outline" disabled={saving || selected.status === 'cancelled'} onClick={() => handleDecision('cancel')}>
                  <Ban className="w-3.5 h-3.5 mr-1" /> Cancel
                </Button>
              </div>

              <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Group detail sections">
                {(['members', 'bookings', 'approvals', 'billing'] as const).map((t) => (
                  <button
                    key={t}
                    type="button"
                    role="tab"
                    aria-selected={tab === t}
                    onClick={() => setTab(t)}
                    className={`px-3 py-1.5 rounded-lg text-xs font-medium capitalize ${
                      tab === t ? 'bg-emerald-600 text-white' : 'bg-navy-900 border border-navy-800 text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {t}
                  </button>
                ))}
              </div>

              {tab === 'members' && (
                <div className="space-y-3">
                  <form onSubmit={handleAddMember} className="grid grid-cols-1 md:grid-cols-3 gap-2">
                    <input aria-label="Member full name" required placeholder="Full name" value={memberForm.full_name} onChange={(e) => setMemberForm({ ...memberForm, full_name: e.target.value })} className={inputCls} />
                    <input aria-label="Member age" type="number" min={0} max={120} placeholder="Age" value={memberForm.age} onChange={(e) => setMemberForm({ ...memberForm, age: e.target.value })} className={inputCls} />
                    <input aria-label="Passport number" placeholder="Passport no." value={memberForm.passport_number} onChange={(e) => setMemberForm({ ...memberForm, passport_number: e.target.value })} className={inputCls} />
                    <input aria-label="NID number" placeholder="NID no." value={memberForm.nid_number} onChange={(e) => setMemberForm({ ...memberForm, nid_number: e.target.value })} className={inputCls} />
                    <input aria-label="Meal preference" placeholder="Meal preference" value={memberForm.meal_preference} onChange={(e) => setMemberForm({ ...memberForm, meal_preference: e.target.value })} className={inputCls} />
                    <input aria-label="Special needs" placeholder="Special needs" value={memberForm.special_needs} onChange={(e) => setMemberForm({ ...memberForm, special_needs: e.target.value })} className={inputCls} />
                    <div className="md:col-span-3 flex justify-end">
                      <Button type="submit" size="sm" disabled={saving}>
                        <UserPlus className="w-3.5 h-3.5 mr-1" /> Add member
                      </Button>
                    </div>
                  </form>
                  <ul className="space-y-2">
                    {(selected.members || []).filter((m) => m.is_active).map((m) => (
                      <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-navy-800 bg-navy-950 p-3 text-xs">
                        <span className="text-slate-100 font-medium">{m.full_name}{m.age ? ` · ${m.age} yrs` : ''}{m.role === 'lead' ? ' · Lead' : ''}</span>
                        <span className="text-slate-400">
                          {[m.passport_number ? `Passport ${m.passport_number}` : null, m.nid_number ? `NID ${m.nid_number}` : null, m.meal_preference, m.special_needs].filter(Boolean).join(' · ') || '—'}
                        </span>
                        <Button size="sm" variant="outline" disabled={saving} onClick={async () => { await adminService.removeCorporateGroupMember(selected.id, m.id); await refreshSelected(); await loadGroups(); }}>
                          Remove
                        </Button>
                      </li>
                    ))}
                    {(selected.members || []).filter((m) => m.is_active).length === 0 && (
                      <li className="text-xs text-slate-400">No active members yet.</li>
                    )}
                  </ul>
                </div>
              )}

              {tab === 'bookings' && (
                <div className="space-y-3">
                  <form onSubmit={handleBooking} className="grid grid-cols-1 md:grid-cols-4 gap-2">
                    <select aria-label="Product type" value={bookingForm.product_type} onChange={(e) => setBookingForm({ ...bookingForm, product_type: e.target.value })} className={inputCls}>
                      <option value="hotel">Hotel</option>
                      <option value="flight">Flight</option>
                      <option value="package">Package</option>
                      <option value="tour">Tour</option>
                      <option value="train">Train</option>
                    </select>
                    <input aria-label="Product name" required placeholder="Product name" value={bookingForm.product_name} onChange={(e) => setBookingForm({ ...bookingForm, product_name: e.target.value })} className={inputCls} />
                    <input aria-label="Provider name" placeholder="Provider" value={bookingForm.provider_name} onChange={(e) => setBookingForm({ ...bookingForm, provider_name: e.target.value })} className={inputCls} />
                    <input aria-label="Price per member in BDT" type="number" min={1} step="0.01" required placeholder="Price / member (BDT)" value={bookingForm.per_member_price_bdt} onChange={(e) => setBookingForm({ ...bookingForm, per_member_price_bdt: e.target.value })} className={inputCls} />
                    <div className="md:col-span-4 flex justify-end">
                      <Button type="submit" size="sm" disabled={saving || (selected.status !== 'agency_approved' && selected.status !== 'confirmed')}>
                        <Plane className="w-3.5 h-3.5 mr-1" /> Book for group
                      </Button>
                    </div>
                  </form>
                  <p className="text-[11px] text-slate-500">Bookings open after agency approval. Price is per member and total is calculated from active members.</p>
                  <ul className="space-y-2">
                    {(selected.bookings || []).map((b) => (
                      <li key={b.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-navy-800 bg-navy-950 p-3 text-xs">
                        <span className="text-slate-100 font-medium">{b.product_name} <span className="text-slate-400">({b.product_type})</span></span>
                        <span className="text-slate-400">{b.member_count} × ৳{Number(b.per_member_price_bdt).toLocaleString()} = ৳{Number(b.total_price_bdt).toLocaleString()} · {b.booking_reference}</span>
                        <Badge variant={b.status === 'confirmed' ? 'emerald' : 'slate'}>{b.status}</Badge>
                      </li>
                    ))}
                    {(selected.bookings || []).length === 0 && <li className="text-xs text-slate-400">No group bookings yet.</li>}
                  </ul>
                </div>
              )}

              {tab === 'approvals' && (
                <ol className="space-y-2">
                  {(selected.approvals || []).map((a) => (
                    <li key={a.id} className="rounded-lg border border-navy-800 bg-navy-950 p-3 text-xs">
                      <span className="font-medium text-slate-100">{a.decision}</span>
                      <span className="text-slate-400"> · {a.from_status} → {a.to_status} · {a.decided_by_name || 'Approver'} · {new Date(a.created_at).toLocaleString()}</span>
                      {a.note && <p className="mt-1 text-slate-400">{a.note}</p>}
                    </li>
                  ))}
                  {(selected.approvals || []).length === 0 && <li className="text-xs text-slate-400">No approval decisions yet.</li>}
                </ol>
              )}

              {tab === 'billing' && (
                <div className="space-y-3">
                  {invoice ? (
                    <Card className="p-4">
                      <p className="text-sm font-bold text-slate-100">Invoice {invoice.invoice_number}</p>
                      <p className="text-xs text-slate-400 mt-1">
                        Total ৳{Number(invoice.total_bdt).toLocaleString()} · Advance ৳{Number(invoice.advance_bdt).toLocaleString()} · Paid ৳{Number(invoice.paid_bdt).toLocaleString()} · Balance ৳{Number(invoice.balance_bdt).toLocaleString()} · Due {invoice.due_date || '—'}
                      </p>
                      <p className="mt-2"><Badge variant={invoice.status === 'paid' ? 'emerald' : invoice.status === 'partially_paid' ? 'amber' : 'slate'}>{invoice.status}</Badge></p>
                    </Card>
                  ) : (
                    <p className="text-xs text-slate-400">No invoice yet.</p>
                  )}
                  <form onSubmit={handlePayment} className="grid grid-cols-1 md:grid-cols-4 gap-2">
                    <input aria-label="Payment amount in BDT" type="number" min={0.01} step="0.01" required placeholder="Amount (BDT)" value={paymentForm.amount_bdt} onChange={(e) => setPaymentForm({ ...paymentForm, amount_bdt: e.target.value })} className={inputCls} />
                    <select aria-label="Payment method" value={paymentForm.payment_method} onChange={(e) => setPaymentForm({ ...paymentForm, payment_method: e.target.value })} className={inputCls}>
                      <option value="bkash">bKash</option>
                      <option value="nagad">Nagad</option>
                      <option value="rocket">Rocket</option>
                      <option value="bank">Bank</option>
                      <option value="card">Card</option>
                      <option value="cash">Cash</option>
                    </select>
                    <select aria-label="Paid by member" value={paymentForm.paid_by_member_id} onChange={(e) => setPaymentForm({ ...paymentForm, paid_by_member_id: e.target.value })} className={inputCls}>
                      <option value="">Paid by (optional)</option>
                      {(selected.members || []).filter((m) => m.is_active).map((m) => (
                        <option key={m.id} value={m.id}>{m.full_name}</option>
                      ))}
                    </select>
                    <input aria-label="Transaction reference" placeholder="Transaction ref." value={paymentForm.transaction_reference} onChange={(e) => setPaymentForm({ ...paymentForm, transaction_reference: e.target.value })} className={inputCls} />
                    <div className="md:col-span-4 flex justify-end">
                      <Button type="submit" size="sm" disabled={saving}>
                        <CreditCard className="w-3.5 h-3.5 mr-1" /> Record payment
                      </Button>
                    </div>
                  </form>
                  <p className="text-[11px] text-slate-500">Payments are split equally across active members by default.</p>
                  <ul className="space-y-2">
                    {(selected.payments || []).map((p) => (
                      <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-navy-800 bg-navy-950 p-3 text-xs">
                        <span className="text-slate-100 font-medium">৳{Number(p.amount_bdt).toLocaleString()} · {p.payment_method}</span>
                        <span className="text-slate-400">{p.transaction_reference || '—'} · {new Date(p.created_at).toLocaleString()}</span>
                        <Badge variant={p.status === 'completed' ? 'emerald' : 'slate'}>{p.status}</Badge>
                      </li>
                    ))}
                    {(selected.payments || []).length === 0 && <li className="text-xs text-slate-400">No payments recorded yet.</li>}
                  </ul>
                  <p className="flex items-center gap-1 text-[11px] text-slate-500"><Receipt className="w-3.5 h-3.5" /> Invoice number and totals are recomputed from bookings and payments on the server.</p>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
};
