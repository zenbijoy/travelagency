import React, { useCallback, useEffect, useState } from 'react';
import {
  Compass,
  Plus,
  Search,
  Copy,
  Globe,
  FileDown,
  Trash2,
  Edit3,
  Calendar,
  MapPin,
  Users,
  CheckCircle2,
  XCircle,
  Layers,
  Image as ImageIcon,
  UserCheck,
  Car,
} from 'lucide-react';
import type {
  AdminBookingAssignmentOptions,
  AdminFleetVehicle,
  AdminTourAnalytics,
  AdminTourItem,
  AdminTourItineraryDay,
  AdminTourParticipantsResponse,
  AdminTourPricingTier,
  AdminTourInclusionExclusion,
  TourPricingTierType,
} from '@shopnojatra/api-client';
import { adminService } from '@/services/adminService';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Modal } from '@/components/ui/Modal';

const TIER_TYPES: TourPricingTierType[] = [
  'adult',
  'child',
  'infant',
  'group',
  'private',
  'single_supplement',
  'seasonal',
];

const CATEGORIES = ['all', 'adventure', 'family', 'honeymoon', 'beach', 'hill_tracks', 'heritage', 'cruise'];

export const ToursManagementView: React.FC = () => {
  const { hasPermission } = useAuth();
  const { addToast } = useToast();
  const canManage = hasPermission('tours.manage') || hasPermission('tours.edit');

  const [tours, setTours] = useState<AdminTourItem[]>([]);
  const [analytics, setAnalytics] = useState<AdminTourAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [categoryFilter, setCategoryFilter] = useState('all');

  const [selectedTour, setSelectedTour] = useState<AdminTourItem | null>(null);
  const [activeSubView, setActiveSubView] = useState<'list' | 'itinerary' | 'departures'>('list');

  // Create/Edit Wizard Modal
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizardStep, setWizardStep] = useState<1 | 2 | 3>(1);
  const [editingTourId, setEditingTourId] = useState<string | null>(null);
  const [savingWizard, setSavingWizard] = useState(false);

  const [formTitle, setFormTitle] = useState('');
  const [formDestination, setFormDestination] = useState('Sajek Valley');
  const [formCountry, setFormCountry] = useState('Bangladesh');
  const [formCategory, setFormCategory] = useState('adventure');
  const [formDays, setFormDays] = useState('3');
  const [formNights, setFormNights] = useState('2');
  const [formBasePrice, setFormBasePrice] = useState('8500');
  const [formMinGroup, setFormMinGroup] = useState('2');
  const [formMaxGroup, setFormMaxGroup] = useState('20');
  const [formDifficulty, setFormDifficulty] = useState('moderate');
  const [formMeetingPoint, setFormMeetingPoint] = useState('');
  const [formFeaturedImg, setFormFeaturedImg] = useState('');
  const [formGalleryCsv, setFormGalleryCsv] = useState('');
  const [formHighlightsCsv, setFormHighlightsCsv] = useState('');
  const [formCancellation, setFormCancellation] = useState('Free cancellation up to 72 hours prior to departure.');
  const [formDescription, setFormDescription] = useState('');
  const [formTiers, setFormTiers] = useState<AdminTourPricingTier[]>([
    { tier_type: 'adult', label: 'Standard Adult', price_bdt: 8500, min_pax: 1, is_active: true },
    { tier_type: 'child', label: 'Child (4-10 yrs)', price_bdt: 5500, min_pax: 1, is_active: true },
  ]);
  const [formIncExc, setFormIncExc] = useState<AdminTourInclusionExclusion[]>([
    { item_type: 'inclusion', category: 'stay', title: 'Resort Accommodation', sort_order: 1 },
    { item_type: 'exclusion', category: 'personal', title: 'Personal Tips & Laundry', sort_order: 1 },
  ]);

  // Itinerary Builder State
  const [itineraryDays, setItineraryDays] = useState<AdminTourItineraryDay[]>([]);
  const [savingItinerary, setSavingItinerary] = useState(false);

  // Departures Calendar State
  const [depDate, setDepDate] = useState('');
  const [depReturnDate, setDepReturnDate] = useState('');
  const [depCapacity, setDepCapacity] = useState('24');
  const [depBooked, setDepBooked] = useState('0');
  const [depWaitlist, setDepWaitlist] = useState('0');
  const [depOverridePrice, setDepOverridePrice] = useState('');
  const [depStatus, setDepStatus] = useState<'scheduled' | 'open' | 'full' | 'departed' | 'completed' | 'cancelled'>('open');

  // Participants & Resource Assignment Drawer
  const [participantsOpen, setParticipantsOpen] = useState(false);
  const [participantsData, setParticipantsData] = useState<AdminTourParticipantsResponse | null>(null);
  const [assignOpts, setAssignOpts] = useState<AdminBookingAssignmentOptions>({ agencies: [], agents: [], guides: [], vehicles: [] });
  const [fleetVehicles, setFleetVehicles] = useState<AdminFleetVehicle[]>([]);
  const [assignBookingId, setAssignBookingId] = useState<string | null>(null);
  const [assignGuideId, setAssignGuideId] = useState('');
  const [assignVehicleId, setAssignVehicleId] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tourRows, stats] = await Promise.all([
        adminService.listTours({
          search: search || undefined,
          status: statusFilter !== 'all' ? statusFilter : undefined,
          category: categoryFilter !== 'all' ? categoryFilter : undefined,
        }),
        adminService.getTourAnalytics(),
      ]);
      setTours(tourRows);
      setAnalytics(stats);
      if (selectedTour) {
        const refreshed = tourRows.find((t) => t.id === selectedTour.id);
        if (refreshed) {
          setSelectedTour(refreshed);
          setItineraryDays(refreshed.itinerary_days || []);
        }
      }
    } catch (err: any) {
      addToast({ type: 'error', title: 'Failed to load tours', message: err.message });
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, categoryFilter, addToast]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const openCreateWizard = () => {
    setEditingTourId(null);
    setWizardStep(1);
    setFormTitle('');
    setFormDestination('Sajek Valley');
    setFormCountry('Bangladesh');
    setFormCategory('adventure');
    setFormDays('3');
    setFormNights('2');
    setFormBasePrice('8500');
    setFormMinGroup('2');
    setFormMaxGroup('20');
    setFormDifficulty('moderate');
    setFormMeetingPoint('Kallyanpur Bus Terminal / Hazrat Shahjalal Gate 3');
    setFormFeaturedImg('');
    setFormGalleryCsv('');
    setFormHighlightsCsv('Sunrise View, Tribal Heritage, Guided Trekking');
    setFormDescription('');
    setFormTiers([
      { tier_type: 'adult', label: 'Standard Adult', price_bdt: 8500, min_pax: 1, is_active: true },
      { tier_type: 'child', label: 'Child (4-10 yrs)', price_bdt: 5500, min_pax: 1, is_active: true },
    ]);
    setFormIncExc([
      { item_type: 'inclusion', category: 'transport', title: 'AC Highway Coach + 4x4 Chander Gari', sort_order: 1 },
      { item_type: 'inclusion', category: 'meals', title: 'All Main Meals (Breakfast, Lunch, Dinner)', sort_order: 2 },
      { item_type: 'exclusion', category: 'personal', title: 'Personal Expenses & Entry Camera Fee', sort_order: 3 },
    ]);
    setWizardOpen(true);
  };

  const openEditWizard = (tour: AdminTourItem) => {
    setEditingTourId(tour.id);
    setWizardStep(1);
    setFormTitle(tour.title);
    setFormDestination(tour.destination);
    setFormCountry(tour.country);
    setFormCategory(tour.category);
    setFormDays(String(tour.duration_days));
    setFormNights(String(tour.duration_nights));
    setFormBasePrice(String(tour.base_price_bdt));
    setFormMinGroup(String(tour.min_group_size));
    setFormMaxGroup(String(tour.max_group_size));
    setFormDifficulty(tour.difficulty);
    setFormMeetingPoint(tour.meeting_point || '');
    setFormFeaturedImg(tour.featured_image_url || '');
    setFormGalleryCsv((tour.gallery_urls || []).join(', '));
    setFormHighlightsCsv((tour.highlights || []).join(', '));
    setFormCancellation(tour.cancellation_policy || '');
    setFormDescription(tour.description || '');
    setFormTiers(tour.pricing_tiers?.length ? tour.pricing_tiers : []);
    setFormIncExc(tour.inclusions_exclusions?.length ? tour.inclusions_exclusions : []);
    setWizardOpen(true);
  };

  const handleSaveWizard = async () => {
    if (!formTitle.trim() || !formDestination.trim()) {
      addToast({ type: 'error', title: 'Validation', message: 'Title and Destination are required.' });
      return;
    }
    setSavingWizard(true);
    try {
      const payload = {
        title: formTitle.trim(),
        destination: formDestination.trim(),
        country: formCountry.trim() || 'Bangladesh',
        category: formCategory,
        duration_days: Number(formDays) || 1,
        duration_nights: Number(formNights) || 0,
        base_price_bdt: Number(formBasePrice) || 0,
        min_group_size: Number(formMinGroup) || 1,
        max_group_size: Number(formMaxGroup) || 20,
        difficulty: formDifficulty,
        meeting_point: formMeetingPoint.trim() || null,
        featured_image_url: formFeaturedImg.trim() || null,
        gallery_urls: formGalleryCsv.split(',').map((s) => s.trim()).filter(Boolean),
        highlights: formHighlightsCsv.split(',').map((s) => s.trim()).filter(Boolean),
        cancellation_policy: formCancellation.trim() || null,
        description: formDescription.trim() || null,
        pricing_tiers: formTiers.filter((t) => t.label.trim()),
        inclusions_exclusions: formIncExc.filter((i) => i.title.trim()),
      };
      if (editingTourId) {
        await adminService.updateTour(editingTourId, payload);
        addToast({ type: 'success', title: 'Tour Updated' });
      } else {
        await adminService.createTour(payload);
        addToast({ type: 'success', title: 'Tour Package Created' });
      }
      setWizardOpen(false);
      await loadData();
    } catch (err: any) {
      addToast({ type: 'error', title: 'Save Failed', message: err.message });
    } finally {
      setSavingWizard(false);
    }
  };

  const handleOpenItinerary = (tour: AdminTourItem) => {
    setSelectedTour(tour);
    setItineraryDays(
      tour.itinerary_days?.length
        ? tour.itinerary_days
        : [
            {
              day_number: 1,
              title: `Arrival in ${tour.destination}`,
              description: '',
              activities: ['Check-in & orientation walk'],
              meals: ['Lunch', 'Dinner'],
              accommodation: 'Eco Resort',
              transport_mode: '4x4 Jeep / Coach',
              location_name: tour.destination,
              latitude: 23.3818,
              longitude: 92.2939,
              gallery_urls: [],
            },
          ]
    );
    setActiveSubView('itinerary');
  };

  const handleSaveItinerary = async () => {
    if (!selectedTour) return;
    setSavingItinerary(true);
    try {
      const saved = await adminService.saveTourItinerary(selectedTour.id, itineraryDays);
      setItineraryDays(saved);
      addToast({ type: 'success', title: 'Itinerary Saved', message: `${saved.length} day(s) updated.` });
      await loadData();
    } catch (err: any) {
      addToast({ type: 'error', title: 'Failed to save itinerary', message: err.message });
    } finally {
      setSavingItinerary(false);
    }
  };

  const handleSaveDeparture = async () => {
    if (!selectedTour || !depDate) {
      addToast({ type: 'error', title: 'Validation', message: 'Departure date is required.' });
      return;
    }
    try {
      await adminService.upsertTourDeparture(selectedTour.id, {
        departure_date: depDate,
        return_date: depReturnDate || null,
        seat_capacity: Number(depCapacity) || 20,
        booked_seats: Number(depBooked) || 0,
        waitlist_count: Number(depWaitlist) || 0,
        price_override_bdt: depOverridePrice ? Number(depOverridePrice) : null,
        status: depStatus,
      });
      addToast({ type: 'success', title: 'Departure Added / Updated' });
      setDepDate('');
      setDepReturnDate('');
      await loadData();
    } catch (err: any) {
      addToast({ type: 'error', title: 'Failed to save departure', message: err.message });
    }
  };

  const openParticipantsDrawer = async (tour: AdminTourItem) => {
    setSelectedTour(tour);
    setParticipantsOpen(true);
    try {
      const [pData, opts, fleet] = await Promise.all([
        adminService.getTourParticipants(tour.id),
        adminService.getBookingAssignmentOptions().catch(() => ({ agencies: [], agents: [], guides: [], vehicles: [] })),
        adminService.listVehicles().catch(() => []),
      ]);
      setParticipantsData(pData);
      setAssignOpts(opts);
      setFleetVehicles(fleet);
    } catch (err: any) {
      addToast({ type: 'error', title: 'Could not load participants', message: err.message });
    }
  };

  const handleAssignResources = async () => {
    if (!assignBookingId) return;
    try {
      await adminService.assignTourBookingResources(assignBookingId, {
        guide_id: assignGuideId || null,
        vehicle_id: assignVehicleId || null,
      });
      addToast({ type: 'success', title: 'Guide & Vehicle Assigned' });
      if (selectedTour) {
        const refreshed = await adminService.getTourParticipants(selectedTour.id);
        setParticipantsData(refreshed);
      }
      setAssignBookingId(null);
    } catch (err: any) {
      addToast({ type: 'error', title: 'Assignment Failed', message: err.message });
    }
  };

  // Compute SVG waypoints preview for itinerary coordinates
  const coordDays = itineraryDays.filter((d) => typeof d.latitude === 'number' && typeof d.longitude === 'number');
  const toMapXY = (lat: number, lng: number) => {
    const x = ((lng - 88.0) / (92.7 - 88.0)) * 360 + 20;
    const y = 220 - ((lat - 20.5) / (26.7 - 20.5)) * 200;
    return { x: Math.max(15, Math.min(385, x)), y: Math.max(15, Math.min(205, y)) };
  };

  return (
    <div className="space-y-6">
      {/* Top Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-100 flex items-center gap-2">
            <Compass className="w-5 h-5 text-emerald-400" />
            Tour Packages, Itineraries & Departures
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Package Wizard, Day-by-Day Itinerary + Map/Gallery, Seat Capacity & Waitlist, and Guide/Vehicle Assignment
          </p>
        </div>
        <div className="flex items-center gap-2">
          {activeSubView !== 'list' && (
            <Button variant="ghost" size="sm" onClick={() => setActiveSubView('list')}>
              Back to Package List
            </Button>
          )}
          {canManage && (
            <Button size="sm" onClick={openCreateWizard}>
              <Plus className="w-4 h-4 mr-1.5" /> Create Tour Package
            </Button>
          )}
        </div>
      </div>

      {/* Analytics KPI Strip */}
      {analytics && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
            <p className="text-xs text-slate-400">Total Packages</p>
            <p className="text-2xl font-bold text-slate-100 mt-1">{analytics.total_tours}</p>
            <p className="text-[11px] text-emerald-400 mt-0.5">{analytics.published_tours} Published</p>
          </div>
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
            <p className="text-xs text-slate-400">Scheduled Departures</p>
            <p className="text-2xl font-bold text-slate-100 mt-1">{analytics.total_departures}</p>
            <p className="text-[11px] text-slate-400 mt-0.5">{analytics.draft_tours} Drafts</p>
          </div>
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
            <p className="text-xs text-slate-400">Seat Occupancy</p>
            <p className="text-2xl font-bold text-emerald-400 mt-1">{analytics.occupancy_rate_pct}%</p>
            <p className="text-[11px] text-slate-400 mt-0.5">
              {analytics.total_booked_seats} / {analytics.total_seat_capacity} Seats
            </p>
          </div>
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
            <p className="text-xs text-slate-400">Waitlist Queue</p>
            <p className="text-2xl font-bold text-amber-400 mt-1">{analytics.total_waitlist}</p>
            <p className="text-[11px] text-slate-400 mt-0.5">Demand Overflow</p>
          </div>
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-4">
            <p className="text-xs text-slate-400">Tour GMV (BDT)</p>
            <p className="text-2xl font-bold text-slate-100 mt-1">৳{analytics.tour_revenue_bdt.toLocaleString()}</p>
            <p className="text-[11px] text-slate-400 mt-0.5">{analytics.total_tour_bookings} Bookings</p>
          </div>
        </div>
      )}

      {/* Sub-View: Package List */}
      {activeSubView === 'list' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3 bg-navy-900 border border-navy-800 rounded-xl p-3">
            <div className="relative flex-1 min-w-[220px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search tour title, destination, slug..."
                className="w-full bg-navy-950 border border-navy-800 rounded-lg pl-9 pr-3 py-1.5 text-xs text-slate-100"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-1.5 text-xs text-slate-200"
            >
              <option value="all">All Statuses</option>
              <option value="published">Published</option>
              <option value="draft">Draft</option>
              <option value="archived">Archived</option>
            </select>
            <select
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="bg-navy-950 border border-navy-800 rounded-lg px-3 py-1.5 text-xs text-slate-200"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c === 'all' ? 'All Categories' : c.replace('_', ' ').toUpperCase()}
                </option>
              ))}
            </select>
          </div>

          <div className="bg-navy-900 border border-navy-800 rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-navy-950/60 border-b border-navy-800 text-slate-400 uppercase">
                <tr>
                  <th className="px-4 py-3">Tour Package</th>
                  <th className="px-4 py-3">Destination</th>
                  <th className="px-4 py-3">Duration</th>
                  <th className="px-4 py-3">Base Price</th>
                  <th className="px-4 py-3">Seats / Waitlist</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-navy-800/70">
                {loading ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                      Loading tour packages...
                    </td>
                  </tr>
                ) : tours.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                      No tour packages found. Click "Create Tour Package" to build your first package.
                    </td>
                  </tr>
                ) : (
                  tours.map((t) => (
                    <tr key={t.id} className="hover:bg-navy-800/30">
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-100">{t.title}</div>
                        <div className="text-[11px] text-slate-400 font-mono">{t.slug} • {t.category}</div>
                      </td>
                      <td className="px-4 py-3 text-slate-200">
                        <span className="inline-flex items-center gap-1">
                          <MapPin className="w-3.5 h-3.5 text-emerald-400" /> {t.destination}, {t.country}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-slate-300">
                        {t.duration_days}D / {t.duration_nights}N ({t.itinerary_days?.length || 0} planned days)
                      </td>
                      <td className="px-4 py-3 font-semibold text-emerald-400">
                        ৳{Number(t.base_price_bdt || 0).toLocaleString()}
                      </td>
                      <td className="px-4 py-3 text-slate-300">
                        {t.total_booked || 0} / {t.total_capacity || 0}
                        {(t.total_waitlist || 0) > 0 && (
                          <span className="ml-1.5 text-amber-400">({t.total_waitlist} WL)</span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <Badge variant={t.is_published ? 'emerald' : 'amber'}>
                          {t.is_published ? 'Published' : t.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                          <Button size="sm" variant="ghost" onClick={() => handleOpenItinerary(t)} title="Itinerary & Map">
                            <Layers className="w-3.5 h-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                              setSelectedTour(t);
                              setActiveSubView('departures');
                            }}
                            title="Departures & Calendar"
                          >
                            <Calendar className="w-3.5 h-3.5" />
                          </Button>
                          <Button size="sm" variant="ghost" onClick={() => openParticipantsDrawer(t)} title="Participants & Assign">
                            <Users className="w-3.5 h-3.5" />
                          </Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => adminService.downloadTourItineraryPdf(t.id, t.slug)}
                            title="Download Itinerary PDF"
                          >
                            <FileDown className="w-3.5 h-3.5 text-sky-400" />
                          </Button>
                          {canManage && (
                            <>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={async () => {
                                  await adminService.toggleTourPublish(t.id, !t.is_published);
                                  addToast({ type: 'success', title: t.is_published ? 'Unpublished' : 'Published' });
                                  loadData();
                                }}
                                title="Toggle Publish"
                              >
                                <Globe className={`w-3.5 h-3.5 ${t.is_published ? 'text-emerald-400' : 'text-slate-400'}`} />
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={async () => {
                                  await adminService.duplicateTour(t.id);
                                  addToast({ type: 'success', title: 'Tour Duplicated' });
                                  loadData();
                                }}
                                title="Duplicate"
                              >
                                <Copy className="w-3.5 h-3.5" />
                              </Button>
                              <Button size="sm" variant="ghost" onClick={() => openEditWizard(t)} title="Edit Wizard">
                                <Edit3 className="w-3.5 h-3.5" />
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={async () => {
                                  if (!window.confirm(`Delete "${t.title}"?`)) return;
                                  await adminService.deleteTour(t.id);
                                  addToast({ type: 'success', title: 'Tour Deleted' });
                                  loadData();
                                }}
                                title="Delete"
                              >
                                <Trash2 className="w-3.5 h-3.5 text-rose-400" />
                              </Button>
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Sub-View: Day-by-Day Itinerary Builder + Coordinate Map + Gallery */}
      {activeSubView === 'itinerary' && selectedTour && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-navy-900 border border-navy-800 rounded-xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-slate-100">Itinerary Builder — {selectedTour.title}</h2>
                <p className="text-xs text-slate-400">Configure daily stops, meals, transport, coordinates & gallery photos</p>
              </div>
              <div className="flex gap-2">
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    setItineraryDays((prev) => [
                      ...prev,
                      {
                        day_number: prev.length + 1,
                        title: `Day ${prev.length + 1} Exploration`,
                        description: '',
                        activities: [],
                        meals: ['Breakfast'],
                        accommodation: '',
                        transport_mode: 'Private Van',
                        location_name: selectedTour.destination,
                        latitude: 23.8103,
                        longitude: 90.4125,
                        gallery_urls: [],
                      },
                    ])
                  }
                >
                  <Plus className="w-4 h-4 mr-1" /> Add Day
                </Button>
                {canManage && (
                  <Button size="sm" onClick={handleSaveItinerary} disabled={savingItinerary}>
                    {savingItinerary ? 'Saving...' : 'Save Itinerary'}
                  </Button>
                )}
              </div>
            </div>

            <div className="space-y-4">
              {itineraryDays.map((day, idx) => (
                <div key={idx} className="bg-navy-950 border border-navy-800 rounded-lg p-4 space-y-3">
                  <div className="flex items-center justify-between gap-3">
                    <span className="px-2.5 py-1 rounded bg-emerald-500/20 text-emerald-300 text-xs font-bold">
                      Day {day.day_number}
                    </span>
                    <input
                      value={day.title}
                      onChange={(e) => {
                        const next = [...itineraryDays];
                        next[idx] = { ...day, title: e.target.value };
                        setItineraryDays(next);
                      }}
                      placeholder="Day Title"
                      className="flex-1 bg-navy-900 border border-navy-800 rounded px-3 py-1.5 text-xs text-slate-100"
                    />
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setItineraryDays(itineraryDays.filter((_, i) => i !== idx).map((d, n) => ({ ...d, day_number: n + 1 })))}
                    >
                      <Trash2 className="w-3.5 h-3.5 text-rose-400" />
                    </Button>
                  </div>
                  <textarea
                    value={day.description || ''}
                    onChange={(e) => {
                      const next = [...itineraryDays];
                      next[idx] = { ...day, description: e.target.value };
                      setItineraryDays(next);
                    }}
                    placeholder="Day description & sightseeing details..."
                    rows={2}
                    className="w-full bg-navy-900 border border-navy-800 rounded px-3 py-1.5 text-xs text-slate-200"
                  />
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
                    <input
                      value={day.location_name || ''}
                      onChange={(e) => {
                        const next = [...itineraryDays];
                        next[idx] = { ...day, location_name: e.target.value };
                        setItineraryDays(next);
                      }}
                      placeholder="Stop Location"
                      className="bg-navy-900 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-200"
                    />
                    <input
                      type="number"
                      step="0.0001"
                      value={day.latitude ?? ''}
                      onChange={(e) => {
                        const next = [...itineraryDays];
                        next[idx] = { ...day, latitude: e.target.value ? Number(e.target.value) : null };
                        setItineraryDays(next);
                      }}
                      placeholder="Latitude"
                      className="bg-navy-900 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-200"
                    />
                    <input
                      type="number"
                      step="0.0001"
                      value={day.longitude ?? ''}
                      onChange={(e) => {
                        const next = [...itineraryDays];
                        next[idx] = { ...day, longitude: e.target.value ? Number(e.target.value) : null };
                        setItineraryDays(next);
                      }}
                      placeholder="Longitude"
                      className="bg-navy-900 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-200"
                    />
                    <input
                      value={day.accommodation || ''}
                      onChange={(e) => {
                        const next = [...itineraryDays];
                        next[idx] = { ...day, accommodation: e.target.value };
                        setItineraryDays(next);
                      }}
                      placeholder="Stay / Hotel"
                      className="bg-navy-900 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-200"
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Right Panel: Spatial Waypoint Map & Gallery Preview */}
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-5 space-y-4">
            <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
              <MapPin className="w-4 h-4 text-emerald-400" /> Itinerary Route Map
            </h3>
            <div className="bg-navy-950 border border-navy-800 rounded-lg p-2">
              <svg viewBox="0 0 400 225" className="w-full h-52">
                <rect x="0" y="0" width="400" height="225" fill="#091221" rx="8" />
                {coordDays.length > 1 && (
                  <polyline
                    fill="none"
                    stroke="#10b981"
                    strokeWidth="2"
                    strokeDasharray="4 3"
                    points={coordDays
                      .map((d) => {
                        const p = toMapXY(d.latitude!, d.longitude!);
                        return `${p.x},${p.y}`;
                      })
                      .join(' ')}
                  />
                )}
                {coordDays.map((d) => {
                  const p = toMapXY(d.latitude!, d.longitude!);
                  return (
                    <g key={d.day_number}>
                      <circle cx={p.x} cy={p.y} r="7" fill="#059669" stroke="#ecfdf5" strokeWidth="1.5" />
                      <text x={p.x + 10} y={p.y + 4} fill="#cbd5e1" fontSize="9">
                        D{d.day_number}: {d.location_name || d.title}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </div>

            <div className="pt-2 border-t border-navy-800 space-y-2">
              <h4 className="text-xs font-semibold text-slate-300 flex items-center gap-1.5">
                <ImageIcon className="w-3.5 h-3.5 text-sky-400" /> Package Gallery ({selectedTour.gallery_urls?.length || 0})
              </h4>
              {selectedTour.gallery_urls?.length ? (
                <div className="grid grid-cols-2 gap-2">
                  {selectedTour.gallery_urls.map((u, i) => (
                    <div key={i} className="rounded border border-navy-800 bg-navy-950 p-1.5 text-[10px] text-slate-400 truncate">
                      {u}
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500">No gallery URLs configured yet (editable inside Tour Wizard).</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Sub-View: Pricing & Departure Calendar */}
      {activeSubView === 'departures' && selectedTour && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="bg-navy-900 border border-navy-800 rounded-xl p-5 space-y-3">
            <h2 className="text-sm font-bold text-slate-100">Add Departure — {selectedTour.title}</h2>
            <label className="block text-xs text-slate-400">
              Departure Date
              <input
                type="date"
                value={depDate}
                onChange={(e) => setDepDate(e.target.value)}
                className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-xs text-slate-100"
              />
            </label>
            <label className="block text-xs text-slate-400">
              Return Date
              <input
                type="date"
                value={depReturnDate}
                onChange={(e) => setDepReturnDate(e.target.value)}
                className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-xs text-slate-100"
              />
            </label>
            <div className="grid grid-cols-3 gap-2">
              <label className="text-xs text-slate-400">
                Capacity
                <input
                  type="number"
                  value={depCapacity}
                  onChange={(e) => setDepCapacity(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-100"
                />
              </label>
              <label className="text-xs text-slate-400">
                Booked
                <input
                  type="number"
                  value={depBooked}
                  onChange={(e) => setDepBooked(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-100"
                />
              </label>
              <label className="text-xs text-slate-400">
                Waitlist
                <input
                  type="number"
                  value={depWaitlist}
                  onChange={(e) => setDepWaitlist(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-100"
                />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs text-slate-400">
                Price Override (BDT)
                <input
                  type="number"
                  value={depOverridePrice}
                  onChange={(e) => setDepOverridePrice(e.target.value)}
                  placeholder="Optional"
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-100"
                />
              </label>
              <label className="text-xs text-slate-400">
                Status
                <select
                  value={depStatus}
                  onChange={(e) => setDepStatus(e.target.value as any)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2.5 py-1.5 text-xs text-slate-100"
                >
                  <option value="scheduled">Scheduled</option>
                  <option value="open">Open</option>
                  <option value="full">Full</option>
                  <option value="departed">Departed</option>
                  <option value="completed">Completed</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              </label>
            </div>
            {canManage && (
              <Button size="sm" className="w-full" onClick={handleSaveDeparture}>
                Save Departure Date
              </Button>
            )}
          </div>

          <div className="lg:col-span-2 bg-navy-900 border border-navy-800 rounded-xl p-5 space-y-4">
            <h3 className="text-sm font-bold text-slate-100">Departure Schedule & Pricing Tiers</h3>
            <div className="space-y-2">
              {(selectedTour.departures || []).length === 0 ? (
                <p className="text-xs text-slate-400">No departure dates scheduled yet.</p>
              ) : (
                selectedTour.departures.map((d) => (
                  <div key={d.id} className="flex flex-wrap items-center justify-between gap-3 bg-navy-950 border border-navy-800 rounded-lg p-3 text-xs">
                    <div>
                      <div className="font-semibold text-slate-100">
                        {d.departure_date} {d.return_date ? `→ ${d.return_date}` : ''}
                      </div>
                      <div className="text-slate-400">
                        Price: ৳{Number(d.price_override_bdt ?? selectedTour.base_price_bdt).toLocaleString()}
                      </div>
                    </div>
                    <div className="flex items-center gap-4">
                      <span className="text-slate-300">
                        Seats: <b>{d.booked_seats}</b>/{d.seat_capacity} ({d.available_seats} left)
                      </span>
                      <span className="text-amber-400">Waitlist: {d.waitlist_count}</span>
                      <Badge variant={d.status === 'open' ? 'emerald' : d.status === 'full' ? 'amber' : 'slate'}>
                        {d.status}
                      </Badge>
                    </div>
                  </div>
                ))
              )}
            </div>

            <div className="pt-3 border-t border-navy-800">
              <h4 className="text-xs font-semibold text-slate-300 mb-2">Active Pricing Tiers</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                {(selectedTour.pricing_tiers || []).map((pt, idx) => (
                  <div key={idx} className="bg-navy-950 border border-navy-800 rounded p-2.5 flex justify-between text-xs">
                    <div>
                      <span className="font-semibold text-slate-100">{pt.label}</span>
                      <span className="ml-2 text-[10px] uppercase text-slate-400">({pt.tier_type})</span>
                    </div>
                    <span className="font-bold text-emerald-400">৳{Number(pt.price_bdt).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Multi-Step Tour Create / Edit Wizard Modal */}
      <Modal
        isOpen={wizardOpen}
        onClose={() => setWizardOpen(false)}
        title={editingTourId ? 'Edit Tour Package Wizard' : 'Create Tour Package Wizard'}
        maxWidth="2xl"
      >
        <div className="space-y-4">
          <div className="flex items-center gap-2 border-b border-navy-800 pb-3">
            {[
              { s: 1, label: '1. Package Info & Gallery' },
              { s: 2, label: '2. Pricing Tiers' },
              { s: 3, label: '3. Inclusions & Exclusions' },
            ].map((item) => (
              <button
                key={item.s}
                type="button"
                onClick={() => setWizardStep(item.s as 1 | 2 | 3)}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium ${
                  wizardStep === item.s ? 'bg-emerald-600 text-white' : 'bg-navy-950 text-slate-400'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          {wizardStep === 1 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
              <label className="block text-slate-300 md:col-span-2">
                Package Title *
                <input
                  value={formTitle}
                  onChange={(e) => setFormTitle(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
                />
              </label>
              <label className="block text-slate-300">
                Destination *
                <input
                  value={formDestination}
                  onChange={(e) => setFormDestination(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
                />
              </label>
              <label className="block text-slate-300">
                Category
                <select
                  value={formCategory}
                  onChange={(e) => setFormCategory(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
                >
                  {CATEGORIES.filter((c) => c !== 'all').map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </label>
              <div className="grid grid-cols-3 gap-2">
                <label className="text-slate-300">
                  Days
                  <input type="number" value={formDays} onChange={(e) => setFormDays(e.target.value)} className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
                </label>
                <label className="text-slate-300">
                  Nights
                  <input type="number" value={formNights} onChange={(e) => setFormNights(e.target.value)} className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
                </label>
                <label className="text-slate-300">
                  Base BDT
                  <input type="number" value={formBasePrice} onChange={(e) => setFormBasePrice(e.target.value)} className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <label className="text-slate-300">
                  Min Group
                  <input type="number" value={formMinGroup} onChange={(e) => setFormMinGroup(e.target.value)} className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
                </label>
                <label className="text-slate-300">
                  Max Group
                  <input type="number" value={formMaxGroup} onChange={(e) => setFormMaxGroup(e.target.value)} className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-2 py-1.5 text-slate-100" />
                </label>
              </div>
              <label className="block text-slate-300 md:col-span-2">
                Meeting Point
                <input
                  value={formMeetingPoint}
                  onChange={(e) => setFormMeetingPoint(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
                />
              </label>
              <label className="block text-slate-300 md:col-span-2">
                Gallery URLs (comma-separated)
                <input
                  value={formGalleryCsv}
                  onChange={(e) => setFormGalleryCsv(e.target.value)}
                  placeholder="https://..., https://..."
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
                />
              </label>
              <label className="block text-slate-300 md:col-span-2">
                Description
                <textarea
                  rows={2}
                  value={formDescription}
                  onChange={(e) => setFormDescription(e.target.value)}
                  className="mt-1 w-full bg-navy-950 border border-navy-800 rounded px-3 py-1.5 text-slate-100"
                />
              </label>
            </div>
          )}

          {wizardStep === 2 && (
            <div className="space-y-3 text-xs">
              <div className="flex justify-between items-center">
                <span className="text-slate-300 font-semibold">Tour Pricing Tiers</span>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() =>
                    setFormTiers((p) => [
                      ...p,
                      { tier_type: 'group', label: 'Group Discount', price_bdt: 7500, min_pax: 4, is_active: true },
                    ])
                  }
                >
                  <Plus className="w-3.5 h-3.5 mr-1" /> Add Tier
                </Button>
              </div>
              {formTiers.map((t, idx) => (
                <div key={idx} className="grid grid-cols-12 gap-2 items-center bg-navy-950 p-2 rounded border border-navy-800">
                  <select
                    value={t.tier_type}
                    onChange={(e) => {
                      const next = [...formTiers];
                      next[idx] = { ...t, tier_type: e.target.value as TourPricingTierType };
                      setFormTiers(next);
                    }}
                    className="col-span-3 bg-navy-900 border border-navy-800 rounded px-2 py-1 text-slate-200"
                  >
                    {TIER_TYPES.map((tt) => (
                      <option key={tt} value={tt}>{tt}</option>
                    ))}
                  </select>
                  <input
                    value={t.label}
                    onChange={(e) => {
                      const next = [...formTiers];
                      next[idx] = { ...t, label: e.target.value };
                      setFormTiers(next);
                    }}
                    placeholder="Label"
                    className="col-span-4 bg-navy-900 border border-navy-800 rounded px-2 py-1 text-slate-200"
                  />
                  <input
                    type="number"
                    value={t.price_bdt}
                    onChange={(e) => {
                      const next = [...formTiers];
                      next[idx] = { ...t, price_bdt: Number(e.target.value) };
                      setFormTiers(next);
                    }}
                    placeholder="Price BDT"
                    className="col-span-2 bg-navy-900 border border-navy-800 rounded px-2 py-1 text-slate-200"
                  />
                  <input
                    type="number"
                    value={t.min_pax}
                    onChange={(e) => {
                      const next = [...formTiers];
                      next[idx] = { ...t, min_pax: Number(e.target.value) || 1 };
                      setFormTiers(next);
                    }}
                    placeholder="Min Pax"
                    className="col-span-2 bg-navy-900 border border-navy-800 rounded px-2 py-1 text-slate-200"
                  />
                  <button
                    type="button"
                    onClick={() => setFormTiers(formTiers.filter((_, i) => i !== idx))}
                    className="col-span-1 text-rose-400 flex justify-center"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          {wizardStep === 3 && (
            <div className="space-y-3 text-xs">
              <div className="flex justify-between items-center">
                <span className="text-slate-300 font-semibold">Inclusions & Exclusions</span>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      setFormIncExc((p) => [
                        ...p,
                        { item_type: 'inclusion', category: 'general', title: '', sort_order: p.length + 1 },
                      ])
                    }
                  >
                    + Inclusion
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() =>
                      setFormIncExc((p) => [
                        ...p,
                        { item_type: 'exclusion', category: 'general', title: '', sort_order: p.length + 1 },
                      ])
                    }
                  >
                    + Exclusion
                  </Button>
                </div>
              </div>
              {formIncExc.map((ie, idx) => (
                <div key={idx} className="flex items-center gap-2 bg-navy-950 p-2 rounded border border-navy-800">
                  {ie.item_type === 'inclusion' ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                  ) : (
                    <XCircle className="w-4 h-4 text-rose-400 shrink-0" />
                  )}
                  <input
                    value={ie.title}
                    onChange={(e) => {
                      const next = [...formIncExc];
                      next[idx] = { ...ie, title: e.target.value };
                      setFormIncExc(next);
                    }}
                    placeholder="Item description..."
                    className="flex-1 bg-navy-900 border border-navy-800 rounded px-2.5 py-1 text-slate-200"
                  />
                  <button type="button" onClick={() => setFormIncExc(formIncExc.filter((_, i) => i !== idx))} className="text-rose-400">
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="flex justify-between pt-4 border-t border-navy-800">
            <Button variant="ghost" size="sm" onClick={() => setWizardOpen(false)}>
              Cancel
            </Button>
            <div className="flex gap-2">
              {wizardStep > 1 && (
                <Button variant="ghost" size="sm" onClick={() => setWizardStep((s) => (s - 1) as 1 | 2 | 3)}>
                  Previous
                </Button>
              )}
              {wizardStep < 3 ? (
                <Button size="sm" onClick={() => setWizardStep((s) => (s + 1) as 1 | 2 | 3)}>
                  Next Step
                </Button>
              ) : (
                <Button size="sm" onClick={handleSaveWizard} disabled={savingWizard}>
                  {savingWizard ? 'Saving...' : 'Save Tour Package'}
                </Button>
              )}
            </div>
          </div>
        </div>
      </Modal>

      {/* Participant Roster & Guide/Vehicle Assignment Drawer Modal */}
      <Modal
        isOpen={participantsOpen}
        onClose={() => setParticipantsOpen(false)}
        title={`Participants & Assignment — ${selectedTour?.title || ''}`}
        maxWidth="2xl"
      >
        <div className="space-y-4 text-xs">
          <div className="space-y-2">
            <h4 className="font-semibold text-slate-200">Linked Tour Bookings</h4>
            {!participantsData || participantsData.bookings.length === 0 ? (
              <p className="text-slate-400">No bookings matched for this tour package yet.</p>
            ) : (
              participantsData.bookings.map((bk) => (
                <div key={bk.booking_id} className="bg-navy-950 border border-navy-800 rounded-lg p-3 space-y-2">
                  <div className="flex justify-between items-center">
                    <span className="font-mono font-semibold text-emerald-400">{bk.booking_reference}</span>
                    <span className="text-slate-300">
                      {bk.guests} Guests • ৳{bk.final_price_bdt.toLocaleString()} • <Badge variant="blue">{bk.status}</Badge>
                    </span>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 text-slate-400">
                    <span>
                      Guide: {bk.assigned_guide_id || 'Unassigned'} | Vehicle: {bk.assigned_vehicle_id || 'Unassigned'}
                    </span>
                    {canManage && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setAssignBookingId(bk.booking_id);
                          setAssignGuideId(bk.assigned_guide_id || '');
                          setAssignVehicleId(bk.assigned_vehicle_id || '');
                        }}
                      >
                        <UserCheck className="w-3.5 h-3.5 mr-1" /> Assign Guide / Vehicle
                      </Button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          {assignBookingId && (
            <div className="bg-navy-950 border border-emerald-500/40 rounded-lg p-3 space-y-2">
              <div className="font-semibold text-emerald-300 flex items-center gap-1.5">
                <Car className="w-4 h-4" /> Assign Guide & Vehicle
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                <select
                  value={assignGuideId}
                  onChange={(e) => setAssignGuideId(e.target.value)}
                  className="bg-navy-900 border border-navy-800 rounded px-2.5 py-1.5 text-slate-200"
                >
                  <option value="">Select Local Guide...</option>
                  {assignOpts.guides.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name} ({g.destination})
                    </option>
                  ))}
                </select>
                <select
                  value={assignVehicleId}
                  onChange={(e) => setAssignVehicleId(e.target.value)}
                  className="bg-navy-900 border border-navy-800 rounded px-2.5 py-1.5 text-slate-200"
                >
                  <option value="">Select Fleet / Partner Vehicle...</option>
                  {fleetVehicles.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.plate_number} — {v.make_model} ({v.seat_capacity} seats)
                    </option>
                  ))}
                  {assignOpts.vehicles.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label} ({v.mode})
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex justify-end gap-2">
                <Button size="sm" variant="ghost" onClick={() => setAssignBookingId(null)}>Cancel</Button>
                <Button size="sm" onClick={handleAssignResources}>Confirm Assignment</Button>
              </div>
            </div>
          )}

          <div className="space-y-1.5 pt-2 border-t border-navy-800">
            <h4 className="font-semibold text-slate-200">Participant Passenger Roster ({participantsData?.participants.length || 0})</h4>
            {(participantsData?.participants || []).map((p) => (
              <div key={p.passenger_id} className="flex justify-between bg-navy-950 px-3 py-2 rounded border border-navy-800">
                <span className="text-slate-100 font-medium">{p.full_name} ({p.passenger_type})</span>
                <span className="text-slate-400">{p.phone || p.email || p.booking_reference}</span>
              </div>
            ))}
          </div>
        </div>
      </Modal>
    </div>
  );
};
