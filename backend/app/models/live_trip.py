"""
Live trip tracking models (Feature 3).

Events are deduplicated by ``(subscription_id, event_key)``. ``is_mock``
is stored on every event so mock data can never be mistaken for a real
provider feed. No gate / status is ever invented: without a configured
provider only mock polls are allowed and they are labelled as such.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func, Boolean, Date, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class LiveTripSubscription(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "live_trip_subscriptions"

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    trip_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    flight_number: Mapped[str] = mapped_column(Text, nullable=False)
    depart_date: Mapped[date] = mapped_column(Date, nullable=False)
    provider: Mapped[str] = mapped_column(Text, default="mock", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False)
    last_polled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class LiveTripEvent(Base, UUIDMixin):
    __tablename__ = "live_trip_events"

    subscription_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("live_trip_subscriptions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_key: Mapped[str] = mapped_column(Text, nullable=False)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    is_mock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
