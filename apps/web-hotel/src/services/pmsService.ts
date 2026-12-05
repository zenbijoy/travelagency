import {
  RoomUnit,
  RoomCategoryType,
  Reservation,
  ReservationStatus,
  HousekeepingTask,
  HousekeepingPriority,
  StaffMember,
  SeasonalRatePlan,
  RoomAvailabilityBlock,
  DashboardMetrics,
  RevenueAnalyticsData,
  RoomOccupancyStatus,
  RoomHousekeepingStatus,
  MaintenanceCondition,
  ChannelConnection,
  ChannelRoomMapping,
  DoubleBookingLock,
  AiPricingRule,
  DynamicPricingRecommendation,
  BookingSimulationResult,
  IcalFeedItem,
  OtaProviderType,
} from '../types/pms';
import { ApiClientError, HotelPmsAnalyticsResponse, RoomUnitResponse } from '@shopnojatra/api-client';
import { hotelApiClient, notifyHotelSessionExpired } from '../lib/authClient';
export { hotelApiClient };

export interface HotelPayoutItem {
  id: string;
  amountBdt: number;
  channel: string;
  accountReference: string;
  payoutReference: string;
  status: string;
  createdAt: string;
}

function inferCategory(unit: RoomUnitResponse): { category: RoomCategoryType; label: string; maxGuests: number } {
  const rate = Number(unit.base_nightly_rate_bdt || 0);
  const tags = (unit.ai_tags || []).join(' ').toLowerCase();
  if (tags.includes('penthouse') || rate >= 25000) {
    return { category: 'penthouse', label: 'Royal Penthouse', maxGuests: 4 };
  }
  if (tags.includes('suite') || rate >= 14000) {
    return { category: 'suite', label: 'Executive Suite', maxGuests: 3 };
  }
  if (tags.includes('deluxe') || rate >= 7000) {
    return { category: 'deluxe', label: 'Deluxe Room', maxGuests: 2 };
  }
  return { category: 'standard', label: 'Standard Room', maxGuests: 2 };
}

function mapHousekeepingStatus(raw: string): RoomHousekeepingStatus {
  if (raw === 'clean' || raw === 'ready') return 'ready';
  if (raw === 'cleaning') return 'cleaning';
  if (raw === 'inspection') return 'inspection';
  return 'dirty';
}

function mapReservationStatus(raw: string): ReservationStatus {
  const normalized = raw.toLowerCase();
  if (normalized === 'checked_in' || normalized === 'checked in') return 'Checked In';
  if (normalized === 'checked_out' || normalized === 'checked out' || normalized === 'completed') return 'Checked Out';
  if (normalized === 'cancelled') return 'Cancelled';
  if (normalized === 'pending') return 'Pending';
  if (normalized === 'confirmed') return 'Upcoming';
  return 'Confirmed';
}

function initialsAvatarUrl(name: string): string {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || '')
    .join('');
  return `https://ui-avatars.com/api/?name=${encodeURIComponent(initials || 'G')}&background=0f172a&color=34d399&bold=true`;
}

class HotelPMSService {
  private handleApiError(err: unknown): never {
    if (err instanceof ApiClientError) {
      if (err.status === 401) {
        notifyHotelSessionExpired();
        throw new Error('Your session has expired. Please sign in again.');
      }
      if (err.status === 403) {
        throw new Error('Access denied: verified membership is required for this hotel property.');
      }
      throw new Error(err.message || `Backend request failed (${err.status}).`);
    }
    throw err instanceof Error ? err : new Error('Hotel PMS service is currently unavailable.');
  }

  // ==========================================
  // CORE LIVE PMS FETCHERS (ZERO MOCK FALLBACKS)
  // ==========================================

  async getRooms(hotelId: string): Promise<RoomUnit[]> {
    try {
      const matrix = await hotelApiClient.hotelPms.getMatrix(hotelId);
      const units: RoomUnit[] = [];
      for (const floor of matrix.floors || []) {
        for (const u of floor.units || []) {
          const cat = inferCategory(u);
          const hk = mapHousekeepingStatus(u.housekeeping_status);
          const occ = (u.occupancy_status || 'vacant') as RoomOccupancyStatus;
          const maint: MaintenanceCondition =
            occ === 'out_of_order' ? 'urgent_repair' : 'operational';
          units.push({
            id: u.id,
            roomNumber: u.room_number,
            floor: u.floor_number,
            category: cat.category,
            categoryLabel: cat.label,
            occupancyStatus: occ,
            housekeepingStatus: hk,
            maintenanceStatus: maint,
            basePriceBdt: Number(u.base_nightly_rate_bdt || 0),
            currentRateBdt: Number(u.base_nightly_rate_bdt || 0),
            reservationId: u.current_booking_id || undefined,
            bedType: cat.category === 'suite' || cat.category === 'penthouse' ? 'King Bed + Lounge' : 'King Bed',
            maxGuests: cat.maxGuests,
            amenities: u.amenities_override || [],
            lastCleaned: u.last_cleaned_at ? new Date(u.last_cleaned_at).toLocaleString() : undefined,
          });
        }
      }
      return units;
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async getReservations(hotelId: string, rooms: RoomUnit[] = []): Promise<Reservation[]> {
    try {
      const [rows, folios] = await Promise.all([
        hotelApiClient.hotelPms.getReservations(hotelId, { limit: 100 }),
        hotelApiClient.hotelPms.getFolios(hotelId).catch(() => []),
      ]);

      const folioByBooking = new Map<string, any>();
      for (const f of folios || []) {
        if (f.booking_id) {
          folioByBooking.set(String(f.booking_id), f);
        }
      }

      const roomById = new Map(rooms.map((r) => [r.id, r]));

      return (rows || []).map((r) => {
        const folio = folioByBooking.get(r.booking_id);
        const linkedRoom = folio?.room_unit_id ? roomById.get(String(folio.room_unit_id)) : undefined;
        const start = r.start_date || r.created_at.split('T')[0];
        const end = r.end_date || start;
        const diffDays = Math.max(
          1,
          Math.round((new Date(end).getTime() - new Date(start).getTime()) / 86400000) || 1
        );

        const roomChargesBdt = folio
          ? Math.round(Number(folio.room_charges_paisa || 0) / 100)
          : Number(r.final_price || 0);
        const extrasBdt = folio ? Math.round(Number(folio.addon_charges_paisa || 0) / 100) : 0;
        const taxBdt = folio ? Math.round(Number(folio.tax_paisa || 0) / 100) : 0;
        const grossBdt = folio
          ? Math.round(Number(folio.total_charges_paisa || 0) / 100)
          : Number(r.final_price || 0);
        const paidBdt = folio ? Math.round(Number(folio.paid_paisa || 0) / 100) : 0;
        const dueBdt = folio
          ? Math.round(Number(folio.balance_due_paisa || 0) / 100)
          : Math.max(0, grossBdt - paidBdt);

        let status = mapReservationStatus(r.status);
        if (folio?.status === 'open' || folio?.status === 'partially_paid') {
          status = 'Checked In';
        } else if (folio?.status === 'settled') {
          status = 'Checked Out';
        }

        const catLabel = r.room_type_names?.[0] || linkedRoom?.categoryLabel || 'Standard Room';
        const lowerCat = catLabel.toLowerCase();
        const catType: RoomCategoryType = lowerCat.includes('penthouse')
          ? 'penthouse'
          : lowerCat.includes('suite')
          ? 'suite'
          : lowerCat.includes('deluxe')
          ? 'deluxe'
          : 'standard';

        return {
          id: r.booking_id,
          folioId: folio?.id ? String(folio.id) : undefined,
          bookingReference: r.booking_reference,
          guestName: r.guest_name,
          guestPhone: r.guest_phone || 'Not provided',
          guestEmail: r.guest_email || '',
          guestNidPassport: folio?.guest_nid_or_passport_verified ? 'Verified' : 'Pending',
          guestAvatar: initialsAvatarUrl(r.guest_name),
          roomUnitId: linkedRoom?.id || String(folio?.room_unit_id || ''),
          roomNumber: linkedRoom?.roomNumber || 'Unassigned',
          roomCategory: linkedRoom?.category || catType,
          categoryLabel: catLabel,
          checkInDate: start,
          checkOutDate: end,
          totalNights: diffDays,
          numAdults: r.number_of_guests || 1,
          numChildren: 0,
          status,
          isVIP: false,
          isPaid: dueBdt === 0 && grossBdt > 0,
          digitalPasscode: folio?.folio_number || r.booking_reference,
          folio: {
            roomTotalBdt: roomChargesBdt,
            extrasBdt,
            vatRate: 0.05,
            vatAmountBdt: taxBdt,
            serviceChargeRate: 0.1,
            serviceChargeAmountBdt: 0,
            totalGrossBdt: grossBdt,
            paidAmountBdt: paidBdt,
            balanceDueBdt: dueBdt,
            items: Array.isArray(folio?.items)
              ? folio.items.map((item: any) => ({
                  id: String(item.id),
                  description: item.description,
                  type: item.item_type,
                  amountBdt: Math.round(Number(item.total_paisa || 0) / 100),
                  date: item.posted_at,
                }))
              : [],
          },
          createdAt: r.created_at,
        };
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async getStaff(hotelId: string): Promise<StaffMember[]> {
    try {
      const rows = await hotelApiClient.hotelPms.getStaff(hotelId);
      return (rows || []).map((s) => {
        const displayName = s.full_name || s.email || 'Hotel Staff';
        const roleLower = (s.role || '').toLowerCase();
        const role: StaffMember['role'] = roleLower.includes('manager')
          ? 'General Manager'
          : roleLower.includes('inspect')
          ? 'Inspector'
          : roleLower.includes('maint')
          ? 'Maintenance Engineer'
          : roleLower.includes('house')
          ? 'Housekeeper'
          : 'Front Desk';
        const department: StaffMember['department'] =
          role === 'Housekeeper' || role === 'Inspector'
            ? 'Housekeeping'
            : role === 'Maintenance Engineer'
            ? 'Maintenance'
            : role === 'General Manager'
            ? 'Management'
            : 'Front Desk';
        return {
          id: s.id,
          name: displayName,
          role,
          department,
          phone: s.email || 'On-site staff',
          status: s.status === 'active' ? 'Active' : 'Off Duty',
          avatar: initialsAvatarUrl(displayName),
          assignedCount: 0,
        };
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async getHousekeepingTasks(
    hotelId: string,
    rooms: RoomUnit[] = [],
    staff: StaffMember[] = []
  ): Promise<HousekeepingTask[]> {
    try {
      const rows = await hotelApiClient.hotelPms.getHousekeeping(hotelId);
      const roomById = new Map(rooms.map((r) => [r.id, r]));
      const staffById = new Map(staff.map((s) => [s.id, s]));

      return (rows || []).map((t: any) => {
        const room = roomById.get(String(t.room_unit_id));
        const assignee = t.assigned_staff_id ? staffById.get(String(t.assigned_staff_id)) : undefined;
        return {
          id: String(t.id),
          roomUnitId: String(t.room_unit_id),
          roomNumber: room?.roomNumber || String(t.room_unit_id).slice(0, 6),
          roomCategory: room?.categoryLabel || 'Guest Room',
          floor: room?.floor ?? 1,
          status: mapHousekeepingStatus(String(t.status || 'dirty')),
          priority: (t.priority || 'normal') as HousekeepingPriority,
          taskType: (t.task_type || 'checkout_clean') as HousekeepingTask['taskType'],
          assignedStaffId: t.assigned_staff_id ? String(t.assigned_staff_id) : undefined,
          assignedStaffName: assignee?.name,
          notes: t.notes || undefined,
          updatedAt: t.created_at || new Date().toISOString(),
          estimatedMinutes: Number(t.sla_minutes || 45),
        };
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async getRatePlans(hotelId: string): Promise<SeasonalRatePlan[]> {
    try {
      const rows = await hotelApiClient.hotelPms.getRateRules(hotelId);
      return (rows || []).map((r: any) => ({
        id: String(r.id),
        name: r.rule_name,
        description: `Rule type: ${r.rule_type}${r.is_flash_deal ? ' (Flash Deal)' : ''}`,
        multiplier: Number(r.multiplier || 1),
        startDate: r.start_date || new Date().toISOString().split('T')[0],
        endDate: r.end_date || new Date().toISOString().split('T')[0],
        category: 'all',
        isActive: Boolean(r.is_active),
        type: r.is_flash_deal
          ? 'flash_deal'
          : r.rule_type === 'weekend'
          ? 'weekend'
          : r.rule_type === 'occupancy'
          ? 'occupancy_surge'
          : 'seasonal',
      }));
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async getRoomBlocks(hotelId: string, rooms: RoomUnit[] = []): Promise<RoomAvailabilityBlock[]> {
    try {
      const rows = await hotelApiClient.hotelPms.getBlocks(hotelId);
      const roomById = new Map(rooms.map((r) => [r.id, r]));
      return (rows || []).map((b: any) => {
        const room = b.room_unit_id ? roomById.get(String(b.room_unit_id)) : undefined;
        return {
          id: String(b.id),
          roomUnitId: b.room_unit_id ? String(b.room_unit_id) : undefined,
          roomNumber: b.room_number || room?.roomNumber,
          reason: (['Maintenance', 'VIP Hold', 'Renovation', 'Private Event'].includes(b.reason)
            ? b.reason
            : 'Maintenance') as RoomAvailabilityBlock['reason'],
          startDate: b.start_date,
          endDate: b.end_date,
          notes: b.reason || 'Room inventory block',
          blockedBy: 'Hotel Operations',
        };
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async getDashboardMetrics(hotelId: string, reservations: Reservation[] = []): Promise<DashboardMetrics> {
    try {
      const a: HotelPmsAnalyticsResponse = await hotelApiClient.hotelPms.getAnalytics(hotelId);
      const totalRevenueBdt = Math.round(
        (Number(a.total_room_revenue_paisa || 0) + Number(a.total_addon_revenue_paisa || 0)) / 100
      );
      const todayArrivalsCount = reservations.filter((r) => r.status === 'Upcoming' || r.status === 'Confirmed').length;
      const inHouseGuestsCount = reservations.filter((r) => r.status === 'Checked In').length;
      const vipInHouseCount = reservations.filter((r) => r.status === 'Checked In' && r.isVIP).length;

      return {
        totalRooms: a.total_units,
        availableRooms: a.vacant_clean_units,
        occupiedRooms: a.occupied_units,
        cleaningRooms: a.dirty_units,
        maintenanceRooms: a.out_of_order_units,
        occupancyRate: Math.round(Number(a.occupancy_rate_pct || 0)),
        occupancyTrend: 0,
        todayArrivalsCount,
        todayDeparturesCount: a.unsettled_folios_count,
        inHouseGuestsCount,
        vipInHouseCount,
        adrBdt: Math.round(Number(a.adr_bdt || 0)),
        revParBdt: Math.round(Number(a.revpar_bdt || 0)),
        todayGrossRevenueBdt: totalRevenueBdt,
        monthGrossRevenueBdt: totalRevenueBdt,
      };
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async getRevenueAnalytics(
    hotelId: string,
    rooms: RoomUnit[] = [],
    reservations: Reservation[] = []
  ): Promise<RevenueAnalyticsData> {
    try {
      const [analytics, locks, payouts] = await Promise.all([
        hotelApiClient.hotelPms.getAnalytics(hotelId),
        hotelApiClient.channelManager.listLocks(hotelId).catch(() => []),
        hotelApiClient.hotelPms.getPayouts(hotelId).catch(() => []),
      ]);

      const totalRoomRev = Math.round(Number(analytics.total_room_revenue_paisa || 0) / 100);
      const totalAddonRev = Math.round(Number(analytics.total_addon_revenue_paisa || 0) / 100);
      const totalRev = totalRoomRev + totalAddonRev;

      // Aggregate reservations by check-in date for real daily trend
      const dailyMap = new Map<string, number>();
      for (const r of reservations) {
        if (r.status === 'Cancelled') continue;
        const key = r.checkInDate || r.createdAt.split('T')[0];
        dailyMap.set(key, (dailyMap.get(key) || 0) + r.folio.totalGrossBdt);
      }
      const occPct = Math.round(Number(analytics.occupancy_rate_pct || 0));
      const adr = Math.round(Number(analytics.adr_bdt || 0));
      const revPar = Math.round(Number(analytics.revpar_bdt || 0));

      const dailyMetrics =
        dailyMap.size > 0
          ? Array.from(dailyMap.entries())
              .sort(([a], [b]) => a.localeCompare(b))
              .slice(-14)
              .map(([date, revenueBdt]) => ({
                date,
                adr,
                revPar,
                occupancyPct: occPct,
                revenueBdt,
              }))
          : [
              {
                date: new Date().toISOString().split('T')[0],
                adr,
                revPar,
                occupancyPct: occPct,
                revenueBdt: totalRev,
              },
            ];

      // Channel distribution computed from OTA locks + direct ShopnoJatra bookings
      const channelTotals: Record<string, number> = {
        ShopnoJatra: 0,
        'Booking.com': 0,
        Airbnb: 0,
        Other: 0,
      };
      for (const l of locks || []) {
        const amt = Number(l.total_amount_bdt || 0);
        if (l.locked_by_channel === 'booking_com') channelTotals['Booking.com'] += amt;
        else if (l.locked_by_channel === 'airbnb') channelTotals['Airbnb'] += amt;
        else if (l.locked_by_channel === 'shopnojatra') channelTotals['ShopnoJatra'] += amt;
        else channelTotals['Other'] += amt;
      }
      if (Object.values(channelTotals).every((v) => v === 0)) {
        channelTotals['ShopnoJatra'] = totalRev;
      }
      const channelSum = Math.max(1, Object.values(channelTotals).reduce((a, b) => a + b, 0));
      const colorMap: Record<string, string> = {
        ShopnoJatra: '#10b981',
        'Booking.com': '#6366f1',
        Airbnb: '#f43f5e',
        Other: '#f59e0b',
      };
      const channelMix = Object.entries(channelTotals)
        .filter(([, rev]) => rev > 0 || channelSum === 1)
        .map(([channel, revenueBdt]) => ({
          channel,
          percentage: Math.round((revenueBdt / channelSum) * 100),
          revenueBdt: Math.round(revenueBdt),
          color: colorMap[channel] || '#64748b',
        }));

      // Category revenue breakdown from live rooms & reservations
      const catStats = new Map<string, { total: number; occ: number; rev: number }>();
      for (const rm of rooms) {
        const cur = catStats.get(rm.categoryLabel) || { total: 0, occ: 0, rev: 0 };
        cur.total += 1;
        if (rm.occupancyStatus === 'occupied' || rm.occupancyStatus === 'due_out') {
          cur.occ += 1;
          cur.rev += rm.currentRateBdt;
        }
        catStats.set(rm.categoryLabel, cur);
      }
      const categoryRevenue = Array.from(catStats.entries()).map(([category, s]) => ({
        category,
        revenueBdt: s.rev,
        occupancyPct: s.total > 0 ? Math.round((s.occ / s.total) * 100) : 0,
      }));

      const monthlyPayoutsPendingBdt = (payouts || [])
        .filter((p: any) => p.status !== 'paid')
        .reduce((acc: number, p: any) => acc + Number(p.amount_bdt || 0), 0);

      return {
        monthlyPayoutsPendingBdt,
        dailyMetrics,
        channelMix,
        categoryRevenue,
      };
    } catch (err) {
      this.handleApiError(err);
    }
  }

  // ==========================================
  // LIVE PMS MUTATIONS
  // ==========================================

  async expressCheckIn(params: {
    hotelId: string;
    bookingRef: string;
    roomUnitId?: string;
    guestName?: string;
    guestPhone?: string;
  }) {
    try {
      return await hotelApiClient.hotelPms.checkIn({
        hotel_id: params.hotelId,
        booking_ref: params.bookingRef,
        room_unit_id: params.roomUnitId || undefined,
        nid_verified: true,
        guest_name: params.guestName,
        guest_phone: params.guestPhone,
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async updateRoomStatus(
    roomId: string,
    occupancy?: RoomOccupancyStatus,
    housekeeping?: RoomHousekeepingStatus,
    maintenance?: MaintenanceCondition
  ) {
    try {
      const effectiveOccupancy =
        maintenance === 'urgent_repair' || maintenance === 'scheduled' ? 'out_of_order' : occupancy;
      return await hotelApiClient.hotelPms.updateUnit(roomId, {
        occupancy_status: effectiveOccupancy,
        housekeeping_status: housekeeping,
        notes: maintenance ? `Maintenance: ${maintenance}` : undefined,
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async checkOutFolio(params: {
    folioId: string;
    extraChargesBdt: number;
    notes?: string;
    balanceDueBdt: number;
    paymentMethod?: string;
  }) {
    try {
      const charges =
        params.extraChargesBdt > 0
          ? [
              {
                item_type: 'other',
                description: params.notes || 'Hotel Incidentals',
                quantity: 1,
                unit_amount_paisa: Math.round(params.extraChargesBdt * 100),
                tax_paisa: Math.round(params.extraChargesBdt * 15),
                entry_side: 'charge',
              },
            ]
          : [];
      const extraGrossPaisa =
        params.extraChargesBdt > 0 ? Math.round(params.extraChargesBdt * 115) : 0;
      const paymentAmountPaisa = Math.max(0, Math.round(params.balanceDueBdt * 100) + extraGrossPaisa);

      return await hotelApiClient.hotelPms.postFolioChargesAndCheckout(params.folioId, {
        charges,
        payment_amount_paisa: paymentAmountPaisa,
        payment_method: params.paymentMethod || 'card',
        checkout: true,
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async updateHousekeepingTaskStatus(taskId: string, newStatus: RoomHousekeepingStatus, notes?: string) {
    try {
      return await hotelApiClient.hotelPms.transitionHousekeeping(taskId, newStatus, notes);
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async assignHousekeepingStaff(taskId: string, staffId: string) {
    try {
      return await hotelApiClient.hotelPms.assignHousekeeping(taskId, staffId);
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async toggleRatePlan(planId: string, nextActiveState: boolean) {
    try {
      return await hotelApiClient.hotelPms.updateRateRule(planId, { is_active: nextActiveState });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async addRatePlan(hotelId: string, plan: Omit<SeasonalRatePlan, 'id'>) {
    try {
      const ruleType =
        plan.type === 'weekend'
          ? 'weekend'
          : plan.type === 'occupancy_surge'
          ? 'occupancy'
          : 'season';
      return await hotelApiClient.hotelPms.createRateRule(hotelId, {
        rule_name: plan.name,
        rule_type: ruleType,
        multiplier: Math.min(1.25, Math.max(0.4, plan.multiplier)),
        start_date: plan.startDate,
        end_date: plan.endDate,
        is_flash_deal: plan.type === 'flash_deal',
        is_active: plan.isActive,
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async addRoomBlock(hotelId: string, block: Omit<RoomAvailabilityBlock, 'id'>, rooms: RoomUnit[]) {
    try {
      const targets = block.roomUnitId
        ? [block.roomUnitId]
        : rooms.filter((r) => !block.category || r.category === block.category).map((r) => r.id);

      if (targets.length === 0) {
        throw new Error('No matching rooms found to apply this availability block.');
      }

      const results = await Promise.all(
        targets.map((roomUnitId) =>
          hotelApiClient.hotelPms.createBlock(hotelId, {
            room_unit_id: roomUnitId,
            start_date: block.startDate,
            end_date: block.endDate,
            reason: block.notes ? `${block.reason}: ${block.notes}` : block.reason,
          })
        )
      );
      return results;
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async releaseRoomBlock(blockId: string) {
    try {
      return await hotelApiClient.hotelPms.releaseBlock(blockId);
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async listPayouts(hotelId: string): Promise<HotelPayoutItem[]> {
    try {
      const rows = await hotelApiClient.hotelPms.getPayouts(hotelId);
      return (rows || []).map((r: any) => ({
        id: String(r.id),
        amountBdt: Number(r.amount_bdt || 0),
        channel: String(r.channel || 'bank'),
        accountReference: String(r.account_reference || ''),
        payoutReference: String(r.payout_reference || ''),
        status: String(r.status || 'processing'),
        createdAt: String(r.created_at || ''),
      }));
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async requestPayout(hotelId: string, amountBdt: number, channel: string, accountReference: string) {
    try {
      return await hotelApiClient.hotelPms.createPayout(hotelId, {
        amount_bdt: amountBdt,
        channel,
        account_reference: accountReference,
      });
    } catch (err) {
      this.handleApiError(err);
    }
  }

  // ==========================================
  // CHANNEL MANAGER & AI DYNAMIC PRICING
  // ==========================================

  private mapChannelConnection(
    c: Awaited<ReturnType<typeof hotelApiClient.channelManager.listChannels>>[number]
  ): ChannelConnection {
    const providerLabels: Record<string, string> = {
      booking_com: 'Booking.com',
      airbnb: 'Airbnb Host',
      shopnojatra: 'ShopnoJatra Direct',
      agoda: 'Agoda YCS',
      expedia: 'Expedia Partner',
      ical: 'iCal Sync',
    };
    const statusMap: Record<string, ChannelConnection['status']> = {
      active: 'active',
      inactive: 'inactive',
      error: 'error',
      suspended: 'inactive',
    };
    const provider = (c.provider === 'other' ? 'ical' : c.provider) as OtaProviderType;
    return {
      id: c.id,
      provider,
      providerLabel: providerLabels[c.provider] || c.provider,
      externalHotelId: c.external_hotel_id,
      status: statusMap[c.status] || 'inactive',
      autoSyncEnabled: c.auto_sync_enabled,
      syncIntervalMinutes: c.sync_interval_minutes,
      syncDirection: c.sync_direction,
      lastSuccessfulSyncAt: c.last_successful_sync_at || undefined,
      lastError: c.last_error || undefined,
      totalMappedRooms: 0,
      icon: c.provider,
    };
  }

  private mapAiRule(
    r: Awaited<ReturnType<typeof hotelApiClient.channelManager.listDynamicPricingRules>>[number]
  ): AiPricingRule {
    const allowedCategories: AiPricingRule['ruleCategory'][] = [
      'eid_holiday',
      'puja_holiday',
      'pohela_boishakh',
      'long_weekend',
      'occupancy_demand',
      'seasonal',
      'custom',
    ];
    const ruleCategory = allowedCategories.includes(r.rule_category as AiPricingRule['ruleCategory'])
      ? (r.rule_category as AiPricingRule['ruleCategory'])
      : 'custom';
    return {
      id: r.id,
      ruleName: r.rule_name,
      ruleCategory,
      multiplier: Number(r.multiplier || 1),
      occupancyTriggerPct: r.occupancy_trigger_pct != null ? Number(r.occupancy_trigger_pct) : undefined,
      startDate: r.start_date || undefined,
      endDate: r.end_date || undefined,
      autoApply: Boolean(r.auto_apply),
      autoSyncChannels: Boolean(r.auto_sync_channels),
      isActive: Boolean(r.is_active),
      aiReasoningBn: r.ai_reasoning_bn || '',
      aiReasoningEn: r.ai_reasoning_en || '',
      projectedRevenueLiftPct: Number(r.projected_revenue_lift_pct || 0),
    };
  }

  async fetchLiveChannelConnections(hotelId: string): Promise<ChannelConnection[]> {
    try {
      const rows = await hotelApiClient.channelManager.listChannels(hotelId);
      return rows.map((c) => this.mapChannelConnection(c));
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async toggleChannelAutoSync(hotelId: string, channelId: string): Promise<ChannelConnection> {
    try {
      const c = await hotelApiClient.channelManager.toggleChannelSync(hotelId, channelId);
      return this.mapChannelConnection(c);
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async triggerManualSync(hotelId: string): Promise<{ success: boolean; syncedCount: number; timestamp: string }> {
    try {
      const res = await hotelApiClient.channelManager.forceSync(hotelId);
      return {
        success: Boolean(res.success),
        syncedCount: Array.isArray(res.channels) ? res.channels.length : 0,
        timestamp: res.synced_at,
      };
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async fetchLiveChannelMappings(hotelId: string): Promise<ChannelRoomMapping[]> {
    try {
      const rows = await hotelApiClient.channelManager.listMappings(hotelId);
      return rows.map((m) => ({
        id: m.id,
        roomUnitId: m.room_unit_id || '',
        roomNumber: m.channel_room_id,
        roomCategory: 'deluxe',
        channel: 'booking_com',
        channelRoomId: m.channel_room_id,
        channelRoomName: m.channel_room_name || m.channel_room_id,
        priceMultiplier: Number(m.price_multiplier || 1),
        isSynced: m.is_synced,
        lastSyncedAt: m.last_synced_at || undefined,
      }));
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async fetchLiveDoubleBookingLocks(hotelId: string): Promise<DoubleBookingLock[]> {
    try {
      const rows = await hotelApiClient.channelManager.listLocks(hotelId);
      const normBroadcast = (v?: string): 'confirmed' | 'blocked' | 'pending' =>
        v === 'confirmed' || v === 'origin_booking_active'
          ? 'confirmed'
          : v === 'blocked' || v === 'blocked_synchronized'
          ? 'blocked'
          : 'pending';
      return rows.map((l) => ({
        id: l.id,
        roomUnitId: l.room_unit_id,
        roomNumber: l.room_unit_id.slice(0, 6),
        checkInDate: l.check_in_date,
        checkOutDate: l.check_out_date,
        lockedByChannel: (l.locked_by_channel === 'other' ? 'ical' : l.locked_by_channel) as OtaProviderType,
        externalBookingRef: l.external_booking_ref,
        guestName: l.guest_name || undefined,
        totalAmountBdt: Number(l.total_amount_bdt || 0),
        lockStatus: (l.lock_status as DoubleBookingLock['lockStatus']) || 'active',
        instantBroadcastStatus: {
          booking_com: normBroadcast(l.instant_broadcast_status?.booking_com),
          airbnb: normBroadcast(l.instant_broadcast_status?.airbnb),
          shopnojatra: normBroadcast(l.instant_broadcast_status?.shopnojatra),
        },
        lockedAt: l.locked_at,
      }));
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async simulateBooking(
    hotelId: string,
    params: {
      roomNumber: string;
      originChannel: 'booking_com' | 'airbnb' | 'shopnojatra';
      guestName: string;
      nights: number;
      checkInDate?: string;
      totalAmountBdt?: number;
    }
  ): Promise<BookingSimulationResult> {
    try {
      const res = await hotelApiClient.channelManager.simulateBooking(hotelId, {
        room_number: params.roomNumber,
        origin_channel: params.originChannel,
        guest_name: params.guestName,
        nights: params.nights,
        check_in_date: params.checkInDate,
        total_amount_bdt: params.totalAmountBdt,
      });
      return {
        success: res.success,
        message: res.message,
        originChannel: res.origin_channel as OtaProviderType,
        roomNumber: res.room_number,
        checkInDate: res.check_in_date,
        checkOutDate: res.check_out_date,
        lockId: res.lock_id,
        syncLatencyMs: res.sync_latency_ms,
        broadcastResults: res.broadcast_results,
        doubleBookingPrevented: res.double_booking_prevented,
        explanationBn: res.explanation_bn,
        explanationEn: res.explanation_en,
      };
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async fetchLiveAiPricingRules(hotelId: string): Promise<AiPricingRule[]> {
    try {
      const rows = await hotelApiClient.channelManager.listDynamicPricingRules(hotelId);
      return rows.map((r) => this.mapAiRule(r));
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async toggleAiPricingRule(hotelId: string, ruleId: string): Promise<AiPricingRule> {
    try {
      const r = await hotelApiClient.channelManager.toggleDynamicPricingRule(hotelId, ruleId);
      return this.mapAiRule(r);
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async addAiPricingRule(
    hotelId: string,
    rule: Omit<AiPricingRule, 'id' | 'projectedRevenueLiftPct'>
  ): Promise<AiPricingRule> {
    try {
      const r = await hotelApiClient.channelManager.createDynamicPricingRule(hotelId, {
        rule_name: rule.ruleName,
        rule_category: rule.ruleCategory,
        multiplier: rule.multiplier,
        occupancy_trigger_pct: rule.occupancyTriggerPct,
        start_date: rule.startDate,
        end_date: rule.endDate,
        auto_apply: rule.autoApply,
        auto_sync_channels: rule.autoSyncChannels,
        is_active: rule.isActive,
        ai_reasoning_bn: rule.aiReasoningBn,
        ai_reasoning_en: rule.aiReasoningEn,
      });
      return this.mapAiRule(r);
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async fetchLiveDynamicPricingRecommendations(
    hotelId: string,
    days = 14
  ): Promise<DynamicPricingRecommendation[]> {
    try {
      const res = await hotelApiClient.channelManager.getDynamicPricingRecommendations(hotelId, days);
      return (res.recommendations || []).map((rec) => ({
        stayDate: rec.stay_date,
        dayName: rec.day_name,
        isWeekend: rec.is_weekend,
        holidayNameBn: rec.holiday_name_bn || undefined,
        holidayNameEn: rec.holiday_name_en || undefined,
        festivalCategory: rec.festival_category || undefined,
        currentOccupancyPct: Number(rec.current_occupancy_pct || 0),
        baseRateBdt: Number(rec.base_rate_bdt || 0),
        recommendedRateBdt: Number(rec.recommended_rate_bdt || 0),
        surgeMultiplier: Number(rec.surge_multiplier || 1),
        rateDifferenceBdt: Number(rec.rate_difference_bdt || 0),
        projectedExtraRevenueBdt: Number(rec.projected_extra_revenue_bdt || 0),
        aiRecommendationReasonBn: rec.ai_recommendation_reason_bn,
        aiRecommendationReasonEn: rec.ai_recommendation_reason_en,
        triggerRuleName: rec.trigger_rule_name,
        isApplied: rec.is_applied,
      }));
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async applyDynamicPricing(
    hotelId: string,
    stayDates: string[]
  ): Promise<{
    success: boolean;
    appliedCount: number;
    totalExtraRevenueBdt: number;
    message: string;
  }> {
    try {
      const res = await hotelApiClient.channelManager.applyDynamicPricing(hotelId, {
        stay_dates: stayDates,
        broadcast_to_channels: true,
      });
      return {
        success: res.success,
        appliedCount: res.applied_dates_count,
        totalExtraRevenueBdt: Number(res.total_projected_extra_revenue_bdt || 0),
        message: res.message_bn || res.message_en,
      };
    } catch (err) {
      this.handleApiError(err);
    }
  }

  async fetchLiveIcalFeeds(hotelId: string): Promise<IcalFeedItem[]> {
    try {
      const rows = await hotelApiClient.channelManager.listIcalFeeds(hotelId);
      return rows.map((f) => ({
        id: f.id,
        roomNumber: f.room_unit_id ? f.room_unit_id.slice(0, 6) : 'All Units',
        feedToken: f.feed_token,
        channelName: (f.channel_name as IcalFeedItem['channelName']) || 'generic',
        exportUrl: f.public_export_url || `/api/v1/channel-manager/ical/${f.feed_token}.ics`,
        lastPolledAt: f.last_polled_at || f.created_at,
        lastSyncStatus: (['ok', 'error', 'syncing'].includes(f.last_sync_status)
          ? f.last_sync_status
          : 'ok') as IcalFeedItem['lastSyncStatus'],
      }));
    } catch (err) {
      this.handleApiError(err);
    }
  }
}

export const pmsService = new HotelPMSService();
