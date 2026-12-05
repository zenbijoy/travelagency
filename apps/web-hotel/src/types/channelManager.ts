export type OtaProviderType = 'booking_com' | 'airbnb' | 'shopnojatra' | 'agoda' | 'expedia' | 'ical';

export type ChannelSyncStatusType = 'active' | 'syncing' | 'error' | 'inactive' | 'suspended';

export interface OtaChannelConnection {
  id: string;
  hotelId: string;
  provider: OtaProviderType;
  providerName: string;
  externalHotelId: string;
  status: ChannelSyncStatusType;
  autoSyncEnabled: boolean;
  syncIntervalMinutes: number;
  syncDirection: 'two_way' | 'push_only' | 'pull_only';
  lastSuccessfulSyncAt?: string;
  lastError?: string;
  badgeColor: string;
  logoUrl?: string;
}

export interface ChannelRoomMappingItem {
  id: string;
  roomUnitId: string;
  roomNumber: string;
  roomCategory: string;
  floor: number;
  channelRoomId: string;
  channelRateCode: string;
  priceMultiplier: number;
  isSynced: boolean;
  lastSyncedAt?: string;
  channelStatuses: {
    bookingCom: 'synced' | 'blocked' | 'error';
    airbnb: 'synced' | 'blocked' | 'error';
    shopnojatra: 'synced' | 'blocked' | 'error';
  };
}

export interface DoubleBookingShieldOverview {
  hotelId: string;
  hotelName: string;
  isShieldActive: boolean;
  totalChannelsConnected: number;
  activeChannels: string[];
  totalRoomsMapped: number;
  lastGlobalSyncAt: string;
  doubleBookingsPreventedCount: number;
  pendingSyncCount: number;
  channelStatuses: Record<string, {
    connected: boolean;
    status: string;
    auto_sync: boolean;
    last_synced_at?: string;
    external_hotel_id?: string;
    error?: string;
  }>;
}

export interface DoubleBookingLockItem {
  id: string;
  roomUnitId: string;
  roomNumber: string;
  checkInDate: string;
  checkOutDate: string;
  lockedByChannel: OtaProviderType;
  externalBookingRef: string;
  guestName: string;
  totalAmountBdt: number;
  lockStatus: 'active' | 'released' | 'cancelled';
  lockedAt: string;
  instantBroadcastStatus: Record<string, string>;
}

export interface BookingSimulationParams {
  roomNumber: string;
  originChannel: 'booking_com' | 'airbnb' | 'shopnojatra';
  guestName: string;
  nights: number;
  checkInDate?: string;
  totalAmountBdt?: number;
}

export interface BookingSimulationResult {
  success: boolean;
  message: string;
  originChannel: string;
  roomNumber: string;
  checkInDate: string;
  checkOutDate: string;
  lockId: string;
  syncLatencyMs: number;
  broadcastResults: Record<string, string>;
  doubleBookingPrevented: boolean;
  explanationBn: string;
  explanationEn: string;
}

export interface DynamicPricingRecommendation {
  stayDate: string;
  dayName: string;
  isWeekend: boolean;
  holidayNameBn?: string;
  holidayNameEn?: string;
  festivalCategory?: string;
  currentOccupancyPct: number;
  baseRateBdt: number;
  recommendedRateBdt: number;
  surgeMultiplier: number;
  rateDifferenceBdt: number;
  projectedExtraRevenueBdt: number;
  aiRecommendationReasonBn: string;
  aiRecommendationReasonEn: string;
  triggerRuleName: string;
  isApplied: boolean;
}

export interface DynamicPricingRecommendationsPayload {
  hotelId: string;
  hotelName: string;
  currency: string;
  totalProjectedExtraRevenueBdt: number;
  averageSurgeMultiplier: number;
  upcomingHolidaysDetected: Array<{
    name_bn: string;
    name_en: string;
    dates: string;
    impact: string;
  }>;
  recommendations: DynamicPricingRecommendation[];
}

export interface AiPricingRuleItem {
  id: string;
  hotelId: string;
  ruleName: string;
  ruleCategory: 'eid_holiday' | 'puja_holiday' | 'pohela_boishakh' | 'long_weekend' | 'occupancy_demand' | 'seasonal' | 'last_minute' | 'custom';
  multiplier: number;
  flatAdjustmentBdt: number;
  minPriceFloorBdt?: number;
  maxPriceCeilingBdt?: number;
  occupancyTriggerPct?: number;
  startDate?: string;
  endDate?: string;
  daysOfWeek: number[];
  autoApply: boolean;
  autoSyncChannels: boolean;
  isActive: boolean;
  aiReasoningBn?: string;
  aiReasoningEn?: string;
  projectedRevenueLiftPct: number;
}

export interface IcalFeedItem {
  id: string;
  hotelId: string;
  roomUnitId?: string;
  feedToken: string;
  feedDirection: 'export' | 'import';
  channelName: string;
  remoteUrl?: string;
  publicExportUrl?: string;
  lastPolledAt?: string;
  lastSyncStatus: string;
  isActive: boolean;
}
