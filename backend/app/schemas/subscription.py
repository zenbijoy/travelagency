"""
Subscription Plan and Version Pydantic Validation Schemas.
"""

from datetime import datetime
from decimal import Decimal
import re
from typing import Any, Dict, List, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator


class PlanFeatureSchema(BaseModel):
    """Configuration for specific feature enablement."""
    enabled: bool = True
    display_name: Optional[str] = None
    description: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class PlanQuotaSchema(BaseModel):
    """Configuration for commercial usage limits."""
    max_bookings_per_month: Optional[int] = None
    max_staff_accounts: Optional[int] = None
    commission_rate_discount: Optional[float] = None
    priority_support: bool = False
    custom_domain_allowed: bool = False
    api_access_allowed: bool = False


class PlanVersionResponse(BaseModel):
    """Immutable plan version representation."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    plan_id: uuid.UUID
    version: int
    price_monthly_cents: int
    price_annual_cents: int
    price_monthly: Optional[Decimal] = None
    price_annual: Optional[Decimal] = None
    currency: str
    features: Dict[str, Any] = Field(default_factory=dict)
    limits: Dict[str, Any] = Field(default_factory=dict)
    commission_config: Dict[str, Any] = Field(default_factory=dict)
    effective_at: datetime
    expires_at: Optional[datetime] = None
    is_default: bool = False
    created_at: datetime


class PlanVersionCreate(BaseModel):
    """Payload to create a new price/feature version for an existing plan."""
    price_monthly_cents: int = Field(..., ge=0, description="Monthly price in integer cents (e.g. 500000 = 5000.00 BDT)")
    price_annual_cents: int = Field(0, ge=0, description="Annual price in integer cents")
    currency: str = Field("BDT", min_length=3, max_length=3, description="ISO-4217 Currency Code")
    features: Optional[Dict[str, Any]] = Field(default_factory=dict)
    limits: Optional[Dict[str, Any]] = Field(default_factory=dict)
    commission_config: Optional[Dict[str, Any]] = Field(default_factory=dict)
    is_default: bool = False

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        v_upper = v.upper()
        if v_upper not in ["BDT", "USD", "EUR", "GBP", "INR"]:
            raise ValueError(f"Unsupported currency code '{v}'. Supported: BDT, USD, EUR, GBP, INR")
        return v_upper


class PlanCreate(BaseModel):
    """Payload for creating a new SaaS commercial plan and its initial version."""
    name: str = Field(..., min_length=2, max_length=100, description="Plan display name")
    slug: str = Field(..., min_length=2, max_length=100, description="URL-safe unique identifier")
    description: Optional[str] = Field(None, max_length=1000)
    plan_type: str = Field("agency", description="Target tenant type: agency, hotel, merchant, enterprise")
    price_monthly_cents: int = Field(..., ge=0, description="Monthly price in cents")
    price_annual_cents: int = Field(0, ge=0, description="Annual price in cents")
    currency: str = Field("BDT", min_length=3, max_length=3)
    trial_duration_days: int = Field(0, ge=0, le=365, description="Free trial period in days")
    trial_duration_locked: bool = Field(False, description="When true, trial cannot be extended or edited by self-service")
    status: str = Field("active", description="Initial status: active, inactive, archived")
    features: Dict[str, Any] = Field(default_factory=dict)
    limits: Dict[str, Any] = Field(default_factory=dict)
    commission_config: Dict[str, Any] = Field(default_factory=dict)
    sort_order: int = Field(0, description="Sort weight for display ordering")

    @field_validator("slug")
    @classmethod
    def validate_slug(cls, v: str) -> str:
        slug = v.strip().lower()
        if not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", slug):
            raise ValueError("Slug must be lowercase alphanumeric characters with single hyphens")
        return slug

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, v: str) -> str:
        v_upper = v.upper()
        if v_upper not in ["BDT", "USD", "EUR", "GBP", "INR"]:
            raise ValueError(f"Unsupported currency code '{v}'")
        return v_upper

    @field_validator("plan_type")
    @classmethod
    def validate_plan_type(cls, v: str) -> str:
        allowed = {"agency", "hotel", "merchant", "enterprise"}
        if v.lower() not in allowed:
            raise ValueError(f"Invalid plan_type '{v}'. Must be one of {allowed}")
        return v.lower()

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        allowed = {"active", "inactive", "archived"}
        if v.lower() not in allowed:
            raise ValueError(f"Invalid status '{v}'. Must be one of {allowed}")
        return v.lower()


class PlanUpdate(BaseModel):
    """Payload for modifying descriptive or display attributes of a plan."""
    name: Optional[str] = Field(None, min_length=2, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    trial_duration_days: Optional[int] = Field(None, ge=0, le=365)
    trial_duration_locked: Optional[bool] = None
    status: Optional[str] = None
    sort_order: Optional[int] = None
    commission_config: Optional[Dict[str, Any]] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None:
            allowed = {"active", "inactive", "archived"}
            if v.lower() not in allowed:
                raise ValueError(f"Invalid status '{v}'. Must be one of {allowed}")
            return v.lower()
        return v


class PlanResponse(BaseModel):
    """Comprehensive commercial plan model response for Admin management."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: Optional[str] = None
    plan_type: str
    price_monthly_cents: int
    price_annual_cents: int
    price_monthly: Optional[Decimal] = None
    price_annual: Optional[Decimal] = None
    currency: str
    trial_duration_days: int
    trial_duration_locked: bool
    status: str
    is_active: bool
    is_public: bool
    features: Dict[str, Any] = Field(default_factory=dict)
    limits: Dict[str, Any] = Field(default_factory=dict)
    commission_config: Dict[str, Any] = Field(default_factory=dict)
    sort_order: int
    created_at: datetime
    updated_at: datetime
    active_version: Optional[PlanVersionResponse] = None
    versions: List[PlanVersionResponse] = Field(default_factory=list)


class PlanPublicResponse(BaseModel):
    """Sanitized public plan catalog response (Zero internal/admin leakage)."""
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: Optional[str] = None
    plan_type: str
    price_monthly_cents: int
    price_annual_cents: int
    price_monthly: Optional[Decimal] = None
    price_annual: Optional[Decimal] = None
    currency: str
    trial_duration_days: int
    features: Dict[str, Any] = Field(default_factory=dict)
    limits: Dict[str, Any] = Field(default_factory=dict)
    sort_order: int
    active_version_number: Optional[int] = None
