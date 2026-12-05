"""
SaaS Subscription Lifecycle, Audit Log, Entitlement Override & Usage Metering Models.
"""

from datetime import datetime, timezone
from typing import Any, Dict, Optional
import uuid

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin

JSON_DICT = JSON().with_variant(JSONB, "postgresql")


class TenantSubscription(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.tenant_subscriptions."""

    __tablename__ = "tenant_subscriptions"

    tenant_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subscription_plans.id", ondelete="RESTRICT"), nullable=False
    )
    plan_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan_versions.id", ondelete="RESTRICT"), nullable=False
    )
    billing_cycle: Mapped[str] = mapped_column(Text, default="monthly", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="trialing", nullable=False, index=True)

    trial_starts_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    trial_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    current_period_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(Text, unique=True, nullable=True)
    extra_metadata: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON_DICT, default=dict, nullable=False)

    __table_args__ = (
        Index("idx_tenant_subscriptions_tenant", "tenant_id", "status"),
    )


class SubscriptionAuditLog(Base, UUIDMixin):
    """Corresponds to public.subscription_audit_logs."""

    __tablename__ = "subscription_audit_logs"

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tenant_subscriptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    actor_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    from_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    to_status: Mapped[str] = mapped_column(Text, nullable=False)
    from_plan_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    to_plan_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extra_metadata: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON_DICT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class TenantEntitlementOverride(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.tenant_entitlement_overrides."""

    __tablename__ = "tenant_entitlement_overrides"

    tenant_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    feature_key: Mapped[str] = mapped_column(Text, nullable=False)
    enabled: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    limit_value: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    effective_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    effective_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)

    __table_args__ = (
        UniqueConstraint("tenant_id", "feature_key", name="uq_tenant_entitlement_override"),
    )


class UsageMeterEvent(Base, UUIDMixin):
    """Corresponds to public.usage_meter_events."""

    __tablename__ = "usage_meter_events"

    tenant_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    subscription_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tenant_subscriptions.id", ondelete="SET NULL"), nullable=True
    )
    metric_key: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    extra_metadata: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON_DICT, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
