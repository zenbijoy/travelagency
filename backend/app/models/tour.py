"""
Tour Package Domain Models:
- Tour
- TourItineraryDay
- TourDeparture
- TourPricingTier
- TourInclusionExclusion
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Tour(Base, UUIDMixin, TimestampMixin):
    """Master Tour Package record."""

    __tablename__ = "tours"

    title: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(Text, default="adventure", nullable=False)
    destination: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    country: Mapped[str] = mapped_column(Text, default="Bangladesh", nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    duration_nights: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    base_price_bdt: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    difficulty: Mapped[str] = mapped_column(Text, default="moderate", nullable=False)
    min_group_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_group_size: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="draft", nullable=False, index=True)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    featured_image_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    gallery_urls: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    map_waypoints: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    meeting_point: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cancellation_policy: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    highlights: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)

    itinerary_days: Mapped[List["TourItineraryDay"]] = relationship(
        "TourItineraryDay",
        back_populates="tour",
        cascade="all, delete-orphan",
        order_by="TourItineraryDay.day_number",
    )
    departures: Mapped[List["TourDeparture"]] = relationship(
        "TourDeparture",
        back_populates="tour",
        cascade="all, delete-orphan",
        order_by="TourDeparture.departure_date",
    )
    pricing_tiers: Mapped[List["TourPricingTier"]] = relationship(
        "TourPricingTier",
        back_populates="tour",
        cascade="all, delete-orphan",
    )
    inclusions_exclusions: Mapped[List["TourInclusionExclusion"]] = relationship(
        "TourInclusionExclusion",
        back_populates="tour",
        cascade="all, delete-orphan",
        order_by="TourInclusionExclusion.sort_order",
    )

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'published', 'archived')", name="chk_tours_status"),
    )


class TourItineraryDay(Base, UUIDMixin, TimestampMixin):
    """Day-by-day tour itinerary entry with map coordinates and gallery."""

    __tablename__ = "tour_itinerary_days"

    tour_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tours.id", ondelete="CASCADE"), nullable=False, index=True
    )
    day_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    activities: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    meals: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    accommodation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transport_mode: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    location_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gallery_urls: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)

    tour: Mapped["Tour"] = relationship("Tour", back_populates="itinerary_days")

    __table_args__ = (
        UniqueConstraint("tour_id", "day_number", name="uq_tour_itinerary_day_num"),
    )


class TourDeparture(Base, UUIDMixin, TimestampMixin):
    """Scheduled tour departure with seat inventory & waitlist."""

    __tablename__ = "tour_departures"

    tour_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tours.id", ondelete="CASCADE"), nullable=False, index=True
    )
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    return_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    seat_capacity: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    booked_seats: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    waitlist_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    price_override_bdt: Mapped[Optional[Decimal]] = mapped_column(Numeric(12, 2), nullable=True)
    status: Mapped[str] = mapped_column(Text, default="scheduled", nullable=False)
    guide_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    vehicle_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    tour: Mapped["Tour"] = relationship("Tour", back_populates="departures")

    __table_args__ = (
        CheckConstraint(
            "status IN ('scheduled', 'open', 'full', 'departed', 'completed', 'cancelled')",
            name="chk_tour_departures_status",
        ),
    )


class TourPricingTier(Base, UUIDMixin, TimestampMixin):
    """Granular pricing tiers (Adult, Child, Infant, Group, Private, Single Supplement, Seasonal)."""

    __tablename__ = "tour_pricing_tiers"

    tour_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tours.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tier_type: Mapped[str] = mapped_column(Text, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    price_bdt: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    min_pax: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_pax: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    season_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    valid_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    valid_until: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    tour: Mapped["Tour"] = relationship("Tour", back_populates="pricing_tiers")

    __table_args__ = (
        CheckConstraint(
            "tier_type IN ('adult', 'child', 'infant', 'group', 'private', 'single_supplement', 'seasonal')",
            name="chk_tour_pricing_tier_type",
        ),
    )


class TourInclusionExclusion(Base, UUIDMixin):
    """Structured inclusions and exclusions per tour package."""

    __tablename__ = "tour_inclusions_exclusions"

    tour_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tours.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_type: Mapped[str] = mapped_column(Text, nullable=False)  # inclusion | exclusion
    category: Mapped[str] = mapped_column(Text, default="general", nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    tour: Mapped["Tour"] = relationship("Tour", back_populates="inclusions_exclusions")

    __table_args__ = (
        CheckConstraint("item_type IN ('inclusion', 'exclusion')", name="chk_tour_inc_exc_type"),
    )
