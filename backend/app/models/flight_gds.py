"""
Flight GDS Integration Models.
Maps Amadeus and Travelport airline GDS reservations, live PNR generation, and e-ticket documentation.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class FlightGdsBooking(Base, TimestampMixin, UUIDMixin):
    """Corresponds to public.flight_gds_bookings."""
    __tablename__ = "flight_gds_bookings"

    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("bookings.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(index=True, nullable=False)
    pnr_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False, index=True)
    gds_provider: Mapped[str] = mapped_column(Text, default="amadeus", nullable=False)  # amadeus, travelport, mock
    gds_order_id: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    airline_code: Mapped[str] = mapped_column(Text, nullable=False)  # e.g. BG, BS, VQ, EK, QR, TG
    airline_name: Mapped[str] = mapped_column(Text, nullable=False)
    flight_number: Mapped[str] = mapped_column(Text, nullable=False)
    origin_iata: Mapped[str] = mapped_column(Text, nullable=False)
    destination_iata: Mapped[str] = mapped_column(Text, nullable=False)
    departure_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    arrival_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    cabin_class: Mapped[str] = mapped_column(Text, default="economy", nullable=False)
    ticket_number: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pnr_status: Mapped[str] = mapped_column(Text, default="confirmed", nullable=False)  # confirmed, ticketed, cancelled, refunded
    passenger_details: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list)
    fare_details: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    raw_gds_response: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
