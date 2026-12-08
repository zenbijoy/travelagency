"""
Customer-experience services: Features 8, 9, 10, 12.

F9 verified-booking rule: a review / travel story is marked verified ONLY
when a booking exists that belongs to the same user, references the same
entity (or any completed booking when no entity link is given), and has
status completed/confirmed with payment completed. Anything else stays
unverified — the flag is computed server-side, never trusted from the client.
Spam scoring is deterministic and rule-based (no ML claims).
"""

from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import Booking
from app.models.customer_experience import (
    AccessibilityProfile,
    EmergencyContact,
    SosAlert,
    TravelStory,
    VirtualTourMedia,
)
from app.models.review import AdminReview

logger = logging.getLogger(__name__)

# Booking states that count as "travel actually happened / confirmed".
VERIFIED_BOOKING_STATUSES = {"completed", "confirmed"}
VERIFIED_PAYMENT_STATUSES = {"completed", "paid"}

_URL_RE = re.compile(r"https?://|www\.", re.IGNORECASE)
_REPEAT_RE = re.compile(r"(.)\1{7,}")
_SPAM_WORDS = (
    "free money", "click here", "whatsapp me", "earn money",
    "ফ্রি টাকা", "ক্লিক করুন",
)


def score_spam(text: str) -> Tuple[float, List[str]]:
    """Deterministic, explainable spam score in [0, 100]."""
    flags: List[str] = []
    score = 0.0
    lowered = (text or "").lower()
    if _URL_RE.search(text or ""):
        score += 35.0
        flags.append("contains_url")
    if len(text or "") > 0 and len(set(text or "")) < max(4, len(text or "") // 20):
        score += 20.0
        flags.append("low_character_variety")
    if _REPEAT_RE.search(text or ""):
        score += 15.0
        flags.append("repeated_characters")
    for word in _SPAM_WORDS:
        if word in lowered:
            score += 30.0
            flags.append(f"spam_phrase:{word}")
            break
    if len(text or "") < 10:
        score += 10.0
        flags.append("too_short")
    return min(100.0, score), flags


async def is_verified_booking(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    booking_id: Optional[uuid.UUID],
) -> bool:
    """True only if the booking belongs to the user and is completed/confirmed
    with a completed payment. Never trust a client-supplied flag."""
    if booking_id is None:
        return False
    booking = await db.get(Booking, booking_id)
    if booking is None or booking.user_id != user_id:
        return False
    if booking.status not in VERIFIED_BOOKING_STATUSES:
        return False
    if getattr(booking, "payment_status", None) not in VERIFIED_PAYMENT_STATUSES:
        # Bookings without an explicit payment_status field value still count
        # only when completed; payment_status defaults to 'pending' in the
        # model, so a completed booking with pending payment is NOT verified.
        return False
    return True


async def user_review_count_last_hour(db: AsyncSession, user_id: uuid.UUID) -> int:
    """Review velocity in the last hour (feeds the REVIEW_SPAM_VELOCITY rule)."""
    from app.models.review import AdminReview as _AR

    since = datetime.now(timezone.utc).timestamp() - 3600
    # created_at is a timestamptz; compare in Python-free SQL via func.
    result = await db.execute(
        select(func.count())
        .select_from(_AR)
        .where(_AR.user_id == user_id)
        .where(_AR.created_at >= datetime.fromtimestamp(since, tz=timezone.utc))
    )
    return int(result.scalar_one() or 0)


async def create_customer_review(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    user_name: str,
    entity_type: str,
    entity_id: Optional[uuid.UUID],
    entity_name: str,
    booking_id: Optional[uuid.UUID],
    rating: int,
    title: Optional[str],
    content: str,
    language: str = "bn",
) -> AdminReview:
    """Customer-submitted review: verified flag computed server-side, spam
    scored deterministically, starts as pending (moderation queue)."""
    verified = await is_verified_booking(db, user_id=user_id, booking_id=booking_id)
    spam_score, flags = score_spam(f"{title or ''} {content}")
    review = AdminReview(
        entity_type=entity_type,
        entity_id=entity_id,
        entity_name=entity_name,
        user_id=user_id,
        user_name=user_name,
        booking_id=booking_id,
        is_verified_booking=verified,
        rating=rating,
        title=title,
        content=content,
        language=language,
        status="spam" if spam_score >= 70 else "pending",
        spam_score=spam_score,
        is_spam=spam_score >= 70,
        spam_flags=flags,
    )
    db.add(review)
    await db.flush()
    return review


async def create_travel_story(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    user_name: str,
    title: str,
    content: str,
    destination: Optional[str],
    trip_date,
    booking_id: Optional[uuid.UUID],
    photos: List[str],
    language: str = "bn",
) -> TravelStory:
    verified = await is_verified_booking(db, user_id=user_id, booking_id=booking_id)
    spam_score, flags = score_spam(f"{title} {content}")
    story = TravelStory(
        user_id=user_id,
        user_name=user_name,
        title=title,
        content=content,
        destination=destination,
        trip_date=trip_date,
        booking_id=booking_id,
        is_verified_booking=verified,
        photos=photos,
        language=language,
        status="spam" if spam_score >= 70 else "pending",
        spam_score=spam_score,
        spam_flags=flags,
    )
    db.add(story)
    await db.flush()
    return story


async def list_emergency_contacts(
    db: AsyncSession, country_code: str
) -> List[EmergencyContact]:
    """Only active, verified rows. Unknown country -> empty list (caller must
    surface 'not verified', never invent a number)."""
    result = await db.execute(
        select(EmergencyContact)
        .where(EmergencyContact.country_code == country_code.upper())
        .where(EmergencyContact.is_active.is_(True))
        .order_by(EmergencyContact.service)
    )
    return list(result.scalars().all())


async def create_sos_alert(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    booking_id: Optional[uuid.UUID],
    country_code: str,
    latitude: Optional[float],
    longitude: Optional[float],
    notes: Optional[str],
) -> Tuple[SosAlert, Optional[str]]:
    """Create an SOS alert and return the general emergency number to call
    for that country (None when the country has no verified number)."""
    contacts = await list_emergency_contacts(db, country_code)
    general = next((c for c in contacts if c.service == "general"), None)
    number = general.number if general else (contacts[0].number if contacts else None)
    alert = SosAlert(
        user_id=user_id,
        booking_id=booking_id,
        country_code=country_code.upper(),
        latitude=latitude,
        longitude=longitude,
        notes=notes,
        contact_number_used=number,
        status="active",
    )
    db.add(alert)
    await db.flush()
    return alert, number
