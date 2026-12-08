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

// ---------------- ADMIN BOOKING OPERATIONS ----------------
export type AdminBookingVertical =
  | 'flight'
  | 'hotel'
  | 'tour'
  | 'package'
  | 'bus'
  | 'train'
  | 'launch'
  | 'guide'
  | 'vehicle'
  | 'car'
  | 'insurance'
  | 'visa';

export type AdminBookingStatus =
  | 'draft'
  | 'pending'
  | 'awaiting_payment'
  | 'payment_pending'
  | 'payment_processing'
  | 'paid'
  | 'processing'
  | 'confirmed'
  | 'ticketed'
  | 'completed'
  | 'cancellation_requested'
  | 'cancelled'
  | 'refund_requested'
  | 'partially_refunded'
  | 'refunded'
  | 'failed'
  | 'on_hold';

export interface AdminBookingSummary {
  id: string;
  booking_reference: string;
  product_type: string;
  status: string;
  flow_step: string;
  origin_city?: string | null;
  destination_city: string;
  destination_country?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  number_of_guests: number;
  total_price: number;
  discount_amount: number;
  tax_amount: number;
  service_fee: number;
  commission_amount: number;
  final_price: number;
  currency: string;
  payment_status: string;
  payment_method?: string | null;
  customer_id: string;
  customer_name: string;
  customer_email: string;
  customer_phone: string;
  agency_id?: string | null;
  agency_name?: string | null;
  assigned_agent_id?: string | null;
  assigned_guide_id?: string | null;
  assigned_guide_name?: string | null;
  assigned_vehicle_id?: string | null;
  assigned_vehicle_label?: string | null;
  items_count: number;
  passengers_count: number;
  created_at: string;
  updated_at: string;
  confirmed_at?: string | null;
  cancelled_at?: string | null;
  completed_at?: string | null;
}

export interface AdminBookingDetail extends AdminBookingSummary {
  notes?: string | null;
  special_requests?: string | null;
  cancellation_policy: Record<string, unknown>;
  booking_metadata: Record<string, unknown>;
  rejected_at?: string | null;
  held_at?: string | null;
  rescheduled_at?: string | null;
  assigned_agent_name?: string | null;
  items: Array<{
    id: string;
    product_id?: string | null;
    product_type: string;
    product_name: string;
    description?: string | null;
    quantity: number;
    unit_price: number;
    line_total: number;
    metadata: Record<string, unknown>;
  }>;
  passengers: Array<{
    id: string;
    first_name: string;
    last_name: string;
    email?: string | null;
    phone?: string | null;
    passenger_type: string;
    passport_number?: string | null;
    seat_preference?: string | null;
  }>;
  payments: Array<{
    id: string;
    payment_method: string;
    payment_status: string;
    amount: number;
    currency: string;
    transaction_id?: string | null;
    payment_gateway?: string | null;
    processed_at?: string | null;
    created_at: string;
  }>;
  documents: Array<{
    id: string;
    document_type: string;
    title: string;
    document_url?: string | null;
    document_path?: string | null;
    mime_type?: string | null;
    size_bytes?: number | null;
    notes?: string | null;
    created_at: string;
  }>;
  tickets: Array<{
    id: string;
    passenger_name: string;
    service_type: string;
    seat?: string | null;
    status: string;
    valid_from: string;
    valid_to: string;
  }>;
  timeline: Array<{
    id: string;
    type: string;
    actor_id?: string | null;
    payload: Record<string, unknown>;
    created_at: string;
  }>;
  saga_execution?: {
    id: string;
    current_step: string;
    step_states: Record<string, unknown>;
    error_details?: string | null;
    updated_at: string;
  } | null;
}

export interface AdminBookingListResponse {
  items: AdminBookingSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
  summary: {
    total: number;
    confirmed: number;
    pending: number;
    cancelled: number;
    refunded: number;
    total_gmv_bdt: number;
  };
}

export interface AdminBookingAssignmentOptions {
  agencies: Array<{ id: string; name: string; status: string }>;
  agents: Array<{ id: string; name: string; role: string }>;
  guides: Array<{ id: string; name: string; destination: string; verified: string }>;
  vehicles: Array<{ id: string; label: string; mode: string; verified: boolean }>;
}

export interface AdminManualBookingCreatePayload {
  customer_name: string;
  customer_email?: string;
  customer_phone?: string;
  product_type: string;
  status?: string;
  origin_city?: string;
  destination_city: string;
  destination_country?: string;
  start_date?: string;
  end_date?: string;
  number_of_guests: number;
  total_price: number;
  discount_amount?: number;
  tax_amount?: number;
  service_fee?: number;
  commission_amount?: number;
  currency?: string;
  agency_id?: string;
  assigned_agent_id?: string;
  assigned_guide_id?: string;
  assigned_vehicle_id?: string;
  payment_method?: string;
  payment_status?: string;
  notes?: string;
  special_requests?: string;
  passengers?: Array<{
    first_name: string;
    last_name: string;
    email?: string;
    phone?: string;
    passenger_type?: 'adult' | 'child' | 'infant';
    passport_number?: string;
    seat_preference?: string;
  }>;
}

// ---------------- ADMIN COMMISSIONS & AGENCY 360 ----------------
export type CommissionRuleScope = 'global' | 'agency' | 'service' | 'destination' | 'seasonal' | 'promotional';
export type CommissionMode = 'percentage' | 'fixed';

export interface AdminCommissionRule {
  id: string;
  name: string;
  rule_scope: CommissionRuleScope;
  agency_id?: string | null;
  agency_name?: string | null;
  service_type?: string | null;
  destination?: string | null;
  season_tag?: string | null;
  promo_code?: string | null;
  commission_mode: CommissionMode;
  percentage_rate: number;
  fixed_amount_paisa: number;
  fixed_amount_bdt: number;
  min_commission_paisa: number;
  min_commission_bdt: number;
  max_commission_paisa?: number | null;
  max_commission_bdt?: number | null;
  priority: number;
  effective_from?: string | null;
  effective_until?: string | null;
  is_active: boolean;
  version: number;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AdminCommissionRuleVersion {
  id: string;
  rule_id: string;
  version: number;
  snapshot: Record<string, unknown>;
  change_reason?: string | null;
  changed_by?: string | null;
  created_at: string;
}

export interface AdminCommissionReport {
  summary: {
    total_earned_bdt: number;
    available_bdt: number;
    pending_bdt: number;
    paid_bdt: number;
    reversed_bdt: number;
    total_records: number;
  };
  by_agency: Array<{
    agency_id: string;
    agency_name: string;
    total_commission_bdt: number;
    credited_bdt: number;
    paid_out_bdt: number;
    pending_bdt: number;
    reversed_bdt: number;
    bookings_count: number;
  }>;
  by_service: Array<{
    service_type: string;
    total_commission_bdt: number;
    count: number;
  }>;
  by_month: Array<{
    month: string;
    total_commission_bdt: number;
    paid_bdt: number;
    count: number;
  }>;
}

export interface AdminAgencyWalletStatement {
  agency: {
    id: string;
    name: string;
    email: string;
    phone: string;
    trade_license_number: string;
    city: string;
    country: string;
    street_address: string;
    branches: Array<Record<string, unknown>>;
    operating_countries: string[];
    services_offered: string[];
    website_url?: string | null;
    logo_url?: string | null;
    description?: string | null;
    tier: 'Platinum' | 'Gold' | 'Silver' | 'Standard';
    commission_rate: number;
    status: string;
    verified_at?: string | null;
  };
  staff: Array<{
    user_id: string;
    name: string;
    email: string;
    role: string;
    status: string;
  }>;
  performance: {
    total_bookings: number;
    active_bookings: number;
    confirmed_bookings: number;
    cancelled_bookings: number;
    total_gmv_bdt: number;
    conversion_rate: number;
    cancellation_rate: number;
    rating: number;
  };
  wallet: {
    available_bdt: number;
    pending_escrow_bdt: number;
    total_credited_bdt: number;
    total_paid_out_bdt: number;
    commission_earned_bdt: number;
    bank_accounts: Array<{
      id: string;
      bank_name: string;
      branch_name?: string | null;
      account_number: string;
      routing_number?: string | null;
      is_primary: boolean;
    }>;
  };
  statement: Array<{
    id: string;
    source: string;
    direction: 'credit' | 'debit';
    amount_bdt: number;
    status: string;
    reference: string;
    memo: string;
    created_at: string;
  }>;
  audit_logs: Array<{
    id: string;
    action: string;
    actor_name: string;
    details: Record<string, unknown>;
    created_at: string;
  }>;
}

// ---------------- ADMIN TOURS & FLEET VEHICLES SCHEMAS ----------------
export type TourPricingTierType =
  | 'adult'
  | 'child'
  | 'infant'
  | 'group'
  | 'private'
  | 'single_supplement'
  | 'seasonal';

export interface AdminTourItineraryDay {
  id?: string;
  tour_id?: string;
  day_number: number;
  title: string;
  description?: string | null;
  activities: string[];
  meals: string[];
  accommodation?: string | null;
  transport_mode?: string | null;
  location_name?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  gallery_urls: string[];
}

export interface AdminTourDeparture {
  id: string;
  tour_id: string;
  departure_date: string;
  return_date?: string | null;
  seat_capacity: number;
  booked_seats: number;
  available_seats: number;
  waitlist_count: number;
  price_override_bdt?: number | null;
  status: 'scheduled' | 'open' | 'full' | 'departed' | 'completed' | 'cancelled';
  guide_id?: string | null;
  vehicle_id?: string | null;
  notes?: string | null;
}

export interface AdminTourPricingTier {
  id?: string;
  tour_id?: string;
  tier_type: TourPricingTierType;
  label: string;
  price_bdt: number;
  min_pax: number;
  max_pax?: number | null;
  season_name?: string | null;
  valid_from?: string | null;
  valid_until?: string | null;
  is_active: boolean;
}

export interface AdminTourInclusionExclusion {
  id?: string;
  tour_id?: string;
  item_type: 'inclusion' | 'exclusion';
  category: string;
  title: string;
  description?: string | null;
  sort_order: number;
}

export interface AdminTourItem {
  id: string;
  title: string;
  slug: string;
  category: string;
  destination: string;
  country: string;
  duration_days: number;
  duration_nights: number;
  base_price_bdt: number;
  currency: string;
  difficulty: string;
  min_group_size: number;
  max_group_size: number;
  status: 'draft' | 'published' | 'archived';
  is_published: boolean;
  featured_image_url?: string | null;
  gallery_urls: string[];
  map_waypoints: Array<{ name: string; lat: number; lng: number }>;
  meeting_point?: string | null;
  cancellation_policy?: string | null;
  highlights: string[];
  description?: string | null;
  itinerary_days: AdminTourItineraryDay[];
  departures: AdminTourDeparture[];
  pricing_tiers: AdminTourPricingTier[];
  inclusions_exclusions: AdminTourInclusionExclusion[];
  total_capacity?: number;
  total_booked?: number;
  total_waitlist?: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AdminTourAnalytics {
  total_tours: number;
  published_tours: number;
  draft_tours: number;
  total_departures: number;
  total_seat_capacity: number;
  total_booked_seats: number;
  total_waitlist: number;
  occupancy_rate_pct: number;
  total_tour_bookings: number;
  tour_revenue_bdt: number;
  top_destinations: Array<{
    destination: string;
    packages: number;
    departures: number;
    booked_seats: number;
  }>;
}

export interface AdminTourParticipantsResponse {
  tour_id: string;
  tour_title: string;
  bookings: Array<{
    booking_id: string;
    booking_reference: string;
    status: string;
    guests: number;
    final_price_bdt: number;
    assigned_guide_id?: string | null;
    assigned_vehicle_id?: string | null;
    departure_id?: string | null;
  }>;
  participants: Array<{
    passenger_id: string;
    booking_id: string;
    booking_reference: string;
    full_name: string;
    passenger_type: string;
    phone?: string | null;
    email?: string | null;
    passport_number?: string | null;
    booking_status: string;
  }>;
  departures_summary: AdminTourDeparture[];
}

export type FleetVehicleType = 'car' | 'microbus' | 'bus' | 'suv' | 'jeep' | 'boat' | 'motorcycle';

export interface AdminFleetDriver {
  id: string;
  full_name: string;
  phone: string;
  email?: string | null;
  nid_number?: string | null;
  license_number: string;
  license_class: string;
  license_expiry: string;
  license_alert: 'valid' | 'expiring_soon' | 'expired';
  emergency_contact?: string | null;
  home_city: string;
  status: 'active' | 'on_trip' | 'off_duty' | 'suspended';
  rating: number;
  total_trips: number;
  notes?: string | null;
  created_at?: string | null;
}

export interface AdminVehicleDocument {
  id: string;
  vehicle_id: string;
  document_type: 'registration' | 'fitness' | 'insurance' | 'tax_token' | 'route_permit';
  document_number: string;
  issued_date?: string | null;
  expiry_date: string;
  alert_level: 'valid' | 'expiring_soon' | 'expired';
  file_url?: string | null;
  verification_status: string;
  notes?: string | null;
}

export interface AdminFleetVehicle {
  id: string;
  driver_id?: string | null;
  driver_name?: string | null;
  driver_phone?: string | null;
  vehicle_type: FleetVehicleType;
  make_model: string;
  registration_number: string;
  plate_number: string;
  year: number;
  color?: string | null;
  seat_capacity: number;
  luggage_capacity: number;
  fuel_type: string;
  ac_available: boolean;
  base_daily_rate_bdt: number;
  base_per_km_bdt: number;
  home_hub: string;
  status: 'available' | 'booked' | 'maintenance' | 'inactive';
  current_lat?: number | null;
  current_lng?: number | null;
  display_lat?: number;
  display_lng?: number;
  current_speed_kmh: number;
  heading: number;
  last_ping_at?: string | null;
  sos_active: boolean;
  geofence_alert: boolean;
  expired_documents_count?: number;
  expiring_documents_count?: number;
  documents?: AdminVehicleDocument[];
  route_history?: Array<{
    latitude: number;
    longitude: number;
    speed_kmh: number;
    heading: number;
    geofence_zone?: string | null;
    geofence_breached: boolean;
    sos_triggered: boolean;
    recorded_at: string;
  }>;
  created_at?: string | null;
}

export interface AdminVehicleBooking {
  id: string;
  booking_reference: string;
  vehicle_id: string;
  driver_id?: string | null;
  service_mode: 'airport' | 'city' | 'intercity' | 'rental';
  customer_name: string;
  customer_phone: string;
  pickup_location: string;
  dropoff_location?: string | null;
  pickup_at: string;
  return_at: string;
  total_fare_bdt: number;
  status: string;
  notes?: string | null;
  created_at?: string | null;
}

export interface AdminVehiclePricingRule {
  id?: string;
  vehicle_type: FleetVehicleType;
  service_mode: 'airport' | 'city' | 'intercity' | 'rental';
  base_fare_bdt: number;
  per_km_bdt: number;
  per_hour_bdt: number;
  daily_rate_bdt: number;
  airport_surcharge_bdt: number;
  night_multiplier: number;
  is_active: boolean;
}

export interface AdminVehicleMaintenanceLog {
  id: string;
  vehicle_id: string;
  log_type: 'service' | 'fuel' | 'repair' | 'accident' | 'downtime';
  title: string;
  description?: string | null;
  cost_bdt: number;
  odometer_km?: number | null;
  vendor_name?: string | null;
  started_at: string;
  completed_at?: string | null;
  downtime_hours: number;
  status: 'scheduled' | 'in_progress' | 'completed';
}

// ---------------- CORPORATE & GROUP TRAVEL ----------------
export type CorporateGroupType = 'office' | 'school' | 'family' | 'other';
export type CorporateGroupStatus =
  | 'requested'
  | 'manager_approved'
  | 'agency_approved'
  | 'confirmed'
  | 'rejected'
  | 'cancelled';
export type CorporateGroupApprovalDecision =
  | 'approve_manager'
  | 'approve_agency'
  | 'confirm'
  | 'reject'
  | 'cancel';

export interface CorporateGroupCreatePayload {
  name: string;
  group_type: CorporateGroupType;
  organisation_name?: string | null;
  contact_name?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  agency_id?: string | null;
  destination: string;
  start_date: string;
  end_date: string;
  expected_members?: number;
  currency?: string;
  notes?: string | null;
}

export interface CorporateGroupMember {
  id: string;
  group_id: string;
  user_id?: string | null;
  full_name: string;
  age?: number | null;
  role: string;
  passport_number?: string | null;
  nid_number?: string | null;
  meal_preference?: string | null;
  special_needs?: string | null;
  phone?: string | null;
  email?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface CorporateGroupMemberCreatePayload {
  user_id?: string | null;
  full_name: string;
  age?: number | null;
  role?: 'member' | 'lead';
  passport_number?: string | null;
  nid_number?: string | null;
  meal_preference?: string | null;
  special_needs?: string | null;
  phone?: string | null;
  email?: string | null;
}

export interface CorporateGroupBooking {
  id: string;
  group_id: string;
  product_type: string;
  product_name: string;
  provider_name?: string | null;
  per_member_price_paisa: number;
  per_member_price_bdt: string;
  member_count: number;
  total_price_paisa: number;
  total_price_bdt: string;
  currency: string;
  booking_reference: string;
  status: string;
  created_at: string;
}

export interface CorporateGroupBookingCreatePayload {
  product_type: 'flight' | 'hotel' | 'package' | 'tour' | 'train';
  product_name: string;
  provider_name?: string | null;
  per_member_price_bdt: number;
  currency?: string;
  details?: Record<string, unknown>;
}

export interface CorporateGroupApproval {
  id: string;
  group_id: string;
  decided_by: string;
  decided_by_name?: string | null;
  decision: CorporateGroupApprovalDecision;
  from_status: CorporateGroupStatus;
  to_status: CorporateGroupStatus;
  note?: string | null;
  created_at: string;
}

export interface CorporateGroupInvoice {
  id: string;
  group_id: string;
  invoice_number: string;
  total_paisa: number;
  total_bdt: string;
  advance_paisa: number;
  advance_bdt: string;
  paid_paisa: number;
  paid_bdt: string;
  balance_paisa: number;
  balance_bdt: string;
  currency: string;
  due_date?: string | null;
  status: string;
  created_at: string;
}

export interface CorporateGroupPayment {
  id: string;
  group_id: string;
  invoice_id: string;
  paid_by_member_id?: string | null;
  payment_method: string;
  amount_paisa: number;
  amount_bdt: string;
  currency: string;
  transaction_reference?: string | null;
  status: string;
  split_shares_bdt: Record<string, string>;
  created_at: string;
}

export interface CorporateGroup {
  id: string;
  agency_id?: string | null;
  tenant_id?: string | null;
  created_by: string;
  name: string;
  group_type: CorporateGroupType;
  organisation_name?: string | null;
  contact_name?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  destination: string;
  start_date: string;
  end_date: string;
  expected_members: number;
  currency: string;
  notes?: string | null;
  status: CorporateGroupStatus;
  members_count: number;
  total_booked_paisa: number;
  total_booked_bdt: string;
  paid_paisa: number;
  paid_bdt: string;
  balance_paisa: number;
  balance_bdt: string;
  created_at: string;
  updated_at: string;
}

export interface CorporateGroupDetail extends CorporateGroup {
  members: CorporateGroupMember[];
  bookings: CorporateGroupBooking[];
  approvals: CorporateGroupApproval[];
  invoices: CorporateGroupInvoice[];
  payments: CorporateGroupPayment[];
}

// ---------------- AGENCY ANALYTICS ----------------
export type AgencyAnalyticsGranularity = 'daily' | 'weekly' | 'monthly';

export interface AgencyAnalyticsSeriesPoint {
  period: string;
  bookings: number;
  revenue_bdt: number;
  commission_bdt: number;
}

export interface AgencyAnalyticsSummary {
  granularity: AgencyAnalyticsGranularity;
  date_from?: string | null;
  date_to?: string | null;
  agency_id?: string | null;
  total_bookings: number;
  cancelled_bookings: number;
  gross_revenue_bdt: number;
  total_commission_bdt: number;
  net_revenue_bdt: number;
  average_booking_value_bdt: number;
  unique_customers: number;
  series: AgencyAnalyticsSeriesPoint[];
}

export interface AgencyAnalyticsTopItem {
  name: string;
  bookings: number;
  revenue_bdt: number;
}

export interface AgencyAnalyticsTop {
  top_destinations: AgencyAnalyticsTopItem[];
  top_product_types: AgencyAnalyticsTopItem[];
  top_items: AgencyAnalyticsTopItem[];
  top_flights: AgencyAnalyticsTopItem[];
  top_hotels: AgencyAnalyticsTopItem[];
}

export interface AgencyAnalyticsRetention {
  total_customers: number;
  new_customers: number;
  returning_customers: number;
  repeat_customers_in_range: number;
  new_customer_share_pct: number;
  returning_customer_share_pct: number;
  repeat_booking_rate_pct: number;
  bookings_in_range: number;
}

export interface AgencyAnalyticsAgencyRow {
  rank: number;
  agency_id?: string | null;
  agency_name: string;
  bookings: number;
  revenue_bdt: number;
  commission_bdt: number;
  unique_customers: number;
  repeat_customers: number;
  average_booking_value_bdt: number;
}

export interface AgencyAnalyticsComparison {
  agencies: AgencyAnalyticsAgencyRow[];
  best_performer?: AgencyAnalyticsAgencyRow | null;
  total_agencies: number;
}

/* ------------------------------------------------------------------ */
/* Phase 1a customer features 1-7 (ShopnoJatra)                        */
/* Money is integer paisa. Forecasts are estimates, never promises.    */
/* ------------------------------------------------------------------ */

export interface Phase1aPriceForecast {
  route_key: string;
  travel_date: string;
  current_price_paisa: number;
  estimated_price_paisa: number | null;
  lower_bound_paisa: number | null;
  upper_bound_paisa: number | null;
  moving_average_paisa: number | null;
  seasonal_baseline_paisa: number | null;
  median_price_paisa: number | null;
  samples_used: number;
  verdict: 'WAIT' | 'STABLE' | 'BUY_NOW' | 'insufficient_data';
  confidence: 'none' | 'low' | 'medium';
  disclaimer: string;
}

export interface Phase1aAlertEvaluation {
  id: string;
  alert_id: string;
  evaluated_at: string;
  snapshot_price_paisa: number;
  median_price_paisa: number | null;
  rule_triggered: string;
  triggered: boolean;
  suppressed: boolean;
  suppress_reason: 'none' | 'cooldown' | 'duplicate' | 'quiet_hours';
  notified_at: string | null;
}

export interface Phase1aMultiCityLeg {
  id?: string;
  seq: number;
  origin: string;
  destination: string;
  depart_date: string;
  transport_type: 'flight' | 'train' | 'bus' | 'launch' | 'car';
  transport_price_paisa: number;
  transport_provider?: string | null;
  hotel_name?: string | null;
  hotel_price_paisa_per_night: number;
  nights: number;
  notes?: string | null;
}

export interface Phase1aMultiCityTrip {
  id: string;
  user_id: string;
  title: string;
  currency: string;
  status: 'draft' | 'confirmed' | 'cancelled';
  total_price_paisa: number;
  version_no: number;
  legs: Phase1aMultiCityLeg[];
  created_at: string;
  updated_at: string;
}

export interface Phase1aLiveProviderStatus {
  configured: boolean;
  status: 'BLOCKED' | 'MOCK_ONLY' | 'LIVE';
  provider: string | null;
  reason: string;
  mock_available: boolean;
}

export interface Phase1aLiveTripEvent {
  id: string;
  subscription_id: string;
  event_key: string;
  event_type: string;
  occurred_at: string;
  payload: Record<string, unknown>;
  is_mock: boolean;
}

export type Phase1aDocType = 'passport' | 'visa' | 'ticket' | 'nid' | 'other';

export interface Phase1aDocumentItem {
  id: string;
  user_id: string;
  doc_type: Phase1aDocType;
  title: string;
  file_key: string | null;
  mime_type: string | null;
  size_bytes: number | null;
  expires_on: string | null;
  created_at: string;
}

export interface Phase1aTripExpense {
  id: string;
  trip_ref: string;
  category: string;
  amount_minor: number;
  currency: string;
  rate_snapshot_id: string | null;
  amount_bdt_paisa: number;
  paid_by: string;
  note: string | null;
  spent_on: string;
}

export interface Phase1aSettlement {
  id: string;
  trip_ref: string;
  from_member: string;
  to_member: string;
  amount_bdt_paisa: number;
  status: string;
}

export interface Phase1aPackingItem {
  id: string;
  list_id: string;
  name: string;
  category: 'clothing' | 'rain' | 'health' | 'documents' | 'gear';
  required: boolean;
  checked: boolean;
  reason: string | null;
}

export interface Phase1aPackingList {
  id: string;
  user_id: string;
  trip_ref: string | null;
  destination: string;
  start_date: string;
  end_date: string;
  source_kind: 'forecast' | 'climate';
  forecast_status: 'ok' | 'blocked_no_provider' | 'climate_only';
  weather_snapshot: Record<string, unknown>;
  items: Phase1aPackingItem[];
  created_at: string;
}
