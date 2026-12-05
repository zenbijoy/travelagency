import React, { useState, useMemo } from 'react';
import { 
  createRootRoute, 
  createRoute, 
  createRouter, 
  RouterProvider, 
  Outlet 
} from '@tanstack/react-router';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { pmsService } from './services/pmsService';
import { useHotelAuth } from './context/HotelAuthContext';
import { Sidebar, ActiveTab } from './components/layout/Sidebar';
import { Header } from './components/layout/Header';
import { Toast, ToastNotification } from './components/common/Toast';

// Dashboard components
import { OccupancyGauge } from './components/dashboard/OccupancyGauge';
import { TodayArrivalsList } from './components/dashboard/TodayArrivalsList';
import { TodayDeparturesList } from './components/dashboard/TodayDeparturesList';
import { QuickCheckInModal } from './components/dashboard/QuickCheckInModal';

// Rooms components
import { RoomInventoryGrid } from './components/rooms/RoomInventoryGrid';
import { RoomDetailModal } from './components/rooms/RoomDetailModal';

// Reservations components
import { ReservationList } from './components/reservations/ReservationList';
import { GuestRegistrationCard } from './components/reservations/GuestRegistrationCard';
import { CheckOutFolioModal } from './components/reservations/CheckOutFolioModal';

// Housekeeping components
import { HousekeepingKanban } from './components/housekeeping/HousekeepingKanban';
import { AssignStaffModal } from './components/housekeeping/AssignStaffModal';

// Rates components
import { SeasonalPricingManager } from './components/rates/SeasonalPricingManager';
import { RoomBlockModal } from './components/rates/RoomBlockModal';

// Channel Manager & AI Dynamic Pricing
import { ChannelManagerDashboard } from './components/channel/ChannelManagerDashboard';
import { AiDynamicPricingSuite } from './components/rates/AiDynamicPricingSuite';

// Reports components
import { RevenueAnalytics } from './components/reports/RevenueAnalytics';
import { WithdrawPayoutModal } from './components/reports/WithdrawPayoutModal';

import { 
  RoomUnit, 
  Reservation, 
  HousekeepingTask, 
  SeasonalRatePlan, 
  RoomAvailabilityBlock, 
  RoomHousekeepingStatus,
  RoomOccupancyStatus,
  MaintenanceCondition
} from './types/pms';

import { 
  BedDouble, 
  CalendarDays, 
  Sparkles, 
  TrendingUp, 
  Users, 
  KeyRound, 
  CheckCircle2, 
  Crown,
  Building2,
  DollarSign,
  Globe,
  ShieldCheck,
  Flame,
  Zap,
  ArrowRight
} from 'lucide-react';

export function HotelPMSApp() {
  const queryClient = useQueryClient();
  const { hotelId } = useHotelAuth();

  // Navigation state
  const [activeTab, setActiveTab] = useState<ActiveTab>('dashboard');
  const [toasts, setToasts] = useState<ToastNotification[]>([]);

  // Modals state
  const [isQuickCheckInOpen, setIsQuickCheckInOpen] = useState(false);
  const [selectedRoomForDetail, setSelectedRoomForDetail] = useState<RoomUnit | null>(null);
  const [selectedResForCard, setSelectedResForCard] = useState<Reservation | null>(null);
  const [selectedResForCheckout, setSelectedResForCheckout] = useState<Reservation | null>(null);
  const [selectedTaskForStaff, setSelectedTaskForStaff] = useState<HousekeepingTask | null>(null);
  const [isRoomBlockModalOpen, setIsRoomBlockModalOpen] = useState(false);
  const [isWithdrawModalOpen, setIsWithdrawModalOpen] = useState(false);

  const addToast = (type: 'success' | 'error' | 'info', message: string) => {
    const id = `toast_${Date.now()}_${Math.random()}`;
    setToasts((prev) => [...prev, { id, type, message }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4000);
  };

  // Queries (all strictly scoped by authenticated hotelId)
  const {
    data: rooms = [],
    isLoading: roomsLoading,
    error: roomsError,
    refetch: refetchRooms,
  } = useQuery({
    queryKey: ['rooms', hotelId],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getRooms(hotelId!),
  });

  const {
    data: reservations = [],
    isLoading: reservationsLoading,
    error: reservationsError,
    refetch: refetchReservations,
  } = useQuery({
    queryKey: ['reservations', hotelId, rooms.length],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getReservations(hotelId!, rooms),
  });

  const {
    data: staff = [],
    refetch: refetchStaff,
  } = useQuery({
    queryKey: ['staff', hotelId],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getStaff(hotelId!),
  });

  const {
    data: housekeepingTasks = [],
    refetch: refetchHousekeeping,
  } = useQuery({
    queryKey: ['housekeeping', hotelId, rooms.length, staff.length],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getHousekeepingTasks(hotelId!, rooms, staff),
  });

  const { data: ratePlans = [], refetch: refetchRatePlans } = useQuery({
    queryKey: ['ratePlans', hotelId],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getRatePlans(hotelId!),
  });

  const { data: roomBlocks = [], refetch: refetchBlocks } = useQuery({
    queryKey: ['roomBlocks', hotelId, rooms.length],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getRoomBlocks(hotelId!, rooms),
  });

  const {
    data: metrics,
    isLoading: metricsLoading,
    error: metricsError,
    refetch: refetchMetrics,
  } = useQuery({
    queryKey: ['metrics', hotelId, reservations.length],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getDashboardMetrics(hotelId!, reservations),
  });

  const { data: revenueAnalytics, refetch: refetchRevenueAnalytics } = useQuery({
    queryKey: ['revenueAnalytics', hotelId, rooms.length, reservations.length],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.getRevenueAnalytics(hotelId!, rooms, reservations),
  });

  const { data: payouts = [], refetch: refetchPayouts } = useQuery({
    queryKey: ['hotelPayouts', hotelId],
    enabled: Boolean(hotelId),
    queryFn: () => pmsService.listPayouts(hotelId!),
  });

  // Channel Manager & AI Pricing Queries (Authenticated, property-scoped via server-resolved hotelId)
  const {
    data: channels = [],
    error: channelsError,
    refetch: refetchChannels,
  } = useQuery({
    queryKey: ['channelConnections', hotelId],
    enabled: Boolean(hotelId),
    retry: false,
    queryFn: () => pmsService.fetchLiveChannelConnections(hotelId!),
  });

  const {
    data: channelMappings = [],
    error: mappingsError,
    refetch: refetchMappings,
  } = useQuery({
    queryKey: ['channelMappings', hotelId],
    enabled: Boolean(hotelId),
    retry: false,
    queryFn: () => pmsService.fetchLiveChannelMappings(hotelId!),
  });

  const {
    data: doubleBookingLocks = [],
    error: locksError,
    refetch: refetchLocks,
  } = useQuery({
    queryKey: ['doubleBookingLocks', hotelId],
    enabled: Boolean(hotelId),
    retry: false,
    queryFn: () => pmsService.fetchLiveDoubleBookingLocks(hotelId!),
  });

  const {
    data: aiPricingRules = [],
    error: aiRulesError,
    refetch: refetchAiRules,
  } = useQuery({
    queryKey: ['aiPricingRules', hotelId],
    enabled: Boolean(hotelId),
    retry: false,
    queryFn: () => pmsService.fetchLiveAiPricingRules(hotelId!),
  });

  const {
    data: dynamicRecommendations = [],
    error: recsError,
    refetch: refetchRecs,
  } = useQuery({
    queryKey: ['dynamicRecommendations', hotelId],
    enabled: Boolean(hotelId),
    retry: false,
    queryFn: () => pmsService.fetchLiveDynamicPricingRecommendations(hotelId!),
  });

  const {
    data: icalFeeds = [],
    error: icalError,
    refetch: refetchIcal,
  } = useQuery({
    queryKey: ['icalFeeds', hotelId],
    enabled: Boolean(hotelId),
    retry: false,
    queryFn: () => pmsService.fetchLiveIcalFeeds(hotelId!),
  });

  const channelUnavailableError =
    (channelsError || mappingsError || locksError || icalError) instanceof Error
      ? ((channelsError || mappingsError || locksError || icalError) as Error).message
      : null;

  const pricingUnavailableError =
    (aiRulesError || recsError) instanceof Error
      ? ((aiRulesError || recsError) as Error).message
      : null;

  const coreError =
    (roomsError || reservationsError || metricsError) instanceof Error
      ? ((roomsError || reservationsError || metricsError) as Error).message
      : null;

  const isCoreLoading = roomsLoading || reservationsLoading || metricsLoading;

  const handleRefreshAll = () => {
    refetchRooms();
    refetchReservations();
    refetchStaff();
    refetchHousekeeping();
    refetchRatePlans();
    refetchBlocks();
    refetchMetrics();
    refetchRevenueAnalytics();
    refetchPayouts();
    refetchChannels();
    refetchMappings();
    refetchLocks();
    refetchAiRules();
    refetchRecs();
    refetchIcal();
    queryClient.invalidateQueries({ queryKey: ['rooms', hotelId] });
    addToast('info', 'Live hotel operations & OTA channel telemetry synchronized.');
  };

  // Mutations
  const expressCheckInMutation = useMutation({
    mutationFn: (data: {
      bookingReference: string;
      roomUnitId?: string;
      guestName?: string;
      guestPhone?: string;
    }) => {
      if (!hotelId) throw new Error('Verified hotel membership required.');
      return pmsService.expressCheckIn({
        hotelId,
        bookingRef: data.bookingReference,
        roomUnitId: data.roomUnitId,
        guestName: data.guestName,
        guestPhone: data.guestPhone,
      });
    },
    onSuccess: (result) => {
      handleRefreshAll();
      addToast(
        'success',
        `Check-in complete for ${result.booking_reference} (Room ${result.room_number})! Key Passcode: ${result.guest_key.qr_pass_code}`
      );
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to check in guest.');
    },
  });

  const updateRoomMutation = useMutation({
    mutationFn: (params: {
      roomId: string;
      occupancy?: RoomOccupancyStatus;
      housekeeping?: RoomHousekeepingStatus;
      maintenance?: MaintenanceCondition;
    }) =>
      pmsService.updateRoomStatus(
        params.roomId,
        params.occupancy,
        params.housekeeping,
        params.maintenance
      ),
    onSuccess: (updatedRoom) => {
      handleRefreshAll();
      addToast(
        'success',
        `Room ${updatedRoom.room_number} updated: ${updatedRoom.occupancy_status.toUpperCase()} • ${updatedRoom.housekeeping_status.toUpperCase()}`
      );
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to update room status.');
    },
  });

  const checkOutMutation = useMutation({
    mutationFn: (params: {
      folioId?: string;
      extraChargesBdt: number;
      notes?: string;
      balanceDueBdt: number;
    }) => {
      if (!params.folioId) {
        throw new Error('No active open folio found for this reservation. Perform check-in first.');
      }
      return pmsService.checkOutFolio({
        folioId: params.folioId,
        extraChargesBdt: params.extraChargesBdt,
        notes: params.notes,
        balanceDueBdt: params.balanceDueBdt,
      });
    },
    onSuccess: (result) => {
      handleRefreshAll();
      const settledBdt = Math.round(Number(result.paid_paisa || 0) / 100);
      addToast(
        'success',
        `Check-out complete! Folio ${result.folio_number} (৳${settledBdt.toLocaleString()}) settled. Housekeeping dispatched.`
      );
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to settle checkout folio.');
    },
  });

  const housekeepingTransitionMutation = useMutation({
    mutationFn: (params: { taskId: string; newStatus: RoomHousekeepingStatus }) =>
      pmsService.updateHousekeepingTaskStatus(params.taskId, params.newStatus),
    onSuccess: (task) => {
      handleRefreshAll();
      addToast('success', `Housekeeping task updated to ${String(task.status).toUpperCase()}`);
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to transition housekeeping task.');
    },
  });

  const staffAssignmentMutation = useMutation({
    mutationFn: (params: { taskId: string; staffId: string }) =>
      pmsService.assignHousekeepingStaff(params.taskId, params.staffId),
    onSuccess: () => {
      handleRefreshAll();
      addToast('success', 'Housekeeping attendant assigned.');
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to assign staff.');
    },
  });

  const toggleRatePlanMutation = useMutation({
    mutationFn: (params: { planId: string; nextActive: boolean }) =>
      pmsService.toggleRatePlan(params.planId, params.nextActive),
    onSuccess: (plan) => {
      handleRefreshAll();
      addToast(
        'success',
        `Rate rule "${plan.rule_name}" is now ${plan.is_active ? 'ACTIVATED' : 'DISABLED'}.`
      );
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to update rate plan.');
    },
  });

  const addRatePlanMutation = useMutation({
    mutationFn: (plan: Omit<SeasonalRatePlan, 'id'>) => {
      if (!hotelId) throw new Error('Verified hotel membership required.');
      return pmsService.addRatePlan(hotelId, plan);
    },
    onSuccess: (plan) => {
      handleRefreshAll();
      addToast('success', `New seasonal rate rule "${plan.rule_name}" created.`);
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to create rate rule.');
    },
  });

  const addBlockMutation = useMutation({
    mutationFn: (block: Omit<RoomAvailabilityBlock, 'id'>) => {
      if (!hotelId) throw new Error('Verified hotel membership required.');
      return pmsService.addRoomBlock(hotelId, block, rooms);
    },
    onSuccess: () => {
      handleRefreshAll();
      addToast('success', 'Room availability block saved.');
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to block room inventory.');
    },
  });

  const releaseBlockMutation = useMutation({
    mutationFn: (blockId: string) => pmsService.releaseRoomBlock(blockId),
    onSuccess: () => {
      handleRefreshAll();
      addToast('success', 'Room availability block released.');
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to release room block.');
    },
  });

  const requestPayoutMutation = useMutation({
    mutationFn: (params: { amount: number; channel: string; account: string }) => {
      if (!hotelId) throw new Error('Verified hotel membership required.');
      return pmsService.requestPayout(hotelId, params.amount, params.channel, params.account);
    },
    onSuccess: (res) => {
      refetchPayouts();
      refetchRevenueAnalytics();
      addToast(
        'success',
        `Payout request for ৳${Number(res.amount_bdt).toLocaleString()} submitted. Ref: ${res.payout_reference}`
      );
    },
    onError: (err) => {
      addToast('error', err instanceof Error ? err.message : 'Unable to submit payout request.');
    },
  });

  const availableRooms = useMemo(
    () => rooms.filter((r) => r.occupancyStatus === 'vacant' && r.housekeepingStatus === 'ready'),
    [rooms]
  );

  const todayArrivals = useMemo(
    () => reservations.filter((r) => r.status === 'Upcoming' || r.status === 'Confirmed'),
    [reservations]
  );

  const todayDepartures = useMemo(() => {
    return rooms
      .filter((r) => r.occupancyStatus === 'due_out')
      .map((room) => ({
        room,
        reservation: reservations.find((res) => res.roomUnitId === room.id && res.status === 'Checked In'),
      }));
  }, [rooms, reservations]);

  const dirtyTasksCount = useMemo(
    () => housekeepingTasks.filter((t) => t.status === 'dirty').length,
    [housekeepingTasks]
  );

  const currentMetrics = metrics || {
    totalRooms: rooms.length,
    availableRooms: availableRooms.length,
    occupiedRooms: rooms.filter((r) => r.occupancyStatus === 'occupied' || r.occupancyStatus === 'due_out').length,
    cleaningRooms: dirtyTasksCount,
    maintenanceRooms: rooms.filter((r) => r.occupancyStatus === 'out_of_order' || r.occupancyStatus === 'blocked').length,
    occupancyRate: rooms.length
      ? Math.round(
          (rooms.filter((r) => r.occupancyStatus === 'occupied' || r.occupancyStatus === 'due_out').length /
            rooms.length) *
            100
        )
      : 0,
    occupancyTrend: 0,
    todayArrivalsCount: todayArrivals.length,
    todayDeparturesCount: todayDepartures.length,
    inHouseGuestsCount: reservations.filter((r) => r.status === 'Checked In').length,
    vipInHouseCount: reservations.filter((r) => r.status === 'Checked In' && r.isVIP).length,
    adrBdt: 0,
    revParBdt: 0,
    todayGrossRevenueBdt: 0,
    monthGrossRevenueBdt: 0,
  };

  const projectedDynamicLiftBdt = useMemo(
    () =>
      dynamicRecommendations.reduce(
        (sum, rec) => sum + Number(rec.projectedExtraRevenueBdt || 0),
        0
      ),
    [dynamicRecommendations]
  );

  const avgSurgePct = useMemo(() => {
    if (dynamicRecommendations.length === 0) return 0;
    const avgMult =
      dynamicRecommendations.reduce((sum, rec) => sum + Number(rec.surgeMultiplier || 1), 0) /
      dynamicRecommendations.length;
    return Math.max(0, Math.round((avgMult - 1) * 1000) / 10);
  }, [dynamicRecommendations]);

  return (
    <div className="flex h-screen bg-[#0b0f19] text-slate-100 overflow-hidden font-sans">
      {/* Toast System */}
      <Toast toasts={toasts} onDismiss={(id) => setToasts((prev) => prev.filter((t) => t.id !== id))} />

      {/* Sidebar Navigation */}
      <Sidebar
        activeTab={activeTab}
        onTabChange={(tab) => setActiveTab(tab)}
        roomBadgeCounts={{
          dirtyHk: dirtyTasksCount,
          todayArrivals: todayArrivals.length,
        }}
      />

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Header
          onQuickCheckIn={() => setIsQuickCheckInOpen(true)}
          onRefresh={handleRefreshAll}
          occupancyRate={currentMetrics.occupancyRate}
        />

        <main className="flex-1 overflow-y-auto p-6 space-y-6">
          {!hotelId && (
            <div className="p-4 rounded-2xl bg-amber-500/10 border border-amber-500/30 text-amber-200 text-xs flex items-center justify-between gap-4">
              <span>
                No active hotel property assignment is linked to this account yet. Assign your user to a verified property in Admin or sign in with hotel staff credentials.
              </span>
            </div>
          )}

          {hotelId && coreError && (
            <div className="p-4 rounded-2xl bg-rose-500/10 border border-rose-500/30 text-rose-200 text-xs flex items-center justify-between gap-4">
              <span>Live PMS sync failed: {coreError}</span>
              <button
                onClick={handleRefreshAll}
                className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-semibold shrink-0"
              >
                Retry Sync
              </button>
            </div>
          )}

          {hotelId && isCoreLoading && rooms.length === 0 && (
            <div className="p-6 rounded-2xl bg-[#111726]/80 border border-slate-800 text-slate-400 text-xs animate-pulse">
              Loading live hotel room inventory, folios, and telemetry...
            </div>
          )}

          {/* TAB 1: DASHBOARD */}
          {activeTab === 'dashboard' && (
            <div className="space-y-6 animate-in fade-in duration-200">
              {/* Top Operational KPI strip */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                <div className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-4.5 backdrop-blur-sm">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                      Total In-House Guests
                    </span>
                    <Users className="w-4 h-4 text-emerald-400" />
                  </div>
                  <div className="text-2xl font-extrabold text-white">
                    {currentMetrics.inHouseGuestsCount}
                  </div>
                  <div className="text-[11px] text-amber-400 font-semibold mt-1 flex items-center gap-1">
                    <Crown className="w-3 h-3" />
                    <span>{currentMetrics.vipInHouseCount} VIP guests currently on site</span>
                  </div>
                </div>

                <div className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-4.5 backdrop-blur-sm">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                      Available Ready Rooms
                    </span>
                    <BedDouble className="w-4 h-4 text-teal-400" />
                  </div>
                  <div className="text-2xl font-extrabold text-white">
                    {currentMetrics.availableRooms} / {currentMetrics.totalRooms}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    Ready for instant check-in allocation
                  </div>
                </div>

                <div className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-4.5 backdrop-blur-sm">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                      Daily ADR
                    </span>
                    <TrendingUp className="w-4 h-4 text-indigo-400" />
                  </div>
                  <div className="text-2xl font-extrabold text-white font-mono">
                    ৳{currentMetrics.adrBdt.toLocaleString()}
                  </div>
                  <div className="text-[11px] text-indigo-400 font-semibold mt-1">
                    RevPAR: ৳{currentMetrics.revParBdt.toLocaleString()}
                  </div>
                </div>

                <div className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-4.5 backdrop-blur-sm">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                      Gross Room & Folio Revenue
                    </span>
                    <DollarSign className="w-4 h-4 text-emerald-400" />
                  </div>
                  <div className="text-2xl font-extrabold text-emerald-400 font-mono">
                    ৳{currentMetrics.todayGrossRevenueBdt.toLocaleString()}
                  </div>
                  <div className="text-[11px] text-slate-400 mt-1">
                    {currentMetrics.occupiedRooms} active rooms billed
                  </div>
                </div>
              </div>

              {/* Multi-Channel Shield & AI Dynamic Pricing Live Control Panel */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Channel Manager Mini Banner */}
                <div 
                  onClick={() => setActiveTab('channel_manager')}
                  className="bg-gradient-to-r from-emerald-950/60 to-slate-900 border border-emerald-500/30 hover:border-emerald-500/50 rounded-2xl p-4.5 cursor-pointer transition-all hover:scale-[1.01] shadow-lg group"
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-400 bg-emerald-500/20 px-2.5 py-0.5 rounded-full border border-emerald-500/30 flex items-center gap-1.5">
                      <ShieldCheck className="w-3.5 h-3.5" />
                      Double-Booking Shield Active
                    </span>
                    <ArrowRight className="w-4 h-4 text-emerald-400 group-hover:translate-x-1 transition-transform" />
                  </div>
                  <h3 className="text-base font-bold text-white">
                    Multi-Channel OTA Auto-Sync
                  </h3>
                  <p className="text-xs text-slate-300 mt-1">
                    {rooms.length} property room units synchronized across Booking.com, Airbnb, and ShopnoJatra with atomic lock protection.
                  </p>
                  <div className="flex items-center gap-2 mt-3 text-[11px] font-mono text-emerald-400 font-bold">
                    <span>{channels.filter(c => c.status === 'active').length} active channels</span>
                    <span>•</span>
                    <span>{doubleBookingLocks.length} inventory locks tracked</span>
                  </div>
                </div>

                {/* AI Dynamic Pricing Mini Banner */}
                <div 
                  onClick={() => setActiveTab('dynamic_pricing')}
                  className="bg-gradient-to-r from-indigo-950/60 to-slate-900 border border-indigo-500/30 hover:border-indigo-500/50 rounded-2xl p-4.5 cursor-pointer transition-all hover:scale-[1.01] shadow-lg group"
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-purple-400 bg-purple-500/20 px-2.5 py-0.5 rounded-full border border-purple-500/30 flex items-center gap-1.5">
                      <Sparkles className="w-3.5 h-3.5" />
                      AI Demand Yield Engine
                    </span>
                    <ArrowRight className="w-4 h-4 text-indigo-400 group-hover:translate-x-1 transition-transform" />
                  </div>
                  <h3 className="text-base font-bold text-white">
                    Automated Holiday & Occupancy Rate Boost
                  </h3>
                  <p className="text-xs text-slate-300 mt-1">
                    {aiPricingRules.filter((r) => r.isActive).length} active rules monitoring upcoming holidays and demand spikes.
                  </p>
                  <div className="flex items-center gap-2 mt-3 text-[11px] font-mono text-indigo-300 font-bold">
                    <span>Projected Lift: +৳{Math.round(projectedDynamicLiftBdt).toLocaleString()}</span>
                    <span>•</span>
                    <span className="text-emerald-400">Avg Surge: +{avgSurgePct}%</span>
                  </div>
                </div>
              </div>

              {/* Occupancy Rate Live Gauge */}
              <OccupancyGauge
                occupancyRate={currentMetrics.occupancyRate}
                totalRooms={currentMetrics.totalRooms}
                availableRooms={currentMetrics.availableRooms}
                occupiedRooms={currentMetrics.occupiedRooms}
                cleaningRooms={currentMetrics.cleaningRooms}
                maintenanceRooms={currentMetrics.maintenanceRooms}
                trend={currentMetrics.occupancyTrend}
              />

              {/* Today's Operational Workflows: Arrivals and Departures */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <TodayArrivalsList
                  arrivals={todayArrivals}
                  onCheckIn={(res) => {
                    expressCheckInMutation.mutate({
                      bookingReference: res.bookingReference,
                      roomUnitId: res.roomUnitId || undefined,
                      guestName: res.guestName,
                      guestPhone: res.guestPhone,
                    });
                  }}
                  onViewDetails={(res) => setSelectedResForCard(res)}
                />

                <TodayDeparturesList
                  departures={todayDepartures}
                  onCheckOut={(res) => setSelectedResForCheckout(res)}
                  onViewDetails={(res) => setSelectedResForCard(res)}
                />
              </div>
            </div>
          )}

          {/* TAB 2: ROOM MANAGEMENT */}
          {activeTab === 'rooms' && (
            <div className="space-y-6 animate-in fade-in duration-200">
              <div>
                <h2 className="text-lg font-bold text-white tracking-wide">
                  Interactive Room Inventory Grid
                </h2>
                <p className="text-xs text-slate-400">
                  Inspect and toggle room status by floor, category, and maintenance condition.
                </p>
              </div>

              <RoomInventoryGrid
                rooms={rooms}
                onSelectRoom={(room) => setSelectedRoomForDetail(room)}
                onQuickToggleStatus={(room) => {
                  const nextOccupancy = room.occupancyStatus === 'vacant' ? 'occupied' : 'vacant';
                  updateRoomMutation.mutate({ roomId: room.id, occupancy: nextOccupancy });
                }}
              />
            </div>
          )}

          {/* TAB 3: RESERVATIONS */}
          {activeTab === 'reservations' && (
            <div className="space-y-6 animate-in fade-in duration-200">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-bold text-white tracking-wide">
                    Reservations & Booking Timeline
                  </h2>
                  <p className="text-xs text-slate-400">
                    Front desk check-in, check-out, and guest registration card workflows.
                  </p>
                </div>

                <button
                  onClick={() => setIsQuickCheckInOpen(true)}
                  className="px-4 py-2 bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold rounded-xl shadow-lg shadow-emerald-600/30 transition-all flex items-center gap-1.5"
                >
                  <KeyRound className="w-4 h-4" />
                  <span>New Guest Check-In</span>
                </button>
              </div>

              <ReservationList
                reservations={reservations}
                onViewGuestCard={(res) => setSelectedResForCard(res)}
                onCheckIn={(res) => {
                  expressCheckInMutation.mutate({
                    bookingReference: res.bookingReference,
                    roomUnitId: res.roomUnitId || undefined,
                    guestName: res.guestName,
                    guestPhone: res.guestPhone,
                  });
                }}
                onCheckOut={(res) => setSelectedResForCheckout(res)}
              />
            </div>
          )}

          {/* TAB 4: HOUSEKEEPING */}
          {activeTab === 'housekeeping' && (
            <div className="space-y-6 animate-in fade-in duration-200">
              <div>
                <h2 className="text-lg font-bold text-white tracking-wide">
                  Housekeeping Task Board (Kanban)
                </h2>
                <p className="text-xs text-slate-400">
                  Room cleaning status turnaround: Dirty → Cleaning → Inspection → Ready.
                </p>
              </div>

              <HousekeepingKanban
                tasks={housekeepingTasks}
                staff={staff}
                onTransitionStatus={(taskId, newStatus) => {
                  housekeepingTransitionMutation.mutate({ taskId, newStatus });
                }}
                onOpenAssignModal={(task) => setSelectedTaskForStaff(task)}
              />
            </div>
          )}

          {/* TAB: CHANNEL MANAGER & MULTI-CHANNEL CALENDAR AUTO-SYNC */}
          {activeTab === 'channel_manager' && (
            <div className="space-y-6 animate-in fade-in duration-200">
              <ChannelManagerDashboard
                channels={channels}
                mappings={channelMappings}
                locks={doubleBookingLocks}
                rooms={rooms}
                icalFeeds={icalFeeds}
                unavailableError={channelUnavailableError}
                onTriggerSync={async () => {
                  if (!hotelId) throw new Error('Verified hotel membership required.');
                  await pmsService.triggerManualSync(hotelId);
                  handleRefreshAll();
                }}
                onToggleAutoSync={async (channelId) => {
                  if (!hotelId) throw new Error('Verified hotel membership required.');
                  try {
                    await pmsService.toggleChannelAutoSync(hotelId, channelId);
                    handleRefreshAll();
                    addToast('info', 'ওটিএ অটো-সিঙ্ক সেটিংস আপডেট করা হয়েছে।');
                  } catch (err) {
                    addToast('error', err instanceof Error ? err.message : 'Unable to toggle auto-sync.');
                  }
                }}
                onSimulateBooking={async (params) => {
                  if (!hotelId) throw new Error('Verified hotel membership required.');
                  const res = await pmsService.simulateBooking(hotelId, params);
                  handleRefreshAll();
                  return res;
                }}
                onToast={addToast}
              />
            </div>
          )}

          {/* TAB: AI DYNAMIC PRICING SUITE */}
          {activeTab === 'dynamic_pricing' && (
            <div className="space-y-6 animate-in fade-in duration-200">
              <AiDynamicPricingSuite
                rules={aiPricingRules}
                recommendations={dynamicRecommendations}
                rooms={rooms}
                unavailableError={pricingUnavailableError}
                onToggleRule={async (ruleId) => {
                  if (!hotelId) throw new Error('Verified hotel membership required.');
                  try {
                    await pmsService.toggleAiPricingRule(hotelId, ruleId);
                    handleRefreshAll();
                    addToast('info', 'এআই প্রাইসিং রুল আপডেট করা হয়েছে।');
                  } catch (err) {
                    addToast('error', err instanceof Error ? err.message : 'Unable to update pricing rule.');
                  }
                }}
                onAddRule={async (rule) => {
                  if (!hotelId) throw new Error('Verified hotel membership required.');
                  await pmsService.addAiPricingRule(hotelId, rule);
                  handleRefreshAll();
                }}
                onApplyDynamicPricing={async (dates) => {
                  if (!hotelId) throw new Error('Verified hotel membership required.');
                  await pmsService.applyDynamicPricing(hotelId, dates);
                  handleRefreshAll();
                }}
                onToast={addToast}
              />
            </div>
          )}

          {/* TAB 5: RATE PLANS & INVENTORY */}
          {activeTab === 'rates' && (
            <div className="space-y-6 animate-in fade-in duration-200">
              <div>
                <h2 className="text-lg font-bold text-white tracking-wide">
                  Rate Plans, Seasonal Pricing & Room Blocks
                </h2>
                <p className="text-xs text-slate-400">
                  Manage dynamic pricing multipliers, weekend surges, and room availability blocks.
                </p>
              </div>

              <SeasonalPricingManager
                ratePlans={ratePlans}
                roomBlocks={roomBlocks}
                rooms={rooms}
                onTogglePlan={(planId) => {
                  const target = ratePlans.find((p) => p.id === planId);
                  toggleRatePlanMutation.mutate({ planId, nextActive: !(target?.isActive ?? false) });
                }}
                onAddPlan={(plan) => addRatePlanMutation.mutate(plan)}
                onOpenBlockModal={() => setIsRoomBlockModalOpen(true)}
                onReleaseBlock={(blockId) => releaseBlockMutation.mutate(blockId)}
              />
            </div>
          )}

          {/* TAB 6: REVENUE & REPORTS */}
          {activeTab === 'reports' && revenueAnalytics && (
            <div className="space-y-6 animate-in fade-in duration-200">
              <div>
                <h2 className="text-lg font-bold text-white tracking-wide">
                  Revenue Analytics & Hospitality Reports
                </h2>
                <p className="text-xs text-slate-400">
                  Daily ADR, RevPAR, channel distribution, and payout withdrawal ledger.
                </p>
              </div>

              <RevenueAnalytics
                analytics={revenueAnalytics}
                metrics={currentMetrics}
                onOpenWithdrawModal={() => setIsWithdrawModalOpen(true)}
              />

              <div className="bg-[#111726]/80 border border-slate-800 rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-white">Recent Property Payout Withdrawals</h3>
                  <span className="text-xs text-slate-400 font-mono">{payouts.length} records</span>
                </div>
                {payouts.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    No payout withdrawals requested yet. Use "Withdraw Payout" above to initiate a settlement transfer.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="text-slate-400 border-b border-slate-800">
                        <tr>
                          <th className="py-2 pr-4">Reference</th>
                          <th className="py-2 pr-4">Channel</th>
                          <th className="py-2 pr-4">Account</th>
                          <th className="py-2 pr-4">Amount (BDT)</th>
                          <th className="py-2 pr-4">Status</th>
                          <th className="py-2">Requested At</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/70">
                        {payouts.map((po) => (
                          <tr key={po.id} className="text-slate-200">
                            <td className="py-2.5 pr-4 font-mono font-bold text-emerald-400">{po.payoutReference}</td>
                            <td className="py-2.5 pr-4 uppercase">{po.channel}</td>
                            <td className="py-2.5 pr-4 font-mono text-slate-300">{po.accountReference}</td>
                            <td className="py-2.5 pr-4 font-mono font-bold">৳{po.amountBdt.toLocaleString()}</td>
                            <td className="py-2.5 pr-4 uppercase text-amber-300 font-semibold">{po.status}</td>
                            <td className="py-2.5 text-slate-400">{new Date(po.createdAt).toLocaleString()}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </main>
      </div>

      {/* ALL MODALS */}
      {/* 1. Quick Check In Modal */}
      <QuickCheckInModal
        isOpen={isQuickCheckInOpen}
        onClose={() => setIsQuickCheckInOpen(false)}
        availableRooms={availableRooms}
        onSubmit={(data) =>
          expressCheckInMutation.mutate({
            bookingReference: data.bookingReference,
            roomUnitId: data.roomUnitId,
            guestName: data.guestName,
            guestPhone: data.guestPhone,
          })
        }
      />

      {/* 2. Room Detail Modal */}
      <RoomDetailModal
        room={selectedRoomForDetail}
        isOpen={!!selectedRoomForDetail}
        onClose={() => setSelectedRoomForDetail(null)}
        onUpdateStatus={(roomId, occ, hk, maint) => {
          updateRoomMutation.mutate({
            roomId,
            occupancy: occ,
            housekeeping: hk,
            maintenance: maint,
          });
        }}
        onViewGuestRegistration={(resId) => {
          const res = reservations.find((r) => r.id === resId);
          if (res) setSelectedResForCard(res);
        }}
      />

      {/* 3. Guest Registration Card Modal */}
      <GuestRegistrationCard
        reservation={selectedResForCard}
        isOpen={!!selectedResForCard}
        onClose={() => setSelectedResForCard(null)}
        onCheckIn={(res) => {
          expressCheckInMutation.mutate({
            bookingReference: res.bookingReference,
            roomUnitId: res.roomUnitId || undefined,
            guestName: res.guestName,
            guestPhone: res.guestPhone,
          });
        }}
        onCheckOut={(res) => setSelectedResForCheckout(res)}
      />

      {/* 4. Check Out & Settle Folio Modal */}
      <CheckOutFolioModal
        reservation={selectedResForCheckout}
        isOpen={!!selectedResForCheckout}
        onClose={() => setSelectedResForCheckout(null)}
        onConfirmCheckOut={(reservationId, extraCharges, notes) => {
          const target = reservations.find((r) => r.id === reservationId);
          checkOutMutation.mutate({
            folioId: target?.folioId,
            extraChargesBdt: extraCharges,
            notes,
            balanceDueBdt: target?.folio.balanceDueBdt ?? 0,
          });
        }}
      />

      {/* 5. Housekeeping Assign Staff Modal */}
      <AssignStaffModal
        task={selectedTaskForStaff}
        staff={staff}
        isOpen={!!selectedTaskForStaff}
        onClose={() => setSelectedTaskForStaff(null)}
        onAssign={(taskId, staffId) => {
          staffAssignmentMutation.mutate({ taskId, staffId });
        }}
      />

      {/* 6. Room Availability Block Modal */}
      <RoomBlockModal
        isOpen={isRoomBlockModalOpen}
        onClose={() => setIsRoomBlockModalOpen(false)}
        rooms={rooms}
        onSubmit={(block) => addBlockMutation.mutate(block)}
      />

      {/* 7. Withdraw Revenue Payout Modal */}
      <WithdrawPayoutModal
        isOpen={isWithdrawModalOpen}
        onClose={() => setIsWithdrawModalOpen(false)}
        availableBalanceBdt={Math.round(currentMetrics.monthGrossRevenueBdt * 0.88)}
        onConfirmPayout={(amount, channel, account) => {
          requestPayoutMutation.mutate({ amount, channel, account });
        }}
      />
    </div>
  );
}
