"""
Coupon / Promo Code / Marketing Campaign Schemas.
Validation input/output models for the coupon restriction engine and admin endpoints.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class DiscountType(str, Enum):
    PERCENTAGE = "percentage"
    FIXED = "fixed"


class ApplicableUserType(str, Enum):
    ALL = "all"
    NEW = "new"
    EXISTING = "existing"


class Channel(str, Enum):
    APP = "app"
    SMS = "sms"
    EMAIL = "email"
    SOCIAL = "social"
    REFERRAL = "referral"


# ---------------------------------------------------------------------------
# Promo Code schemas
# ---------------------------------------------------------------------------

class PromoCodeCreate(BaseModel):
    code: str = Field(..., min_length=3, max_length=32, pattern="^[A-Z0-9_-]+$")
    description: Optional[str] = Field(None, max_length=200)

    discount_type: DiscountType = DiscountType.PERCENTAGE
    discount_amount: Decimal = Field(..., gt=0)
    max_discount_paisa: Optional[int] = Field(None, ge=0)

    min_order_value_paisa: int = Field(default=0, ge=0)
    min_passenger_count: int = Field(default=1, ge=1)

    max_uses_total: Optional[int] = Field(None, ge=1)
    max_uses_per_user: int = Field(default=1, ge=1)

    applicable_user_type: ApplicableUserType = ApplicableUserType.ALL
    applicable_agencies: List[str] = Field(default_factory=list)
    applicable_services: List[str] = Field(default_factory=list)
    applicable_destinations: List[str] = Field(default_factory=list)
    applicable_countries: List[str] = Field(default_factory=list)
    applicable_payment_methods: List[str] = Field(default_factory=list)

    stacking_allowed: bool = False
    max_stack_count: int = Field(default=1, ge=1)

    starts_at: datetime
    expires_at: Optional[datetime] = None
    is_active: bool = True
    campaign_id: Optional[uuid.UUID] = None


class PromoCodeUpdate(BaseModel):
    description: Optional[str] = Field(None, max_length=200)
    discount_type: Optional[DiscountType] = None
    discount_amount: Optional[Decimal] = Field(None, gt=0)
    max_discount_paisa: Optional[int] = Field(None, ge=0)
    min_order_value_paisa: Optional[int] = Field(None, ge=0)
    min_passenger_count: Optional[int] = Field(None, ge=1)
    max_uses_total: Optional[int] = Field(None, ge=1)
    max_uses_per_user: Optional[int] = Field(None, ge=1)
    applicable_user_type: Optional[ApplicableUserType] = None
    applicable_agencies: Optional[List[str]] = None
    applicable_services: Optional[List[str]] = None
    applicable_destinations: Optional[List[str]] = None
    applicable_countries: Optional[List[str]] = None
    applicable_payment_methods: Optional[List[str]] = None
    stacking_allowed: Optional[bool] = None
    max_stack_count: Optional[int] = Field(None, ge=1)
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    is_active: Optional[bool] = None
    campaign_id: Optional[uuid.UUID] = None


class PromoCodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    description: Optional[str]
    discount_type: str
    discount_amount: Decimal
    max_discount_paisa: Optional[int]
    min_order_value_paisa: int
    min_passenger_count: int
    max_uses_total: Optional[int]
    max_uses_per_user: int
    applicable_user_type: str
    applicable_agencies: List[str]
    applicable_services: List[str]
    applicable_destinations: List[str]
    applicable_countries: List[str]
    applicable_payment_methods: List[str]
    stacking_allowed: bool
    max_stack_count: int
    starts_at: datetime
    expires_at: Optional[datetime]
    is_active: bool
    created_by: Optional[uuid.UUID]
    redeemed_count: int
    campaign_id: Optional[uuid.UUID]
    created_at: datetime
    updated_at: datetime


class PromoCodeListQuery(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    is_active: Optional[bool] = None
    code: Optional[str] = None
    service: Optional[str] = None
    campaign_id: Optional[uuid.UUID] = None


# ---------------------------------------------------------------------------
# Validation engine schemas
# ---------------------------------------------------------------------------

class PromoCodeValidateRequest(BaseModel):
    code: str = Field(..., min_length=1)
    user_id: uuid.UUID
    is_new_user: bool = False
    order_value_paisa: int = Field(default=0, ge=0)
    passenger_count: int = Field(default=1, ge=1)
    service: Optional[str] = None  # ride | flight | hotel | tour
    agency_id: Optional[uuid.UUID] = None
    destination_slug: Optional[str] = None
    country_code: Optional[str] = None
    payment_method: Optional[str] = None
    stack_group_id: Optional[uuid.UUID] = None
    existing_stack_discount_paisa: int = Field(default=0, ge=0)


class DiscountBreakdown(BaseModel):
    promo_code: str
    discount_type: str
    discount_amount: Decimal
    applied_discount_paisa: int
    capped_at_max: bool = False


class PromoCodeValidateResult(BaseModel):
    valid: bool
    code: Optional[str] = None
    discount_paisa: int = 0
    breakdown: List[DiscountBreakdown] = Field(default_factory=list)
    reason: Optional[str] = None
    max_uses_total: Optional[int] = None
    uses_remaining: Optional[int] = None
    max_uses_per_user: Optional[int] = None
    user_uses_remaining: Optional[int] = None
    expires_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Bulk generation
# ---------------------------------------------------------------------------

class BulkGenerateRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=1000)
    prefix: Optional[str] = Field(None, max_length=8, pattern="^[A-Z0-9]+$")
    length: int = Field(default=8, ge=4, max_length=16)
    discount_type: DiscountType = DiscountType.PERCENTAGE
    discount_amount: Decimal = Field(..., gt=0)
    max_discount_paisa: Optional[int] = Field(None, ge=0)
    min_order_value_paisa: int = Field(default=0, ge=0)
    max_uses_total: Optional[int] = Field(None, ge=1)
    max_uses_per_user: int = Field(default=1, ge=1)
    applicable_user_type: ApplicableUserType = ApplicableUserType.ALL
    starts_at: datetime
    expires_at: Optional[datetime] = None
    is_active: bool = True
    campaign_id: Optional[uuid.UUID] = None


class BulkGenerateResult(BaseModel):
    generated: int
    codes: List[str]


# ---------------------------------------------------------------------------
# Marketing Campaign schemas
# ---------------------------------------------------------------------------

class MarketingCampaignCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    slug: str = Field(..., min_length=2, max_length=60, pattern="^[a-z0-9_-]+$")
    description: Optional[str] = Field(None, max_length=500)
    channel: Channel = Channel.APP
    target_audience: Dict[str, Any] = Field(default_factory=dict)
    budget_paisa: int = Field(default=0, ge=0)
    starts_at: datetime
    expires_at: Optional[datetime] = None
    is_active: bool = True


class MarketingCampaignUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    slug: Optional[str] = Field(None, min_length=2, max_length=60, pattern="^[a-z0-9_-]+$")
    description: Optional[str] = Field(None, max_length=500)
    channel: Optional[Channel] = None
    target_audience: Optional[Dict[str, Any]] = None
    budget_paisa: Optional[int] = Field(None, ge=0)
    starts_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    is_active: Optional[bool] = None


class MarketingCampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: Optional[str]
    channel: str
    target_audience: Dict[str, Any]
    budget_paisa: int
    spent_paisa: int
    starts_at: datetime
    expires_at: Optional[datetime]
    is_active: bool
    created_by: Optional[uuid.UUID]
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# Redemption & Analytics
# ---------------------------------------------------------------------------

class CouponRedemptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    promo_code_id: uuid.UUID
    campaign_id: Optional[uuid.UUID]
    user_id: uuid.UUID
    booking_id: Optional[uuid.UUID]
    ride_request_id: Optional[uuid.UUID]
    discount_paisa: int
    stack_group_id: Optional[uuid.UUID]
    redeemed_at: datetime


class CouponAnalytics(BaseModel):
    total_campaigns: int
    active_campaigns: int
    total_promo_codes: int
    active_promo_codes: int
    total_redemptions: int
    total_discount_paisa: int
    total_spent_paisa: int
    roi_percent: float
    conversion_rate_percent: float
    top_codes: List[Dict[str, Any]] = Field(default_factory=list)
    redemptions_by_day: List[Dict[str, Any]] = Field(default_factory=list)
