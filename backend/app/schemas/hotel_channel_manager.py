"""
Pydantic Schemas for Hotel Channel Manager & AI Dynamic Pricing.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

REDACTED_SECRET_PLACEHOLDER = "***REDACTED***"
_SENSITIVE_CONFIG_TOKENS = (
    "secret",
    "key",
    "token",
    "password",
    "passwd",
    "credential",
    "auth",
    "signature",
    "private",
    "pin",
)


def redact_sensitive_ota_config(value: Any) -> Any:
    """Recursively mask credential-bearing fields in OTA channel configurations."""
    if isinstance(value, dict):
        sanitized: Dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).lower()
            if any(tok in key_lower for tok in _SENSITIVE_CONFIG_TOKENS):
                sanitized[k] = REDACTED_SECRET_PLACEHOLDER if v not in (None, "") else ""
            else:
                sanitized[k] = redact_sensitive_ota_config(v)
        return sanitized
    if isinstance(value, list):
        return [redact_sensitive_ota_config(item) for item in value]
    return value


OtaProviderType = Literal['booking_com', 'airbnb', 'shopnojatra', 'agoda', 'expedia', 'hotelbeds', 'ical', 'other']
SyncStatusType = Literal['synced', 'syncing', 'error', 'pending', 'locked']
PricingCategoryType = Literal[
    'eid_holiday', 'puja_holiday', 'pohela_boishakh', 'long_weekend', 
    'occupancy_demand', 'seasonal', 'last_minute', 'custom'
]


# ============================================================================
# 1. OTA CHANNEL CONNECTIONS & HEALTH
# ============================================================================

class OtaConnectionBase(BaseModel):
    provider: OtaProviderType
    external_hotel_id: str
    status: Literal['inactive', 'active', 'suspended', 'error'] = 'active'
    auto_sync_enabled: bool = True
    sync_interval_minutes: int = Field(default=5, ge=1, le=60)
    sync_direction: Literal['two_way', 'push_only', 'pull_only'] = 'two_way'
    config: Dict[str, Any] = Field(default_factory=dict)


class OtaConnectionCreateRequest(OtaConnectionBase):
    pass


class OtaConnectionResponse(OtaConnectionBase):
    id: uuid.UUID
    hotel_id: uuid.UUID
    last_successful_sync_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @field_validator("config", mode="before")
    @classmethod
    def sanitize_config_credentials(cls, v: Any) -> Dict[str, Any]:
        if not isinstance(v, dict):
            return {}
        return redact_sensitive_ota_config(v)


class ChannelSyncHealthOverview(BaseModel):
    hotel_id: uuid.UUID
    hotel_name: str
    is_shield_active: bool
    total_channels_connected: int
    active_channels: List[str]
    total_rooms_mapped: int
    last_global_sync_at: Optional[datetime]
    double_bookings_prevented_count: int
    pending_sync_count: int
    channel_statuses: Dict[str, Dict[str, Any]]


# ============================================================================
# 2. CHANNEL ROOM MAPPING
# ============================================================================

class ChannelMappingCreateRequest(BaseModel):
    connection_id: uuid.UUID
    room_unit_id: Optional[uuid.UUID] = None
    room_type_id: Optional[uuid.UUID] = None
    channel_room_id: str
    channel_room_name: Optional[str] = None
    channel_rate_code: str = "STANDARD"
    price_multiplier: Decimal = Field(default=Decimal("1.000"), ge=Decimal("0.500"), le=Decimal("2.500"))


class ChannelMappingResponse(BaseModel):
    id: uuid.UUID
    hotel_id: uuid.UUID
    connection_id: uuid.UUID
    room_unit_id: Optional[uuid.UUID] = None
    room_type_id: Optional[uuid.UUID] = None
    channel_room_id: str
    channel_room_name: Optional[str] = None
    channel_rate_code: str
    price_multiplier: Decimal
    is_synced: bool
    last_synced_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# 3. DOUBLE-BOOKING PREVENTION & LOCKS
# ============================================================================

class DoubleBookingCheckRequest(BaseModel):
    room_unit_id: uuid.UUID
    check_in_date: date
    check_out_date: date
    requesting_channel: OtaProviderType


class DoubleBookingCheckResponse(BaseModel):
    is_available: bool
    conflict_reason: Optional[str] = None
    conflicting_channel: Optional[str] = None
    conflicting_ref: Optional[str] = None


class AcquireBookingLockRequest(BaseModel):
    room_unit_id: uuid.UUID
    check_in_date: date
    check_out_date: date
    locked_by_channel: OtaProviderType
    external_booking_ref: str
    guest_name: Optional[str] = None
    guest_contact: Optional[str] = None
    total_amount_bdt: Decimal = Decimal("0.00")
    notes: Optional[str] = None


class DoubleBookingLockResponse(BaseModel):
    id: uuid.UUID
    hotel_id: uuid.UUID
    room_unit_id: uuid.UUID
    check_in_date: date
    check_out_date: date
    locked_by_channel: str
    external_booking_ref: str
    guest_name: Optional[str] = None
    total_amount_bdt: Decimal
    lock_status: str
    instant_broadcast_status: Dict[str, Any]
    locked_at: datetime
    released_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# 4. BOOKING SIMULATION & TEST BENCH
# ============================================================================

class BookingSimulationRequest(BaseModel):
    room_number: str
    origin_channel: Literal['booking_com', 'airbnb', 'shopnojatra']
    guest_name: str
    nights: int = Field(default=2, ge=1, le=30)
    check_in_date: Optional[date] = None
    total_amount_bdt: Optional[Decimal] = None


class BookingSimulationResponse(BaseModel):
    success: bool
    message: str
    origin_channel: str
    room_number: str
    check_in_date: date
    check_out_date: date
    lock_id: uuid.UUID
    sync_latency_ms: int
    broadcast_results: Dict[str, str]
    double_booking_prevented: bool
    explanation_bn: str
    explanation_en: str


# ============================================================================
# 5. AI DYNAMIC PRICING RULES & RECOMMENDATIONS
# ============================================================================

class AiPricingRuleCreateRequest(BaseModel):
    room_type_id: Optional[uuid.UUID] = None
    rule_name: str
    rule_category: PricingCategoryType
    multiplier: Decimal = Field(default=Decimal("1.150"), ge=Decimal("0.500"), le=Decimal("3.000"))
    flat_adjustment_bdt: Decimal = Decimal("0.00")
    min_price_floor_bdt: Optional[Decimal] = None
    max_price_ceiling_bdt: Optional[Decimal] = None
    occupancy_trigger_pct: Optional[Decimal] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    days_of_week: List[int] = Field(default_factory=list)
    auto_apply: bool = True
    auto_sync_channels: bool = True
    is_active: bool = True
    ai_reasoning_bn: Optional[str] = None
    ai_reasoning_en: Optional[str] = None


class AiPricingRuleResponse(AiPricingRuleCreateRequest):
    id: uuid.UUID
    hotel_id: uuid.UUID
    projected_revenue_lift_pct: Decimal = Decimal("0.00")
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DynamicPricingRecommendationItem(BaseModel):
    stay_date: date
    day_name: str
    is_weekend: bool
    holiday_name_bn: Optional[str] = None
    holiday_name_en: Optional[str] = None
    festival_category: Optional[str] = None
    current_occupancy_pct: Decimal
    base_rate_bdt: Decimal
    recommended_rate_bdt: Decimal
    surge_multiplier: Decimal
    rate_difference_bdt: Decimal
    projected_extra_revenue_bdt: Decimal
    ai_recommendation_reason_bn: str
    ai_recommendation_reason_en: str
    trigger_rule_name: str
    is_applied: bool


class DynamicPricingRecommendationsResponse(BaseModel):
    hotel_id: uuid.UUID
    hotel_name: str
    currency: str = "BDT"
    total_projected_extra_revenue_bdt: Decimal
    average_surge_multiplier: Decimal
    upcoming_holidays_detected: List[Dict[str, Any]]
    recommendations: List[DynamicPricingRecommendationItem]


class ApplyDynamicRatesRequest(BaseModel):
    stay_dates: List[date]
    room_type_id: Optional[uuid.UUID] = None
    broadcast_to_channels: bool = True


class ApplyDynamicRatesResponse(BaseModel):
    success: bool
    applied_dates_count: int
    updated_rooms_count: int
    total_projected_extra_revenue_bdt: Decimal
    broadcast_status: Dict[str, str]
    message_bn: str
    message_en: str


# ============================================================================
# 6. ICAL FEEDS
# ============================================================================

class IcalFeedCreateRequest(BaseModel):
    room_unit_id: Optional[uuid.UUID] = None
    feed_direction: Literal['export', 'import']
    channel_name: Literal['booking_com', 'airbnb', 'shopnojatra', 'generic']
    remote_url: Optional[str] = None


class IcalFeedResponse(BaseModel):
    id: uuid.UUID
    hotel_id: uuid.UUID
    room_unit_id: Optional[uuid.UUID] = None
    feed_token: str
    feed_direction: str
    channel_name: str
    remote_url: Optional[str] = None
    public_export_url: Optional[str] = None
    last_polled_at: Optional[datetime] = None
    last_sync_status: str
    sync_error_message: Optional[str] = None
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ============================================================================
# 7. CONFIGURABLE HOLIDAY & FESTIVAL EVENTS
# ============================================================================

class HolidayEventCreateRequest(BaseModel):
    hotel_id: Optional[uuid.UUID] = None
    name_bn: str
    name_en: str
    category: Literal['eid_holiday', 'puja_holiday', 'pohela_boishakh', 'national_holiday', 'seasonal', 'local_festival', 'custom']
    start_date: date
    end_date: date
    default_multiplier: Decimal = Field(default=Decimal("1.300"), ge=Decimal("0.500"), le=Decimal("3.000"))
    description_bn: Optional[str] = None
    description_en: Optional[str] = None
    is_active: bool = True


class HolidayEventResponse(HolidayEventCreateRequest):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
