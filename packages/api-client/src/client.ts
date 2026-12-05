import {
  StandardResponse,
  PaginatedResponse,
  CheckEmailRequest,
  CheckEmailResponse,
  UserClaims,
  UserProfile,
  CurrentUserResponse,
  FlightSearchParams,
  FlightResponse,
  FlightSeatResponse,
  SeatLockRequest,
  HotelSearchParams,
  HotelResponse,
  HotelRoomResponse,
  RoomUnitCreateRequest,
  RoomUnitUpdateRequest,
  RoomUnitResponse,
  RoomMatrixResponse,
  HotelPmsAnalyticsResponse,
  BookingCreateRequest,
  BookingResponse,
  BookingQuoteRequest,
  BookingQuoteResponse,
  BookingStatusUpdateRequest,
  PaymentInitiateRequest,
  PaymentInitiateResponse,
  AgencyBalancesResponse,
  AgencyPayoutItem,
  AgencyStatementResponse,
  AdminProviderApproveRequest,
  AdminProviderRejectRequest,
  PayoutBatchResponse,
  KYCQueueItemResponse,
  KYCSubmissionResponse,
  KYCAdminApproveRequest,
  KYCAdminRejectRequest,
  KYCAdminRequestChangesRequest,
  HotelReservationItem,
  HotelGuestDirectoryItem,
  HotelStaffMemberItem,
  DestinationListApiResponse,
  DestinationDetailApiItem,
  TourSearchApiResponse,
  RecommendationsApiResponse,
  SmartTripPlanRequestPayload,
  SmartTripPlanApiResponse,
  SavedTripPlanApiItem,
  WishlistApiItem,
  BudgetEstimatePayload,
  BudgetEstimateApiResponse,
  OtaConnectionCreateRequest,
  OtaConnectionResponse,
  ChannelSyncHealthOverview,
  ChannelMappingCreateRequest,
  ChannelMappingResponse,
  DoubleBookingCheckRequest,
  DoubleBookingCheckResponse,
  AcquireBookingLockRequest,
  DoubleBookingLockResponse,
  BookingSimulationRequest,
  BookingSimulationResponse,
  AiPricingRuleCreateRequest,
  AiPricingRuleResponse,
  DynamicPricingRecommendationsResponse,
  ApplyDynamicRatesRequest,
  ApplyDynamicRatesResponse,
  IcalFeedResponse,
  HolidayEventCreateRequest,
  HolidayEventResponse,
  PublicQuoteRequest,
  PublicQuoteResponse,
  AgencyPortalProfile,
  AgencyDashboardApiResponse,
  AgencyBookingApiItem,
  AgencyCustomerApiItem,
  AgencyCommissionApiItem,
  AgencyTeamMemberApiItem,
  AgencyBankAccountApiItem,
  AdminPlatformMetricsApiResponse,
  NotificationInboxListResponse,
  NotificationSummaryApi,
  NotificationWhyApi,
  UserNotificationPreferencesApi,
  UserNotificationPreferencesUpdateApi,
  ScheduledNotificationApi,
  ScheduledNotificationListApi,
  ScheduledNotificationCreateApi,
  ScheduledNotificationUpdateApi,
  TestNotificationResultApi,
  SyncAutomaticRemindersResultApi,
} from './types';

export interface ApiClientConfig {
  baseUrl?: string;
  getToken?: () => Promise<string | null> | string | null;
  apiKey?: string;
  defaultHeaders?: Record<string, string>;
  fetch?: typeof fetch;
  timeoutMs?: number;
}

export class ApiClientError extends Error {
  public status: number;
  public statusText: string;
  public data: unknown;

  constructor(status: number, statusText: string, data: unknown) {
    const msg =
      typeof data === 'object' && data !== null && 'detail' in data
        ? String((data as { detail: unknown }).detail)
        : `API Request failed with status ${status}: ${statusText}`;
    super(msg);
    this.name = 'ApiClientError';
    this.status = status;
    this.statusText = statusText;
    this.data = data;
  }
}

export class ShopnoJatraClient {
  public baseUrl: string;
  private getToken?: () => Promise<string | null> | string | null;
  private apiKey?: string;
  private defaultHeaders: Record<string, string>;
  private fetchFn: typeof fetch;
  private timeoutMs: number;

  constructor(config: ApiClientConfig = {}) {
    this.baseUrl = config.baseUrl || 'http://localhost:8000';
    this.getToken = config.getToken;
    this.apiKey = config.apiKey;
    this.defaultHeaders = config.defaultHeaders || {};
    this.fetchFn = config.fetch || (typeof window !== 'undefined' ? window.fetch.bind(window) : globalThis.fetch);
    this.timeoutMs = config.timeoutMs ?? 20000;
  }

  /**
   * Core request dispatcher with automatic token injection, correlation ID, timeout, and error wrapping
   */
  public async request<T>(
    endpoint: string,
    options: RequestInit & { params?: Record<string, unknown>; idempotencyKey?: string; timeoutMs?: number } = {}
  ): Promise<T> {
    const { params, idempotencyKey, timeoutMs, headers: customHeaders, signal: externalSignal, ...customOptions } = options;

    let url = `${this.baseUrl.replace(/\/+$/, '')}/${endpoint.replace(/^\/+/, '')}`;

    if (params) {
      const searchParams = new URLSearchParams();
      for (const [key, value] of Object.entries(params)) {
        if (value !== undefined && value !== null && value !== '') {
          if (Array.isArray(value)) {
            value.forEach((v) => searchParams.append(key, String(v)));
          } else {
            searchParams.append(key, String(value));
          }
        }
      }
      const qs = searchParams.toString();
      if (qs) {
        url += (url.includes('?') ? '&' : '?') + qs;
      }
    }

    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      Accept: 'application/json',
      'X-Correlation-ID':
        typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
          ? crypto.randomUUID()
          : `req-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
      ...this.defaultHeaders,
      ...((customHeaders as Record<string, string>) || {}),
    };

    if (idempotencyKey) {
      headers['X-Idempotency-Key'] = idempotencyKey;
    }

    if (this.apiKey) {
      headers['X-API-Key'] = this.apiKey;
    }

    if (this.getToken) {
      try {
        const token = await this.getToken();
        if (token) {
          headers['Authorization'] = `Bearer ${token}`;
        }
      } catch (err) {
        console.warn('Failed to resolve auth token for API request', err);
      }
    }

    const effectiveTimeout = timeoutMs ?? this.timeoutMs;
    const controller = typeof AbortController !== 'undefined' ? new AbortController() : undefined;
    let timeoutHandle: ReturnType<typeof setTimeout> | undefined;
    if (controller && effectiveTimeout > 0 && !externalSignal) {
      timeoutHandle = setTimeout(() => controller.abort(), effectiveTimeout);
    }

    let response: Response;
    try {
      response = await this.fetchFn(url, {
        ...customOptions,
        headers,
        signal: externalSignal ?? controller?.signal,
      });
    } finally {
      if (timeoutHandle) clearTimeout(timeoutHandle);
    }

    const contentType = response.headers.get('content-type');
    const isJson = contentType && contentType.includes('application/json');

    if (!response.ok) {
      let errorData: unknown = null;
      try {
        errorData = isJson ? await response.json() : await response.text();
      } catch {
        errorData = response.statusText;
      }
      throw new ApiClientError(response.status, response.statusText, errorData);
    }

    if (response.status === 204) {
      return null as unknown as T;
    }

    if (isJson) {
      return (await response.json()) as T;
    }

    return (await response.text()) as unknown as T;
  }

  // ==================== AUTH MODULE ====================
  public auth = {
    checkEmail: (email: string) => {
      return this.request<StandardResponse<CheckEmailResponse>>('/api/v1/auth/check-email', {
        method: 'POST',
        body: JSON.stringify({ email }),
      });
    },

    me: () => {
      return this.request<StandardResponse<CurrentUserResponse>>('/api/v1/auth/me', {
        method: 'GET',
      });
    },

    inspectClaims: () => {
      return this.request<StandardResponse<UserClaims>>('/api/v1/auth/inspect-claims', {
        method: 'GET',
      });
    },
  };

  // ==================== FLIGHTS MODULE ====================
  public flights = {
    search: (params: FlightSearchParams) => {
      return this.request<PaginatedResponse<FlightResponse>>('/api/v1/flights/search', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    getById: (flightId: string) => {
      return this.request<StandardResponse<FlightResponse>>(`/api/v1/flights/${flightId}`, {
        method: 'GET',
      });
    },

    getSeats: (flightId: string) => {
      return this.request<StandardResponse<FlightSeatResponse[]>>(`/api/v1/flights/${flightId}/seats`, {
        method: 'GET',
      });
    },

    lockSeat: (flightId: string, seatId: string, passengerId?: string) => {
      return this.request<StandardResponse<{ locked: boolean; expires_at: string }>>(
        `/api/v1/flights/${flightId}/seats/${seatId}/lock`,
        {
          method: 'POST',
          body: JSON.stringify({ passenger_id: passengerId }),
        }
      );
    },

    unlockSeat: (flightId: string, seatId: string) => {
      return this.request<StandardResponse<{ unlocked: boolean }>>(
        `/api/v1/flights/${flightId}/seats/${seatId}/lock`,
        {
          method: 'DELETE',
        }
      );
    },
  };

  // ==================== HOTELS MODULE ====================
  public hotels = {
    search: (params: HotelSearchParams) => {
      return this.request<PaginatedResponse<HotelResponse>>('/api/v1/hotels/search', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    getById: (hotelId: string) => {
      return this.request<StandardResponse<HotelResponse>>(`/api/v1/hotels/${hotelId}`, {
        method: 'GET',
      });
    },

    getRooms: (hotelId: string) => {
      return this.request<StandardResponse<HotelRoomResponse[]>>(`/api/v1/hotels/${hotelId}/rooms`, {
        method: 'GET',
      });
    },
  };

  // ==================== HOTEL PMS MODULE ====================
  public hotelPms = {
    getMatrix: (hotelId: string) => {
      return this.request<RoomMatrixResponse>(`/api/v1/hotel-pms/${hotelId}/matrix`, {
        method: 'GET',
      });
    },

    createUnit: (hotelId: string, data: RoomUnitCreateRequest) => {
      return this.request<RoomUnitResponse>(`/api/v1/hotel-pms/${hotelId}/units`, {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    updateUnit: (unitId: string, data: RoomUnitUpdateRequest) => {
      return this.request<RoomUnitResponse>(`/api/v1/hotel-pms/units/${unitId}`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      });
    },

    checkIn: (data: {
      hotel_id: string;
      booking_ref: string;
      room_unit_id?: string;
      nid_verified?: boolean;
      guest_name?: string;
      guest_phone?: string;
      wifi_ssid?: string;
      wifi_password?: string;
    }) => {
      return this.request<{
        hotel_id: string;
        booking_id: string;
        booking_reference: string;
        room_unit_id: string;
        room_number: string;
        floor_number: number;
        folio_id: string;
        folio_number: string;
        guest_key: {
          id: string;
          qr_pass_code: string;
          pin_code_last4?: string | null;
          wifi_ssid?: string | null;
          status: string;
        };
      }>('/api/v1/hotel-pms/check-in', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    getHousekeeping: (hotelId: string) => {
      return this.request<any[]>(`/api/v1/hotel-pms/${hotelId}/housekeeping`, {
        method: 'GET',
      });
    },

    transitionHousekeeping: (taskId: string, targetStatus: string, notes?: string) => {
      return this.request<any>(`/api/v1/hotel-pms/housekeeping/${taskId}/transition`, {
        method: 'POST',
        body: JSON.stringify({ target_status: targetStatus, notes }),
      });
    },

    getAnalytics: (hotelId: string) => {
      return this.request<HotelPmsAnalyticsResponse>(`/api/v1/hotel-pms/${hotelId}/analytics`, {
        method: 'GET',
      });
    },

    getReservations: (hotelId: string, params?: { status_filter?: string; search?: string; limit?: number }) => {
      return this.request<HotelReservationItem[]>(`/api/v1/hotel-pms/${hotelId}/reservations`, {
        method: 'GET',
        params,
      });
    },

    getGuests: (hotelId: string, params?: { search?: string; limit?: number }) => {
      return this.request<HotelGuestDirectoryItem[]>(`/api/v1/hotel-pms/${hotelId}/guests`, {
        method: 'GET',
        params,
      });
    },

    getStaff: (hotelId: string) => {
      return this.request<HotelStaffMemberItem[]>(`/api/v1/hotel-pms/${hotelId}/staff`, {
        method: 'GET',
      });
    },

    assignHousekeeping: (taskId: string, staffId: string) => {
      return this.request<any>(`/api/v1/hotel-pms/housekeeping/${taskId}/assign`, {
        method: 'PATCH',
        body: JSON.stringify({ staff_id: staffId }),
      });
    },

    getFolios: (hotelId: string, statusFilter?: string) => {
      return this.request<any[]>(`/api/v1/hotel-pms/${hotelId}/folios`, {
        method: 'GET',
        params: statusFilter ? { status_filter: statusFilter } : undefined,
      });
    },

    postFolioChargesAndCheckout: (
      folioId: string,
      payload: {
        charges?: Array<{
          item_type: string;
          description: string;
          quantity?: number;
          unit_amount_paisa: number;
          tax_paisa?: number;
          entry_side?: string;
        }>;
        payment_amount_paisa?: number;
        payment_method?: string;
        checkout?: boolean;
      }
    ) => {
      return this.request<any>(`/api/v1/hotel-pms/folios/${folioId}/charges`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    getRateRules: (hotelId: string) => {
      return this.request<any[]>(`/api/v1/hotel-pms/${hotelId}/rate-rules`, { method: 'GET' });
    },

    createRateRule: (hotelId: string, payload: Record<string, unknown>) => {
      return this.request<any>(`/api/v1/hotel-pms/${hotelId}/rate-rules`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    updateRateRule: (ruleId: string, payload: Record<string, unknown>) => {
      return this.request<any>(`/api/v1/hotel-pms/rate-rules/${ruleId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    getBlocks: (hotelId: string) => {
      return this.request<any[]>(`/api/v1/hotel-pms/${hotelId}/blocks`, { method: 'GET' });
    },

    createBlock: (hotelId: string, payload: { room_unit_id: string; start_date: string; end_date: string; reason: string }) => {
      return this.request<any>(`/api/v1/hotel-pms/${hotelId}/blocks`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    releaseBlock: (blockId: string) => {
      return this.request<{ success: boolean; released: boolean }>(`/api/v1/hotel-pms/blocks/${blockId}`, {
        method: 'DELETE',
      });
    },

    getPayouts: (hotelId: string) => {
      return this.request<any[]>(`/api/v1/hotel-pms/${hotelId}/payouts`, { method: 'GET' });
    },

    createPayout: (hotelId: string, payload: { amount_bdt: number; channel: string; account_reference: string }) => {
      return this.request<any>(`/api/v1/hotel-pms/${hotelId}/payouts`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },
  };

  // ==================== CHANNEL MANAGER & AI DYNAMIC PRICING ====================
  public channelManager = {
    getOverview: (hotelId: string) => {
      return this.request<ChannelSyncHealthOverview>(`/api/v1/channel-manager/${hotelId}/overview`, {
        method: 'GET',
      });
    },

    listChannels: (hotelId: string) => {
      return this.request<OtaConnectionResponse[]>(`/api/v1/channel-manager/${hotelId}/channels`, {
        method: 'GET',
      });
    },

    upsertChannel: (hotelId: string, payload: OtaConnectionCreateRequest) => {
      return this.request<OtaConnectionResponse>(`/api/v1/channel-manager/${hotelId}/channels`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    toggleChannelSync: (hotelId: string, connectionId: string) => {
      return this.request<OtaConnectionResponse>(
        `/api/v1/channel-manager/${hotelId}/channels/${connectionId}/toggle-sync`,
        { method: 'PATCH' }
      );
    },

    forceSync: (hotelId: string) => {
      return this.request<{
        success: boolean;
        hotel_id: string;
        synced_at: string;
        channels: string[];
        message_bn: string;
        message_en: string;
      }>(`/api/v1/channel-manager/${hotelId}/sync`, {
        method: 'POST',
      });
    },

    listMappings: (hotelId: string) => {
      return this.request<ChannelMappingResponse[]>(`/api/v1/channel-manager/${hotelId}/mappings`, {
        method: 'GET',
      });
    },

    createMapping: (hotelId: string, payload: ChannelMappingCreateRequest) => {
      return this.request<ChannelMappingResponse>(`/api/v1/channel-manager/${hotelId}/mappings`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    checkConflict: (hotelId: string, payload: DoubleBookingCheckRequest) => {
      return this.request<DoubleBookingCheckResponse>(`/api/v1/channel-manager/${hotelId}/check-conflict`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    acquireLock: (hotelId: string, payload: AcquireBookingLockRequest) => {
      return this.request<DoubleBookingLockResponse>(`/api/v1/channel-manager/${hotelId}/acquire-lock`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    listLocks: (hotelId: string, limit = 50) => {
      return this.request<DoubleBookingLockResponse[]>(`/api/v1/channel-manager/${hotelId}/locks`, {
        method: 'GET',
        params: { limit },
      });
    },

    simulateBooking: (hotelId: string, payload: BookingSimulationRequest) => {
      return this.request<BookingSimulationResponse>(`/api/v1/channel-manager/${hotelId}/simulate-booking`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    getDynamicPricingRecommendations: (hotelId: string, days = 14) => {
      return this.request<DynamicPricingRecommendationsResponse>(
        `/api/v1/channel-manager/${hotelId}/dynamic-pricing/recommendations`,
        {
          method: 'GET',
          params: { days },
        }
      );
    },

    applyDynamicPricing: (hotelId: string, payload: ApplyDynamicRatesRequest) => {
      return this.request<ApplyDynamicRatesResponse>(
        `/api/v1/channel-manager/${hotelId}/dynamic-pricing/apply`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
    },

    listDynamicPricingRules: (hotelId: string) => {
      return this.request<AiPricingRuleResponse[]>(
        `/api/v1/channel-manager/${hotelId}/dynamic-pricing/rules`,
        { method: 'GET' }
      );
    },

    createDynamicPricingRule: (hotelId: string, payload: AiPricingRuleCreateRequest) => {
      return this.request<AiPricingRuleResponse>(
        `/api/v1/channel-manager/${hotelId}/dynamic-pricing/rules`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
    },

    toggleDynamicPricingRule: (hotelId: string, ruleId: string) => {
      return this.request<AiPricingRuleResponse>(
        `/api/v1/channel-manager/${hotelId}/rules/${ruleId}/toggle`,
        { method: 'PATCH' }
      );
    },

    listHolidays: (hotelId: string) => {
      return this.request<HolidayEventResponse[]>(`/api/v1/channel-manager/${hotelId}/holidays`, {
        method: 'GET',
      });
    },

    createHoliday: (hotelId: string, payload: HolidayEventCreateRequest) => {
      return this.request<HolidayEventResponse>(`/api/v1/channel-manager/${hotelId}/holidays`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    listIcalFeeds: (hotelId: string) => {
      return this.request<IcalFeedResponse[]>(`/api/v1/channel-manager/${hotelId}/ical/feeds`, {
        method: 'GET',
      });
    },

    getIcalFeedUrl: (hotelId: string, params?: { room_unit_id?: string; channel?: string }) => {
      return this.request<IcalFeedResponse>(`/api/v1/channel-manager/${hotelId}/ical/feed-url`, {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },
  };

  // ==================== BOOKINGS MODULE ====================
  public bookings = {
    create: (data: BookingCreateRequest) => {
      return this.request<StandardResponse<BookingResponse>>('/api/v1/bookings', {
        method: 'POST',
        body: JSON.stringify(data),
        idempotencyKey: data.idempotency_key || undefined,
      });
    },

    list: (params?: {
      status?: string;
      agency_id?: string;
      page?: number;
      page_size?: number;
      search?: string;
    }) => {
      return this.request<PaginatedResponse<BookingResponse>>('/api/v1/bookings', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    getById: (bookingId: string) => {
      return this.request<StandardResponse<BookingResponse>>(`/api/v1/bookings/${bookingId}`, {
        method: 'GET',
      });
    },

    getQuote: (data: BookingQuoteRequest) => {
      return this.request<StandardResponse<BookingQuoteResponse>>('/api/v1/bookings/quote', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    createQuote: (data: PublicQuoteRequest) => {
      return this.request<StandardResponse<PublicQuoteResponse>>('/api/v1/bookings/quotes', {
        method: 'POST',
        body: JSON.stringify(data),
      });
    },

    getQuoteById: (quoteId: string) => {
      return this.request<StandardResponse<PublicQuoteResponse>>(`/api/v1/bookings/quotes/${quoteId}`, {
        method: 'GET',
      });
    },

    updateStatus: (bookingId: string, data: BookingStatusUpdateRequest) => {
      return this.request<StandardResponse<BookingResponse>>(`/api/v1/bookings/${bookingId}/status`, {
        method: 'PATCH',
        body: JSON.stringify(data),
      });
    },

    cancel: (bookingId: string, reason?: string) => {
      return this.request<StandardResponse<BookingResponse>>(`/api/v1/bookings/${bookingId}/cancel`, {
        method: 'POST',
        body: JSON.stringify({ cancellation_reason: reason }),
      });
    },

    getTicket: (bookingId: string) => {
      return this.request<StandardResponse<{ ticket_url: string; qr_data: string }>>(
        `/api/v1/bookings/${bookingId}/ticket`,
        {
          method: 'GET',
        }
      );
    },

    scanTicket: (bookingId: string, qrPayload: string) => {
      return this.request<StandardResponse<{ valid: boolean; status: string; scanned_at: string }>>(
        `/api/v1/bookings/${bookingId}/scan-ticket`,
        {
          method: 'POST',
          body: JSON.stringify({ qr_payload: qrPayload }),
        }
      );
    },
  };

  // ==================== PAYMENTS MODULE ====================
  public payments = {
    initiate: (data: PaymentInitiateRequest) => {
      return this.request<StandardResponse<PaymentInitiateResponse>>('/api/v1/payments/initiate', {
        method: 'POST',
        body: JSON.stringify(data),
        idempotencyKey: data.idempotency_key || undefined,
      });
    },

    webhookBkash: (payload: unknown) => {
      return this.request<any>('/api/v1/payments/webhook/bkash', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    webhookNagad: (payload: unknown) => {
      return this.request<any>('/api/v1/payments/webhook/nagad', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    webhookRocket: (payload: unknown) => {
      return this.request<any>('/api/v1/payments/webhook/rocket', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    webhookStripe: (payload: unknown) => {
      return this.request<any>('/api/v1/payments/webhook/stripe', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    webhookCard: (payload: unknown) => {
      return this.request<any>('/api/v1/payments/webhook/card', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },
  };

  // ==================== AGENCY MODULE ====================
  public agency = {
    getProfile: () => {
      return this.request<StandardResponse<AgencyPortalProfile>>('/api/v1/agency/profile', { method: 'GET' });
    },

    updateProfile: (payload: Record<string, unknown>) => {
      return this.request<StandardResponse<AgencyPortalProfile>>('/api/v1/agency/profile', {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    getDashboard: () => {
      return this.request<StandardResponse<AgencyDashboardApiResponse>>('/api/v1/agency/dashboard', { method: 'GET' });
    },

    listBookings: (params?: { status?: string; service_type?: string; search?: string; page?: number; page_size?: number }) => {
      return this.request<StandardResponse<{ items: AgencyBookingApiItem[]; total: number; page: number; page_size: number }>>(
        '/api/v1/agency/bookings',
        { method: 'GET', params: params as unknown as Record<string, unknown> }
      );
    },

    createBooking: (payload: Record<string, unknown>) => {
      return this.request<StandardResponse<AgencyBookingApiItem>>('/api/v1/agency/bookings', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    updateBookingStatus: (bookingId: string, payload: { status: string; reason?: string }) => {
      return this.request<StandardResponse<AgencyBookingApiItem>>(`/api/v1/agency/bookings/${bookingId}/status`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    listCustomers: (search?: string) => {
      return this.request<StandardResponse<AgencyCustomerApiItem[]>>('/api/v1/agency/customers', {
        method: 'GET',
        params: search ? { search } : undefined,
      });
    },

    listCommissions: () => {
      return this.request<StandardResponse<AgencyCommissionApiItem[]>>('/api/v1/agency/commissions', { method: 'GET' });
    },

    requestPayout: (payload: { amount_bdt: number; bank_account_id: string }) => {
      return this.request<StandardResponse<Record<string, unknown>>>('/api/v1/agency/earnings/payouts/request', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    listTeam: () => {
      return this.request<StandardResponse<AgencyTeamMemberApiItem[]>>('/api/v1/agency/team', { method: 'GET' });
    },

    inviteTeamMember: (payload: { email: string; name: string; role: string }) => {
      return this.request<StandardResponse<AgencyTeamMemberApiItem>>('/api/v1/agency/team/invite', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    updateTeamMember: (memberId: string, payload: { role?: string; status?: string }) => {
      return this.request<StandardResponse<AgencyTeamMemberApiItem>>(`/api/v1/agency/team/${memberId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    removeTeamMember: (memberId: string) => {
      return this.request<StandardResponse<{ deleted: boolean }>>(`/api/v1/agency/team/${memberId}`, {
        method: 'DELETE',
      });
    },

    listBankAccounts: () => {
      return this.request<StandardResponse<AgencyBankAccountApiItem[]>>('/api/v1/agency/bank-accounts', { method: 'GET' });
    },

    createBankAccount: (payload: {
      bank_name: string;
      branch_name?: string;
      account_number: string;
      routing_number: string;
      account_name?: string;
      account_type?: string;
    }) => {
      return this.request<StandardResponse<AgencyBankAccountApiItem>>('/api/v1/agency/bank-accounts', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    setPrimaryBankAccount: (accountId: string) => {
      return this.request<StandardResponse<{ id: string; is_primary: boolean }>>(
        `/api/v1/agency/bank-accounts/${accountId}/primary`,
        { method: 'PATCH' }
      );
    },

    getMyKycSubmission: () => {
      return this.request<StandardResponse<KYCSubmissionResponse | null>>('/api/v1/kyc/my-submission', { method: 'GET' });
    },

    presignKycDocument: (payload: { doc_type: string; filename: string; mime: string; size_bytes: number }) => {
      return this.request<StandardResponse<{ upload_url: string; r2_key: string; expires_in_seconds: number }>>(
        '/api/v1/kyc/documents/presign',
        { method: 'POST', body: JSON.stringify(payload) }
      );
    },

    submitKycDocuments: (payload: { documents: Array<Record<string, unknown>> }) => {
      return this.request<StandardResponse<KYCSubmissionResponse>>('/api/v1/kyc/submit', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    getEarningsSummary: () => {
      return this.request<StandardResponse<AgencyBalancesResponse>>('/api/v1/agency/earnings/summary', {
        method: 'GET',
      });
    },

    getEarningsStatement: (params?: { start_date?: string; end_date?: string }) => {
      return this.request<StandardResponse<AgencyStatementResponse>>('/api/v1/agency/earnings/statement', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    getPayouts: (params?: { page?: number; page_size?: number }) => {
      return this.request<PaginatedResponse<AgencyPayoutItem>>('/api/v1/agency/earnings/payouts', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },
  };

  // ==================== ADMIN MODULE ====================
  public admin = {
    getMetrics: () => {
      return this.request<StandardResponse<AdminPlatformMetricsApiResponse>>('/api/v1/admin/metrics', { method: 'GET' });
    },

    getSystemHealth: () => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/system-health', { method: 'GET' });
    },

    listAgencies: (params?: { status?: string; search?: string }) => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/agencies', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    updateAgencyStatus: (agencyId: string, payload: { status: string; reason: string }) => {
      return this.request<StandardResponse<any>>(`/api/v1/admin/agencies/${agencyId}/status`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    listHotels: (params?: { status?: string; search?: string }) => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/hotels', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    updateHotelStatus: (hotelId: string, payload: { status: string; reason: string }) => {
      return this.request<StandardResponse<any>>(`/api/v1/admin/hotels/${hotelId}/status`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    listTransactions: (params?: { status?: string; gateway?: string; search?: string }) => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/transactions', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    reconcileTransaction: (paymentId: string) => {
      return this.request<StandardResponse<{ id: string; reconciled: boolean; reconciled_at: string }>>(
        `/api/v1/admin/transactions/${paymentId}/reconcile`,
        { method: 'POST' }
      );
    },

    listGateways: () => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/gateways', { method: 'GET' });
    },

    listRefunds: (params?: { status?: string; search?: string }) => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/refunds', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    processRefundDecision: (refundId: string, payload: { action: 'approve' | 'reject' | 'hold'; note: string }) => {
      return this.request<StandardResponse<any>>(`/api/v1/admin/refunds/${refundId}/decision`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    listRbacUsers: () => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/rbac/users', { method: 'GET' });
    },

    updateRbacUser: (adminId: string, payload: { role?: string; status?: string; permissions?: Record<string, boolean> }) => {
      return this.request<StandardResponse<any>>(`/api/v1/admin/rbac/users/${adminId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    listAuditLogs: (params?: { module?: string; search?: string; limit?: number }) => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/audit-logs', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    listSuppliers: () => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/suppliers', { method: 'GET' });
    },

    toggleSupplierCircuitBreaker: (supplierId: string) => {
      return this.request<StandardResponse<{ id: string; circuit_breaker_open: boolean; status: string }>>(
        `/api/v1/admin/suppliers/${supplierId}/circuit-breaker`,
        { method: 'POST' }
      );
    },
    getPendingProviders: () => {
      return this.request<StandardResponse<any[]>>('/api/v1/admin/marketplace/providers/pending', {
        method: 'GET',
      });
    },

    approveProvider: (providerId: string, data?: AdminProviderApproveRequest) => {
      return this.request<StandardResponse<{ approved: boolean }>>(
        `/api/v1/admin/marketplace/providers/${providerId}/approve`,
        {
          method: 'POST',
          body: JSON.stringify(data || {}),
        }
      );
    },

    rejectProvider: (providerId: string, data: AdminProviderRejectRequest) => {
      return this.request<StandardResponse<{ rejected: boolean }>>(
        `/api/v1/admin/marketplace/providers/${providerId}/reject`,
        {
          method: 'POST',
          body: JSON.stringify(data),
        }
      );
    },

    getPayoutBatches: (params?: { status?: string; page?: number; page_size?: number }) => {
      return this.request<PaginatedResponse<PayoutBatchResponse>>('/api/v1/admin/payouts/batches', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    createPayoutBatch: (params?: { minimum_threshold_paisa?: number }) => {
      return this.request<StandardResponse<PayoutBatchResponse>>('/api/v1/admin/payouts/batches/create', {
        method: 'POST',
        params: params as unknown as Record<string, unknown>,
      });
    },

    getPayoutBatch: (batchId: string) => {
      return this.request<StandardResponse<PayoutBatchResponse>>(`/api/v1/admin/payouts/batches/${batchId}`, {
        method: 'GET',
      });
    },

    approvePayoutBatch: (batchId: string) => {
      return this.request<StandardResponse<PayoutBatchResponse>>(`/api/v1/admin/payouts/batches/${batchId}/approve`, {
        method: 'POST',
      });
    },

    markPayoutBatchPaid: (batchId: string) => {
      return this.request<StandardResponse<PayoutBatchResponse>>(`/api/v1/admin/payouts/batches/${batchId}/mark-paid`, {
        method: 'POST',
      });
    },

    exportPayoutCsv: (batchId: string) => {
      return this.request<string>(`/api/v1/admin/payouts/batches/${batchId}/export-csv`, {
        method: 'GET',
      });
    },

    // KYC Admin queue
    kyc: {
      getQueue: () => {
        return this.request<StandardResponse<KYCQueueItemResponse[]>>('/api/v1/kyc/admin/queue', {
          method: 'GET',
        });
      },

      getSubmission: (submissionId: string) => {
        return this.request<StandardResponse<KYCSubmissionResponse>>(`/api/v1/kyc/admin/submissions/${submissionId}`, {
          method: 'GET',
        });
      },

      approve: (submissionId: string, data?: KYCAdminApproveRequest) => {
        return this.request<StandardResponse<KYCSubmissionResponse>>(
          `/api/v1/kyc/admin/submissions/${submissionId}/approve`,
          {
            method: 'POST',
            body: JSON.stringify(data || {}),
          }
        );
      },

      reject: (submissionId: string, data: KYCAdminRejectRequest) => {
        return this.request<StandardResponse<KYCSubmissionResponse>>(
          `/api/v1/kyc/admin/submissions/${submissionId}/reject`,
          {
            method: 'POST',
            body: JSON.stringify(data),
          }
        );
      },

      requestChanges: (submissionId: string, data: KYCAdminRequestChangesRequest) => {
        return this.request<StandardResponse<KYCSubmissionResponse>>(
          `/api/v1/kyc/admin/submissions/${submissionId}/request-changes`,
          {
            method: 'POST',
            body: JSON.stringify(data),
          }
        );
      },
    },
  };

  // ==================== TRAVEL DISCOVERY & SMART PLANNER ====================
  public discovery = {
    listDestinations: (params?: {
      search?: string;
      category?: string;
      country?: string;
      division?: string;
      featured?: boolean;
      popular?: boolean;
      trending?: boolean;
      sort_by?: string;
      page?: number;
      page_size?: number;
    }) => {
      return this.request<StandardResponse<DestinationListApiResponse>>('/api/v1/discovery/destinations', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    getDestinationBySlug: (slug: string) => {
      return this.request<StandardResponse<DestinationDetailApiItem>>(`/api/v1/discovery/destinations/${slug}`, {
        method: 'GET',
      });
    },

    searchTours: (params?: {
      q?: string;
      destination?: string;
      travel_date?: string;
      duration_min?: number;
      duration_max?: number;
      travelers?: number;
      min_budget?: number;
      max_budget?: number;
      category?: string;
      min_rating?: number;
      available_only?: boolean;
      agency?: string;
      sort_by?: string;
      page?: number;
      page_size?: number;
    }) => {
      return this.request<StandardResponse<TourSearchApiResponse>>('/api/v1/discovery/tours', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    getRecommendations: (params?: {
      interests?: string[];
      max_budget?: number;
      travel_style?: string;
      limit?: number;
    }) => {
      return this.request<StandardResponse<RecommendationsApiResponse>>('/api/v1/discovery/recommendations', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    generateSmartTrip: (payload: SmartTripPlanRequestPayload) => {
      return this.request<StandardResponse<SmartTripPlanApiResponse>>('/api/v1/discovery/trip-planner/generate', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    listSavedPlans: () => {
      return this.request<StandardResponse<SavedTripPlanApiItem[]>>('/api/v1/discovery/trip-planner/plans', {
        method: 'GET',
      });
    },

    savePlan: (payload: {
      title: string;
      destination: string;
      start_date?: string | null;
      end_date?: string | null;
      duration_days: number;
      travelers_count: number;
      budget?: number | null;
      currency: string;
      travel_style?: string | null;
      accommodation_preference?: string | null;
      transportation_preference?: string | null;
      interests: string[];
      itinerary_data: Record<string, unknown>;
      summary?: string | null;
    }) => {
      return this.request<StandardResponse<SavedTripPlanApiItem>>('/api/v1/discovery/trip-planner/plans', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    updatePlan: (planId: string, payload: Record<string, unknown>) => {
      return this.request<StandardResponse<SavedTripPlanApiItem>>(`/api/v1/discovery/trip-planner/plans/${planId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    duplicatePlan: (planId: string) => {
      return this.request<StandardResponse<SavedTripPlanApiItem>>(
        `/api/v1/discovery/trip-planner/plans/${planId}/duplicate`,
        { method: 'POST' }
      );
    },

    deletePlan: (planId: string) => {
      return this.request<StandardResponse<{ deleted: boolean }>>(
        `/api/v1/discovery/trip-planner/plans/${planId}`,
        { method: 'DELETE' }
      );
    },

    sharePlan: (planId: string, is_public = true) => {
      return this.request<StandardResponse<SavedTripPlanApiItem>>(
        `/api/v1/discovery/trip-planner/plans/${planId}/share`,
        {
          method: 'POST',
          body: JSON.stringify({ is_public }),
        }
      );
    },

    getSharedPlan: (shareToken: string) => {
      return this.request<StandardResponse<SavedTripPlanApiItem>>(
        `/api/v1/discovery/trip-planner/shared/${shareToken}`,
        { method: 'GET' }
      );
    },

    estimateBudget: (payload: BudgetEstimatePayload) => {
      return this.request<StandardResponse<BudgetEstimateApiResponse>>('/api/v1/discovery/budget-estimate', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    listWishlist: () => {
      return this.request<StandardResponse<WishlistApiItem[]>>('/api/v1/discovery/wishlist', {
        method: 'GET',
      });
    },

    addWishlistItem: (payload: {
      item_kind: 'destination' | 'tour' | 'itinerary';
      item_id: string;
      title: string;
      subtitle?: string;
      href: string;
      image?: string;
      metadata?: Record<string, unknown>;
    }) => {
      return this.request<StandardResponse<WishlistApiItem>>('/api/v1/discovery/wishlist', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    removeWishlistItem: (itemKind: string, itemId: string) => {
      return this.request<StandardResponse<{ deleted: boolean }>>(
        `/api/v1/discovery/wishlist/${itemKind}/${itemId}`,
        { method: 'DELETE' }
      );
    },
  };

  // ==================== NOTIFICATIONS, TIMED & AUTOMATIC REMINDERS ====================
  public notifications = {
    list: (params?: {
      page?: number;
      page_size?: number;
      unread_only?: boolean;
      category?: string;
      priority?: string;
      q?: string;
      include_archived?: boolean;
      archived_only?: boolean;
      include_snoozed?: boolean;
    }) => {
      return this.request<NotificationInboxListResponse>('/api/v1/notifications', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    summary: () => {
      return this.request<NotificationSummaryApi>('/api/v1/notifications/summary', {
        method: 'GET',
      });
    },

    markRead: (notificationId: string) => {
      return this.request<{ success: boolean; notification_id: string; is_read: boolean; read_at?: string | null }>(
        `/api/v1/notifications/${notificationId}/read`,
        { method: 'POST' }
      );
    },

    markAllRead: () => {
      return this.request<{ success: boolean; marked_count: number }>('/api/v1/notifications/read-all', {
        method: 'POST',
      });
    },

    snooze: (notificationId: string, payload: { snooze_minutes?: number; snooze_until?: string }) => {
      return this.request<{ success: boolean; notification_id: string; snoozed_until: string; outbox_id?: string | null; message: string }>(
        `/api/v1/notifications/${notificationId}/snooze`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
    },

    archive: (notificationId: string) => {
      return this.request<{ success: boolean; notification_id: string; archived: boolean; archived_at?: string | null }>(
        `/api/v1/notifications/${notificationId}/archive`,
        { method: 'POST' }
      );
    },

    unarchive: (notificationId: string) => {
      return this.request<{ success: boolean; notification_id: string; archived: boolean; archived_at?: string | null }>(
        `/api/v1/notifications/${notificationId}/unarchive`,
        { method: 'POST' }
      );
    },

    remove: (notificationId: string) => {
      return this.request<{ success: boolean; notification_id: string; deleted: boolean }>(
        `/api/v1/notifications/${notificationId}`,
        { method: 'DELETE' }
      );
    },

    interact: (
      notificationId: string,
      payload: {
        interaction_type: 'opened' | 'clicked' | 'dismissed' | 'ignored' | 'cta_completed' | 'converted';
        channel?: 'push' | 'in_app' | 'email' | 'sms';
        metadata?: Record<string, unknown>;
      }
    ) => {
      return this.request<{ success: boolean; notification_id: string; interaction_type: string; message: string }>(
        `/api/v1/notifications/${notificationId}/interact`,
        {
          method: 'POST',
          body: JSON.stringify(payload),
        }
      );
    },

    why: (notificationId: string) => {
      return this.request<NotificationWhyApi>(`/api/v1/notifications/${notificationId}/why`, {
        method: 'GET',
      });
    },

    sendTest: (payload?: { title?: string; message?: string; channels?: Array<'in_app' | 'push' | 'email' | 'sms'>; bypass_quiet_hours?: boolean }) => {
      return this.request<TestNotificationResultApi>('/api/v1/notifications/test', {
        method: 'POST',
        body: JSON.stringify(payload ?? {}),
      });
    },

    getPreferences: () => {
      return this.request<UserNotificationPreferencesApi>('/api/v1/notifications/preferences', {
        method: 'GET',
      });
    },

    updatePreferences: (payload: UserNotificationPreferencesUpdateApi) => {
      return this.request<UserNotificationPreferencesApi>('/api/v1/notifications/preferences', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
    },

    syncAutomaticReminders: () => {
      return this.request<SyncAutomaticRemindersResultApi>('/api/v1/notifications/automations/sync-my-reminders', {
        method: 'POST',
      });
    },

    listScheduled: (params?: { status?: string; reminder_type?: string; booking_id?: string }) => {
      return this.request<ScheduledNotificationListApi>('/api/v1/notifications/scheduled', {
        method: 'GET',
        params: params as unknown as Record<string, unknown>,
      });
    },

    createScheduled: (payload: ScheduledNotificationCreateApi) => {
      return this.request<ScheduledNotificationApi>('/api/v1/notifications/scheduled', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
    },

    createFromBooking: (
      bookingId: string,
      payload?: { offsets_minutes?: number[]; channels?: Array<'in_app' | 'push' | 'email' | 'sms'>; bypass_quiet_hours?: boolean }
    ) => {
      return this.request<{ success: boolean; booking_id: string; created_count: number; skipped_past_count: number; items: ScheduledNotificationApi[]; message: string }>(
        `/api/v1/notifications/scheduled/from-booking/${bookingId}`,
        {
          method: 'POST',
          body: JSON.stringify(payload ?? {}),
        }
      );
    },

    updateScheduled: (reminderId: string, payload: ScheduledNotificationUpdateApi) => {
      return this.request<ScheduledNotificationApi>(`/api/v1/notifications/scheduled/${reminderId}`, {
        method: 'PATCH',
        body: JSON.stringify(payload),
      });
    },

    pauseScheduled: (reminderId: string) => {
      return this.request<ScheduledNotificationApi>(`/api/v1/notifications/scheduled/${reminderId}/pause`, {
        method: 'POST',
      });
    },

    resumeScheduled: (reminderId: string) => {
      return this.request<ScheduledNotificationApi>(`/api/v1/notifications/scheduled/${reminderId}/resume`, {
        method: 'POST',
      });
    },

    triggerScheduledNow: (reminderId: string) => {
      return this.request<TestNotificationResultApi>(`/api/v1/notifications/scheduled/${reminderId}/trigger-now`, {
        method: 'POST',
      });
    },

    deleteScheduled: (reminderId: string) => {
      return this.request<{ success: boolean; notification_id: string; deleted: boolean }>(
        `/api/v1/notifications/scheduled/${reminderId}`,
        { method: 'DELETE' }
      );
    },
  };
}

export function createApiClient(config?: ApiClientConfig): ShopnoJatraClient {
  return new ShopnoJatraClient(config);
}
