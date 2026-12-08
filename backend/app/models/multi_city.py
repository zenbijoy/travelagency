"""
Multi-city itinerary models (Feature 2).

Separate from the marketplace ``Itinerary`` model (single destination,
creator-owned): a multi-city trip is a user-owned ordered chain of legs
with per-leg transport + hotel costs, all in integer paisa, and a
versioned snapshot on every change.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import func, BigInteger, Date, DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class MultiCityTrip(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "multi_city_trips"

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    currency: Mapped[str] = mapped_column(Text, default="BDT", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="draft", nullable=False)
    total_price_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    legs: Mapped[List["MultiCityLeg"]] = relationship(
        "MultiCityLeg", back_populates="trip", cascade="all, delete-orphan",
        order_by="MultiCityLeg.seq",
    )


class MultiCityLeg(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "multi_city_legs"

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("multi_city_trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    origin: Mapped[str] = mapped_column(Text, nullable=False)
    destination: Mapped[str] = mapped_column(Text, nullable=False)
    depart_date: Mapped[date] = mapped_column(Date, nullable=False)
    transport_type: Mapped[str] = mapped_column(Text, default="flight", nullable=False)
    transport_price_paisa: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    transport_provider: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    hotel_name: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    hotel_price_paisa_per_night: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    nights: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    trip: Mapped["MultiCityTrip"] = relationship("MultiCityTrip", back_populates="legs")


class MultiCityTripVersion(Base, UUIDMixin):
    """Immutable snapshot of a trip (legs + total) at a version number."""

    __tablename__ = "multi_city_trip_versions"

    trip_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("multi_city_trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
