"""
SQLAlchemy 2.0 Models for Hotel Channel Manager & AI Dynamic Pricing.
Covers:
- OTA Connections (Booking.com, Airbnb, ShopnoJatra, Agoda, Expedia, iCal)
- Inventory Snapshots & Cross-Channel Availability Mapping
- Real-Time Double Booking Prevention Locks (Atomic lock across channels)
- AI Dynamic Pricing Rules (Holidays like Eid, Durga Puja, Pohela Boishakh, Weekends, Occupancy Surge)
- Dynamic Pricing Logs & Revenue Projections
- iCal Calendar Feeds (Bi-directional RFC-5545 calendar sync)
"""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin

JSON_JSONB = JSON().with_variant(JSONB, "postgresql")


class HotelOtaConnection(Base, UUIDMixin, TimestampMixin):
    """Corresponds to public.hotel_ota_connections."""
    __tablename__ = "hotel_ota_connections"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    external_hotel_id: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="inactive", nullable=False)
    auto_sync_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_interval_minutes: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    sync_direction: Mapped[str] = mapped_column(Text, default="two_way", nullable=False)
    credentials_vault_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    webhook_secret_hash: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_successful_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    config: Mapped[Dict[str, Any]] = mapped_column(JSON_JSONB, default=dict, nullable=False)

    mappings: Mapped[List["HotelChannelMapping"]] = relationship(
        "HotelChannelMapping", back_populates="connection", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("hotel_id", "provider", "external_hotel_id", name="uq_hotel_ota_connection"),
        CheckConstraint(
            "provider IN ('booking_com', 'airbnb', 'shopnojatra', 'agoda', 'expedia', 'hotelbeds', 'ical', 'other')",
            name="chk_ota_provider",
        ),
        CheckConstraint(
            "status IN ('inactive', 'active', 'suspended', 'error')",
            name="chk_ota_status",
        ),
    )


class HotelOtaSyncJob(Base, UUIDMixin, TimestampMixin):
    """Durable status and error log for OTA sync attempts."""
    __tablename__ = "hotel_ota_sync_jobs"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotel_ota_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="queued", nullable=False, index=True)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON_JSONB, default=dict, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "job_type IN ('inventory', 'rates', 'reservation_pull', 'reservation_ack', 'cancellation')",
            name="chk_hotel_ota_sync_job_type",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed', 'cancelled')",
            name="chk_hotel_ota_sync_job_status",
        ),
    )


class HotelChannelMapping(Base, UUIDMixin, TimestampMixin):
    """Corresponds to public.hotel_channel_mappings."""
    __tablename__ = "hotel_channel_mappings"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotel_ota_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("hotel_room_units.id", ondelete="CASCADE"), nullable=True, index=True
    )
    room_type_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("hotel_rooms.id", ondelete="CASCADE"), nullable=True, index=True
    )
    channel_room_id: Mapped[str] = mapped_column(Text, nullable=False)
    channel_room_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    channel_rate_code: Mapped[str] = mapped_column(Text, default="STANDARD", nullable=False)
    price_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 3), default=Decimal("1.000"), nullable=False)
    is_synced: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    connection: Mapped["HotelOtaConnection"] = relationship("HotelOtaConnection", back_populates="mappings")

    __table_args__ = (
        UniqueConstraint("connection_id", "channel_room_id", name="uq_channel_room_mapping"),
    )


class HotelDoubleBookingLock(Base, UUIDMixin, TimestampMixin):
    """Corresponds to public.hotel_double_booking_locks."""
    __tablename__ = "hotel_double_booking_locks"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_unit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotel_room_units.id", ondelete="CASCADE"), nullable=False, index=True
    )
    check_in_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    check_out_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    locked_by_channel: Mapped[str] = mapped_column(Text, nullable=False)
    external_booking_ref: Mapped[str] = mapped_column(Text, nullable=False)
    guest_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    guest_contact: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_amount_bdt: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    lock_status: Mapped[str] = mapped_column(Text, default="active", nullable=False, index=True)
    instant_broadcast_status: Mapped[Dict[str, Any]] = mapped_column(
        JSON_JSONB,
        default=lambda: {"booking_com": "pending", "airbnb": "pending", "shopnojatra": "pending"},
        nullable=False,
    )
    locked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False
    )
    released_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "lock_status IN ('active', 'released', 'cancelled')",
            name="chk_double_booking_lock_status",
        ),
    )


class HotelAiPricingRule(Base, UUIDMixin, TimestampMixin):
    """Corresponds to public.hotel_ai_pricing_rules."""
    __tablename__ = "hotel_ai_pricing_rules"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_type_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("hotel_rooms.id", ondelete="CASCADE"), nullable=True, index=True
    )
    rule_name: Mapped[str] = mapped_column(Text, nullable=False)
    rule_category: Mapped[str] = mapped_column(Text, nullable=False)
    multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 3), default=Decimal("1.150"), nullable=False)
    flat_adjustment_bdt: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    min_price_floor_bdt: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    max_price_ceiling_bdt: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 2), nullable=True)
    occupancy_trigger_pct: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2), nullable=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    days_of_week: Mapped[List[int]] = mapped_column(JSON_JSONB, default=list, nullable=False)
    auto_apply: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_sync_channels: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_reasoning_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ai_reasoning_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    projected_revenue_lift_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "rule_category IN ('eid_holiday', 'puja_holiday', 'pohela_boishakh', 'long_weekend', 'occupancy_demand', 'seasonal', 'last_minute', 'custom')",
            name="chk_hotel_ai_pricing_category",
        ),
        CheckConstraint("multiplier >= 0.500 AND multiplier <= 3.000", name="chk_hotel_ai_pricing_mult"),
    )


class HotelDynamicPricingLog(Base, UUIDMixin):
    """Corresponds to public.hotel_dynamic_pricing_logs."""
    __tablename__ = "hotel_dynamic_pricing_logs"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_type_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotel_rooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("hotel_room_units.id", ondelete="SET NULL"), nullable=True, index=True
    )
    stay_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    base_price_bdt: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    calculated_price_bdt: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    applied_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 3), nullable=False)
    trigger_event: Mapped[str] = mapped_column(Text, nullable=False)
    broadcast_channels: Mapped[List[str]] = mapped_column(
        JSON_JSONB, default=lambda: ["booking_com", "airbnb", "shopnojatra"], nullable=False
    )
    extra_revenue_projected_bdt: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False
    )


class HotelIcalFeed(Base, UUIDMixin, TimestampMixin):
    """Corresponds to public.hotel_ical_feeds."""
    __tablename__ = "hotel_ical_feeds"

    hotel_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("hotel_room_units.id", ondelete="CASCADE"), nullable=True, index=True
    )
    feed_token: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    feed_direction: Mapped[str] = mapped_column(Text, nullable=False)
    channel_name: Mapped[str] = mapped_column(Text, nullable=False)
    remote_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_polled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str] = mapped_column(Text, default="ok", nullable=False)
    sync_error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        CheckConstraint("feed_direction IN ('export', 'import')", name="chk_ical_feed_direction"),
        CheckConstraint("channel_name IN ('booking_com', 'airbnb', 'shopnojatra', 'generic')", name="chk_ical_channel"),
    )


class HotelHolidayEvent(Base, UUIDMixin, TimestampMixin):
    """Corresponds to public.hotel_holiday_events (configurable festival & holiday calendar)."""
    __tablename__ = "hotel_holiday_events"

    hotel_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("hotels.id", ondelete="CASCADE"), nullable=True, index=True
    )
    name_bn: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    default_multiplier: Mapped[Decimal] = mapped_column(Numeric(5, 3), default=Decimal("1.300"), nullable=False)
    description_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "category IN ('eid_holiday', 'puja_holiday', 'pohela_boishakh', 'national_holiday', 'seasonal', 'local_festival', 'custom')",
            name="chk_holiday_category",
        ),
    )

