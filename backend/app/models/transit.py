"""
Transit Domain Models.
Includes Bangladesh Railway schedules and stations, Intercity Bus and Launch real-time telemetry,
and Telecom SMS/OTP verification logs.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class RailwayStation(Base, UUIDMixin):
    """Corresponds to public.train_stations."""
    __tablename__ = "train_stations"

    station_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    name_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    city: Mapped[str] = mapped_column(Text, nullable=False)
    division: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    country: Mapped[str] = mapped_column(Text, default="Bangladesh")
    latitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 7), nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 7), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class RailwayTrain(Base, UUIDMixin):
    """Corresponds to public.trains."""
    __tablename__ = "trains"

    train_number: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    train_name: Mapped[str] = mapped_column(Text, nullable=False)
    train_name_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    train_type: Mapped[str] = mapped_column(Text, default="Intercity")
    route_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    departure_station_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("train_stations.id", ondelete="SET NULL"), nullable=True
    )
    arrival_station_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("train_stations.id", ondelete="SET NULL"), nullable=True
    )
    departure_city: Mapped[str] = mapped_column(Text, nullable=False)
    arrival_city: Mapped[str] = mapped_column(Text, nullable=False)
    off_day: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    departure_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    arrival_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_text: Mapped[str] = mapped_column(Text, default="5h 30m")
    base_price: Mapped[float] = mapped_column(Numeric(10, 2), default=450.0, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT")
    available_seats: Mapped[int] = mapped_column(Integer, default=120)
    classes: Mapped[List[str]] = mapped_column(JSON, default=lambda: ["Shovon", "Snigdha", "AC_Seat", "AC_Berth"])
    total_distance_km: Mapped[float] = mapped_column(Numeric(8, 2), default=0.0)
    delay_minutes: Mapped[int] = mapped_column(Integer, default=0)
    running_status: Mapped[str] = mapped_column(Text, default="on_time")  # on_time, delayed, cancelled, arrived
    confidence_score: Mapped[float] = mapped_column(Numeric(4, 2), default=0.95)
    is_live_telemetry: Mapped[bool] = mapped_column(Boolean, default=False)
    schedule_stops: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    last_synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class IntercityTransit(Base, UUIDMixin):
    """Corresponds to public.intercity_transits."""
    __tablename__ = "intercity_transits"

    service_type: Mapped[str] = mapped_column(Text, nullable=False)  # bus, launch, ferry
    operator_name: Mapped[str] = mapped_column(Text, nullable=False)
    operator_name_bn: Mapped[str] = mapped_column(Text, nullable=False)
    vehicle_number: Mapped[str] = mapped_column(Text, nullable=False)
    route_code: Mapped[str] = mapped_column(Text, nullable=False)
    origin_city: Mapped[str] = mapped_column(Text, nullable=False)
    origin_bn: Mapped[str] = mapped_column(Text, nullable=False)
    destination_city: Mapped[str] = mapped_column(Text, nullable=False)
    destination_bn: Mapped[str] = mapped_column(Text, nullable=False)
    terminal_point: Mapped[str] = mapped_column(Text, nullable=False)
    departure_time: Mapped[str] = mapped_column(Text, nullable=False)
    arrival_time: Mapped[str] = mapped_column(Text, nullable=False)
    fare_bdt: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    vehicle_class: Mapped[str] = mapped_column(Text, nullable=False)  # AC Sleeper, Scania Multi-axle, VIP Cabin, Deck
    total_seats: Mapped[int] = mapped_column(Integer, default=40)
    available_seats: Mapped[int] = mapped_column(Integer, default=40)
    current_lat: Mapped[Optional[float]] = mapped_column(Numeric(10, 7), nullable=True)
    current_lng: Mapped[Optional[float]] = mapped_column(Numeric(10, 7), nullable=True)
    current_speed_kmh: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0)
    heading: Mapped[float] = mapped_column(Numeric(6, 2), default=0.0)
    traffic_status: Mapped[str] = mapped_column(Text, default="clear")  # clear, moderate, heavy
    status: Mapped[str] = mapped_column(Text, default="running")  # scheduled, running, resting, completed, delayed
    stops: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    route_geometry: Mapped[List[List[float]]] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )


class OtpVerification(Base, UUIDMixin):
    """Corresponds to public.otp_verifications."""
    __tablename__ = "otp_verifications"

    phone_number: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    otp_hash: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str] = mapped_column(Text, default="login", nullable=False)
    operator: Mapped[str] = mapped_column(Text, default="unknown")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class SmsDispatchLog(Base, UUIDMixin):
    """Corresponds to public.sms_dispatch_logs."""
    __tablename__ = "sms_dispatch_logs"

    phone_number: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    operator: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    gateway_provider: Mapped[str] = mapped_column(Text, nullable=False)
    message_type: Mapped[str] = mapped_column(Text, nullable=False)
    message_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)  # sent, delivered, failed
    provider_message_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cost_bdt: Mapped[float] = mapped_column(Numeric(6, 4), default=0.25)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
