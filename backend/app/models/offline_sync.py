"""
Offline sync models (Feature 4).

The server keeps only a versioned manifest + a change queue for artefacts
the user already owns (ticket / itinerary / hotel / emergency contact).
Live booking is NOT part of offline sync: it always needs connectivity
and any such change is rejected, never queued as if it had succeeded.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from sqlalchemy import func, DateTime, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.types import JSON

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


class OfflineSyncManifest(Base, TimestampMixin, UUIDMixin):
    __tablename__ = "offline_sync_manifests"

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    device_id: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class OfflineSyncChange(Base, UUIDMixin):
    __tablename__ = "offline_sync_changes"

    manifest_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("offline_sync_manifests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    operation: Mapped[str] = mapped_column(Text, default="upsert", nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict)
    client_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, default="pending", nullable=False)
    server_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), server_default=func.now(), nullable=False)
