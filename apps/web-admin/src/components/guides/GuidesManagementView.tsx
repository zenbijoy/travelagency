import React, { useCallback, useEffect, useState } from 'react';
import {
  Compass,
  ShieldAlert,
  UserCheck,
  CalendarCheck,
  Plus,
  RefreshCw,
  CheckCircle2,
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

export const GuidesManagementView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canManage = hasPermission('marketplace.verify');

  const [tab, setTab] = useState<'guides' | 'bookings' | 'sos'>('guides');
  const [loading, setLoading] = useState(true);
  const [analytics, setAnalytics] = useState<any>(null);
  const [guides, setGuides] = useState<any[]>([]);
  const [bookings, setBookings] = useState<any[]>([]);
  const [sosAlerts, setSosAlerts] = useState<any[]>([]);
  const [search, setSearch] = useState('');

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    full_name: '',
    phone: '',
    email: '',
    provider_category: 'local_guide',
    primary_destination: "Cox's Bazar",
    daily_rate: '1800',
    hourly_rate: '300',
    experience_years: '3',
  });

  const [detailGuide, setDetailGuide] = useState<any | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [ana, list, bk, sos] = await Promise.all([
        adminService.getGuideAnalytics(),
        adminService.listGuides({ search: search.trim() || undefined }),
        adminService.listGuideBookings(),
        adminService.listGuideSosAlerts(),
      ]);
      setAnalytics(ana);
      setGuides(list);
      setBookings(bk);
      setSosAlerts(sos);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load local guides' });
    } finally {
      setLoading(false);
    }
  }, [search, addToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminService.createGuide({
        ...form,
        daily_rate: Number(form.daily_rate),
        hourly_rate: Number(form.hourly_rate),
        experience_years: Number(form.experience_years),
      });
      addToast({ type: 'success', title: 'Local guide onboarded' });
      setCreateOpen(false);
      setForm({
        full_name: '',
        phone: '',
        email: '',
        provider_category: 'local_guide',
        primary_destination: "Cox's Bazar",
        daily_rate: '1800',
        hourly_rate: '300',
        experience_years: '3',
      });
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to register guide' });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Local Guides, Boatmen & Live SOS Console</h2>
          <p className="text-sm text-slate-400">
            Verify local guides, manage rates and availability, oversee bookings, and respond to live trip SOS alerts.
          </p>
        </div>
        <div className="flex gap-2">
          {canManage && (
            <Button size="sm" onClick={() => setCreateOpen(true)}>
              <Plus className="w-4 h-4 mr-1" /> Register Guide
            </Button>
          )}
          <Button size="sm" variant="outline" onClick={loadAll}>
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          title="Verified Guides"
          value={`${analytics?.verified_guides ?? 0} / ${analytics?.total_guides ?? 0}`}
          icon={<UserCheck className="w-5 h-5" />}
          highlightColor="emerald"
          subtitle={`${analytics?.pending_guides ?? 0} pending KYC`}
        />
        <StatCard
          title="Guide Bookings"
          value={analytics?.total_bookings ?? 0}
          icon={<CalendarCheck className="w-5 h-5" />}
          highlightColor="blue"
          subtitle="Marketplace reservations"
        />
        <StatCard
          title="Guide Revenue"
          value={`৳${Number(analytics?.guide_revenue_bdt || 0).toLocaleString()}`}
          icon={<Compass className="w-5 h-5" />}
          highlightColor="purple"
          subtitle="Gross local guide GMV"
        />
        <StatCard
          title="Active SOS Alerts"
          value={analytics?.active_sos_alerts ?? 0}
          icon={<ShieldAlert className="w-5 h-5" />}
          highlightColor="amber"
          subtitle="Emergency trip dispatches"
        />
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          {[
            { id: 'guides', label: 'Guides Directory' },
            { id: 'bookings', label: 'Guide Bookings' },
            { id: 'sos', label: `Live SOS (${sosAlerts.filter((s) => s.status === 'active').length})` },
          ].map((item) => (
            <Button key={item.id} size="sm" variant={tab === item.id ? 'primary' : 'outline'} onClick={() => setTab(item.id as any)}>
              {item.label}
            </Button>
          ))}
        </div>
        <div className="w-64">
          <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search guide, phone, destination..." />
        </div>
      </div>

      {tab === 'guides' && (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-navy-800 text-xs text-slate-400 uppercase">
                  <th className="p-3">Guide / Provider</th>
                  <th className="p-3">Category & Destination</th>
                  <th className="p-3">Rates (BDT)</th>
                  <th className="p-3">Rating & Trips</th>
                  <th className="p-3">Verification</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {guides.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="p-8 text-center text-slate-400">No guides registered yet.</td>
                  </tr>
                ) : (
                  guides.map((g) => (
                    <tr key={g.id} className="border-b border-navy-800/50">
                      <td className="p-3">
                        <div className="font-semibold text-slate-100">{g.full_name}</div>
                        <div className="text-xs text-slate-400">{g.phone} • {g.languages?.join(', ')}</div>
                      </td>
                      <td className="p-3">
                        <Badge variant="blue" size="sm">{g.provider_category}</Badge>
                        <div className="text-xs text-slate-300 mt-1">{g.primary_destination}</div>
                      </td>
                      <td className="p-3 font-mono text-xs text-slate-200">
                        ৳{Number(g.daily_rate).toLocaleString()}/day • ৳{Number(g.hourly_rate).toLocaleString()}/hr
                      </td>
                      <td className="p-3 text-xs text-slate-300">
                        ★ {Number(g.rating).toFixed(1)} ({g.reviews_count}) • {g.total_trips} trips
                      </td>
                      <td className="p-3">
                        <Badge variant={g.verification_status === 'verified' ? 'emerald' : g.verification_status === 'pending' ? 'amber' : 'rose'} size="sm">
                          {g.verification_status}
                        </Badge>
                      </td>
                      <td className="p-3 text-right">
                        <div className="flex justify-end gap-1.5">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={async () => setDetailGuide(await adminService.getGuideDetail(g.id))}
                          >
                            <Eye className="w-3.5 h-3.5 mr-1" /> Profile
                          </Button>
                          {canManage && g.verification_status !== 'verified' && (
                            <Button
                              size="sm"
                              onClick={async () => {
                                await adminService.updateGuide(g.id, { verification_status: 'verified' });
                                addToast({ type: 'success', title: 'Guide verified' });
                                await loadAll();
                              }}
                            >
                              Verify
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
        </Card>
      )}

      {tab === 'bookings' && (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-navy-800 text-xs text-slate-400 uppercase">
                  <th className="p-3">Reference</th>
                  <th className="p-3">Guide</th>
                  <th className="p-3">Tour Date & Guests</th>
                  <th className="p-3">Amount</th>
                  <th className="p-3">Status</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {bookings.length === 0 ? (
                  <tr><td colSpan={6} className="p-8 text-center text-slate-400">No guide marketplace bookings found.</td></tr>
                ) : (
                  bookings.map((b) => (
                    <tr key={b.id} className="border-b border-navy-800/50">
                      <td className="p-3 font-mono text-emerald-400">{b.booking_reference}</td>
                      <td className="p-3 text-slate-200">{b.provider_name}</td>
                      <td className="p-3 text-xs text-slate-300">{b.tour_date} • {b.number_of_guests} pax</td>
                      <td className="p-3 font-mono text-slate-200">৳{Number(b.total_price).toLocaleString()}</td>
                      <td className="p-3"><Badge variant="blue" size="sm">{b.status}</Badge></td>
                      <td className="p-3 text-right">
                        {canManage && (
                          <div className="flex justify-end gap-1.5">
                            <Button size="sm" variant="outline" onClick={async () => { await adminService.updateGuideBookingStatus(b.id, 'confirm'); await loadAll(); }}>Confirm</Button>
                            <Button size="sm" variant="outline" onClick={async () => { await adminService.updateGuideBookingStatus(b.id, 'complete'); await loadAll(); }}>Complete</Button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {tab === 'sos' && (
        <Card className="space-y-3">
          <h3 className="font-semibold text-slate-100">Emergency SOS Feed (Trip Sessions)</h3>
          {sosAlerts.length === 0 ? (
            <p className="text-sm text-slate-400">No active or historical SOS emergency alerts.</p>
          ) : (
            sosAlerts.map((s) => (
              <div key={s.id} className="flex flex-wrap items-center justify-between gap-3 bg-navy-950 border border-rose-500/30 rounded-lg p-3 text-sm">
                <div>
                  <div className="font-semibold text-rose-300">{s.provider_name} ({s.provider_phone || 'No phone'}) — {s.event_type}</div>
                  <div className="text-xs text-slate-400">
                    GPS: {s.latitude}, {s.longitude} • {s.address_context || 'Field location'} • Status: {s.status}
                  </div>
                </div>
                {canManage && s.status !== 'resolved' && (
                  <div className="flex gap-2">
                    <Button size="sm" variant="outline" onClick={async () => { await adminService.handleGuideSosAlert(s.id, 'acknowledge'); await loadAll(); }}>
                      Acknowledge
                    </Button>
                    <Button size="sm" onClick={async () => { await adminService.handleGuideSosAlert(s.id, 'resolve'); await loadAll(); }}>
                      <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Resolve
                    </Button>
                  </div>
                )}
              </div>
            ))
          )}
        </Card>
      )}

      <Modal isOpen={createOpen} onClose={() => setCreateOpen(false)} title="Onboard Local Guide / Boatman">
        <form onSubmit={handleCreate} className="space-y-3 text-sm">
          <Input required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="Full Name" />
          <div className="grid grid-cols-2 gap-2">
            <Input required value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} placeholder="Phone (+8801...)" />
            <Input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="Email (optional)" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <select value={form.provider_category} onChange={(e) => setForm({ ...form, provider_category: e.target.value })} className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-slate-200">
              <option value="local_guide">Local Guide</option>
              <option value="boatman">Boatman</option>
              <option value="translator">Translator</option>
              <option value="tour_escort">Tour Escort</option>
            </select>
            <Input required value={form.primary_destination} onChange={(e) => setForm({ ...form, primary_destination: e.target.value })} placeholder="Primary Destination" />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Input type="number" value={form.daily_rate} onChange={(e) => setForm({ ...form, daily_rate: e.target.value })} placeholder="Daily Rate BDT" />
            <Input type="number" value={form.hourly_rate} onChange={(e) => setForm({ ...form, hourly_rate: e.target.value })} placeholder="Hourly Rate BDT" />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Register Guide</Button>
          </div>
        </form>
      </Modal>

      <Modal isOpen={!!detailGuide} onClose={() => setDetailGuide(null)} title={detailGuide?.full_name || 'Guide Profile'} maxWidth="2xl">
        {detailGuide && (
          <div className="space-y-3 text-sm">
            <div className="text-slate-300">{detailGuide.primary_destination} • {detailGuide.phone}</div>
            <div className="text-xs text-slate-400">Documents ({detailGuide.documents?.length || 0}), Services ({detailGuide.services?.length || 0})</div>
            <div className="flex gap-2">
              <Badge variant={detailGuide.nid_verified ? 'emerald' : 'slate'}>NID {detailGuide.nid_verified ? 'Verified' : 'Unverified'}</Badge>
              <Badge variant={detailGuide.police_clearance_verified ? 'emerald' : 'slate'}>Police Clearance</Badge>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
};
