"""
Booking Domain Models and State Machine Entities.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class Booking(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.bookings."""
    __tablename__ = "bookings"

    # Phase 0: (user_id, idempotency_key) is the DB backstop for the
    # idempotency check-then-insert in BookingService.redeem_*.
    # (Postgres unique constraints treat NULLs as distinct, so bookings
    # without a key are unaffected.)
    __table_args__ = (
        UniqueConstraint(
            "user_id", "idempotency_key", name="uq_bookings_user_idempotency_key"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    traveler_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    agency_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("agencies.id", ondelete="SET NULL"), index=True)
    booking_reference: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    product_type: Mapped[str] = mapped_column(Text, nullable=False)  # hotel, flight, train, tour, package
    status: Mapped[str] = mapped_column(Text, default="draft", nullable=False, index=True)
    flow_step: Mapped[str] = mapped_column(Text, default="traveler_details", nullable=False)
    origin_city: Mapped[Optional[str]] = mapped_column(Text)
    destination_city: Mapped[str] = mapped_column(Text, nullable=False)
    destination_country: Mapped[Optional[str]] = mapped_column(Text, default="Bangladesh")
    start_date: Mapped[Optional[date]] = mapped_column(Date)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    number_of_guests: Mapped[int] = mapped_column(Integer, default=1)
    total_price: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT")
    discount_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    tax_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    service_fee: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    final_price: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    special_requests: Mapped[Optional[str]] = mapped_column(Text)
    cancellation_policy: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    held_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rescheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Operational assignments & flexible metadata
    assigned_agent_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True, nullable=True)
    assigned_guide_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True, nullable=True)
    assigned_vehicle_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True, nullable=True)
    booking_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)

    # Multi-tenancy isolation boundary (resolved server-side, never from client).
    tenant_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tenants.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # Client nonce for idempotent booking creation (server-validated).
    idempotency_key: Mapped[Optional[str]] = mapped_column(Text, index=True, nullable=True)
    # Server-issued quote redeemed to create this booking.
    quote_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("booking_quotes.id", ondelete="SET NULL"), unique=True, index=True, nullable=True
    )

    items: Mapped[List["BookingItem"]] = relationship("BookingItem", back_populates="booking", cascade="all, delete-orphan")
    passengers: Mapped[List["BookingPassenger"]] = relationship("BookingPassenger", back_populates="booking", cascade="all, delete-orphan")
    payments: Mapped[List["BookingPayment"]] = relationship("BookingPayment", back_populates="booking", cascade="all, delete-orphan")
    events: Mapped[List["BookingEvent"]] = relationship("BookingEvent", back_populates="booking", cascade="all, delete-orphan")
    documents: Mapped[List["BookingDocument"]] = relationship("BookingDocument", back_populates="booking", cascade="all, delete-orphan")


class BookingItem(Base, UUIDMixin):
    """Corresponds to public.booking_items."""
    __tablename__ = "booking_items"

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    product_type: Mapped[str] = mapped_column(Text, nullable=False)
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    line_total: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0)
    item_metadata: Mapped[Dict[str, Any]] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    booking: Mapped["Booking"] = relationship("Booking", back_populates="items")


class BookingPassenger(Base, UUIDMixin):
    """Corresponds to public.booking_passengers."""
    __tablename__ = "booking_passengers"

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    first_name: Mapped[str] = mapped_column(Text, nullable=False)
    last_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(Text)
    phone: Mapped[Optional[str]] = mapped_column(Text)
    passenger_type: Mapped[str] = mapped_column(Text, default="adult")  # adult, child, infant
    passport_number: Mapped[Optional[str]] = mapped_column(Text)
    seat_preference: Mapped[Optional[str]] = mapped_column(Text)
    seat_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    booking: Mapped["Booking"] = relationship("Booking", back_populates="passengers")


class BookingPayment(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.booking_payments."""
    __tablename__ = "booking_payments"

    # Phase 0: one gateway transaction id can complete a payment only once
    # per provider. Backstops the replay guard in PaymentService.
    __table_args__ = (
        UniqueConstraint(
            "payment_method", "transaction_id",
            name="uq_booking_payments_method_transaction_id",
        ),
    )

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    payment_method: Mapped[str] = mapped_column(Text, nullable=False)  # bkash, nagad, rocket, stripe, card, wallet
    payment_status: Mapped[str] = mapped_column(Text, default="pending")  # pending, completed, failed, refunded
    amount: Mapped[float] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT")
    transaction_id: Mapped[Optional[str]] = mapped_column(Text, index=True)
    payment_gateway: Mapped[Optional[str]] = mapped_column(Text)
    gateway_response: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    booking: Mapped["Booking"] = relationship("Booking", back_populates="payments")


class BookingEvent(Base, UUIDMixin):
    """Corresponds to public.booking_events."""
    __tablename__ = "booking_events"

    booking_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(Text, nullable=False)  # created, paid, confirmed, rescheduled, cancelled, refunded, checked_in
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    booking: Mapped["Booking"] = relationship("Booking", back_populates="events")


class BookingQuote(Base, TimestampMixin, UUIDMixin):
    """Server-generated, time-bounded, single-use booking price quote (exact integer paisa)."""
    __tablename__ = "booking_quotes"

    user_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    tenant_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("tenants.id", ondelete="SET NULL"), index=True, nullable=True
    )
    product_type: Mapped[str] = mapped_column(Text, nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    hotel_id: Mapped[Optional[uuid.UUID]] = mapped_column(index=True, nullable=True)
    product_name: Mapped[str] = mapped_column(Text, nullable=False)
    destination_city: Mapped[str] = mapped_column(Text, nullable=False)
    origin_city: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    nights: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    unit_price_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    subtotal_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    tax_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    service_fee_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_paisa: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    redeemed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    redeemed_booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)


class BookingDocument(Base, UUIDMixin):
    """Supporting travel documents, invoices, and vouchers attached to a booking."""
    __tablename__ = "booking_documents"

    booking_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(String(100), nullable=False, default="document")
    title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    document_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    document_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    mime_type: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    uploaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    booking: Mapped["Booking"] = relationship("Booking", back_populates="documents")


class BookingSagaExecution(Base, TimestampMixin, UUIDMixin):
    """Durable Booking Saga Execution State Machine (Temporal Pattern)."""
    __tablename__ = "booking_saga_executions"

    idempotency_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    trip_booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    current_step: Mapped[str] = mapped_column(Text, default="INITIALIZED", nullable=False, index=True)
    step_states: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    services_payload: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    total_amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0.0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    error_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)




