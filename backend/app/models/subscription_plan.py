"""
Subscription Plan and Plan Version Models.

Provides database models for ShopnoJatra SaaS monetization, tiered subscription
plans, commercial limits, and immutable versioned snapshots.
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid
from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class SubscriptionPlan(Base, TimestampMixin, UUIDMixin):
    """
    Corresponds to public.subscription_plans.
    Parent commercial plan defining identity, current active pricing, tier, and status.
    """

    __tablename__ = "subscription_plans"

    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, unique=True, index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    plan_type: Mapped[str] = mapped_column(Text, default="agency", nullable=False, index=True)

    # Integer cents to eliminate any floating-point arithmetic errors (e.g. 500000 = 5000.00 BDT)
    price_monthly_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    price_annual_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)

    trial_duration_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    trial_duration_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Status: 'active', 'inactive', 'archived'
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False, index=True)

    # JSON feature toggles & quota limits
    features: Mapped[Dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    limits: Mapped[Dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    commission_config: Mapped[Dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)

    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationship to immutable historical versions
    versions: Mapped[List["SubscriptionPlanVersion"]] = relationship(
        "SubscriptionPlanVersion",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="SubscriptionPlanVersion.version.desc()",
    )

    __table_args__ = (
        Index("idx_subscription_plans_slug", "slug"),
        Index("idx_subscription_plans_status", "status"),
        Index("idx_subscription_plans_plan_type", "plan_type"),
    )

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def is_public(self) -> bool:
        return self.status == "active" and not self.trial_duration_locked

    @property
    def price_monthly(self) -> Decimal:
        return Decimal(self.price_monthly_cents) / Decimal(100)

    @property
    def price_annual(self) -> Decimal:
        return Decimal(self.price_annual_cents) / Decimal(100)


class SubscriptionPlanVersion(Base, UUIDMixin):
    """
    Corresponds to public.plan_versions.
    Immutable versioned snapshot of plan terms (pricing, features, limits, quotas).
    Whenever pricing or quotas change, a new version is created rather than modifying historical data.
    """

    __tablename__ = "plan_versions"

    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subscription_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)

    # Price snapshot in cents
    price_monthly_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    price_annual_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)

    # Feature and quota configurations snapshot
    features: Mapped[Dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    limits: Mapped[Dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)
    commission_config: Mapped[Dict[str, Any]] = mapped_column(JSON().with_variant(JSONB, "postgresql"), default=dict, nullable=False)

    effective_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    plan: Mapped["SubscriptionPlan"] = relationship("SubscriptionPlan", back_populates="versions")

    __table_args__ = (
        UniqueConstraint("plan_id", "version", name="uq_plan_versions_plan_version"),
        Index("idx_plan_versions_plan_id", "plan_id"),
        Index("idx_plan_versions_effective_at", "effective_at"),
    )

    @property
    def version_number(self) -> int:
        return self.version

    @property
    def price_monthly(self) -> Decimal:
        return Decimal(self.price_monthly_cents) / Decimal(100)

    @property
    def price_annual(self) -> Decimal:
        return Decimal(self.price_annual_cents) / Decimal(100)
