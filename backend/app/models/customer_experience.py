"""
Phase 1b customer-experience models: Features 8, 9, 10, 11, 12.

F8  VirtualTourMedia — 360 / photo / video metadata + moderation.
    is_sample=True media is sample/placeholder and must be labelled so in UI.
F9  TravelStory — travel stories; verified-booking flag mirrors admin_reviews.
F10 EmergencyContact (seeded ONLY with verified numbers) + SosAlert.
F11 VoiceSession — Bangla voice assistant session log (no raw audio stored).
F12 AccessibilityProfile — verified vs unverified accessibility metadata.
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
    Float,
    Index,
    Integer,
    JSON,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDMixin


VIRTUAL_TOUR_ENTITY_TYPES = ("hotel", "tour", "destination", "agency")
VIRTUAL_TOUR_MEDIA_TYPES = ("pano_360", "photo", "video", "guided_tour")
MODERATION_STATUSES = ("pending", "approved", "rejected")
STORY_STATUSES = ("pending", "approved", "rejected", "hidden", "flagged", "spam")
EMERGENCY_SERVICES = ("general", "police", "ambulance", "fire", "tourist_police", "health")
SOS_STATUSES = ("active", "acknowledged", "resolved", "cancelled")
VOICE_APPROVAL_STATUSES = ("not_required", "pending_approval", "approved", "rejected", "executed")
ACCESSIBILITY_ENTITY_TYPES = ("hotel", "tour", "transport", "destination")
VERIFICATION_STATUSES = ("verified", "unverified", "unknown")


class VirtualTourMedia(Base, UUIDMixin, TimestampMixin):
    """360 / photo / video media attached to a hotel, tour or destination."""

    __tablename__ = "virtual_tour_media"
    __table_args__ = (
        Index("ix_virtual_tour_media_entity", "entity_type", "entity_id", "moderation_status"),
    )

    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    entity_name: Mapped[str] = mapped_column(Text, nullable=False)
    media_type: Mapped[str] = mapped_column(Text, nullable=False)
    title_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    title_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cdn_url: Mapped[str] = mapped_column(Text, nullable=False)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # Sample media must never be presented as real footage.
    is_sample: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sample_note_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sample_note_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    moderation_status: Mapped[str] = mapped_column(Text, default="pending", nullable=False, index=True)
    moderated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    moderated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    moderation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    media_metadata: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    uploaded_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)


class TravelStory(Base, UUIDMixin, TimestampMixin):
    """Customer travel story; only verified-booking stories get the badge."""

    __tablename__ = "travel_stories"
    __table_args__ = (
        Index("ix_travel_stories_status_created", "status", "created_at"),
        Index("ix_travel_stories_verified", "is_verified_booking"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    user_name: Mapped[str] = mapped_column(Text, default="Traveler", nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    destination: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trip_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    is_verified_booking: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    photos: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    language: Mapped[str] = mapped_column(Text, default="bn", nullable=False)
    status: Mapped[str] = mapped_column(Text, default="pending", nullable=False, index=True)
    moderation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    moderated_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    moderated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    likes_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    spam_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    spam_flags: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)


class EmergencyContact(Base, UUIDMixin, TimestampMixin):
    """Country emergency number. Only verified numbers are seeded; every row
    carries its source and the date it was verified."""

    __tablename__ = "emergency_contacts"
    __table_args__ = (
        Index("ix_emergency_contacts_country", "country_code", "is_active"),
    )

    country_code: Mapped[str] = mapped_column(Text, nullable=False, index=True)  # ISO alpha-2
    country_name_en: Mapped[str] = mapped_column(Text, nullable=False)
    country_name_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    service: Mapped[str] = mapped_column(Text, nullable=False)
    number: Mapped[str] = mapped_column(Text, nullable=False)
    notes_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_name: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verified_at: Mapped[date] = mapped_column(Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class SosAlert(Base, UUIDMixin, TimestampMixin):
    """SOS alert raised by a traveller; support can acknowledge / resolve it."""

    __tablename__ = "sos_alerts"
    __table_args__ = (
        Index("ix_sos_alerts_user_status", "user_id", "status"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(nullable=False, index=True)
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    country_code: Mapped[str] = mapped_column(Text, nullable=False)
    latitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitude: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(Text, default="active", nullable=False, index=True)
    contact_number_used: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    acknowledged_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class VoiceSession(Base, UUIDMixin, TimestampMixin):
    """Bangla voice assistant session. Stores transcript + resolved intent only;
    raw audio is never stored. Sensitive actions stay pending_approval."""

    __tablename__ = "voice_sessions"
    __table_args__ = (
        Index("ix_voice_sessions_user", "user_id", "created_at"),
    )

    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    language: Mapped[str] = mapped_column(Text, default="bn", nullable=False)
    transcript: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    intent_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    stt_provider: Mapped[str] = mapped_column(Text, default="mock", nullable=False)
    tts_provider: Mapped[str] = mapped_column(Text, default="mock", nullable=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approval_status: Mapped[str] = mapped_column(Text, default="not_required", nullable=False)
    action_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    response_text_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    response_text_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class AccessibilityProfile(Base, UUIDMixin, TimestampMixin):
    """Inclusive-travel metadata for a hotel / tour / transport / destination.
    verification_status separates on-site verified facts from self-reported
    (unverified) claims; the UI must render them differently."""

    __tablename__ = "accessibility_profiles"
    __table_args__ = (
        Index("ix_accessibility_profiles_entity", "entity_type", "entity_id"),
    )

    entity_type: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    entity_id: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True, index=True)
    entity_name: Mapped[str] = mapped_column(Text, nullable=False)
    wheelchair_accessible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    step_free_entry: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accessible_bathroom: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accessible_parking: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    child_friendly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    elderly_friendly: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    braille_signage: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    hearing_loop: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_status: Mapped[str] = mapped_column(Text, default="unverified", nullable=False, index=True)
    verification_source: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    verified_by: Mapped[Optional[uuid.UUID]] = mapped_column(nullable=True)
    notes_bn: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
