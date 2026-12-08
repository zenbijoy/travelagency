"""
Phase 1b growth & commerce models: Features 13, 14, 17, 28, 36, 42, 45.

F13 TravelBundle / BundlePurchase — dynamic bundles, integer-paisa pricing.
F14 FlashSale — time-boxed sales on top of existing promo_codes.
F17 DemandForecast — deterministic trend forecast over agency analytics.
F28 PaymentGatewayConfig / GatewayTransaction — bkash/nagad/sslcommerz
    adapters. Mock/sandbox by default; NO credentials stored in these tables.
F36 LocaleString — Bangla/English UI strings (extends cms_translations).
F42 LocalExperience / LocalExperienceBooking — local experience marketplace.
F45 WaitlistEntry — waitlist for sold-out inventory.

Money is ALWAYS integer paisa (1 BDT = 100 paisa). Never float for money.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    JSON,
    Numeric,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


BUNDLE_ENTITY_TYPES = ("hotel", "tour", "flight", "package", "bundle")
FLASH_SALE_ENTITY_TYPES = ("hotel", "tour", "flight", "package", "bundle")
FORECAST_SCOPE_TYPES = ("agency", "destination", "product_type", "platform")
GATEWAY_PROVIDERS = ("bkash", "nagad", "sslcommerz")
EXPERIENCE_CATEGORIES = ("food", "craft", "guide", "performance", "workshop", "homestay")
WAITLIST_ENTITY_TYPES = ("tour", "hotel", "flight", "package", "bundle", "experience")


class TravelBundle(Base, UUIDMixin, TimestampMixin):
    """A dynamic bundle (flight + hotel + tour …) with paisa pricing."""

    __tablename__ = "travel_bundles"
    __table_args__ = (
        Index("ix_travel_bundles_active", "is_active", "valid_until"),
    )

    agency_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    name_bn: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # [{type, ref_id, label, price_paisa}] — component prices sum to base price.
    components: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    base_price_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    discount_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    final_price_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    valid_from: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    max_seats: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    seats_sold: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)


class BundlePurchase(Base, UUIDMixin, TimestampMixin):
    """A customer's purchase of a travel bundle."""

    __tablename__ = "bundle_purchases"
    __table_args__ = (
        Index("ix_bundle_purchases_user", "user_id", "created_at"),
    )

    bundle_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="pending", nullable=False, index=True)
    booking_reference: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class FlashSale(Base, UUIDMixin, TimestampMixin):
    """Time-boxed flash sale with a stock cap; price math in paisa."""

    __tablename__ = "flash_sales"
    __table_args__ = (
        Index("ix_flash_sales_window", "is_active", "starts_at", "ends_at"),
        CheckConstraint("sale_price_paisa <= original_price_paisa", name="chk_flash_sale_price"),
        CheckConstraint("ends_at > starts_at", name="chk_flash_sale_window"),
    )

    name_bn: Mapped[str] = mapped_column(Text, nullable=False)
    name_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    entity_name: Mapped[str] = mapped_column(Text, nullable=False)
    original_price_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sale_price_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    stock_cap: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sold_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    promo_code_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    created_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)


class DemandForecast(Base, UUIDMixin):
    """Deterministic demand/revenue forecast snapshot (linear trend over
    historical bookings). Method is recorded; no ML accuracy is claimed."""

    __tablename__ = "demand_forecasts"
    __table_args__ = (
        Index("ix_demand_forecasts_scope", "scope_type", "scope_id", "period_start"),
    )

    scope_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    scope_id: Mapped[str] = mapped_column(Text, default="all", nullable=False)
    scope_label: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    predicted_bookings: Mapped[float] = mapped_column(Numeric(12, 2), default=0, nullable=False)
    predicted_revenue_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    method: Mapped[str] = mapped_column(Text, default="deterministic_linear_trend", nullable=False)
    confidence: Mapped[float] = mapped_column(Numeric(5, 2), default=0, nullable=False)
    input_summary: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    generated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )


class PaymentGatewayConfig(Base, UUIDMixin, TimestampMixin):
    """Per-provider gateway config. is_mock=True by default: the adapter
    returns canned sandbox responses and never calls a real gateway.
    Secrets are NEVER stored here — they come from env / vault at runtime."""

    __tablename__ = "payment_gateway_configs"
    __table_args__ = (
        Index("ix_payment_gateway_configs_provider", "provider", "environment"),
    )

    provider: Mapped[str] = mapped_column(Text, nullable=False)
    environment: Mapped[str] = mapped_column(Text, default="sandbox", nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    display_name_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    display_name_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    config: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    updated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)


class GatewayTransaction(Base, UUIDMixin, TimestampMixin):
    """One charge attempt through a gateway adapter (mock / sandbox / prod)."""

    __tablename__ = "gateway_transactions"
    __table_args__ = (
        Index("ix_gateway_transactions_user", "user_id", "created_at"),
    )

    provider: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    payment_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="initiated", nullable=False, index=True)
    provider_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mode: Mapped[str] = mapped_column(Text, default="mock", nullable=False)
    provider_response: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    idempotency_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True, unique=True)


class LocaleString(Base, UUIDMixin, TimestampMixin):
    """One UI string in one locale (bn/en), namespaced by feature area."""

    __tablename__ = "locale_strings"
    __table_args__ = (
        Index("ix_locale_strings_ns_key", "namespace", "key"),
    )

    namespace: Mapped[str] = mapped_column(Text, default="common", nullable=False)
    key: Mapped[str] = mapped_column(Text, nullable=False)
    locale: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    is_reviewed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class LocalExperience(Base, UUIDMixin, TimestampMixin):
    """A local experience (food, craft, guide, performance, workshop,
    homestay) offered by a local host. Host verification is explicit."""

    __tablename__ = "local_experiences"
    __table_args__ = (
        Index("ix_local_experiences_status", "status", "category"),
    )

    host_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    host_name: Mapped[str] = mapped_column(Text, nullable=False)
    title_bn: Mapped[str] = mapped_column(Text, nullable=False)
    title_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    location: Mapped[str] = mapped_column(Text, nullable=False)
    price_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    duration_minutes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_guests: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_verified_host: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="pending", nullable=False)


class LocalExperienceBooking(Base, UUIDMixin, TimestampMixin):
    """A customer's booking of a local experience."""

    __tablename__ = "local_experience_bookings"
    __table_args__ = (
        Index("ix_local_experience_bookings_user", "user_id", "created_at"),
    )

    experience_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    experience_date: Mapped[date] = mapped_column(Date, nullable=False)
    guests: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    amount_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="pending", nullable=False, index=True)


class WaitlistEntry(Base, UUIDMixin, TimestampMixin):
    """Waitlist entry for sold-out inventory; FIFO by created_at."""

    __tablename__ = "waitlist_entries"
    __table_args__ = (
        Index("ix_waitlist_entries_entity", "entity_type", "entity_id", "status", "created_at"),
    )

    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    entity_name: Mapped[str] = mapped_column(Text, nullable=False)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    party_size: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="waiting", nullable=False, index=True)
    notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    converted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
