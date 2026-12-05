/**
 * ShopnoJatra API Client - TypeScript Data Shapes & Contracts
 * Derived from docs/openapi.json
 */

export interface StandardResponse<T> {
  success: boolean;
  message: string;
  data: T | null;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

// ---------------- AUTH SCHEMAS ----------------
export interface CheckEmailRequest {
  email: string;
}

export interface CheckEmailResponse {
  exists: boolean;
  email: string;
}

export interface UserClaims {
  sub: string;
  email?: string;
  role?: string;
  agency_id?: string;
  hotel_id?: string;
  permissions?: string[];
  [key: string]: unknown;
}

export interface UserTenantMembershipSummary {
  tenant_id: string;
  name: string;
  slug: string;
  role: string;
  status: string;
}

export interface UserProfile {
  id: string;
  email?: string | null;
  full_name?: string | null;
  role: 'user' | 'creator' | 'partner' | 'agency' | 'hotel_staff' | 'admin';
  roles: string[];
  admin_role?: string | null;
  admin_permissions: Record<string, boolean>;
  agency_id?: string | null;
  agency_name?: string | null;
  agency_role?: string | null;
  hotel_id?: string | null;
  hotel_name?: string | null;
  hotel_role?: string | null;
  tenant_memberships?: UserTenantMembershipSummary[];
  active_tenant_id?: string | null;
  is_active: boolean;
  is_active_admin?: boolean;
  effective_permissions?: string[];
  metadata: Record<string, unknown>;
}

export type CurrentUserResponse = UserProfile;

// ---------------- FLIGHT SCHEMAS ----------------
export interface FlightSearchParams {
  origin: string;
  destination: string;
  departure_date: string;
  return_date?: string;
  passengers?: number;
  cabin_class?: 'economy' | 'premium_economy' | 'business' | 'first';
  max_price?: number;
  airline_code?: string;
  page?: number;
  page_size?: number;
}

export interface FlightResponse {
  id: string;
  flight_number: string;
  airline: string;
  origin_airport: string;
  destination_airport: string;
  departure_time: string;
  arrival_time: string;
  duration_minutes: number;
  aircraft_type?: string;
  base_price: number;
  currency: string;
  baggage_allowance?: string;
  available_seats: number;
  status: string;
  is_refundable: boolean;
}

export interface FlightSeatResponse {
  id: string;
  flight_id: string;
  seat_number: string;
  cabin_class: string;
  is_available: boolean;
  is_locked: boolean;
  price_modifier: number;
}

export interface SeatLockRequest {
  seat_id: string;
  passenger_id?: string;
  duration_seconds?: number;
}

// ---------------- HOTEL SCHEMAS ----------------
export interface HotelSearchParams {
  city: string;
  check_in: string;
  check_out: string;
  guests?: number;
  rooms?: number;
  min_star_rating?: number;
  min_price?: number;
  max_price?: number;
  sort_by?: 'price_asc' | 'price_desc' | 'rating_desc' | 'popularity';
  page?: number;
  page_size?: number;
}

export interface HotelResponse {
  id: string;
  name: string;
  slug: string;
  description?: string;
  address: string;
  city: string;
  country: string;
  star_rating: number;
  review_score?: number;
  review_count?: number;
  hero_image?: string;
  images: string[];
  amenities: string[];
  check_in_time?: string;
  check_out_time?: string;
  is_featured: boolean;
  rooms?: HotelRoomResponse[];
}

export interface HotelRoomResponse {
  id: string;
  hotel_id: string;
  name: string;
  room_type: string;
  description?: string;
  max_occupancy: number;
  bed_type?: string;
  size_sqm?: number;
  base_price_per_night: number;
  currency: string;
  images: string[];
  amenities: string[];
  is_available: boolean;
}

// PMS Unit & Operations
export interface RoomUnitCreateRequest {
  room_type_id: string;
  room_number: string;
  floor_number?: number;
  wing?: string | null;
  is_vip_room?: boolean;
  dynamic_pricing_enabled?: boolean;
  base_nightly_rate_bdt: number | string;
  amenities_override?: string[];
  ai_tags?: string[];
  notes?: string | null;
}

export interface RoomUnitUpdateRequest {
  occupancy_status?: string;
  housekeeping_status?: string;
  is_vip_room?: boolean;
  dynamic_pricing_enabled?: boolean;
  base_nightly_rate_bdt?: number | string;
  ai_tags?: string[];
  notes?: string | null;
  is_active?: boolean;
}

export interface RoomUnitResponse {
  id: string;
  hotel_id: string;
  room_type_id: string;
  room_number: string;
  floor_number: number;
  wing?: string | null;
  occupancy_status: string;
  housekeeping_status: string;
  current_booking_id?: string | null;
  current_guest_id?: string | null;
  is_vip_room: boolean;
  dynamic_pricing_enabled: boolean;
  base_nightly_rate_bdt: number | string;
  amenities_override?: string[];
  ai_tags?: string[];
  last_cleaned_at?: string | null;
  last_inspected_at?: string | null;
  notes?: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface RoomMatrixFloorGroup {
  floor_number: number;
  total_units?: number;
  vacant_count?: number;
  occupied_count?: number;
  dirty_count?: number;
  units: RoomUnitResponse[];
}

export interface RoomMatrixResponse {
  hotel_id: string;
  total_units: number;
  vacant_clean_units: number;
  occupied_units: number;
  dirty_units: number;
  out_of_order_units: number;
  occupancy_pct: number | string;
  floors: RoomMatrixFloorGroup[];
}

export interface HotelPmsAnalyticsResponse {
  hotel_id: string;
  total_units: number;
  occupied_units: number;
  vacant_clean_units: number;
  dirty_units: number;
  out_of_order_units: number;
  occupancy_rate_pct: number | string;
  adr_bdt: number | string;
  revpar_bdt: number | string;
  goppar_bdt: number | string;
  total_room_revenue_paisa: number;
  total_addon_revenue_paisa: number;
  unsettled_folios_count: number;
  unsettled_balance_paisa: number;
  housekeeping_pending_count: number;
  open_maintenance_tickets: number;
  critical_maintenance_tickets: number;
}

// ---------------- BOOKING SCHEMAS ----------------
export interface BookingPassengerCreate {
  first_name: string;
  last_name: string;
  email?: string | null;
  phone?: string | null;
  passenger_type?: string;
  passport_number?: string | null;
  seat_preference?: string | null;
  seat_id?: string | null;
}

export interface BookingPassengerResponse {
  id: string;
  booking_id: string;
  first_name: string;
  last_name: string;
  email?: string;
  phone?: string;
  passenger_type: string;
  passport_number?: string;
  seat_number?: string;
}

export interface BookingItemCreate {
  product_type: 'flight' | 'hotel' | 'tour' | 'activity' | 'transfer' | 'package';
  product_id: string;
  product_name: string;
  description?: string | null;
  quantity?: number;
  /** @deprecated Server ignores client-supplied unit_price in favor of persisted quote pricing. */
  unit_price?: number;
  item_metadata?: Record<string, unknown>;
}

export interface BookingItemResponse {
  id: string;
  booking_id: string;
  product_type: string;
  product_id: string;
  product_name: string;
  description?: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  item_metadata?: Record<string, unknown>;
}

export interface BookingCreateRequest {
  quote_id?: string | null;
  product_type: 'flight' | 'hotel' | 'tour' | 'activity' | 'transfer' | 'package';
  destination_city: string;
  origin_city?: string | null;
  destination_country?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  number_of_guests?: number;
  agency_id?: string | null;
  items?: BookingItemCreate[];
  passengers?: BookingPassengerCreate[];
  special_requests?: string | null;
  notes?: string | null;
  idempotency_key?: string | null;
}

export interface BookingQuoteRequest {
  provider_id: string;
  service_id: string;
  tour_date: string;
  duration_days?: number;
  number_of_guests?: number;
}

export interface BookingQuoteResponse {
  quote_id: string;
  provider_id: string;
  service_id: string;
  base_price: number;
  discount: number;
  taxes: number;
  service_fee: number;
  total_price: number;
  currency: string;
  expires_at: string;
}

export type BackendBookingStatus =
  | 'draft'
  | 'details_pending'
  | 'payment_pending'
  | 'confirmed'
  | 'completed'
  | 'cancelled'
  | 'refunded'
  | 'PENDING_PAYMENT'
  | 'CONFIRMED'
  | 'CANCELLED'
  | 'COMPLETED'
  | 'REFUNDED'
  | 'EXPIRED'
  | 'FAILED';

export interface BookingResponse {
  id: string;
  booking_reference: string;
  product_type: string;
  status: BackendBookingStatus;
  flow_step?: string;
  origin_city?: string;
  destination_city: string;
  start_date?: string;
  end_date?: string;
  number_of_guests: number;
  total_price: number;
  discount_amount: number;
  tax_amount: number;
  service_fee: number;
  final_price: number;
  currency: string;
  created_at: string;
  confirmed_at?: string;
  items: BookingItemResponse[];
  passengers: BookingPassengerResponse[];
}

export interface BookingStatusUpdateRequest {
  target_status: BackendBookingStatus;
  payment_transaction_id?: string | null;
  cancellation_reason?: string | null;
  admin_override?: boolean;
}

// ---------------- PAYMENT SCHEMAS ----------------
export interface PaymentInitiateRequest {
  booking_id?: string | null;
  amount: number;
  currency?: string;
  method: 'bkash' | 'nagad' | 'rocket' | 'stripe' | 'card' | 'wallet';
  phone?: string | null;
  email?: string | null;
  reference?: string | null;
  nonce?: string | null;
  timestamp_ms?: number | null;
  idempotency_key?: string | null;
}

export interface PaymentInitiateResponse {
  id?: string;
  payment_id?: string;
  transaction_id?: string | null;
  method?: string;
  reference?: string | null;
  redirect_url?: string | null;
  gateway_reference?: string;
  status: 'PENDING' | 'SUCCESS' | 'FAILED' | 'pending' | 'completed' | 'failed';
  amount: number;
  currency: string;
}

// ---------------- AGENCY SCHEMAS ----------------
export interface AgencyBalancesResponse {
  agency_id: string;
  currency: string;
  pending_paisa: number;
  available_paisa: number;
  paid_paisa: number;
  pending_bdt: number;
  available_bdt: number;
  paid_bdt: number;
}

export interface AgencyPayoutItem {
  id: string;
  batch_id?: string;
  amount_paisa: number;
  amount_bdt: number;
  reference?: string;
  status: 'PENDING' | 'PROCESSING' | 'PAID' | 'REJECTED';
  created_at: string;
  paid_at?: string;
}

export interface AgencyStatementResponse {
  agency_id: string;
  start_date: string;
  end_date: string;
  total_sales: number;
  commission_earned: number;
  payouts_completed: number;
  current_balance: number;
  entries: Array<{
    date: string;
    description: string;
    reference: string;
    type: 'CREDIT' | 'DEBIT';
    amount: number;
    balance_after: number;
  }>;
}

// ---------------- ADMIN SCHEMAS ----------------
export interface AdminProviderApproveRequest {
  admin_notes?: string;
  badge?: string;
}

export interface AdminProviderRejectRequest {
  reason: string;
  admin_notes?: string;
}

export interface PayoutItemResponse {
  id: string;
  batch_id: string;
  agency_id: string;
  agency_name?: string | null;
  amount_paisa: number;
  amount_bdt: string;
  reference?: string | null;
  status: string;
  created_at: string;
  paid_at?: string | null;
}

export interface PayoutBatchResponse {
  id: string;
  status: string;
  total_paisa: number;
  total_bdt: string;
  payout_count: number;
  created_by?: string | null;
  created_at: string;
  paid_at?: string | null;
  payouts?: PayoutItemResponse[] | null;
}

export interface KYCQueueItemResponse {
  id: string;
  agency_id: string;
  agency_name: string;
  status: 'PENDING' | 'UNDER_REVIEW' | 'CHANGES_REQUESTED' | 'APPROVED' | 'REJECTED';
  submitted_at: string;
  documents_count: number;
  created_at: string;
}

export interface KYCSubmissionResponse {
  id: string;
  agency_id: string;
  agency_name: string;
  status: string;
  submitted_at: string;
  reviewed_by?: string;
  reviewed_at?: string;
  decision_reason?: string;
  created_at: string;
  updated_at: string;
  documents: Array<{
    id: string;
    doc_type: string;
    r2_key: string;
    file_name: string;
    size_bytes: number;
    sha256: string;
    expires_on?: string;
  }>;
  audit_logs: Array<{
    id: string;
    actor_id: string;
    action: string;
    note?: string;
    created_at: string;
  }>;
}

export interface KYCAdminApproveRequest {
  admin_notes?: string;
}

export interface KYCAdminRejectRequest {
  reason: string;
  admin_notes?: string;
}

export interface KYCAdminRequestChangesRequest {
  requested_changes: string[];
  admin_notes?: string;
}

export interface HotelReservationItem {
  booking_id: string;
  booking_reference: string;
  status: string;
  guest_user_id: string;
  guest_name: string;
  guest_email?: string | null;
  guest_phone?: string | null;
  room_type_names: string[];
  start_date?: string | null;
  end_date?: string | null;
  number_of_guests: number;
  final_price: number;
  currency: string;
  created_at: string;
}

export interface HotelGuestDirectoryItem {
  guest_user_id: string;
  guest_name: string;
  guest_email?: string | null;
  guest_phone?: string | null;
  total_bookings: number;
  total_spend_bdt: number;
  last_stay_date?: string | null;
  nid_or_passport_verified: boolean;
}

export interface HotelStaffMemberItem {
  id: string;
  hotel_id: string;
  user_id: string;
  full_name?: string | null;
  email?: string | null;
  role: string;
  status: string;
  created_at: string;
}

// ---------------- DISCOVERY & SMART TRIP PLANNER SCHEMAS ----------------
export interface DestinationAttractionItem {
  name: string;
  description: string;
  image?: string | null;
}

export interface DestinationApiItem {
  id: string;
  slug: string;
  name: string;
  bengali_name?: string | null;
  country: string;
  division: string;
  category: string;
  categories: string[];
  tagline: string;
  overview: string;
  best_time_to_visit: string;
  estimated_budget_min: number | string;
  estimated_budget_max: number | string;
  currency: string;
  hero_image: string;
  gallery: string[];
  highlights: string[];
  top_attractions: DestinationAttractionItem[];
  activities: string[];
  is_featured: boolean;
  is_popular: boolean;
  is_trending: boolean;
  trending_rank?: number | null;
  popularity_score: number;
}

export interface TourSummaryApiItem {
  id: string;
  slug: string;
  title: string;
  description?: string | null;
  cover_image: string;
  destination: string;
  destination_country: string;
  duration_days: number;
  estimated_budget: number | string;
  currency: string;
  travel_category: string;
  difficulty_level: string;
  rating: number | string;
  review_count: number;
  highlights: string[];
  included_services: string[];
  excluded_services: string[];
  is_featured: boolean;
  availability_status: string;
  price_is_estimate: boolean;
  agency_name?: string | null;
  days: Array<{
    day_number: number;
    title: string;
    subtitle?: string | null;
    notes?: string | null;
    items: Array<{
      title: string;
      subtitle?: string | null;
      category: string;
      start_time?: string | null;
      estimated_cost: number;
    }>;
  }>;
}

export interface DestinationDetailApiItem extends DestinationApiItem {
  related_tours: TourSummaryApiItem[];
  related_destinations: DestinationApiItem[];
}

export interface DestinationListApiResponse {
  items: DestinationApiItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
  facets: {
    countries: string[];
    divisions: string[];
    categories: string[];
  };
}

export interface TourSearchApiResponse {
  items: TourSummaryApiItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface SmartTripPlanRequestPayload {
  destination: string;
  start_date?: string | null;
  end_date?: string | null;
  duration_days: number;
  travelers_count: number;
  budget?: number | null;
  currency: string;
  interests: string[];
  travel_style: string;
  preferred_activities: string[];
  accommodation_preference: string;
  transportation_preference: string;
  save_to_account: boolean;
}

export interface SmartActivityItem {
  id: string;
  slot: 'morning' | 'afternoon' | 'evening';
  title: string;
  description: string;
  location: string;
  estimated_cost: number | string;
  is_estimate: boolean;
  travel_time_minutes?: number | null;
  travel_time_note?: string | null;
  alternatives: string[];
}

export interface SmartTripDayItem {
  day_number: number;
  theme: string;
  activities: SmartActivityItem[];
  notes?: string | null;
}

export interface SmartBudgetLineItem {
  category: string;
  estimated_amount: number | string;
  confirmed_amount: number | string;
  is_estimate: boolean;
  label: string;
  notes?: string | null;
}

export interface SmartTripPlanApiResponse {
  plan_id?: string | null;
  title: string;
  destination: string;
  start_date?: string | null;
  end_date?: string | null;
  duration_days: number;
  travelers_count: number;
  currency: string;
  travel_style: string;
  accommodation_preference: string;
  transportation_preference: string;
  ai_generated: boolean;
  provider: string;
  is_estimate: boolean;
  suggested_destinations: string[];
  days: SmartTripDayItem[];
  budget_breakdown: SmartBudgetLineItem[];
  total_estimated_cost: number | string;
  per_person_estimated_cost: number | string;
  practical_tips: string[];
  data_availability_notes: string[];
}

export interface SavedTripPlanApiItem {
  id: string;
  title: string;
  destination: string;
  start_date?: string | null;
  end_date?: string | null;
  duration_days: number;
  travelers_count: number;
  budget?: number | string | null;
  currency: string;
  travel_style?: string | null;
  accommodation_preference?: string | null;
  transportation_preference?: string | null;
  interests: string[];
  itinerary_data: Record<string, unknown>;
  summary?: string | null;
  is_public: boolean;
  share_token?: string | null;
  created_at: string;
  updated_at: string;
}

export interface WishlistApiItem {
  id: string;
  item_kind: 'destination' | 'tour' | 'itinerary';
  item_id: string;
  title: string;
  subtitle?: string | null;
  href: string;
  image?: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface BudgetEstimatePayload {
  travelers_count: number;
  currency: string;
  target_currency?: string | null;
  accommodation_estimate: number;
  transportation_estimate: number;
  food_estimate: number;
  activity_estimate: number;
  additional_expenses_estimate: number;
  tour_package_id?: string | null;
}

export interface BudgetEstimateApiResponse {
  currency: string;
  travelers_count: number;
  estimated_breakdown: Record<string, number | string>;
  confirmed_breakdown: Record<string, number | string>;
  total_estimated_cost: number | string;
  total_confirmed_cost: number | string;
  combined_projected_total: number | string;
  per_person_estimated_cost: number | string;
  per_person_confirmed_cost: number | string;
  per_person_combined_cost: number | string;
  labels: Record<string, string>;
  fx_conversion_available: boolean;
  fx_note: string;
}

export interface RecommendationsApiResponse {
  personalized: boolean;
  basis: string;
  items: Array<{
    destination: DestinationApiItem;
    score: number;
    reasons: string[];
  }>;
}

// ---------------- CHANNEL MANAGER & AI DYNAMIC PRICING SCHEMAS ----------------
export type ChannelOtaProviderType =
  | 'booking_com'
  | 'airbnb'
  | 'shopnojatra'
  | 'agoda'
  | 'expedia'
  | 'ical'
  | 'other';

export interface OtaConnectionCreateRequest {
  provider: ChannelOtaProviderType;
  external_hotel_id: string;
  status?: 'inactive' | 'active' | 'suspended' | 'error';
  auto_sync_enabled?: boolean;
  sync_interval_minutes?: number;
  sync_direction?: 'two_way' | 'push_only' | 'pull_only';
  config?: Record<string, unknown>;
}

export interface OtaConnectionResponse {
  id: string;
  hotel_id: string;
  provider: ChannelOtaProviderType;
  external_hotel_id: string;
  status: 'inactive' | 'active' | 'suspended' | 'error';
  auto_sync_enabled: boolean;
  sync_interval_minutes: number;
  sync_direction: 'two_way' | 'push_only' | 'pull_only';
  config: Record<string, unknown>;
  last_successful_sync_at?: string | null;
  last_error?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChannelSyncHealthOverview {
  hotel_id: string;
  hotel_name: string;
  is_shield_active: boolean;
  total_channels_connected: number;
  active_channels: string[];
  total_rooms_mapped: number;
  last_global_sync_at?: string | null;
  double_bookings_prevented_count: number;
  pending_sync_count: number;
  channel_statuses: Record<string, Record<string, unknown>>;
}

export interface ChannelMappingCreateRequest {
  connection_id: string;
  room_unit_id?: string | null;
  room_type_id?: string | null;
  channel_room_id: string;
  channel_room_name?: string | null;
  channel_rate_code?: string;
  price_multiplier?: number | string;
}

export interface ChannelMappingResponse {
  id: string;
  hotel_id: string;
  connection_id: string;
  room_unit_id?: string | null;
  room_type_id?: string | null;
  channel_room_id: string;
  channel_room_name?: string | null;
  channel_rate_code: string;
  price_multiplier: number | string;
  is_synced: boolean;
  last_synced_at?: string | null;
  created_at: string;
}

export interface DoubleBookingCheckRequest {
  room_unit_id: string;
  check_in_date: string;
  check_out_date: string;
  requesting_channel: ChannelOtaProviderType;
}

export interface DoubleBookingCheckResponse {
  is_available: boolean;
  conflict_reason?: string | null;
  conflicting_channel?: string | null;
  conflicting_ref?: string | null;
}

export interface AcquireBookingLockRequest {
  room_unit_id: string;
  check_in_date: string;
  check_out_date: string;
  locked_by_channel: ChannelOtaProviderType;
  external_booking_ref: string;
  guest_name?: string | null;
  guest_contact?: string | null;
  total_amount_bdt?: number | string;
  notes?: string | null;
}

export interface DoubleBookingLockResponse {
  id: string;
  hotel_id: string;
  room_unit_id: string;
  check_in_date: string;
  check_out_date: string;
  locked_by_channel: string;
  external_booking_ref: string;
  guest_name?: string | null;
  total_amount_bdt: number | string;
  lock_status: string;
  instant_broadcast_status: Record<string, string>;
  locked_at: string;
  released_at?: string | null;
}

export interface BookingSimulationRequest {
  room_number: string;
  origin_channel: 'booking_com' | 'airbnb' | 'shopnojatra';
  guest_name: string;
  nights?: number;
  check_in_date?: string | null;
  total_amount_bdt?: number | string | null;
}

export interface BookingSimulationResponse {
  success: boolean;
  message: string;
  origin_channel: string;
  room_number: string;
  check_in_date: string;
  check_out_date: string;
  lock_id: string;
  sync_latency_ms: number;
  broadcast_results: Record<string, string>;
  double_booking_prevented: boolean;
  explanation_bn: string;
  explanation_en: string;
}

export interface AiPricingRuleCreateRequest {
  room_type_id?: string | null;
  rule_name: string;
  rule_category:
    | 'eid_holiday'
    | 'puja_holiday'
    | 'pohela_boishakh'
    | 'long_weekend'
    | 'occupancy_demand'
    | 'seasonal'
    | 'last_minute'
    | 'custom';
  multiplier?: number | string;
  flat_adjustment_bdt?: number | string;
  min_price_floor_bdt?: number | string | null;
  max_price_ceiling_bdt?: number | string | null;
  occupancy_trigger_pct?: number | string | null;
  start_date?: string | null;
  end_date?: string | null;
  days_of_week?: number[];
  auto_apply?: boolean;
  auto_sync_channels?: boolean;
  is_active?: boolean;
  ai_reasoning_bn?: string | null;
  ai_reasoning_en?: string | null;
}

export interface AiPricingRuleResponse extends AiPricingRuleCreateRequest {
  id: string;
  hotel_id: string;
  projected_revenue_lift_pct: number | string;
  created_at: string;
  updated_at: string;
}

export interface DynamicPricingRecommendationItem {
  stay_date: string;
  day_name: string;
  is_weekend: boolean;
  holiday_name_bn?: string | null;
  holiday_name_en?: string | null;
  festival_category?: string | null;
  current_occupancy_pct: number | string;
  base_rate_bdt: number | string;
  recommended_rate_bdt: number | string;
  surge_multiplier: number | string;
  rate_difference_bdt: number | string;
  projected_extra_revenue_bdt: number | string;
  ai_recommendation_reason_bn: string;
  ai_recommendation_reason_en: string;
  trigger_rule_name: string;
  is_applied: boolean;
}

export interface DynamicPricingRecommendationsResponse {
  hotel_id: string;
  hotel_name: string;
  currency: string;
  total_projected_extra_revenue_bdt: number | string;
  average_surge_multiplier: number | string;
  upcoming_holidays_detected: Array<Record<string, unknown>>;
  recommendations: DynamicPricingRecommendationItem[];
}

export interface ApplyDynamicRatesRequest {
  stay_dates: string[];
  room_type_id?: string | null;
  broadcast_to_channels?: boolean;
}

export interface ApplyDynamicRatesResponse {
  success: boolean;
  applied_dates_count: number;
  updated_rooms_count: number;
  total_projected_extra_revenue_bdt: number | string;
  broadcast_status: Record<string, string>;
  message_bn: string;
  message_en: string;
}

export interface IcalFeedResponse {
  id: string;
  hotel_id: string;
  room_unit_id?: string | null;
  feed_token: string;
  feed_direction: string;
  channel_name: string;
  remote_url?: string | null;
  public_export_url?: string | null;
  last_polled_at?: string | null;
  last_sync_status: string;
  sync_error_message?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface HolidayEventCreateRequest {
  hotel_id?: string | null;
  name_bn: string;
  name_en: string;
  category:
    | 'eid_holiday'
    | 'puja_holiday'
    | 'pohela_boishakh'
    | 'national_holiday'
    | 'seasonal'
    | 'local_festival'
    | 'custom';
  start_date: string;
  end_date: string;
  default_multiplier?: number | string;
  description_bn?: string | null;
  description_en?: string | null;
  is_active?: boolean;
}

export interface HolidayEventResponse extends HolidayEventCreateRequest {
  id: string;
  created_at: string;
  updated_at: string;
}

// ---------------- WEB PORTAL DOMAIN CONTRACTS ----------------

export interface PublicQuoteRequest {
  product_type: 'hotel' | 'flight' | 'tour' | 'package' | 'train' | 'car';
  product_id: string;
  room_id?: string;
  quantity: number;
  start_date?: string;
  end_date?: string;
}

export interface PublicQuoteResponse {
  quote_id: string;
  product_type: string;
  product_id: string;
  hotel_id?: string | null;
  product_name?: string;
  destination_city?: string;
  origin_city?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  quantity: number;
  nights?: number;
  unit_price_paisa?: number;
  subtotal_paisa?: number;
  tax_paisa?: number;
  service_fee_paisa?: number;
  total_paisa?: number;
  unit_price: number;
  subtotal: number;
  taxes: number;
  service_fee: number;
  total_price: number;
  currency: string;
  status?: string;
  expires_at: string;
}

export interface AgencyPortalProfile {
  id: string;
  name: string;
  slug: string;
  trade_license_number: string;
  tin: string;
  kyc_status: string;
  commission_tier: string;
  balance_bdt: number;
  pending_payout_bdt: number;
  currency: string;
  phone: string;
  email: string;
  address: string;
  logo_url?: string | null;
  flight_markup_percent: number;
  hotel_markup_percent: number;
}

export interface AgencyDashboardApiResponse {
  total_bookings: number;
  total_bookings_growth_percent: number;
  gross_volume_bdt: number;
  gross_volume_growth_percent: number;
  commissions_earned_bdt: number;
  commissions_growth_percent: number;
  active_agents_count: number;
  pending_bookings_count: number;
  monthly_revenue_trend: Array<{
    month: string;
    volume_bdt: number;
    commission_bdt: number;
  }>;
  service_distribution: Array<{
    service: string;
    percentage: number;
    bookings_count: number;
  }>;
}

export interface AgencyBookingApiItem {
  id: string;
  booking_reference: string;
  pnr: string;
  customer_name: string;
  customer_email: string;
  customer_phone: string;
  service_type: 'flight' | 'hotel' | 'tour' | 'holiday';
  title: string;
  route_or_details: string;
  travel_date: string;
  return_date?: string | null;
  guests_count: number;
  status: 'confirmed' | 'pending' | 'cancelled' | 'completed';
  total_price_bdt: number;
  commission_bdt: number;
  markup_bdt: number;
  payment_status: 'paid' | 'partial' | 'unpaid' | 'refunded';
  assigned_agent: string;
  assigned_agent_id: string;
  created_at: string;
  updated_at: string;
  supplier_name: string;
  notes?: string | null;
  special_requests?: string | null;
  passengers: Array<{
    id: string;
    name: string;
    type: 'adult' | 'child' | 'infant';
    passport_no?: string | null;
    seat_preference?: string | null;
  }>;
}

export interface AgencyCustomerApiItem {
  id: string;
  name: string;
  email: string;
  phone: string;
  avatar_url: string;
  is_vip: boolean;
  total_bookings: number;
  total_spent_bdt: number;
  outstanding_balance_bdt: number;
  last_booking_date: string;
  nationality: string;
  frequent_destinations: string[];
  travel_history: Array<{
    booking_id: string;
    reference: string;
    service_title: string;
    date: string;
    amount_bdt: number;
    status: string;
  }>;
}

export interface AgencyCommissionApiItem {
  id: string;
  booking_reference: string;
  service_type: 'flight' | 'hotel' | 'tour' | 'holiday';
  customer_name: string;
  gross_volume_bdt: number;
  commission_rate_percent: number;
  commission_earned_bdt: number;
  status: 'available' | 'pending_clearance' | 'settled';
  date: string;
  invoice_number: string;
}

export interface AgencyTeamMemberApiItem {
  id: string;
  name: string;
  email: string;
  role: 'AGENCY_OWNER' | 'AGENCY_MANAGER' | 'AGENCY_AGENT' | 'AGENCY_FINANCE';
  status: 'active' | 'inactive' | 'pending_invite';
  joined_date: string;
  bookings_handled_count: number;
  sales_volume_bdt: number;
  avatar_url?: string | null;
}

export interface AgencyBankAccountApiItem {
  id: string;
  bank_name: string;
  account_name: string;
  account_number: string;
  routing_number: string;
  branch_name: string;
  is_primary: boolean;
  verification_status: 'verified' | 'pending' | 'action_required';
  account_type: 'Current' | 'Savings' | 'Escrow';
}

export interface AdminPlatformMetricsApiResponse {
  gmv_bdt: number;
  gmv_usd: number;
  active_agencies: number;
  active_hotels: number;
  total_bookings: number;
  completed_bookings: number;
  pending_refunds_count: number;
  pending_kyc_count: number;
  gross_margin_percentage: number;
  currency: 'BDT' | 'USD';
  history_30_days: Array<{
    date: string;
    gmv_bdt: number;
    gmv_usd: number;
    bookings: number;
  }>;
}

// ============================================================================
// Notification Inbox, Preferences & Timed/Automatic Notifications
// ============================================================================

export type NotificationChannelType = 'push' | 'in_app' | 'email' | 'sms';
export type ScheduledScheduleType = 'once' | 'daily' | 'weekly' | 'monthly' | 'custom_interval';
export type ScheduledReminderType =
  | 'custom'
  | 'trip_departure'
  | 'hotel_checkin'
  | 'hotel_checkout'
  | 'packing'
  | 'document_expiry'
  | 'payment_due'
  | 'flight_checkin'
  | 'price_check';
export type ScheduledNotificationStatus = 'active' | 'paused' | 'completed' | 'cancelled';

export interface NotificationInboxItemApi {
  id: string;
  user_id: string;
  title: string;
  message: string;
  category: string;
  priority: string;
  is_read: boolean;
  read_at?: string | null;
  channels: string[];
  cta_label?: string | null;
  deep_link?: string | null;
  personalization_tier?: 'generic' | 'light' | 'deep' | 'suppressed' | null;
  relevance_score?: number | null;
  confidence_score?: number | null;
  has_explanation: boolean;
  data: Record<string, unknown>;
  expires_at?: string | null;
  archived_at?: string | null;
  snoozed_until?: string | null;
  created_at: string;
}

export interface NotificationInboxListResponse {
  items: NotificationInboxItemApi[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface NotificationSummaryApi {
  unread_count: number;
  total_count: number;
  archived_count: number;
  snoozed_count: number;
  unread_by_category: Record<string, number>;
  active_scheduled_count: number;
  due_soon_scheduled_count: number;
  quiet_hours_enabled: boolean;
  quiet_hours_active: boolean;
  timezone: string;
  auto_notifications_enabled_count: number;
}

export interface NotificationWhyApi {
  notification_id: string;
  category: string;
  personalization_tier: 'generic' | 'light' | 'deep' | 'suppressed';
  relevance_score?: number | null;
  confidence_score?: number | null;
  summary: string;
  explanation_factors: string[];
  matched_preferences: string[];
  can_adjust_preferences: boolean;
  can_opt_out_category: boolean;
  preferences_route: string;
}

export interface NotificationPreferencesSummaryApi {
  push_enabled: boolean;
  email_enabled: boolean;
  sms_enabled: boolean;
  in_app_enabled: boolean;
  category_booking: boolean;
  category_security: boolean;
  category_flight_alerts: boolean;
  category_marketing: boolean;
  category_community: boolean;
  category_price_alerts: boolean;
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  timezone: string;
  frequency_cap_marketing_per_day: number;
  auto_trip_reminders: boolean;
  auto_checkin_reminders: boolean;
  auto_price_drop_alerts: boolean;
  auto_abandoned_search: boolean;
  auto_weather_alerts: boolean;
  auto_digest_enabled: boolean;
  auto_reminder_offsets_minutes: number[];
}

export interface UserNotificationPreferencesApi {
  user_id: string;
  personalization_enabled: boolean;
  preferred_language: 'en' | 'bn';
  communication_tone: 'concise' | 'informative' | 'friendly' | 'formal';
  digest_frequency: 'daily' | 'weekly' | 'disabled';
  preferred_send_window: 'morning' | 'afternoon' | 'evening' | 'late_evening' | 'flexible';
  home_city?: string | null;
  travel_origin?: string | null;
  location_consent: boolean;
  favorite_destinations: string[];
  travel_interests: string[];
  travel_styles: string[];
  preferred_transport: string[];
  preferred_accommodation: string[];
  preferred_amenities: string[];
  budget_tier: string;
  price_sensitivity_level?: 'low' | 'medium' | 'high' | null;
  notification_preferences: NotificationPreferencesSummaryApi;
  updated_at?: string | null;
}

export interface UserNotificationPreferencesUpdateApi {
  personalization_enabled?: boolean;
  preferred_language?: 'en' | 'bn';
  communication_tone?: 'concise' | 'informative' | 'friendly' | 'formal';
  digest_frequency?: 'daily' | 'weekly' | 'disabled';
  preferred_send_window?: 'morning' | 'afternoon' | 'evening' | 'late_evening' | 'flexible';
  push_enabled?: boolean;
  email_enabled?: boolean;
  sms_enabled?: boolean;
  in_app_enabled?: boolean;
  category_booking?: boolean;
  category_security?: boolean;
  category_flight_alerts?: boolean;
  category_marketing?: boolean;
  category_community?: boolean;
  category_price_alerts?: boolean;
  quiet_hours_enabled?: boolean;
  quiet_hours_start?: string;
  quiet_hours_end?: string;
  timezone?: string;
  frequency_cap_marketing_per_day?: number;
  auto_trip_reminders?: boolean;
  auto_checkin_reminders?: boolean;
  auto_price_drop_alerts?: boolean;
  auto_abandoned_search?: boolean;
  auto_weather_alerts?: boolean;
  auto_digest_enabled?: boolean;
  auto_reminder_offsets_minutes?: number[];
}

export interface ScheduledNotificationApi {
  id: string;
  user_id: string;
  title: string;
  message: string;
  reminder_type: ScheduledReminderType | string;
  category: string;
  schedule_type: ScheduledScheduleType;
  scheduled_for: string;
  next_run_at?: string | null;
  last_run_at?: string | null;
  timezone: string;
  interval_minutes?: number | null;
  days_of_week: number[];
  channels: NotificationChannelType[];
  priority: number;
  bypass_quiet_hours: boolean;
  booking_id?: string | null;
  offset_minutes?: number | null;
  deep_link?: string | null;
  data: Record<string, unknown>;
  status: ScheduledNotificationStatus;
  trigger_count: number;
  max_occurrences?: number | null;
  expires_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ScheduledNotificationListApi {
  items: ScheduledNotificationApi[];
  total: number;
  active_count: number;
  paused_count: number;
  completed_count: number;
}

export interface ScheduledNotificationCreateApi {
  title: string;
  message: string;
  reminder_type?: ScheduledReminderType;
  category?: 'booking' | 'flight_alerts' | 'price_alerts' | 'marketing' | 'community' | 'security' | 'system';
  schedule_type?: ScheduledScheduleType;
  scheduled_for: string;
  timezone?: string;
  interval_minutes?: number;
  days_of_week?: number[];
  channels?: NotificationChannelType[];
  priority?: number;
  bypass_quiet_hours?: boolean;
  booking_id?: string;
  offset_minutes?: number;
  deep_link?: string;
  max_occurrences?: number;
  expires_at?: string;
}

export interface ScheduledNotificationUpdateApi {
  title?: string;
  message?: string;
  reminder_type?: ScheduledReminderType;
  schedule_type?: ScheduledScheduleType;
  scheduled_for?: string;
  timezone?: string;
  interval_minutes?: number;
  days_of_week?: number[];
  channels?: NotificationChannelType[];
  priority?: number;
  bypass_quiet_hours?: boolean;
  deep_link?: string;
  max_occurrences?: number;
  expires_at?: string;
}

export interface TestNotificationResultApi {
  success: boolean;
  outbox_id: string;
  event_id: string;
  dispatched_channels: string[];
  notification_id?: string | null;
  message: string;
}

export interface SyncAutomaticRemindersResultApi {
  success: boolean;
  bookings_scanned: number;
  created_count: number;
  outbox_staged_count: number;
  message: string;
}
