"""
Coupon / Promo Code / Marketing Campaign Models.
Replaces the removed ride_service.PROMO_CATALOG hardcoded dictionary with
DB-backed promo codes, marketing campaigns, and coupon redemptions.
Uses integer paisa accounting (1 BDT = 100 paisa).
"""

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin

JSON_JSONB = JSON().with_variant(JSONB, "postgresql")


class PromoCode(Base, UUIDMixin, TimestampMixin):
    """DB-backed promo code with full restriction engine (replaces PROMO_CATALOG)."""

    __tablename__ = "promo_codes"
    __table_args__ = (
        Index("ix_promo_codes_code", "code", unique=True),
        Index("ix_promo_codes_is_active", "is_active"),
        Index("ix_promo_codes_expires_at", "expires_at"),
    )

    code: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Discount type & amount
    discount_type: Mapped[str] = mapped_column(
        Text, nullable=False
    )  # "percentage" | "fixed"
    discount_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    max_discount_paisa: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)

    # Eligibility / restrictions
    min_order_value_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    min_passenger_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    max_uses_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_uses_per_user: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    applicable_user_type: Mapped[str] = mapped_column(
        Text, default="all", nullable=False
    )  # "all" | "new" | "existing"
    applicable_agencies: Mapped[List[str]] = mapped_column(
        JSON_JSONB, default=list, nullable=False
    )  # [] = all agencies
    applicable_services: Mapped[List[str]] = mapped_column(
        JSON_JSONB, default=list, nullable=False
    )  # e.g. ["ride", "flight", "hotel", "tour"]
    applicable_destinations: Mapped[List[str]] = mapped_column(
        JSON_JSONB, default=list, nullable=False
    )  # destination slugs
    applicable_countries: Mapped[List[str]] = mapped_column(
        JSON_JSONB, default=list, nullable=False
    )  # ISO country codes
    applicable_payment_methods: Mapped[List[str]] = mapped_column(
        JSON_JSONB, default=list, nullable=False
    )  # e.g. ["bkash", "nagad", "card"]

    # Stacking rules
    stacking_allowed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_stack_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Validity window
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    redeemed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    campaign_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), nullable=True
    )

    campaign: Mapped[Optional["MarketingCampaign"]] = relationship(
        "MarketingCampaign", back_populates="promo_codes"
    )
    redemptions: Mapped[List["CouponRedemption"]] = relationship(
        "CouponRedemption", back_populates="promo_code", cascade="all, delete-orphan"
    )


class MarketingCampaign(Base, UUIDMixin, TimestampMixin):
    """Marketing campaign grouping promo codes with budget & ROI tracking."""

    __tablename__ = "marketing_campaigns"
    __table_args__ = (
        Index("ix_marketing_campaigns_slug", "slug", unique=True),
        Index("ix_marketing_campaigns_is_active", "is_active"),
    )

    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    channel: Mapped[str] = mapped_column(
        Text, default="app", nullable=False
    )  # "app" | "sms" | "email" | "social" | "referral"
    target_audience: Mapped[Dict[str, Any]] = mapped_column(
        JSON_JSONB, default=dict, nullable=False
    )

    budget_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    spent_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)

    promo_codes: Mapped[List["PromoCode"]] = relationship(
        "PromoCode", back_populates="campaign", cascade="all, delete-orphan"
    )


class CouponRedemption(Base, UUIDMixin, TimestampMixin):
    """Record of a single promo code redemption against a booking/ride."""

    __tablename__ = "coupon_redemptions"
    __table_args__ = (
        Index("ix_coupon_redemptions_promo_code_id", "promo_code_id"),
        Index("ix_coupon_redemptions_user_id", "user_id"),
        Index("ix_coupon_redemptions_redeemed_at", "redeemed_at"),
        CheckConstraint("discount_paisa >= 0", name="ck_coupon_redemptions_discount_nonneg"),
    )

    promo_code_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("promo_codes.id", ondelete="CASCADE"), nullable=False
    )
    campaign_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("marketing_campaigns.id", ondelete="SET NULL"), nullable=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    ride_request_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)

    discount_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    stack_group_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)

    redeemed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
        nullable=False,
    )

    promo_code: Mapped["PromoCode"] = relationship("PromoCode", back_populates="redemptions")
    campaign: Mapped[Optional["MarketingCampaign"]] = relationship("MarketingCampaign")
