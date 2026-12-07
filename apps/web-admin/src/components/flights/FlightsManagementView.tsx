import React, { useCallback, useEffect, useState } from 'react';
import {
  Plane,
  AlertTriangle,
  Ticket,
  Percent,
  Building,
  Plus,
  RefreshCw,
  CheckCircle2,
  Trash2,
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

export const FlightsManagementView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canManage = hasPermission('flights.manage');

  const [tab, setTab] = useState<'inventory' | 'airlines' | 'pricing' | 'pnr' | 'disruptions'>('inventory');
  const [loading, setLoading] = useState(true);
  const [analytics, setAnalytics] = useState<any>(null);
  const [flights, setFlights] = useState<any[]>([]);
  const [airlines, setAirlines] = useState<any[]>([]);
  const [airports, setAirports] = useState<any[]>([]);
  const [rules, setRules] = useState<any[]>([]);
  const [pnrs, setPnrs] = useState<any[]>([]);
  const [disruptions, setDisruptions] = useState<any[]>([]);
  const [search, setSearch] = useState('');

  // Modals
  const [airlineOpen, setAirlineOpen] = useState(false);
  const [airlineForm, setAirlineForm] = useState({ code: '', name: '', country: 'Bangladesh' });

  const [airportOpen, setAirportOpen] = useState(false);
  const [airportForm, setAirportForm] = useState({ code: '', name: '', city: '', country: 'Bangladesh' });

  const [flightOpen, setFlightOpen] = useState(false);
  const [flightForm, setFlightForm] = useState({
    flight_number: '',
    airline_id: '',
    origin_airport_id: '',
    destination_airport_id: '',
    departure_time: '',
    arrival_time: '',
    duration_minutes: '60',
    aircraft_type: 'Boeing 737-800',
    base_price: '4500',
    total_seats: '162',
  });

  const [disruptionOpen, setDisruptionOpen] = useState(false);
  const [disruptionForm, setDisruptionForm] = useState({
    flight_number: '',
    airline_code: 'BG',
    disruption_type: 'delay',
    severity: 'medium',
    delay_minutes: '45',
    reason: '',
    affected_passengers: '120',
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [anaRes, flRes, alRes, apRes, ruleRes, pnrRes, disRes] = await Promise.all([
        adminService.getFlightAnalytics(),
        adminService.listFlights({ search: search.trim() || undefined }),
        adminService.listAirlines(),
        adminService.listAirports(),
        adminService.listFlightPricingRules(),
        adminService.listFlightPnrs({ search: search.trim() || undefined }),
        adminService.listFlightDisruptions(),
      ]);
      setAnalytics(anaRes);
      setFlights(flRes);
      setAirlines(alRes);
      setAirports(apRes);
      setRules(ruleRes);
      setPnrs(pnrRes);
      setDisruptions(disRes);
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to load flight telemetry' });
    } finally {
      setLoading(false);
    }
  }, [search, addToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateAirline = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminService.createAirline(airlineForm);
      addToast({ type: 'success', title: 'Airline added' });
      setAirlineOpen(false);
      setAirlineForm({ code: '', name: '', country: 'Bangladesh' });
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to create airline' });
    }
  };

  const handleCreateAirport = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminService.createAirport(airportForm);
      addToast({ type: 'success', title: 'Airport hub added' });
      setAirportOpen(false);
      setAirportForm({ code: '', name: '', city: '', country: 'Bangladesh' });
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to add airport' });
    }
  };

  const handleCreateFlight = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminService.createFlight({
        ...flightForm,
        duration_minutes: Number(flightForm.duration_minutes),
        base_price: Number(flightForm.base_price),
        total_seats: Number(flightForm.total_seats),
      });
      addToast({ type: 'success', title: 'Flight schedule created' });
      setFlightOpen(false);
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to create flight' });
    }
  };

  const handleSaveRules = async () => {
    try {
      const saved = await adminService.saveFlightPricingRules(rules);
      setRules(saved);
      addToast({ type: 'success', title: 'Fare & markup rules saved' });
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to save pricing rules' });
    }
  };

  const handleCreateDisruption = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminService.createFlightDisruption({
        ...disruptionForm,
        delay_minutes: Number(disruptionForm.delay_minutes),
        affected_passengers: Number(disruptionForm.affected_passengers),
      });
      addToast({ type: 'success', title: 'Flight disruption alert logged' });
      setDisruptionOpen(false);
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'Failed to log disruption' });
    }
  };

  const handlePnrAction = async (pnrCode: string, action: 'issue' | 'reissue' | 'cancel') => {
    try {
      await adminService.executePnrAction(pnrCode, { action });
      addToast({ type: 'success', title: `PNR ${pnrCode} ${action} completed` });
      await loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: err?.message || 'PNR action failed' });
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-slate-100">Flight Operations, GDS & Disruptions</h2>
          <p className="text-sm text-slate-400">
            Manage airline partners, flight schedules, markup rules, PNR ticketing, and live disruption alerts.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {canManage && (
            <>
              <Button size="sm" variant="outline" onClick={() => setAirlineOpen(true)}>
                <Plus className="w-4 h-4 mr-1" /> Airline
              </Button>
              <Button size="sm" variant="outline" onClick={() => setAirportOpen(true)}>
                <Plus className="w-4 h-4 mr-1" /> Airport
              </Button>
              <Button size="sm" onClick={() => setFlightOpen(true)}>
                <Plus className="w-4 h-4 mr-1" /> Add Flight
              </Button>
            </>
          )}
          <Button size="sm" variant="outline" onClick={loadAll}>
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <StatCard
          title="Scheduled Flights"
          value={analytics?.scheduled_flights ?? 0}
          icon={<Plane className="w-5 h-5" />}
          highlightColor="blue"
          subtitle={`${analytics?.active_airlines ?? 0} active airlines`}
        />
        <StatCard
          title="Issued / Total PNRs"
          value={`${analytics?.ticketed_pnrs ?? 0} / ${analytics?.total_pnrs ?? 0}`}
          icon={<Ticket className="w-5 h-5" />}
          highlightColor="emerald"
          subtitle="GDS reservations tracked"
        />
        <StatCard
          title="GDS Revenue"
          value={`৳${Number(analytics?.gds_revenue_bdt || 0).toLocaleString()}`}
          icon={<Percent className="w-5 h-5" />}
          highlightColor="purple"
          subtitle="Confirmed & ticketed fares"
        />
        <StatCard
          title="Active Disruptions"
          value={analytics?.active_disruptions ?? 0}
          icon={<AlertTriangle className="w-5 h-5" />}
          highlightColor="amber"
          subtitle="Delays & cancellations"
        />
      </div>

      {/* Tabs + Search */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-2">
          {[
            { id: 'inventory', label: 'Flights Inventory' },
            { id: 'airlines', label: 'Airlines & Airports' },
            { id: 'pricing', label: 'Fare & Markup Rules' },
            { id: 'pnr', label: 'GDS PNR Queue' },
            { id: 'disruptions', label: 'Disruption Monitor' },
          ].map((item) => (
            <Button
              key={item.id}
              size="sm"
              variant={tab === item.id ? 'primary' : 'outline'}
              onClick={() => setTab(item.id as any)}
            >
              {item.label}
            </Button>
          ))}
        </div>
        <div className="w-64">
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search flight #, PNR, airline..."
          />
        </div>
      </div>

      {tab === 'inventory' && (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-navy-800 text-xs text-slate-400 uppercase">
                  <th className="p-3">Flight</th>
                  <th className="p-3">Route</th>
                  <th className="p-3">Departure</th>
                  <th className="p-3">Seats</th>
                  <th className="p-3">Base Fare</th>
                  <th className="p-3">Status</th>
                  <th className="p-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody>
                {flights.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="p-8 text-center text-slate-400">
                      No scheduled flights found. Add airlines/airports and create a flight schedule.
                    </td>
                  </tr>
                ) : (
                  flights.map((f) => (
                    <tr key={f.id} className="border-b border-navy-800/50">
                      <td className="p-3">
                        <div className="font-mono font-semibold text-slate-100">{f.flight_number}</div>
                        <div className="text-xs text-slate-400">{f.airline_name || f.airline_code} • {f.aircraft_type}</div>
                      </td>
                      <td className="p-3 font-mono text-slate-200">
                        {f.origin_code || '—'} → {f.destination_code || '—'}
                      </td>
                      <td className="p-3 text-xs text-slate-300">
                        {f.departure_time ? new Date(f.departure_time).toLocaleString() : '—'}
                      </td>
                      <td className="p-3 font-mono text-slate-300">
                        {f.available_seats} / {f.total_seats}
                      </td>
                      <td className="p-3 font-mono text-emerald-400">
                        ৳{Number(f.base_price || 0).toLocaleString()}
                      </td>
                      <td className="p-3">
                        <Badge variant={f.status === 'scheduled' ? 'emerald' : f.status === 'delayed' ? 'amber' : 'rose'} size="sm">
                          {f.status}
                        </Badge>
                      </td>
                      <td className="p-3 text-right">
                        {canManage && (
                          <Button
                            size="sm"
                            variant="danger"
                            onClick={async () => {
                              await adminService.deleteFlight(f.id);
                              addToast({ type: 'success', title: 'Flight deleted' });
                              await loadAll();
                            }}
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </Button>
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

      {tab === 'airlines' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <Card className="space-y-3">
            <h3 className="font-semibold text-slate-100 flex items-center gap-2">
              <Building className="w-4 h-4 text-emerald-400" /> Registered Airlines ({airlines.length})
            </h3>
            <div className="space-y-2">
              {airlines.map((a) => (
                <div key={a.id} className="flex items-center justify-between bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                  <div>
                    <span className="font-mono font-bold text-emerald-400 mr-2">{a.code}</span>
                    <span className="text-slate-100">{a.name}</span>
                    <div className="text-xs text-slate-400">{a.country}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={a.is_active ? 'emerald' : 'rose'} size="sm">
                      {a.is_active ? 'Active' : 'Suspended'}
                    </Badge>
                    {canManage && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={async () => {
                          await adminService.updateAirline(a.id, { is_active: !a.is_active });
                          await loadAll();
                        }}
                      >
                        Toggle
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card className="space-y-3">
            <h3 className="font-semibold text-slate-100">Configured Airports ({airports.length})</h3>
            <div className="space-y-2 max-h-96 overflow-y-auto">
              {airports.map((ap) => (
                <div key={ap.id} className="flex items-center justify-between bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                  <div>
                    <span className="font-mono font-bold text-blue-400 mr-2">{ap.code}</span>
                    <span className="text-slate-100">{ap.name}</span>
                    <div className="text-xs text-slate-400">{ap.city}, {ap.country}</div>
                  </div>
                  <Badge variant="slate" size="sm">{ap.timezone}</Badge>
                </div>
              ))}
            </div>
          </Card>
        </div>
      )}

      {tab === 'pricing' && (
        <Card className="space-y-4">
          <div className="flex justify-between items-center">
            <div>
              <h3 className="font-semibold text-slate-100">Airline Markup & Cancellation Fee Matrix</h3>
              <p className="text-xs text-slate-400">Priority-ordered fare rules applied across GDS and scheduled inventory.</p>
            </div>
            {canManage && (
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() =>
                    setRules((prev) => [
                      ...prev,
                      {
                        name: 'Domestic Standard Markup',
                        airline_code: '',
                        route_pattern: 'DAC-*',
                        cabin_class: 'economy',
                        markup_percent: 3.5,
                        fixed_fee_bdt: 250,
                        cancellation_fee_bdt: 750,
                        priority: prev.length * 10 + 10,
                        is_active: true,
                      },
                    ])
                  }
                >
                  <Plus className="w-3.5 h-3.5 mr-1" /> Add Rule
                </Button>
                <Button size="sm" onClick={handleSaveRules}>Save Rules</Button>
              </div>
            )}
          </div>
          <div className="space-y-2">
            {rules.map((r, idx) => (
              <div key={idx} className="grid grid-cols-1 md:grid-cols-6 gap-2 bg-navy-950 border border-navy-800 rounded-lg p-3 text-xs">
                <Input
                  value={r.name}
                  onChange={(e) => setRules((prev) => prev.map((x, i) => (i === idx ? { ...x, name: e.target.value } : x)))}
                  placeholder="Rule name"
                />
                <Input
                  value={r.airline_code || ''}
                  onChange={(e) => setRules((prev) => prev.map((x, i) => (i === idx ? { ...x, airline_code: e.target.value } : x)))}
                  placeholder="Airline (e.g. BG)"
                />
                <Input
                  value={r.route_pattern || ''}
                  onChange={(e) => setRules((prev) => prev.map((x, i) => (i === idx ? { ...x, route_pattern: e.target.value } : x)))}
                  placeholder="Route (DAC-CXB)"
                />
                <Input
                  type="number"
                  value={String(r.markup_percent)}
                  onChange={(e) => setRules((prev) => prev.map((x, i) => (i === idx ? { ...x, markup_percent: Number(e.target.value) } : x)))}
                  placeholder="Markup %"
                />
                <Input
                  type="number"
                  value={String(r.fixed_fee_bdt)}
                  onChange={(e) => setRules((prev) => prev.map((x, i) => (i === idx ? { ...x, fixed_fee_bdt: Number(e.target.value) } : x)))}
                  placeholder="Fixed Fee BDT"
                />
                <Input
                  type="number"
                  value={String(r.cancellation_fee_bdt)}
                  onChange={(e) => setRules((prev) => prev.map((x, i) => (i === idx ? { ...x, cancellation_fee_bdt: Number(e.target.value) } : x)))}
                  placeholder="Cancel Fee BDT"
                />
              </div>
            ))}
          </div>
        </Card>
      )}

      {tab === 'pnr' && (
        <Card className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-navy-800 text-xs text-slate-400 uppercase">
                  <th className="p-3">PNR / Ticket</th>
                  <th className="p-3">Flight & Route</th>
                  <th className="p-3">Provider</th>
                  <th className="p-3">Pax</th>
                  <th className="p-3">Status</th>
                  <th className="p-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody>
                {pnrs.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="p-8 text-center text-slate-400">No GDS PNR bookings recorded yet.</td>
                  </tr>
                ) : (
                  pnrs.map((p) => (
                    <tr key={p.id} className="border-b border-navy-800/50">
                      <td className="p-3">
                        <div className="font-mono font-bold text-emerald-400">{p.pnr_code}</div>
                        <div className="text-xs text-slate-400 font-mono">{p.ticket_number || 'Not ticketed'}</div>
                      </td>
                      <td className="p-3">
                        <div className="text-slate-100">{p.airline_code} {p.flight_number}</div>
                        <div className="text-xs text-slate-400">{p.origin_iata} → {p.destination_iata}</div>
                      </td>
                      <td className="p-3 uppercase text-xs text-slate-300">{p.gds_provider}</td>
                      <td className="p-3 text-slate-200">{p.passenger_count}</td>
                      <td className="p-3">
                        <Badge variant={p.pnr_status === 'ticketed' ? 'emerald' : p.pnr_status === 'cancelled' ? 'rose' : 'blue'} size="sm">
                          {p.pnr_status}
                        </Badge>
                      </td>
                      <td className="p-3 text-right">
                        {canManage && (
                          <div className="flex justify-end gap-1.5">
                            <Button size="sm" variant="outline" onClick={() => handlePnrAction(p.pnr_code, 'issue')}>Issue</Button>
                            <Button size="sm" variant="outline" onClick={() => handlePnrAction(p.pnr_code, 'reissue')}>Reissue</Button>
                            <Button size="sm" variant="danger" onClick={() => handlePnrAction(p.pnr_code, 'cancel')}>Cancel</Button>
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

      {tab === 'disruptions' && (
        <Card className="space-y-4">
          <div className="flex justify-between items-center">
            <h3 className="font-semibold text-slate-100">Live Schedule Disruptions & Alerts</h3>
            {canManage && (
              <Button size="sm" onClick={() => setDisruptionOpen(true)}>
                <AlertTriangle className="w-4 h-4 mr-1" /> Log Disruption
              </Button>
            )}
          </div>
          <div className="space-y-2">
            {disruptions.map((d) => (
              <div key={d.id} className="flex flex-wrap items-center justify-between gap-2 bg-navy-950 border border-navy-800 rounded-lg p-3 text-sm">
                <div>
                  <div className="font-semibold text-slate-100">
                    {d.airline_code} {d.flight_number} — <span className="uppercase">{d.disruption_type}</span> ({d.delay_minutes} min)
                  </div>
                  <div className="text-xs text-slate-400">{d.reason || 'Operational disruption'} • {d.affected_passengers} pax affected</div>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={d.status === 'active' ? 'amber' : 'emerald'} size="sm">{d.status}</Badge>
                  {canManage && d.status === 'active' && (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        await adminService.updateFlightDisruption(d.id, { status: 'resolved' });
                        addToast({ type: 'success', title: 'Disruption marked resolved' });
                        await loadAll();
                      }}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5 mr-1" /> Resolve
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Airline Modal */}
      <Modal isOpen={airlineOpen} onClose={() => setAirlineOpen(false)} title="Add Airline Partner">
        <form onSubmit={handleCreateAirline} className="space-y-3">
          <Input required value={airlineForm.code} onChange={(e) => setAirlineForm({ ...airlineForm, code: e.target.value })} placeholder="IATA Code (e.g. BG)" />
          <Input required value={airlineForm.name} onChange={(e) => setAirlineForm({ ...airlineForm, name: e.target.value })} placeholder="Airline Name" />
          <Input value={airlineForm.country} onChange={(e) => setAirlineForm({ ...airlineForm, country: e.target.value })} placeholder="Country" />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setAirlineOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Create Airline</Button>
          </div>
        </form>
      </Modal>

      {/* Airport Modal */}
      <Modal isOpen={airportOpen} onClose={() => setAirportOpen(false)} title="Add Airport Hub">
        <form onSubmit={handleCreateAirport} className="space-y-3">
          <Input required value={airportForm.code} onChange={(e) => setAirportForm({ ...airportForm, code: e.target.value })} placeholder="IATA Code (e.g. DAC)" />
          <Input required value={airportForm.name} onChange={(e) => setAirportForm({ ...airportForm, name: e.target.value })} placeholder="Airport Name" />
          <Input required value={airportForm.city} onChange={(e) => setAirportForm({ ...airportForm, city: e.target.value })} placeholder="City" />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setAirportOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Create Airport</Button>
          </div>
        </form>
      </Modal>

      {/* Flight Schedule Modal */}
      <Modal isOpen={flightOpen} onClose={() => setFlightOpen(false)} title="Schedule Flight">
        <form onSubmit={handleCreateFlight} className="space-y-3 text-sm">
          <Input required value={flightForm.flight_number} onChange={(e) => setFlightForm({ ...flightForm, flight_number: e.target.value })} placeholder="Flight Number (e.g. BG-147)" />
          <select required value={flightForm.airline_id} onChange={(e) => setFlightForm({ ...flightForm, airline_id: e.target.value })} className="w-full bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-slate-200">
            <option value="">Select Airline...</option>
            {airlines.map((a) => <option key={a.id} value={a.id}>{a.code} — {a.name}</option>)}
          </select>
          <div className="grid grid-cols-2 gap-2">
            <select required value={flightForm.origin_airport_id} onChange={(e) => setFlightForm({ ...flightForm, origin_airport_id: e.target.value })} className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-slate-200">
              <option value="">Origin...</option>
              {airports.map((ap) => <option key={ap.id} value={ap.id}>{ap.code} — {ap.city}</option>)}
            </select>
            <select required value={flightForm.destination_airport_id} onChange={(e) => setFlightForm({ ...flightForm, destination_airport_id: e.target.value })} className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-2 text-slate-200">
              <option value="">Destination...</option>
              {airports.map((ap) => <option key={ap.id} value={ap.id}>{ap.code} — {ap.city}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Input type="datetime-local" required value={flightForm.departure_time} onChange={(e) => setFlightForm({ ...flightForm, departure_time: e.target.value })} />
            <Input type="datetime-local" required value={flightForm.arrival_time} onChange={(e) => setFlightForm({ ...flightForm, arrival_time: e.target.value })} />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <Input type="number" value={flightForm.duration_minutes} onChange={(e) => setFlightForm({ ...flightForm, duration_minutes: e.target.value })} placeholder="Minutes" />
            <Input type="number" value={flightForm.base_price} onChange={(e) => setFlightForm({ ...flightForm, base_price: e.target.value })} placeholder="Base Fare BDT" />
            <Input type="number" value={flightForm.total_seats} onChange={(e) => setFlightForm({ ...flightForm, total_seats: e.target.value })} placeholder="Seats" />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setFlightOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Create Flight</Button>
          </div>
        </form>
      </Modal>

      {/* Disruption Modal */}
      <Modal isOpen={disruptionOpen} onClose={() => setDisruptionOpen(false)} title="Log Flight Disruption Alert">
        <form onSubmit={handleCreateDisruption} className="space-y-3 text-sm">
          <div className="grid grid-cols-2 gap-2">
            <Input required value={disruptionForm.airline_code} onChange={(e) => setDisruptionForm({ ...disruptionForm, airline_code: e.target.value })} placeholder="Airline Code (BG)" />
            <Input required value={disruptionForm.flight_number} onChange={(e) => setDisruptionForm({ ...disruptionForm, flight_number: e.target.value })} placeholder="Flight # (BG-433)" />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <select value={disruptionForm.disruption_type} onChange={(e) => setDisruptionForm({ ...disruptionForm, disruption_type: e.target.value })} className="bg-navy-950 border border-navy-800 rounded-lg px-2 py-2 text-slate-200">
              <option value="delay">Delay</option>
              <option value="cancellation">Cancellation</option>
              <option value="gate_change">Gate Change</option>
              <option value="diversion">Diversion</option>
            </select>
            <select value={disruptionForm.severity} onChange={(e) => setDisruptionForm({ ...disruptionForm, severity: e.target.value })} className="bg-navy-950 border border-navy-800 rounded-lg px-2 py-2 text-slate-200">
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="critical">Critical</option>
            </select>
            <Input type="number" value={disruptionForm.delay_minutes} onChange={(e) => setDisruptionForm({ ...disruptionForm, delay_minutes: e.target.value })} placeholder="Delay mins" />
          </div>
          <Input value={disruptionForm.reason} onChange={(e) => setDisruptionForm({ ...disruptionForm, reason: e.target.value })} placeholder="Operational reason..." />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setDisruptionOpen(false)}>Cancel</Button>
            <Button type="submit" size="sm">Log Alert</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
