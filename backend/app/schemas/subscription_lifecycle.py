"""
Pydantic Schemas for SaaS Subscription Lifecycle, Entitlements & Usage Metering.
"""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
import uuid

from pydantic import BaseModel, ConfigDict, Field


SubscriptionStatusType = Literal[
    "trialing", "active", "past_due", "suspended", "cancelled", "expired"
]
BillingCycleType = Literal["monthly", "annual"]


class StartSubscriptionRequest(BaseModel):
    plan_id: uuid.UUID
    billing_cycle: BillingCycleType = "monthly"
    start_trial: bool = True
    idempotency_key: Optional[str] = Field(None, min_length=6, max_length=120)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ChangePlanRequest(BaseModel):
    new_plan_id: uuid.UUID
    billing_cycle: Optional[BillingCycleType] = None


class CancelSubscriptionRequest(BaseModel):
    immediate: bool = False
    reason: Optional[str] = Field(None, max_length=500)


class EntitlementOverrideRequest(BaseModel):
    feature_key: str = Field(..., min_length=2, max_length=100)
    enabled: Optional[bool] = None
    limit_value: Optional[int] = Field(None, ge=0)
    effective_from: Optional[datetime] = None
    effective_until: Optional[datetime] = None
    reason: Optional[str] = Field(None, max_length=500)


class UsageRecordRequest(BaseModel):
    metric_key: str = Field(..., min_length=2, max_length=100)
    quantity: int = Field(default=1, ge=1, le=100000)
    idempotency_key: str = Field(..., min_length=6, max_length=120)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TenantSubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tenant_id: uuid.UUID
    plan_id: uuid.UUID
    plan_version_id: uuid.UUID
    plan_name: Optional[str] = None
    plan_slug: Optional[str] = None
    billing_cycle: str
    status: str
    trial_starts_at: Optional[datetime] = None
    trial_ends_at: Optional[datetime] = None
    current_period_start: datetime
    current_period_end: datetime
    cancel_at_period_end: bool
    cancelled_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class EntitlementCheckResponse(BaseModel):
    tenant_id: uuid.UUID
    feature_key: str
    allowed: bool
    enabled: bool
    limit_value: Optional[int] = None
    used_value: int = 0
    remaining: Optional[int] = None
    source: Literal["override", "plan", "none"]


class TenantEntitlementsSummaryResponse(BaseModel):
    tenant_id: uuid.UUID
    subscription_status: Optional[str] = None
    plan_slug: Optional[str] = None
    features: Dict[str, bool] = Field(default_factory=dict)
    limits: Dict[str, Optional[int]] = Field(default_factory=dict)
    usage: Dict[str, int] = Field(default_factory=dict)


class UsageRecordResponse(BaseModel):
    id: uuid.UUID
    tenant_id: uuid.UUID
    metric_key: str
    quantity: int
    total_period_usage: int
    idempotency_key: str
