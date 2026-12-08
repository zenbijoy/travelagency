"""
Packing list models (Feature 7).

``source_kind`` records what the list was built from -- a live ``forecast``
or a ``climate`` baseline -- so the two are never presented as the same
thing. ``weather_snapshot`` stores the (non-sensitive) numbers used.
"""

import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func, Boolean, Date, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class PackingList(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "packing_lists"

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    trip_ref: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    destination: Mapped[str] = mapped_column(Text, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    source_kind: Mapped[str] = mapped_column(Text, default="climate", nullable=False)
    forecast_status: Mapped[str] = mapped_column(Text, default="climate_only", nullable=False)
    weather_snapshot: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)


class PackingItem(Base, UUIDMixin):
    __tablename__ = "packing_items"

    list_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("packing_lists.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(Text, default="gear", nullable=False)
    required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    checked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
