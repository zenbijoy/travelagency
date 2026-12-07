import React, { useCallback, useEffect, useState } from 'react';
import { AlertCircle, BedDouble, CalendarDays, ClipboardList, Link2, Plus, RefreshCw, Save, Settings2, Trash2 } from 'lucide-react';
import { adminApiClient, API_BASE_URL, getStoredAdminToken } from '@/lib/authClient';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Modal } from '@/components/ui/Modal';
import type { TenantHotel } from '@/types';

type ConsoleTab = 'profile' | 'rooms' | 'pricing' | 'policies' | 'reservations' | 'channels';
type InventoryDay = { date: string; available_count: number; status: 'available' | 'blocked' | 'maintenance'; price_modifier: number };
type HotelRoom = {
  id: string;
  name: string;
  room_type: string;
  base_price_per_night: number;
  currency: string;
  inventory_count: number;
  calendar: InventoryDay[];
};
type PricingRule = {
  rule_name: string;
  rule_type: 'weekend' | 'seasonal' | 'holiday' | 'dynamic';
  multiplier: number;
  flat_adjustment_bdt: number;
  start_date?: string | null;
  end_date?: string | null;
  days_of_week: number[];
  is_active: boolean;
};

const TABS: Array<{ id: ConsoleTab; label: string }> = [
  { id: 'profile', label: 'Property' },
  { id: 'rooms', label: 'Rooms & inventory' },
  { id: 'pricing', label: 'Pricing' },
  { id: 'policies', label: 'Policies & contracts' },
  { id: 'reservations', label: 'Reservations' },
  { id: 'channels', label: 'OTA sync' },
];

const dateOnly = (value: Date) => value.toISOString().slice(0, 10);
const addDays = (value: string, days: number) => {
  const date = new Date(`${value}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + days);
  return dateOnly(date);
};

export const HotelDetailConsole: React.FC<{
  hotel: TenantHotel;
  canManage: boolean;
  onClose: () => void;
  onSaved: () => void;
}> = ({ hotel: summary, canManage, onClose, onSaved }) => {
  const { addToast } = useToast();
  const [tab, setTab] = useState<ConsoleTab>('profile');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [hotel, setHotel] = useState<any>(summary);
  const [rooms, setRooms] = useState<HotelRoom[]>([]);
  const [pricing, setPricing] = useState<PricingRule[]>([]);
  const [reservations, setReservations] = useState<any[]>([]);
  const [policiesText, setPoliciesText] = useState('{}');
  const [syncHealth, setSyncHealth] = useState<any>(null);
  const [syncLogs, setSyncLogs] = useState<any[]>([]);
  const [selectedRoomId, setSelectedRoomId] = useState('');
  const [roomEditName, setRoomEditName] = useState('');
  const [roomEditPrice, setRoomEditPrice] = useState('');
  const [roomName, setRoomName] = useState('');
  const [roomType, setRoomType] = useState<'standard' | 'deluxe' | 'suite'>('standard');
  const [roomPrice, setRoomPrice] = useState('');
  const [roomCount, setRoomCount] = useState('1');
  const [inventoryDays, setInventoryDays] = useState<InventoryDay[]>([]);
  const [ruleName, setRuleName] = useState('');
  const [ruleType, setRuleType] = useState<PricingRule['rule_type']>('weekend');
  const [ruleMultiplier, setRuleMultiplier] = useState('1.1');
  const [profile, setProfile] = useState({
    name: summary.name,
    city: summary.city,
    address: summary.address,
    latitude: '',
    longitude: '',
    hero_image: '',
    images: '',
    videos: '',
    amenities: '',
  });

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [hotelResult, roomsResult, pricingResult, policyResult, reservationResult] = await Promise.all([
        adminApiClient.admin.getHotel(summary.id),
        adminApiClient.admin.listHotelRooms(summary.id),
        adminApiClient.admin.getHotelPricing(summary.id),
        adminApiClient.admin.getHotelPolicies(summary.id),
        adminApiClient.admin.listHotelReservations(summary.id),
      ]);
      const hotelData = hotelResult.data || summary;
      const hotelPolicies = hotelData.policies || {};
      setHotel(hotelData);
      setProfile({
        name: hotelData.name || '',
        city: hotelData.city || '',
        address: hotelData.address || '',
        latitude: hotelData.latitude == null ? '' : String(hotelData.latitude),
        longitude: hotelData.longitude == null ? '' : String(hotelData.longitude),
        hero_image: hotelData.hero_image || '',
        images: (hotelData.images || []).join(', '),
        videos: (hotelData.videos || []).join(', '),
        amenities: (hotelData.amenities || []).join(', '),
      });
      setRooms(roomsResult.data || []);
      setPricing(pricingResult.data || []);
      setPoliciesText(JSON.stringify(policyResult.data?.policies || hotelPolicies, null, 2));
      setReservations(reservationResult.data || []);
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Could not load hotel console',
        message: error instanceof Error ? error.message : 'Please retry.',
      });
    } finally {
      setLoading(false);
    }
  }, [addToast, summary]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    const activeRoom = rooms.find((room) => room.id === selectedRoomId) || rooms[0];
    if (!activeRoom) {
      setSelectedRoomId('');
      setInventoryDays([]);
      return;
    }
    setSelectedRoomId(activeRoom.id);
    setInventoryDays(activeRoom.calendar || []);
    setRoomEditName(activeRoom.name);
    setRoomEditPrice(String(activeRoom.base_price_per_night));
  }, [rooms, selectedRoomId]);

  const loadChannelHealth = useCallback(async () => {
    try {
      const [health, logs] = await Promise.all([
        adminApiClient.request<any>(`/api/v1/channel-manager/${summary.id}/overview`),
        adminApiClient.request<any[]>(`/api/v1/channel-manager/${summary.id}/sync-logs?limit=30`),
      ]);
      setSyncHealth(health);
      setSyncLogs(logs);
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Could not load OTA health',
        message: error instanceof Error ? error.message : 'Please retry.',
      });
    }
  }, [addToast, summary.id]);

  useEffect(() => {
    if (tab === 'channels') void loadChannelHealth();
  }, [loadChannelHealth, tab]);

  const saveProfile = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const result = await adminApiClient.admin.updateHotel(summary.id, {
        name: profile.name,
        city: profile.city,
        address: profile.address,
        latitude: profile.latitude ? Number(profile.latitude) : null,
        longitude: profile.longitude ? Number(profile.longitude) : null,
        hero_image: profile.hero_image || null,
        images: profile.images.split(',').map((item) => item.trim()).filter(Boolean),
        videos: profile.videos.split(',').map((item) => item.trim()).filter(Boolean),
        amenities: profile.amenities.split(',').map((item) => item.trim()).filter(Boolean),
      });
      setHotel(result.data || hotel);
      addToast({ type: 'success', title: 'Hotel details saved' });
      onSaved();
    } catch (error) {
      addToast({ type: 'error', title: 'Hotel update failed', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const createRoom = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!roomName.trim() || Number(roomPrice) <= 0) return;
    setSaving(true);
    try {
      await adminApiClient.admin.createHotelRoom(summary.id, {
        name: roomName.trim(),
        room_type: roomType,
        base_price_per_night: Number(roomPrice),
        currency: 'BDT',
        inventory_count: Number(roomCount),
        inventory_start: dateOnly(new Date()),
        inventory_end: addDays(dateOnly(new Date()), 89),
      });
      setRoomName('');
      setRoomPrice('');
      setRoomCount('1');
      await loadData();
      addToast({ type: 'success', title: 'Room category created' });
    } catch (error) {
      addToast({ type: 'error', title: 'Could not create room', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const saveInventory = async () => {
    if (!selectedRoomId || inventoryDays.length === 0) return;
    setSaving(true);
    try {
      await adminApiClient.admin.updateHotelInventory(summary.id, selectedRoomId, {
        dates: inventoryDays.map((day) => ({
          available_date: day.date,
          available_count: Number(day.available_count),
          status: day.status,
          price_modifier: Number(day.price_modifier || 1),
        })),
      });
      addToast({ type: 'success', title: 'Inventory calendar saved' });
      await loadData();
    } catch (error) {
      addToast({ type: 'error', title: 'Inventory update failed', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const saveRoomDetails = async () => {
    if (!selectedRoomId || !roomEditName.trim() || Number(roomEditPrice) <= 0) return;
    setSaving(true);
    try {
      await adminApiClient.admin.updateHotelRoom(summary.id, selectedRoomId, {
        name: roomEditName.trim(),
        base_price_per_night: Number(roomEditPrice),
      });
      await loadData();
      addToast({ type: 'success', title: 'Room details saved' });
    } catch (error) {
      addToast({ type: 'error', title: 'Room update failed', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const savePricing = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      const rules = [...pricing, {
        rule_name: ruleName.trim(),
        rule_type: ruleType,
        multiplier: Number(ruleMultiplier),
        flat_adjustment_bdt: 0,
        days_of_week: ruleType === 'weekend' ? [5, 6] : [],
        is_active: true,
      }];
      if (!ruleName.trim()) {
        addToast({ type: 'error', title: 'Pricing rule name is required' });
        return;
      }
      await adminApiClient.admin.updateHotelPricing(summary.id, { rules });
      setRuleName('');
      await loadData();
      addToast({ type: 'success', title: 'Pricing rules saved' });
    } catch (error) {
      addToast({ type: 'error', title: 'Pricing update failed', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const savePolicies = async () => {
    setSaving(true);
    try {
      const policies = JSON.parse(policiesText) as Record<string, unknown>;
      await adminApiClient.admin.updateHotelPolicies(summary.id, { policies });
      addToast({ type: 'success', title: 'Policies and contracts saved' });
      await loadData();
    } catch (error) {
      addToast({
        type: 'error',
        title: 'Policies were not saved',
        message: error instanceof Error ? error.message : 'Enter a valid JSON object.',
      });
    } finally {
      setSaving(false);
    }
  };

  const archiveHotel = async () => {
    if (!window.confirm(`Archive ${summary.name}? It will be removed from active hotel listings.`)) return;
    setSaving(true);
    try {
      await adminApiClient.admin.archiveHotel(summary.id);
      addToast({ type: 'success', title: 'Hotel archived' });
      onSaved();
      onClose();
    } catch (error) {
      addToast({ type: 'error', title: 'Could not archive hotel', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const updateReservation = async (bookingId: string, action: 'check_in' | 'check_out' | 'no_show') => {
    setSaving(true);
    try {
      await adminApiClient.admin.updateHotelReservation(summary.id, bookingId, { action });
      await loadData();
      addToast({ type: 'success', title: 'Reservation updated' });
    } catch (error) {
      addToast({ type: 'error', title: 'Reservation update failed', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const downloadVoucher = async (bookingId: string) => {
    try {
      const token = getStoredAdminToken();
      const response = await fetch(
        `${API_BASE_URL}/api/v1/admin/hotels/${summary.id}/reservations/${bookingId}/voucher`,
        { headers: token ? { Authorization: `Bearer ${token}` } : {} }
      );
      if (!response.ok) throw new Error(`Voucher request failed (${response.status})`);
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = `hotel-voucher-${bookingId}.pdf`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      addToast({ type: 'error', title: 'Voucher download failed', message: error instanceof Error ? error.message : 'Please retry.' });
    }
  };

  const triggerOtaSync = async () => {
    setSaving(true);
    try {
      const result = await adminApiClient.request<any>(`/api/v1/channel-manager/${summary.id}/sync`, { method: 'POST' });
      await loadChannelHealth();
      addToast({
        type: result.success ? 'success' : 'error',
        title: result.success ? 'OTA sync completed' : 'OTA sync needs attention',
        message: result.message_en,
      });
    } catch (error) {
      addToast({ type: 'error', title: 'OTA sync failed', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const deletePricingRule = async (index: number) => {
    const rules = pricing.filter((_, itemIndex) => itemIndex !== index);
    setSaving(true);
    try {
      await adminApiClient.admin.updateHotelPricing(summary.id, { rules });
      setPricing(rules);
      addToast({ type: 'success', title: 'Pricing rule removed' });
    } catch (error) {
      addToast({ type: 'error', title: 'Could not remove pricing rule', message: error instanceof Error ? error.message : 'Please retry.' });
    } finally {
      setSaving(false);
    }
  };

  const selectedRoom = rooms.find((room) => room.id === selectedRoomId);

  return (
    <Modal isOpen title={`Hotel Console — ${summary.name}`} subtitle={`${summary.city} · ${summary.status}`} onClose={onClose} maxWidth="5xl">
      <div className="space-y-5">
        <div className="flex flex-wrap gap-2 border-b border-navy-800 pb-3">
          {TABS.map((item) => (
            <Button key={item.id} size="sm" variant={tab === item.id ? 'emerald' : 'ghost'} onClick={() => setTab(item.id)}>
              {item.label}
            </Button>
          ))}
          <Button size="sm" variant="ghost" className="ml-auto" onClick={() => { void loadData(); if (tab === 'channels') void loadChannelHealth(); }}>
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </Button>
        </div>

        {loading ? <p className="py-12 text-center text-sm text-slate-400">Loading property data…</p> : (
          <>
            {tab === 'profile' && (
              <form className="grid gap-4 md:grid-cols-2" onSubmit={saveProfile}>
                {([
                  ['name', 'Property name'],
                  ['city', 'City'],
                  ['address', 'Street address'],
                  ['latitude', 'Latitude'],
                  ['longitude', 'Longitude'],
                  ['hero_image', 'Hero image URL'],
                  ['images', 'Gallery image URLs (comma-separated)'],
                  ['videos', 'Video URLs (comma-separated)'],
                  ['amenities', 'Amenities (comma-separated)'],
                ] as const).map(([field, label]) => (
                  <label key={field} className="space-y-1 text-xs text-slate-300">
                    {label}
                    <Input value={profile[field]} onChange={(event) => setProfile((current) => ({ ...current, [field]: event.target.value }))} disabled={!canManage} />
                  </label>
                ))}
                <div className="md:col-span-2 flex justify-end">
                  {canManage && hotel.is_active !== false && (
                    <Button type="button" variant="danger" className="mr-auto" isLoading={saving} onClick={() => void archiveHotel()}>
                      <Trash2 className="h-4 w-4" /> Archive hotel
                    </Button>
                  )}
                  <Button type="submit" isLoading={saving} disabled={!canManage}><Save className="h-4 w-4" /> Save property</Button>
                </div>
              </form>
            )}

            {tab === 'rooms' && (
              <div className="space-y-5">
                <div className="grid gap-3 md:grid-cols-4">
                  {rooms.map((room) => (
                    <button key={room.id} type="button" onClick={() => { setSelectedRoomId(room.id); setInventoryDays(room.calendar || []); setRoomEditName(room.name); setRoomEditPrice(String(room.base_price_per_night)); }} className={`rounded-lg border p-3 text-left ${selectedRoomId === room.id ? 'border-emerald-500 bg-emerald-500/10' : 'border-navy-700 bg-navy-950'}`}>
                      <span className="flex items-center gap-2 text-sm font-semibold text-slate-100"><BedDouble className="h-4 w-4 text-emerald-400" />{room.name}</span>
                      <span className="mt-1 block text-xs text-slate-400">{room.room_type} · {room.inventory_count} units · {room.currency} {room.base_price_per_night}/night</span>
                    </button>
                  ))}
                </div>
                {selectedRoom && (
                  <div className="rounded-xl border border-navy-800 p-4">
                    <div className="mb-4 grid gap-2 sm:grid-cols-[1fr_180px_auto]">
                      <Input aria-label="Room name" value={roomEditName} onChange={(event) => setRoomEditName(event.target.value)} disabled={!canManage} />
                      <Input aria-label="Base rate in BDT" type="number" min="0.01" step="0.01" value={roomEditPrice} onChange={(event) => setRoomEditPrice(event.target.value)} disabled={!canManage} />
                      <Button size="sm" onClick={() => void saveRoomDetails()} isLoading={saving} disabled={!canManage}>Save room</Button>
                    </div>
                    <div className="mb-3 flex items-center justify-between">
                      <h4 className="text-sm font-semibold text-slate-100"><CalendarDays className="mr-2 inline h-4 w-4 text-emerald-400" />Availability calendar — {selectedRoom.name}</h4>
                      <Button size="sm" onClick={() => void saveInventory()} isLoading={saving} disabled={!canManage}>Save calendar</Button>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead><tr className="border-b border-navy-800 text-slate-400"><th className="p-2">Date</th><th className="p-2">Available units</th><th className="p-2">Status</th><th className="p-2">Rate multiplier</th></tr></thead>
                        <tbody>{inventoryDays.slice(0, 31).map((day, index) => (
                          <tr key={day.date} className="border-b border-navy-800/70 text-slate-200">
                            <td className="p-2">{day.date}</td>
                            <td className="p-2"><Input type="number" min="0" value={day.available_count} disabled={!canManage} onChange={(event) => setInventoryDays((list) => list.map((item, idx) => idx === index ? { ...item, available_count: Number(event.target.value) } : item))} /></td>
                            <td className="p-2"><select className="rounded border border-navy-700 bg-navy-950 p-2" value={day.status} disabled={!canManage} onChange={(event) => setInventoryDays((list) => list.map((item, idx) => idx === index ? { ...item, status: event.target.value as InventoryDay['status'] } : item))}><option value="available">Available</option><option value="blocked">Blocked</option><option value="maintenance">Maintenance</option></select></td>
                            <td className="p-2"><Input type="number" min="0.1" max="10" step="0.01" value={day.price_modifier} disabled={!canManage} onChange={(event) => setInventoryDays((list) => list.map((item, idx) => idx === index ? { ...item, price_modifier: Number(event.target.value) } : item))} /></td>
                          </tr>
                        ))}</tbody>
                      </table>
                      {inventoryDays.length === 0 && <p className="py-5 text-center text-slate-400">No calendar dates. Add inventory to generate an availability calendar.</p>}
                    </div>
                  </div>
                )}
                <form className="grid gap-3 rounded-xl border border-navy-800 p-4 md:grid-cols-5" onSubmit={createRoom}>
                  <h4 className="md:col-span-5 text-sm font-semibold text-slate-100">Add room category</h4>
                  <Input placeholder="Room name" value={roomName} onChange={(event) => setRoomName(event.target.value)} disabled={!canManage} />
                  <select value={roomType} onChange={(event) => setRoomType(event.target.value as typeof roomType)} disabled={!canManage} className="rounded-lg border border-navy-700 bg-navy-950 px-3 text-sm text-slate-100"><option value="standard">Standard</option><option value="deluxe">Deluxe</option><option value="suite">Suite</option></select>
                  <Input type="number" min="1" step="0.01" placeholder="BDT per night" value={roomPrice} onChange={(event) => setRoomPrice(event.target.value)} disabled={!canManage} />
                  <Input type="number" min="0" max="500" placeholder="Units" value={roomCount} onChange={(event) => setRoomCount(event.target.value)} disabled={!canManage} />
                  <Button type="submit" isLoading={saving} disabled={!canManage}><Plus className="h-4 w-4" /> Create room</Button>
                </form>
              </div>
            )}

            {tab === 'pricing' && (
              <div className="space-y-4">
                <div className="space-y-2">
                  {pricing.map((rule, index) => (
                    <div key={`${rule.rule_name}-${index}`} className="flex items-center gap-3 rounded-lg border border-navy-800 p-3 text-sm">
                      <span className="flex-1 font-medium text-slate-100">{rule.rule_name}</span>
                      <Badge variant="slate">{rule.rule_type}</Badge>
                      <span className="text-slate-300">{rule.multiplier}×</span>
                      <button type="button" title="Remove rule" disabled={!canManage || saving} onClick={() => void deletePricingRule(index)} className="text-rose-400 disabled:opacity-40"><Trash2 className="h-4 w-4" /></button>
                    </div>
                  ))}
                  {pricing.length === 0 && <p className="text-sm text-slate-400">No pricing rules configured.</p>}
                </div>
                <form className="grid gap-3 rounded-xl border border-navy-800 p-4 md:grid-cols-4" onSubmit={savePricing}>
                  <Input placeholder="Rule name" value={ruleName} onChange={(event) => setRuleName(event.target.value)} disabled={!canManage} />
                  <select value={ruleType} onChange={(event) => setRuleType(event.target.value as PricingRule['rule_type'])} disabled={!canManage} className="rounded-lg border border-navy-700 bg-navy-950 px-3 text-sm text-slate-100"><option value="weekend">Weekend</option><option value="seasonal">Seasonal</option><option value="holiday">Holiday</option><option value="dynamic">Dynamic</option></select>
                  <Input type="number" min="0.5" max="3" step="0.01" value={ruleMultiplier} onChange={(event) => setRuleMultiplier(event.target.value)} disabled={!canManage} />
                  <Button type="submit" isLoading={saving} disabled={!canManage}><Plus className="h-4 w-4" /> Add rule</Button>
                </form>
              </div>
            )}

            {tab === 'policies' && (
              <div className="space-y-3">
                <div className="flex items-center gap-2 text-xs text-slate-400"><Settings2 className="h-4 w-4" /> Cancellation, check-in/out, contract records, and audit history are stored with this hotel's policy data.</div>
                <textarea value={policiesText} onChange={(event) => setPoliciesText(event.target.value)} disabled={!canManage} rows={16} className="w-full rounded-lg border border-navy-700 bg-navy-950 p-3 font-mono text-xs text-slate-100" />
                <div className="flex justify-end"><Button onClick={() => void savePolicies()} isLoading={saving} disabled={!canManage}><Save className="h-4 w-4" /> Save policies</Button></div>
              </div>
            )}

            {tab === 'reservations' && (
              <div className="space-y-3">
                {reservations.map((reservation) => (
                  <div key={reservation.id} className="flex flex-wrap items-center gap-3 rounded-lg border border-navy-800 p-3">
                    <div className="min-w-[180px] flex-1">
                      <p className="text-sm font-semibold text-slate-100">{reservation.booking_reference} · {reservation.guest_name || 'Guest'}</p>
                      <p className="text-xs text-slate-400">{reservation.check_in || '—'} → {reservation.check_out || '—'} · {reservation.currency} {reservation.total_price}</p>
                    </div>
                    <Badge variant="slate">{reservation.hotel_status || reservation.status}</Badge>
                    <Button size="sm" variant="outline" onClick={() => void downloadVoucher(reservation.id)}>Voucher</Button>
                    {canManage && <select aria-label="Reservation action" value="" disabled={saving} onChange={(event) => { if (event.target.value) void updateReservation(reservation.id, event.target.value as 'check_in' | 'check_out' | 'no_show'); }} className="rounded border border-navy-700 bg-navy-950 p-2 text-xs text-slate-200">
                      <option value="">Reservation action</option><option value="check_in">Check-in</option><option value="check_out">Check-out</option><option value="no_show">No-show</option>
                    </select>}
                  </div>
                ))}
                {reservations.length === 0 && <p className="py-10 text-center text-sm text-slate-400">No reservations linked to this property.</p>}
              </div>
            )}

            {tab === 'channels' && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-navy-800 p-4">
                  <div><h4 className="text-sm font-semibold text-slate-100"><Link2 className="mr-2 inline h-4 w-4 text-emerald-400" />Provider connection health</h4><p className="mt-1 text-xs text-slate-400">Latest successful provider communication is shown separately from failed adapter attempts.</p></div>
                  {canManage && <Button onClick={() => void triggerOtaSync()} isLoading={saving}>Sync inventory now</Button>}
                </div>
                <div className="grid gap-3 md:grid-cols-3">
                  {Object.entries(syncHealth?.channel_statuses || {}).map(([provider, state]: [string, any]) => (
                    <div key={provider} className="rounded-lg border border-navy-800 p-3">
                      <div className="flex justify-between"><span className="text-sm font-medium text-slate-100">{provider}</span><Badge variant={state.status === 'active' ? 'emerald' : state.status === 'error' ? 'rose' : 'slate'}>{state.status}</Badge></div>
                      <p className="mt-2 text-xs text-slate-400">Last success: {state.last_synced_at || 'Never'}</p>
                      {state.error && <p className="mt-1 flex gap-1 text-xs text-rose-300"><AlertCircle className="h-3.5 w-3.5 shrink-0" />{state.error}</p>}
                    </div>
                  ))}
                  {!syncHealth && <p className="text-xs text-slate-400">Loading provider status…</p>}
                </div>
                <div className="space-y-2">
                  <h4 className="text-sm font-semibold text-slate-100"><ClipboardList className="mr-2 inline h-4 w-4" />Recent sync health log</h4>
                  {syncLogs.map((log) => <div key={log.id} className="flex flex-wrap items-center gap-2 rounded border border-navy-800 p-2 text-xs"><Badge variant={log.status === 'completed' ? 'emerald' : log.status === 'failed' ? 'rose' : 'amber'}>{log.status}</Badge><span className="text-slate-300">{log.payload?.provider || log.job_type}</span><span className="text-slate-500">{log.created_at}</span>{log.error_message && <span className="text-rose-300">{log.error_message}</span>}</div>)}
                  {syncLogs.length === 0 && <p className="text-xs text-slate-400">No OTA sync attempts recorded.</p>}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </Modal>
  );
};
