"""
Unified Admin Review & Content Moderation Models.
Supports Flight, Hotel, Tour, Guide, Vehicle, Agency, and Destination reviews
with verified booking flags, admin replies, and VibeAnalyzerService sentiment/spam telemetry.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    Integer,
    JSON,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


REVIEW_ENTITY_TYPES = (
    "flight",
    "hotel",
    "tour",
    "guide",
    "vehicle",
    "agency",
    "destination",
)

REVIEW_STATUSES = (
    "pending",
    "approved",
    "rejected",
    "hidden",
    "flagged",
    "spam",
)


class AdminReview(Base, UUIDMixin, TimestampMixin):
    """Unified review moderation & sentiment analytics entity."""

    __tablename__ = "admin_reviews"
    __table_args__ = (
        CheckConstraint(
            "entity_type IN ('flight', 'hotel', 'tour', 'guide', 'vehicle', 'agency', 'destination')",
            name="chk_admin_reviews_entity_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'hidden', 'flagged', 'spam')",
            name="chk_admin_reviews_status",
        ),
        CheckConstraint("rating >= 1 AND rating <= 5", name="chk_admin_reviews_rating_range"),
        Index("ix_admin_reviews_entity_type_status", "entity_type", "status"),
        Index("ix_admin_reviews_verified", "is_verified_booking"),
        Index("ix_admin_reviews_rating", "rating"),
    )

    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    entity_name: Mapped[str] = mapped_column(Text, nullable=False)
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    user_name: Mapped[str] = mapped_column(Text, default="Traveler", nullable=False)
    user_email: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    is_verified_booking: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    photos: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)

    status: Mapped[str] = mapped_column(Text, default="pending", nullable=False, index=True)
    moderation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Phase 1b (Feature 9): helpful votes + review language (migration 20261219).
    helpful_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    language: Mapped[str] = mapped_column(Text, default="bn", nullable=False)
    moderated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    moderated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    admin_reply: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    replied_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    replied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # VibeAnalyzerService enrichment
    sentiment_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    sentiment_label: Mapped[str] = mapped_column(Text, default="neutral", nullable=False)
    spam_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_spam: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    spam_flags: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    vibe_dimensions: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    vibe_tags: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    source_table: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_record_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
