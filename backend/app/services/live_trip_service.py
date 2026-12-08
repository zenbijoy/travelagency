"""
Feature 3 -- Live trip tracking.

A provider adapter interface with exactly one implementation today: a
clearly-labelled mock. No live flight provider is configured, so:

* ``get_provider_status()`` reports BLOCKED (not_configured).
* Polling with any provider other than ``mock`` raises ConflictError(BLOCKED).
* Mock events carry ``is_mock=True`` and payload ``provider: "mock"``.
* Gate / delay / cancellation data is only ever stored when a provider
  (real or mock) actually returned it -- it is never invented.

To go live later: implement ``FlightProviderAdapter`` against FlightAware
(the repo already has a FlightAware connector) and flip
``LIVE_PROVIDER_CONFIGURED`` via settings; nothing else in this module
needs to change. Event dedup is by ``event_key`` (unique per subscription).
"""

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.models.live_trip import LiveTripEvent, LiveTripSubscription

LIVE_PROVIDER_CONFIGURED = False  # No real flight provider credentials wired in.
LIVE_PROVIDER_NAME = "flightaware"  # Intended provider once configured.
BLOCKED_REASON = (
    "কোনো লাইভ ফ্লাইট প্রোভাইডার কনফিগার করা নেই; গেট/স্ট্যাটাস বানিয়ে "
    "দেখানো হয় না। Mock ডেটা দিয়ে পরীক্ষা করা যায়।"
)


class FlightProviderAdapter(Protocol):
    """Contract every flight-status provider must satisfy."""

    provider_name: str

    async def fetch_status(self, flight_number: str, depart_date) -> Optional[Dict[str, Any]]:
        """Return a status dict or None when the flight is unknown.

        Dict shape: {"status": str, "gate": str|None, "delay_minutes": int,
        "events": [{"event_type": str, "occurred_at": iso, "detail": {...}}]}
        ``status`` is one of scheduled|delayed|cancelled|departed|arrived.
        """


class MockFlightProvider:
    """Deterministic canned feed, explicitly labelled mock.

    Returns the same status for a given flight number so tests and demos
    are reproducible. Nothing here is presented as a real flight.
    """

    provider_name = "mock"

    async def fetch_status(self, flight_number: str, depart_date) -> Optional[Dict[str, Any]]:
        number = (flight_number or "").strip().upper()
        # Deterministic occurred_at: derived from the flight + date, NOT
        # from "now", so repeated polls dedup to the same event.
        occurred = datetime.combine(depart_date, datetime.min.time()).replace(
            tzinfo=timezone.utc
        ) + timedelta(hours=8)
        occurred_iso = occurred.isoformat()
        if "CANCEL" in number:
            status, delay, events = "cancelled", 0, [
                {"event_type": "cancellation", "occurred_at": occurred_iso,
                 "detail": {"reason": "mock cancellation"}},
            ]
        elif "DELAY" in number:
            status, delay, events = "delayed", 90, [
                {"event_type": "delay", "occurred_at": occurred_iso,
                 "detail": {"delay_minutes": 90, "reason": "mock late arrival"}},
            ]
        else:
            status, delay, events = "scheduled", 0, [
                {"event_type": "gate_change", "occurred_at": occurred_iso,
                 "detail": {"gate": "G12", "previous_gate": "G07"}},
            ]
        return {
            "status": status,
            "gate": None if status == "cancelled" else "G12",
            "delay_minutes": delay,
            "is_mock": True,
            "provider": "mock",
            "events": events,
        }


def get_provider_status() -> dict:
    if LIVE_PROVIDER_CONFIGURED:
        return {
            "configured": True, "status": "LIVE", "provider": LIVE_PROVIDER_NAME,
            "reason": "Live provider configured.", "mock_available": True,
        }
    return {
        "configured": False, "status": "BLOCKED", "provider": None,
        "reason": BLOCKED_REASON, "mock_available": True,
    }


def _event_key(subscription_id: uuid.UUID, event_type: str, occurred_at: str, detail: str) -> str:
    raw = f"{subscription_id}|{event_type}|{occurred_at}|{detail}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


_NOTIFICATION_TEXT = {
    "gate_change": "গেট পরিবর্তন হয়েছে।",
    "delay": "ফ্লাইট বিলম্বিত হয়েছে।",
    "cancellation": "ফ্লাইট বাতিল হয়েছে।",
    "status": "ফ্লাইটের স্ট্যাটাস আপডেট হয়েছে।",
    "departed": "ফ্লাইট ছেড়ে গেছে।",
    "arrived": "ফ্লাইট পৌঁছেছে।",
}


class LiveTripService:
    @staticmethod
    def provider_for(name: str) -> FlightProviderAdapter:
        if name == "mock":
            return MockFlightProvider()
        # Any real provider name is BLOCKED until configured.
        raise ConflictError(
            f"Live provider '{name}' is BLOCKED: {BLOCKED_REASON}",
            code="PROVIDER_BLOCKED",
        )

    @staticmethod
    async def subscribe(
        db: AsyncSession, user_id: uuid.UUID, flight_number: str, depart_date,
        trip_ref=None, provider: str = "mock",
    ) -> LiveTripSubscription:
        if provider != "mock":
            LiveTripService.provider_for(provider)  # raises BLOCKED
        sub = LiveTripSubscription(
            user_id=user_id, trip_ref=trip_ref,
            flight_number=flight_number.strip().upper(),
            depart_date=depart_date, provider=provider, status="active",
        )
        db.add(sub)
        await db.commit()
        await db.refresh(sub)
        return sub

    @staticmethod
    async def get_subscription(
        db: AsyncSession, subscription_id: uuid.UUID, user_id: uuid.UUID
    ) -> LiveTripSubscription:
        sub = (
            await db.execute(
                select(LiveTripSubscription).where(
                    LiveTripSubscription.id == subscription_id,
                    LiveTripSubscription.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if sub is None:
            raise NotFoundError("LiveTripSubscription", str(subscription_id))
        return sub

    @staticmethod
    async def poll(
        db: AsyncSession, sub: LiveTripSubscription
    ) -> dict:
        provider = LiveTripService.provider_for(sub.provider)
        fetched = await provider.fetch_status(sub.flight_number, sub.depart_date)
        now = datetime.now(timezone.utc)
        notifications: List[Dict[str, Any]] = []
        new_count = 0
        if fetched:
            for event in fetched.get("events", []):
                event_type = event["event_type"]
                occurred = datetime.fromisoformat(event["occurred_at"])
                key = _event_key(
                    sub.id, event_type, event["occurred_at"], str(event.get("detail", {}))
                )
                exists = (
                    await db.execute(
                        select(LiveTripEvent).where(
                            LiveTripEvent.subscription_id == sub.id,
                            LiveTripEvent.event_key == key,
                        )
                    )
                ).scalar_one_or_none()
                if exists is not None:
                    continue  # dedup: already stored
                db.add(
                    LiveTripEvent(
                        subscription_id=sub.id,
                        event_key=key,
                        event_type=event_type,
                        occurred_at=occurred,
                        payload={**event.get("detail", {}), "provider": provider.provider_name},
                        is_mock=True,
                        created_at=now,
                    )
                )
                new_count += 1
                notifications.append(
                    {
                        "event_type": event_type,
                        "title": _NOTIFICATION_TEXT.get(event_type, "আপডেট"),
                        "flight_number": sub.flight_number,
                        "detail": event.get("detail", {}),
                        "is_mock": True,
                    }
                )
            if fetched.get("status") == "cancelled":
                sub.status = "cancelled"
        sub.last_polled_at = now
        db.add(sub)
        await db.commit()
        total = (
            await db.execute(
                select(LiveTripEvent).where(LiveTripEvent.subscription_id == sub.id)
            )
        ).scalars().all()
        return {
            "subscription_id": sub.id,
            "provider": sub.provider,
            "is_mock": True,
            "events_new": new_count,
            "events_total": len(total),
            "notifications": notifications,
            "latest_status": fetched,
        }

    @staticmethod
    async def list_events(
        db: AsyncSession, subscription_id: uuid.UUID
    ) -> List[LiveTripEvent]:
        stmt = (
            select(LiveTripEvent)
            .where(LiveTripEvent.subscription_id == subscription_id)
            .order_by(LiveTripEvent.occurred_at.desc())
        )
        return list((await db.execute(stmt)).scalars().all())
