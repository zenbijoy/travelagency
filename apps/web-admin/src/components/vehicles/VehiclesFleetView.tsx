import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Car,
  Plus,
  Search,
  Radio,
  AlertTriangle,
  ShieldAlert,
  FileCheck2,
  CalendarClock,
  Wrench,
  DollarSign,
  Navigation,
  Users,
  Trash2,
  Send,
  BookmarkCheck,
} from 'lucide-react';
import type {
  AdminFleetDriver,
  AdminFleetVehicle,
  AdminVehicleBooking,
  AdminVehicleDocument,
  AdminVehicleMaintenanceLog,
  AdminVehiclePricingRule,
  FleetVehicleType,
} from '@shopnojatra/api-client';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';

const VEHICLE_TYPES: FleetVehicleType[] = ['car', 'microbus', 'bus', 'suv', 'jeep', 'boat', 'motorcycle'];
const SERVICE_MODES = ['airport', 'city', 'intercity', 'rental'] as const;

const BD_HUBS = [
  { name: 'Dhaka', lat: 23.8103, lng: 90.4125 },
  { name: 'Sylhet', lat: 24.8949, lng: 91.8687 },
  { name: 'Chattogram', lat: 22.3569, lng: 91.7832 },
  { name: "Cox's Bazar", lat: 21.4272, lng: 92.0058 },
  { name: 'Sajek', lat: 23.3818, lng: 92.2939 },
  { name: 'Khulna', lat: 22.8456, lng: 89.5403 },
];

export const VehiclesFleetView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canManage = hasPermission('vehicles.manage') || hasPermission('vehicles.edit');

  const [activeTab, setActiveTab] = useState<
    'live_map' | 'fleet' | 'drivers' | 'documents' | 'availability' | 'bookings_pricing' | 'maintenance'
  >('live_map');

  const [vehicles, setVehicles] = useState<AdminFleetVehicle[]>([]);
  const [drivers, setDrivers] = useState<AdminFleetDriver[]>([]);
  const [bookings, setBookings] = useState<AdminVehicleBooking[]>([]);
  const [pricingRules, setPricingRules] = useState<AdminVehiclePricingRule[]>([]);
  const [selectedVehicleId, setSelectedVehicleId] = useState<string>('');
  const [vehicleDocs, setVehicleDocs] = useState<AdminVehicleDocument[]>([]);
  const [maintenanceLogs, setMaintenanceLogs] = useState<AdminVehicleMaintenanceLog[]>([]);

  // Live Fleet Map / WebSocket telemetry state
  const [liveVehicles, setLiveVehicles] = useState<AdminFleetVehicle[]>([]);
  const [wsConnected, setWsConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const [pingLat, setPingLat] = useState('23.8220');
  const [pingLng, setPingLng] = useState('90.4250');
  const [pingSpeed, setPingSpeed] = useState('52');
  const [pingSos, setPingSos] = useState(false);

  // Filters
  const [typeFilter, setTypeFilter] = useState('all');
  const [search, setSearch] = useState('');

  // Create Vehicle Modal
  const [vehicleModalOpen, setVehicleModalOpen] = useState(false);
  const [vType, setVType] = useState<FleetVehicleType>('suv');
  const [vModel, setVModel] = useState('Toyota Noah Hybrid');
  const [vPlate, setVPlate] = useState('');
  const [vReg, setVReg] = useState('');
  const [vSeats, setVSeats] = useState('7');
  const [vHub, setVHub] = useState('Dhaka');
  const [vDriverId, setVDriverId] = useState('');
  const [vDailyRate, setVDailyRate] = useState('5500');

  // Create Driver Modal
  const [driverModalOpen, setDriverModalOpen] = useState(false);
  const [dName, setDName] = useState('');
  const [dPhone, setDPhone] = useState('');
  const [dLicense, setDLicense] = useState('');
  const [dExpiry, setDExpiry] = useState('');
  const [dHub, setDHub] = useState('Dhaka');

  // Add Document State
  const [docType, setDocType] = useState<'registration' | 'fitness' | 'insurance' | 'tax_token' | 'route_permit'>('fitness');
  const [docNum, setDocNum] = useState('');
  const [docExpiry, setDocExpiry] = useState('');

  // Availability & Conflict Checker State
  const [availStart, setAvailStart] = useState('');
  const [availEnd, setAvailEnd] = useState('');
  const [availResult, setAvailResult] = useState<{ is_available: boolean; conflicts: any[]; slots: any[] } | null>(null);

  // Booking Create State
  const [bkMode, setBkMode] = useState<'airport' | 'city' | 'intercity' | 'rental'>('airport');
  const [bkCustomer, setBkCustomer] = useState('');
  const [bkPhone, setBkPhone] = useState('');
  const [bkPickupLoc, setBkPickupLoc] = useState('Hazrat Shahjalal Airport (DAC)');
  const [bkDropoffLoc, setBkDropoffLoc] = useState('Gulshan 2, Dhaka');
  const [bkStart, setBkStart] = useState('');
  const [bkEnd, setBkEnd] = useState('');
  const [bkDriverId, setBkDriverId] = useState('');

  // Maintenance Create State
  const [mType, setMType] = useState<'service' | 'fuel' | 'repair' | 'accident' | 'downtime'>('service');
  const [mTitle, setMTitle] = useState('');
  const [mCost, setMCost] = useState('2500');
  const [mOdometer, setMOdometer] = useState('');
  const [mDowntime, setMDowntime] = useState('4');

  const loadAll = useCallback(async () => {
    try {
      const [vRows, dRows, bRows, pRows, live] = await Promise.all([
        adminService.listVehicles({
          vehicle_type: typeFilter !== 'all' ? typeFilter : undefined,
          search: search || undefined,
        }),
        adminService.listDrivers(),
        adminService.listVehicleBookings(),
        adminService.getVehiclePricing(),
        adminService.getLiveFleetTelemetry(),
      ]);
      setVehicles(vRows);
      setDrivers(dRows);
      setBookings(bRows);
      setPricingRules(pRows);
      setLiveVehicles(live.vehicles || vRows);
      if (!selectedVehicleId && vRows.length > 0) {
        setSelectedVehicleId(vRows[0].id);
      }
    } catch (err: any) {
      addToast({ type: 'error', title: 'Fleet Load Error', message: err.message });
    }
  }, [typeFilter, search, selectedVehicleId, addToast]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Connect WebSocket /ws/fleet/live when viewing Live Map
  useEffect(() => {
    let ws: WebSocket | null = null;
    try {
      ws = new WebSocket(adminService.getFleetWebSocketUrl());
      wsRef.current = ws;
      ws.onopen = () => setWsConnected(true);
      ws.onclose = () => setWsConnected(false);
      ws.onerror = () => setWsConnected(false);
      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.vehicle_id && typeof msg.latitude === 'number' && typeof msg.longitude === 'number') {
            setLiveVehicles((prev) =>
              prev.map((v) =>
                v.id === msg.vehicle_id
                  ? {
                      ...v,
                      display_lat: msg.latitude,
                      display_lng: msg.longitude,
                      current_lat: msg.latitude,
                      current_lng: msg.longitude,
                      current_speed_kmh: Number(msg.speed_kmh ?? v.current_speed_kmh),
                      heading: Number(msg.heading ?? v.heading),
                      geofence_alert: Boolean(msg.geofence_alert),
                      sos_active: Boolean(msg.sos_active),
                      last_ping_at: msg.server_time || new Date().toISOString(),
                    }
                  : v
              )
            );
            if (msg.sos_active) {
              addToast({ type: 'error', title: 'SOS ALERT', message: `${msg.plate_number || msg.vehicle_id} triggered SOS!` });
            } else if (msg.geofence_alert) {
              addToast({ type: 'info', title: 'Geofence Breach', message: `${msg.plate_number || msg.vehicle_id} exited corridor` });
            }
          }
        } catch {
          // ignore non-json pong
        }
      };
    } catch {
      setWsConnected(false);
    }
    return () => {
      if (ws) ws.close();
    };
  }, [addToast]);

  useEffect(() => {
    if (!selectedVehicleId) return;
    adminService
      .getVehicleDocuments(selectedVehicleId)
      .then((res) => setVehicleDocs(res.documents))
      .catch(() => {});
    adminService
      .listVehicleMaintenance(selectedVehicleId)
      .then((res) => setMaintenanceLogs(res))
      .catch(() => {});
    adminService
      .checkVehicleAvailability(selectedVehicleId)
      .then((res) => setAvailResult(res))
      .catch(() => {});
  }, [selectedVehicleId]);

  const selectedVehicle = vehicles.find((v) => v.id === selectedVehicleId) || liveVehicles.find((v) => v.id === selectedVehicleId);

  const toSvgXY = (lat: number, lng: number) => {
    const x = ((lng - 88.0) / (92.7 - 88.0)) * 560 + 20;
    const y = 340 - ((lat - 20.5) / (26.7 - 20.5)) * 310;
    return { x: Math.max(18, Math.min(582, x)), y: Math.max(18, Math.min(342, y)) };
  };

  const handleSendGpsPing = async () => {
    if (!selectedVehicleId) return;
    try {
      await adminService.sendVehicleTelemetryPing(selectedVehicleId, {
        latitude: Number(pingLat),
        longitude: Number(pingLng),
        speed_kmh: Number(pingSpeed) || 0,
        heading: 45,
        sos_triggered: pingSos,
      });
      addToast({ type: 'success', title: 'Telemetry Ping Broadcast' });
      const live = await adminService.getLiveFleetTelemetry();
      setLiveVehicles(live.vehicles);
    } catch (err: any) {
      addToast({ type: 'error', title: 'Ping Failed', message: err.message });
    }
  };

  const handleCreateVehicle = async () => {
    if (!vPlate.trim() || !vReg.trim()) {
      addToast({ type: 'error', title: 'Validation', message: 'Plate Number and Registration Number required.' });
      return;
    }
    try {
      await adminService.createVehicle({
        vehicle_type: vType,
        make_model: vModel,
        plate_number: vPlate.trim(),
        registration_number: vReg.trim(),
        seat_capacity: Number(vSeats) || 4,
        home_hub: vHub,
        driver_id: vDriverId || null,
        base_daily_rate_bdt: Number(vDailyRate) || 3500,
      });
      setVehicleModalOpen(false);
      setVPlate('');
      setVReg('');
      addToast({ type: 'success', title: 'Vehicle Registered' });
      loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: 'Failed', message: err.message });
    }
  };

  const handleCreateDriver = async () => {
    if (!dName.trim() || !dPhone.trim() || !dLicense.trim() || !dExpiry) {
      addToast({ type: 'error', title: 'Validation', message: 'All driver license fields are required.' });
      return;
    }
    try {
      await adminService.createDriver({
        full_name: dName.trim(),
        phone: dPhone.trim(),
        license_number: dLicense.trim(),
        license_expiry: dExpiry,
        home_city: dHub,
      });
      setDriverModalOpen(false);
      setDName('');
      setDPhone('');
      setDLicense('');
      addToast({ type: 'success', title: 'Driver Onboarded' });
      loadAll();
    } catch (err: any) {
      addToast({ type: 'error', title: 'Failed', message: err.message });
    }
  };

  const sosCount = liveVehicles.filter((v) => v.sos_active).length;
  const geofenceCount = liveVehicles.filter((v) => v.geofence_alert).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-100 flex items-center gap-2">
            <Car className="w-5 h-5 text-emerald-400" />
            Vehicles Fleet, Drivers & Live Spatial GPS Tracking
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Live Fleet WebSocket Map, Compliance Expiry Alerts, Conflict-Free Availability, Charters & Maintenance
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant={wsConnected ? 'emerald' : 'amber'}>
            <Radio className="w-3 h-3 mr-1 inline" />
            {wsConnected ? 'WS /ws/fleet/live Connected' : 'REST Telemetry Sync'}
          </Badge>
          {canManage && (
            <>
              <Button size="sm" variant="ghost" onClick={() => setDriverModalOpen(true)}>
                <Plus className="w-4 h-4 mr-1" /> Add Driver
              </Button>
              <Button size="sm" onClick={() => setVehicleModalOpen(true)}>
                <Plus className="w-4 h-4 mr-1" /> Add Vehicle
              </Button>
            </>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-navy-800 pb-3">
        {[
          { id: 'live_map', label: 'Live Fleet Map', icon: Navigation },
          { id: 'fleet', label: `Vehicles (${vehicles.length})`, icon: Car },
          { id: 'drivers', label: `Drivers (${drivers.length})`, icon: Users },
          { id: 'documents', label: 'Documents & Expiry', icon: FileCheck2 },
          { id: 'availability', label: 'Availability & Conflicts', icon: CalendarClock },
          { id: 'bookings_pricing', label: 'Bookings & Pricing', icon: DollarSign },
          { id: 'maintenance', label: 'Maintenance & Downtime', icon: Wrench },
        ].map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                activeTab === tab.id
                  ? 'bg-emerald-600 text-white'
                  : 'bg-navy-900 text-slate-300 border border-navy-800 hover:bg-navy-800'
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {tab.label}
            </button>
          );
        })}
      </div>

      {/* Vehicle Selector Strip for Vehicle-Scoped Sub-Tabs */}
      {(['live_map', 'documents', 'availability', 'maintenance'] as const).includes(activeTab as any) && vehicles.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 bg-navy-900 border border-navy-800 rounded-xl p-3 text-xs">
          <span className="text-slate-400 font-semibold">Active Vehicle Focus:</span>
          <select
            value={selectedVehicleId}
            onChange={(e) => setSelectedVehicleId(e.target.value)}
            className="bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
          >
            {vehicles.map((v) => (
              <option key={v.id} value={v.id}>
                {v.plate_number} — {v.make_model} ({v.vehicle_type}, {v.home_hub})
              </option>
            ))}
          </select>
          {sosCount > 0 && (
            <Badge variant="rose">
              <ShieldAlert className="w-3 h-3 mr-1 inline" /> {sosCount} SOS Alert(s)
            </Badge>
          )}
          {geofenceCount > 0 && (
            <Badge variant="amber">
              <AlertTriangle className="w-3 h-3 mr-1 inline" /> {geofenceCount} Geofence Alert(s)
            </Badge>
          )}
        </div>
      )}

      {/* TAB 1: LIVE FLEET MAP (Spatial-Engine + WebSocket) */}
      {activeTab === 'live_map' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-100">Bangladesh Live Fleet Map (Spatial-Engine & /ws/fleet/live)</h2>
              <span className="text-[11px] text-slate-400">{liveVehicles.length} Tracked Units</span>
            </div>
            <div className="bg-navy-950 border border-navy-800 rounded-xl p-2">
              <svg viewBox="0 0 600 360" className="w-full h-80">
                <rect x="0" y="0" width="600" height="360" fill="#07101e" rx="10" />
                {/* Hub Geofence Rings */}
                {BD_HUBS.map((hub) => {
                  const pt = toSvgXY(hub.lat, hub.lng);
                  return (
                    <g key={hub.name}>
                      <circle cx={pt.x} cy={pt.y} r="28" fill="#0ea5e915" stroke="#0284c7" strokeDasharray="3 3" />
                      <text x={pt.x + 6} y={pt.y - 6} fill="#64748b" fontSize="9">{hub.name}</text>
                    </g>
                  );
                })}
                {/* Selected Vehicle Route History Polyline */}
                {selectedVehicle?.route_history && selectedVehicle.route_history.length > 1 && (
                  <polyline
                    fill="none"
                    stroke="#38bdf8"
                    strokeWidth="2.5"
                    points={selectedVehicle.route_history
                      .map((p) => {
                        const xy = toSvgXY(p.latitude, p.longitude);
                        return `${xy.x},${xy.y}`;
                      })
                      .join(' ')}
                  />
                )}
                {/* Live Vehicle Markers */}
                {liveVehicles.map((v) => {
                  const lat = v.display_lat ?? v.current_lat ?? 23.8103;
                  const lng = v.display_lng ?? v.current_lng ?? 90.4125;
                  const pt = toSvgXY(lat, lng);
                  const fill = v.sos_active ? '#ef4444' : v.geofence_alert ? '#f59e0b' : '#10b981';
                  return (
                    <g
                      key={v.id}
                      onClick={() => setSelectedVehicleId(v.id)}
                      style={{ cursor: 'pointer' }}
                    >
                      <circle
                        cx={pt.x}
                        cy={pt.y}
                        r={v.id === selectedVehicleId ? 9 : 6}
                        fill={fill}
                        stroke="#ffffff"
                        strokeWidth={v.id === selectedVehicleId ? 2 : 1}
                      />
                      <text x={pt.x + 10} y={pt.y + 3} fill="#e2e8f0" fontSize="9.5" fontWeight="bold">
                        {v.plate_number} ({Math.round(v.current_speed_kmh || 0)} km/h)
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>
          </div>

          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-4 text-xs">
            <h3 className="text-sm font-bold text-slate-100">GPS Telemetry & SOS Control</h3>
            {selectedVehicle ? (
              <div className="bg-navy-950 border border-navy-800 rounded-lg p-3 space-y-1.5">
                <div className="font-semibold text-slate-100">{selectedVehicle.plate_number} • {selectedVehicle.make_model}</div>
                <div className="text-slate-400">
                  Coords: {(selectedVehicle.display_lat ?? selectedVehicle.current_lat ?? 0).toFixed(4)},{' '}
                  {(selectedVehicle.display_lng ?? selectedVehicle.current_lng ?? 0).toFixed(4)}
                </div>
                <div className="text-slate-400">Speed: {selectedVehicle.current_speed_kmh} km/h • Hub: {selectedVehicle.home_hub}</div>
                <div className="flex gap-2 pt-1">
                  <Badge variant={selectedVehicle.sos_active ? 'rose' : 'emerald'}>
                    {selectedVehicle.sos_active ? 'SOS ACTIVE' : 'Normal'}
                  </Badge>
                  {selectedVehicle.geofence_alert && <Badge variant="amber">Geofence Alert</Badge>}
                </div>
              </div>
            ) : (
              <p className="text-slate-400">Add a vehicle to stream live telemetry.</p>
            )}

            {canManage && selectedVehicleId && (
              <div className="space-y-2 border-t border-navy-800 pt-3">
                <div className="font-semibold text-slate-300">Send GPS Telemetry / SOS Ping</div>
                <div className="grid grid-cols-3 gap-2">
                  <input value={pingLat} onChange={(e) => setPingLat(e.target.value)} placeholder="Lat" className="bg-navy-950 border border-navy-800 rounded px-2 py-1 text-slate-100" />
                  <input value={pingLng} onChange={(e) => setPingLng(e.target.value)} placeholder="Lng" className="bg-navy-950 border border-navy-800 rounded px-2 py-1 text-slate-100" />
                  <input value={pingSpeed} onChange={(e) => setPingSpeed(e.target.value)} placeholder="km/h" className="bg-navy-950 border border-navy-800 rounded px-2 py-1 text-slate-100" />
                </div>
                <label className="flex items-center gap-2 text-slate-300">
                  <input type="checkbox" checked={pingSos} onChange={(e) => setPingSos(e.target.checked)} />
                  Trigger SOS Emergency Beacon
                </label>
                <Button size="sm" className="w-full" onClick={handleSendGpsPing}>
                  <Send className="w-3.5 h-3.5 mr-1.5" /> Broadcast GPS Ping
                </Button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: FLEET VEHICLES CRUD */}
      {activeTab === 'fleet' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3 bg-navy-900 border border-navy-800 rounded-xl p-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search plate, model, registration..."
                className="w-full bg-navy-950 border border-navy-800 rounded-lg pl-9 pr-3 py-1.5 text-xs text-slate-100"
              />
            </div>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-1.5 text-xs text-slate-200"
            >
              <option value="all">All Vehicle Types</option>
              {VEHICLE_TYPES.map((vt) => (
                <option key={vt} value={vt}>{vt.toUpperCase()}</option>
              ))}
            </select>
          </div>

          <div className="bg-navy-900 border border-navy-800 rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-navy-950/60 border-b border-navy-800 text-slate-400 uppercase">
                <tr>
                  <th className="px-4 py-3">Vehicle & Plate</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Capacity</th>
                  <th className="px-4 py-3">Driver</th>
                  <th className="px-4 py-3">Daily Rate</th>
                  <th className="px-4 py-3">Docs Alert</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800/70">
                {vehicles.map((v) => (
                  <tr key={v.id} className="hover:bg-navy-800/30">
                    <td className="px-4 py-3">
                      <div className="font-semibold text-slate-100">{v.make_model}</div>
                      <div className="text-[11px] font-mono text-slate-400">{v.plate_number} • {v.home_hub}</div>
                    </td>
                    <td className="px-4 py-3 uppercase text-slate-300">{v.vehicle_type}</td>
                    <td className="px-4 py-3 text-slate-300">{v.seat_capacity} Seats</td>
                    <td className="px-4 py-3 text-slate-300">{v.driver_name || 'Unassigned'}</td>
                    <td className="px-4 py-3 font-semibold text-emerald-400">৳{v.base_daily_rate_bdt.toLocaleString()}</td>
                    <td className="px-4 py-3">
                      {(v.expired_documents_count || 0) > 0 ? (
                        <Badge variant="rose">{v.expired_documents_count} Expired</Badge>
                      ) : (v.expiring_documents_count || 0) > 0 ? (
                        <Badge variant="amber">{v.expiring_documents_count} Expiring</Badge>
                      ) : (
                        <Badge variant="emerald">Compliant</Badge>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={v.status === 'available' ? 'emerald' : v.status === 'maintenance' ? 'rose' : 'amber'}>
                        {v.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-right">
                      {canManage && (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={async () => {
                            if (!window.confirm(`Remove ${v.plate_number}?`)) return;
                            await adminService.deleteVehicle(v.id);
                            loadAll();
                          }}
                        >
                          <Trash2 className="w-3.5 h-3.5 text-rose-400" />
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: DRIVERS & LICENSES */}
      {activeTab === 'drivers' && (
        <div className="bg-navy-900 border border-navy-800 rounded-xl overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-navy-950/60 border-b border-navy-800 text-slate-400 uppercase">
              <tr>
                <th className="px-4 py-3">Driver</th>
                <th className="px-4 py-3">License #</th>
                <th className="px-4 py-3">Expiry & Alert</th>
                <th className="px-4 py-3">Home Hub</th>
                <th className="px-4 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-navy-800/70">
              {drivers.map((d) => (
                <tr key={d.id}>
                  <td className="px-4 py-3">
                    <div className="font-semibold text-slate-100">{d.full_name}</div>
                    <div className="text-[11px] text-slate-400">{d.phone}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-300">{d.license_number} ({d.license_class})</td>
                  <td className="px-4 py-3">
                    <span className="text-slate-300 mr-2">{d.license_expiry}</span>
                    <Badge variant={d.license_alert === 'expired' ? 'rose' : d.license_alert === 'expiring_soon' ? 'amber' : 'emerald'}>
                      {d.license_alert}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 text-slate-300">{d.home_city}</td>
                  <td className="px-4 py-3"><Badge variant="blue">{d.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* TAB 4: VEHICLE COMPLIANCE DOCUMENTS */}
      {activeTab === 'documents' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 text-xs">
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-100">Add Vehicle Document</h3>
            <select
              value={docType}
              onChange={(e) => setDocType(e.target.value as any)}
              className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
            >
              <option value="registration">Registration</option>
              <option value="fitness">Fitness</option>
              <option value="insurance">Insurance</option>
              <option value="tax_token">Tax Token</option>
              <option value="route_permit">Route Permit</option>
            </select>
            <input value={docNum} onChange={(e) => setDocNum(e.target.value)} placeholder="Document Number" className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
            <input type="date" value={docExpiry} onChange={(e) => setDocExpiry(e.target.value)} className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
            {canManage && selectedVehicleId && (
              <Button
                size="sm"
                className="w-full"
                onClick={async () => {
                  await adminService.addVehicleDocument(selectedVehicleId, {
                    document_type: docType,
                    document_number: docNum,
                    expiry_date: docExpiry,
                  });
                  addToast({ type: 'success', title: 'Document Uploaded' });
                  const res = await adminService.getVehicleDocuments(selectedVehicleId);
                  setVehicleDocs(res.documents);
                }}
              >
                Upload Compliance Document
              </Button>
            )}
          </div>
          <div className="lg:col-span-2 bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-2">
            <h3 className="text-sm font-bold text-slate-100">Vehicle Compliance Queue</h3>
            {vehicleDocs.map((doc) => (
              <div key={doc.id} className="flex justify-between items-center bg-navy-950 border border-navy-800 rounded p-3">
                <div>
                  <span className="font-semibold text-slate-100 uppercase">{doc.document_type.replace('_', ' ')}</span>
                  <span className="ml-2 text-slate-400 font-mono">#{doc.document_number}</span>
                </div>
                <div className="flex items-center gap-3">
                  <span className="text-slate-300">Exp: {doc.expiry_date}</span>
                  <Badge variant={doc.alert_level === 'expired' ? 'rose' : doc.alert_level === 'expiring_soon' ? 'amber' : 'emerald'}>
                    {doc.alert_level}
                  </Badge>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 5: AVAILABILITY & CONFLICT CHECKER */}
      {activeTab === 'availability' && (
        <div className="bg-navy-900 border border-navy-800 rounded-xl p-5 space-y-4 text-xs">
          <h3 className="text-sm font-bold text-slate-100">Availability Window & Conflict Detector</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <input type="datetime-local" value={availStart} onChange={(e) => setAvailStart(e.target.value)} className="bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
            <input type="datetime-local" value={availEnd} onChange={(e) => setAvailEnd(e.target.value)} className="bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
            <div className="flex gap-2">
              <Button
                size="sm"
                variant="ghost"
                onClick={async () => {
                  if (!selectedVehicleId || !availStart || !availEnd) return;
                  const res = await adminService.checkVehicleAvailability(selectedVehicleId, new Date(availStart).toISOString(), new Date(availEnd).toISOString());
                  setAvailResult(res);
                }}
              >
                Check Conflicts
              </Button>
              {canManage && (
                <Button
                  size="sm"
                  onClick={async () => {
                    if (!selectedVehicleId || !availStart || !availEnd) return;
                    try {
                      await adminService.setVehicleAvailability(selectedVehicleId, {
                        start_at: new Date(availStart).toISOString(),
                        end_at: new Date(availEnd).toISOString(),
                        status: 'blocked',
                        reason: 'Admin Schedule Lock',
                      });
                      addToast({ type: 'success', title: 'Slot Reserved / Blocked' });
                    } catch (err: any) {
                      addToast({ type: 'error', title: 'Schedule Conflict (409)', message: err.message });
                    }
                  }}
                >
                  Block Slot
                </Button>
              )}
            </div>
          </div>
          {availResult && (
            <div className="bg-navy-950 border border-navy-800 rounded p-3 space-y-2">
              <div>
                Availability Result: <Badge variant={availResult.conflicts.length === 0 ? 'emerald' : 'rose'}>
                  {availResult.conflicts.length === 0 ? 'Clear / No Conflicts' : `${availResult.conflicts.length} Conflict(s)`}
                </Badge>
              </div>
              {availResult.slots.map((s: any) => (
                <div key={s.id} className="text-slate-400">
                  [{s.status}] {s.start_at} → {s.end_at} ({s.reason || 'Locked'})
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 6: VEHICLE BOOKINGS & PRICING MATRIX */}
      {activeTab === 'bookings_pricing' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 text-xs">
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-100">Create Charter / Transfer Booking</h3>
            <div className="grid grid-cols-2 gap-2">
              <select value={bkMode} onChange={(e) => setBkMode(e.target.value as any)} className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100">
                {SERVICE_MODES.map((m) => <option key={m} value={m}>{m.toUpperCase()}</option>)}
              </select>
              <select value={bkDriverId} onChange={(e) => setBkDriverId(e.target.value)} className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100">
                <option value="">Default Vehicle Driver</option>
                {drivers.map((d) => <option key={d.id} value={d.id}>{d.full_name}</option>)}
              </select>
              <input value={bkCustomer} onChange={(e) => setBkCustomer(e.target.value)} placeholder="Customer Name" className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
              <input value={bkPhone} onChange={(e) => setBkPhone(e.target.value)} placeholder="Customer Phone" className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
              <input value={bkPickupLoc} onChange={(e) => setBkPickupLoc(e.target.value)} placeholder="Pickup Location" className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
              <input value={bkDropoffLoc} onChange={(e) => setBkDropoffLoc(e.target.value)} placeholder="Dropoff Location" className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
              <input type="datetime-local" value={bkStart} onChange={(e) => setBkStart(e.target.value)} className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
              <input type="datetime-local" value={bkEnd} onChange={(e) => setBkEnd(e.target.value)} className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
            </div>
            {canManage && selectedVehicleId && (
              <Button
                size="sm"
                onClick={async () => {
                  try {
                    await adminService.createVehicleBooking({
                      vehicle_id: selectedVehicleId,
                      driver_id: bkDriverId || null,
                      service_mode: bkMode,
                      customer_name: bkCustomer,
                      customer_phone: bkPhone,
                      pickup_location: bkPickupLoc,
                      dropoff_location: bkDropoffLoc,
                      pickup_at: new Date(bkStart).toISOString(),
                      return_at: new Date(bkEnd).toISOString(),
                    });
                    addToast({ type: 'success', title: 'Booking Confirmed & Driver Assigned' });
                    loadAll();
                  } catch (err: any) {
                    addToast({ type: 'error', title: 'Booking Blocked', message: err.message });
                  }
                }}
              >
                <BookmarkCheck className="w-3.5 h-3.5 mr-1" /> Book & Assign Driver
              </Button>
            )}
            <div className="space-y-1.5 pt-2 border-t border-navy-800">
              {bookings.map((b) => (
                <div key={b.id} className="bg-navy-950 border border-navy-800 rounded p-2.5 flex justify-between">
                  <div>
                    <span className="font-mono text-emerald-400 font-semibold">{b.booking_reference}</span>
                    <span className="ml-2 text-slate-200">{b.customer_name} ({b.service_mode})</span>
                  </div>
                  <Badge variant="blue">{b.status} • ৳{b.total_fare_bdt.toLocaleString()}</Badge>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <div className="flex justify-between items-center">
              <h3 className="text-sm font-bold text-slate-100">Vehicle Pricing Matrix</h3>
              {canManage && (
                <Button
                  size="sm"
                  onClick={async () => {
                    const saved = await adminService.updateVehiclePricing(
                      pricingRules.length
                        ? pricingRules
                        : [{ vehicle_type: 'suv', service_mode: 'airport', base_fare_bdt: 1200, per_km_bdt: 35, per_hour_bdt: 400, daily_rate_bdt: 5500, airport_surcharge_bdt: 300, night_multiplier: 1.2, is_active: true }]
                    );
                    setPricingRules(saved);
                    addToast({ type: 'success', title: 'Pricing Matrix Saved' });
                  }}
                >
                  Save Pricing Rules
                </Button>
              )}
            </div>
            {pricingRules.length === 0 ? (
              <p className="text-slate-400">Click Save Pricing Rules to initialize default SUV Airport pricing rule.</p>
            ) : (
              pricingRules.map((pr, idx) => (
                <div key={idx} className="bg-navy-950 border border-navy-800 rounded p-2.5 flex justify-between">
                  <span className="uppercase text-slate-200 font-semibold">{pr.vehicle_type} • {pr.service_mode}</span>
                  <span className="text-emerald-400">Base ৳{pr.base_fare_bdt} | ৳{pr.per_km_bdt}/km | ৳{pr.daily_rate_bdt}/day</span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 7: MAINTENANCE, FUEL & DOWNTIME */}
      {activeTab === 'maintenance' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 text-xs">
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-3">
            <h3 className="text-sm font-bold text-slate-100">Log Maintenance / Fuel / Downtime</h3>
            <select value={mType} onChange={(e) => setMType(e.target.value as any)} className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100">
              <option value="service">Service</option>
              <option value="fuel">Fuel Refill</option>
              <option value="repair">Repair</option>
              <option value="accident">Accident</option>
              <option value="downtime">Downtime</option>
            </select>
            <input value={mTitle} onChange={(e) => setMTitle(e.target.value)} placeholder="Title (e.g. Engine Oil & Brake Check)" className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
            <div className="grid grid-cols-3 gap-2">
              <input type="number" value={mCost} onChange={(e) => setMCost(e.target.value)} placeholder="Cost BDT" className="bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
              <input type="number" value={mOdometer} onChange={(e) => setMOdometer(e.target.value)} placeholder="Odometer" className="bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
              <input type="number" value={mDowntime} onChange={(e) => setMDowntime(e.target.value)} placeholder="Hours" className="bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
            </div>
            {canManage && selectedVehicleId && (
              <Button
                size="sm"
                className="w-full"
                onClick={async () => {
                  await adminService.createVehicleMaintenance(selectedVehicleId, {
                    log_type: mType,
                    title: mTitle || `${mType} entry`,
                    cost_bdt: Number(mCost) || 0,
                    odometer_km: mOdometer ? Number(mOdometer) : null,
                    downtime_hours: Number(mDowntime) || 0,
                    status: 'in_progress',
                  });
                  addToast({ type: 'success', title: 'Maintenance Logged' });
                  const logs = await adminService.listVehicleMaintenance(selectedVehicleId);
                  setMaintenanceLogs(logs);
                  loadAll();
                }}
              >
                Save Maintenance Log
              </Button>
            )}
          </div>
          <div className="lg:col-span-2 bg-navy-900 border border-navy-800 rounded-xl p-4 space-y-2">
            <h3 className="text-sm font-bold text-slate-100">Maintenance & Downtime History</h3>
            {maintenanceLogs.map((m) => (
              <div key={m.id} className="bg-navy-950 border border-navy-800 rounded p-3 flex justify-between">
                <div>
                  <Badge variant="amber">{m.log_type.toUpperCase()}</Badge>
                  <span className="ml-2 font-semibold text-slate-100">{m.title}</span>
                </div>
                <span className="text-slate-300">৳{m.cost_bdt.toLocaleString()} • {m.downtime_hours}h downtime</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Modal: Create Vehicle */}
      <Modal isOpen={vehicleModalOpen} onClose={() => setVehicleModalOpen(false)} title="Add Fleet Vehicle">
        <div className="space-y-3 text-xs">
          <select value={vType} onChange={(e) => setVType(e.target.value as FleetVehicleType)} className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100">
            {VEHICLE_TYPES.map((vt) => <option key={vt} value={vt}>{vt.toUpperCase()}</option>)}
          </select>
          <input value={vModel} onChange={(e) => setVModel(e.target.value)} placeholder="Make & Model" className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
          <div className="grid grid-cols-2 gap-2">
            <input value={vPlate} onChange={(e) => setVPlate(e.target.value)} placeholder="Plate Number (e.g. DHK-GA-19)" className="bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
            <input value={vReg} onChange={(e) => setVReg(e.target.value)} placeholder="Registration Number" className="bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <input type="number" value={vSeats} onChange={(e) => setVSeats(e.target.value)} placeholder="Seats" className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
            <input value={vHub} onChange={(e) => setVHub(e.target.value)} placeholder="Home Hub" className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
            <input type="number" value={vDailyRate} onChange={(e) => setVDailyRate(e.target.value)} placeholder="Daily BDT" className="bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-slate-100" />
          </div>
          <select value={vDriverId} onChange={(e) => setVDriverId(e.target.value)} className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100">
            <option value="">Assign Driver (Optional)...</option>
            {drivers.map((d) => <option key={d.id} value={d.id}>{d.full_name} ({d.phone})</option>)}
          </select>
          <div className="flex justify-end gap-2 pt-2">
            <Button size="sm" variant="ghost" onClick={() => setVehicleModalOpen(false)}>Cancel</Button>
            <Button size="sm" onClick={handleCreateVehicle}>Save Vehicle</Button>
          </div>
        </div>
      </Modal>

      {/* Modal: Add Driver */}
      <Modal isOpen={driverModalOpen} onClose={() => setDriverModalOpen(false)} title="Onboard Fleet Driver">
        <div className="space-y-3 text-xs">
          <input value={dName} onChange={(e) => setDName(e.target.value)} placeholder="Driver Full Name" className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
          <input value={dPhone} onChange={(e) => setDPhone(e.target.value)} placeholder="Phone Number" className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
          <input value={dLicense} onChange={(e) => setDLicense(e.target.value)} placeholder="Driving License Number" className="w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
          <div className="grid grid-cols-2 gap-2">
            <input type="date" value={dExpiry} onChange={(e) => setDExpiry(e.target.value)} className="bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
            <input value={dHub} onChange={(e) => setDHub(e.target.value)} placeholder="Home City" className="bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100" />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button size="sm" variant="ghost" onClick={() => setDriverModalOpen(false)}>Cancel</Button>
            <Button size="sm" onClick={handleCreateDriver}>Save Driver</Button>
          </div>
        </div>
      </Modal>
    </div>
  );
};
