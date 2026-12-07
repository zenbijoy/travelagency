"""
Admin Fleet, Commercial Vehicle, Driver, Compliance, Booking & Live GPS Telemetry Models.
"""

from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class FleetDriver(Base, UUIDMixin, TimestampMixin):
    """Commercial fleet driver with license verification & expiry tracking."""

    __tablename__ = "fleet_drivers"

    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    nid_number: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    license_number: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    license_class: Mapped[str] = mapped_column(Text, default="Professional Medium", nullable=False)
    license_expiry: Mapped[date] = mapped_column(Date, nullable=False)
    emergency_contact: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    home_city: Mapped[str] = mapped_column(Text, default="Dhaka", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False, index=True)
    rating: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=Decimal("5.00"), nullable=False)
    total_trips: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    vehicles: Mapped[list["FleetVehicle"]] = relationship("FleetVehicle", back_populates="driver")

    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'on_trip', 'off_duty', 'suspended')",
            name="chk_fleet_drivers_status",
        ),
    )


class FleetVehicle(Base, UUIDMixin, TimestampMixin):
    """Fleet Vehicle across Car, Microbus, Bus, SUV, Jeep, Boat, Motorcycle."""

    __tablename__ = "fleet_vehicles"

    driver_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("fleet_drivers.id", ondelete="SET NULL"), nullable=True, index=True
    )
    vehicle_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    make_model: Mapped[str] = mapped_column(Text, nullable=False)
    registration_number: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    plate_number: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    year: Mapped[int] = mapped_column(Integer, default=2024, nullable=False)
    color: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    seat_capacity: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    luggage_capacity: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    fuel_type: Mapped[str] = mapped_column(Text, default="octane", nullable=False)
    ac_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    base_daily_rate_bdt: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("3500.00"), nullable=False)
    base_per_km_bdt: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("25.00"), nullable=False)
    home_hub: Mapped[str] = mapped_column(Text, default="Dhaka", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="available", nullable=False, index=True)

    # Live Telemetry State
    current_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_lng: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_speed_kmh: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    heading: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    last_ping_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    sos_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    geofence_alert: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    driver: Mapped[Optional["FleetDriver"]] = relationship("FleetDriver", back_populates="vehicles")
    documents: Mapped[list["VehicleDocument"]] = relationship(
        "VehicleDocument", back_populates="vehicle", cascade="all, delete-orphan"
    )
    availability_slots: Mapped[list["VehicleAvailabilitySlot"]] = relationship(
        "VehicleAvailabilitySlot", back_populates="vehicle", cascade="all, delete-orphan"
    )
    maintenance_logs: Mapped[list["VehicleMaintenanceLog"]] = relationship(
        "VehicleMaintenanceLog", back_populates="vehicle", cascade="all, delete-orphan"
    )
    telemetry_history: Mapped[list["VehicleTelemetryHistory"]] = relationship(
        "VehicleTelemetryHistory", back_populates="vehicle", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(
            "vehicle_type IN ('car', 'microbus', 'bus', 'suv', 'jeep', 'boat', 'motorcycle')",
            name="chk_fleet_vehicles_type",
        ),
        CheckConstraint(
            "status IN ('available', 'booked', 'maintenance', 'inactive')",
            name="chk_fleet_vehicles_status",
        ),
    )


class VehicleDocument(Base, UUIDMixin, TimestampMixin):
    """Vehicle Regulatory Document with expiry monitoring."""

    __tablename__ = "vehicle_documents"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fleet_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_type: Mapped[str] = mapped_column(Text, nullable=False)
    document_number: Mapped[str] = mapped_column(Text, nullable=False)
    issued_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    file_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verification_status: Mapped[str] = mapped_column(Text, default="pending", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    vehicle: Mapped["FleetVehicle"] = relationship("FleetVehicle", back_populates="documents")

    __table_args__ = (
        CheckConstraint(
            "document_type IN ('registration', 'fitness', 'insurance', 'tax_token', 'route_permit')",
            name="chk_vehicle_documents_type",
        ),
    )


class VehicleAvailabilitySlot(Base, UUIDMixin):
    """Scheduled blocks/reservations for vehicle conflict checking."""

    __tablename__ = "vehicle_availability_slots"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fleet_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(Text, default="blocked", nullable=False)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    vehicle: Mapped["FleetVehicle"] = relationship("FleetVehicle", back_populates="availability_slots")


class VehicleBooking(Base, UUIDMixin, TimestampMixin):
    """Vehicle Charter / Transfer Booking (Airport, City, Intercity, Rental)."""

    __tablename__ = "vehicle_bookings"

    booking_reference: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fleet_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    driver_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("fleet_drivers.id", ondelete="SET NULL"), nullable=True
    )
    service_mode: Mapped[str] = mapped_column(Text, nullable=False)
    customer_name: Mapped[str] = mapped_column(Text, nullable=False)
    customer_phone: Mapped[str] = mapped_column(Text, nullable=False)
    pickup_location: Mapped[str] = mapped_column(Text, nullable=False)
    dropoff_location: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pickup_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pickup_lng: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dropoff_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dropoff_lng: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pickup_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    return_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_fare_bdt: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(Text, default="confirmed", nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "service_mode IN ('airport', 'city', 'intercity', 'rental')",
            name="chk_vehicle_bookings_service_mode",
        ),
    )


class VehiclePricingRule(Base, UUIDMixin, TimestampMixin):
    """Standard Pricing Matrix by vehicle_type and service_mode."""

    __tablename__ = "vehicle_pricing_rules"

    vehicle_type: Mapped[str] = mapped_column(Text, nullable=False)
    service_mode: Mapped[str] = mapped_column(Text, nullable=False)
    base_fare_bdt: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("500.00"), nullable=False)
    per_km_bdt: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("25.00"), nullable=False)
    per_hour_bdt: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("300.00"), nullable=False)
    daily_rate_bdt: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("3500.00"), nullable=False)
    airport_surcharge_bdt: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("250.00"), nullable=False)
    night_multiplier: Mapped[Decimal] = mapped_column(Numeric(4, 2), default=Decimal("1.15"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        UniqueConstraint("vehicle_type", "service_mode", name="uq_vehicle_pricing_type_mode"),
    )


class VehicleMaintenanceLog(Base, UUIDMixin):
    """Service, Fuel, Repair, Accident & Downtime Log."""

    __tablename__ = "vehicle_maintenance_logs"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fleet_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    log_type: Mapped[str] = mapped_column(Text, nullable=False)  # service | fuel | repair | accident | downtime
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cost_bdt: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    odometer_km: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    vendor_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    downtime_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0.00"), nullable=False)
    status: Mapped[str] = mapped_column(Text, default="scheduled", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    vehicle: Mapped["FleetVehicle"] = relationship("FleetVehicle", back_populates="maintenance_logs")

    __table_args__ = (
        CheckConstraint(
            "log_type IN ('service', 'fuel', 'repair', 'accident', 'downtime')",
            name="chk_vehicle_maintenance_type",
        ),
    )


class VehicleTelemetryHistory(Base, UUIDMixin):
    """GPS Breadcrumb, Speed, Geofence Breach & SOS Telemetry History."""

    __tablename__ = "vehicle_telemetry_history"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("fleet_vehicles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    speed_kmh: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    heading: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    geofence_zone: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    geofence_breached: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    sos_triggered: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    vehicle: Mapped["FleetVehicle"] = relationship("FleetVehicle", back_populates="telemetry_history")
