"""
Feature 2 -- Multi-city trips.

A trip is an ordered chain of legs. Validation is strict and deterministic:
legs must be date-ascending, consecutive legs must connect
(next origin == previous destination), and a leg's origin != destination.
All money is integer paisa. Every mutation bumps ``version_no`` and stores
an immutable snapshot row, so an itinerary can always be rolled back to
(or at least inspected at) any earlier version.
"""

import uuid
from typing import Any, Dict, List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import BadRequestError, NotFoundError
from app.models.multi_city import MultiCityLeg, MultiCityTrip, MultiCityTripVersion
from app.schemas.multi_city import MultiCityLegIn


def validate_legs(legs: List[MultiCityLegIn]) -> None:
    if not legs:
        return
    seqs = [leg.seq for leg in legs]
    if len(set(seqs)) != len(seqs):
        raise BadRequestError("Leg sequence numbers must be unique.")
    ordered = sorted(legs, key=lambda leg: leg.seq)
    for prev, cur in zip(ordered, ordered[1:]):
        if cur.depart_date < prev.depart_date:
            raise BadRequestError("Leg depart dates must be non-decreasing.")
        if cur.origin.strip().lower() != prev.destination.strip().lower():
            raise BadRequestError(
                f"Leg {cur.seq} must start where leg {prev.seq} ends "
                f"({prev.destination}); got {cur.origin}."
            )
    for leg in ordered:
        if leg.origin.strip().lower() == leg.destination.strip().lower():
            raise BadRequestError(f"Leg {leg.seq}: origin and destination must differ.")
        if leg.transport_type not in ("flight", "train", "bus", "launch", "car"):
            raise BadRequestError(f"Leg {leg.seq}: unknown transport_type '{leg.transport_type}'.")


def leg_total_paisa(leg) -> int:
    return int(leg.transport_price_paisa) + int(leg.hotel_price_paisa_per_night) * int(leg.nights)


def trip_total_paisa(legs) -> int:
    return sum(leg_total_paisa(leg) for leg in legs)


def _snapshot_dict(trip: MultiCityTrip) -> Dict[str, Any]:
    return {
        "title": trip.title,
        "currency": trip.currency,
        "status": trip.status,
        "total_price_paisa": trip.total_price_paisa,
        "legs": [
            {
                "seq": leg.seq,
                "origin": leg.origin,
                "destination": leg.destination,
                "depart_date": leg.depart_date.isoformat(),
                "transport_type": leg.transport_type,
                "transport_price_paisa": leg.transport_price_paisa,
                "transport_provider": leg.transport_provider,
                "hotel_name": leg.hotel_name,
                "hotel_price_paisa_per_night": leg.hotel_price_paisa_per_night,
                "nights": leg.nights,
            }
            for leg in trip.legs
        ],
    }


class MultiCityService:
    @staticmethod
    async def _save_version(db: AsyncSession, trip: MultiCityTrip) -> None:
        db.add(
            MultiCityTripVersion(
                trip_id=trip.id, version_no=trip.version_no, snapshot=_snapshot_dict(trip)
            )
        )

    @staticmethod
    async def create_trip(db: AsyncSession, user_id: uuid.UUID, title: str, currency: str,
                          legs_in: List[MultiCityLegIn]) -> MultiCityTrip:
        validate_legs(legs_in)
        trip = MultiCityTrip(user_id=user_id, title=title, currency=currency.upper(), status="draft")
        db.add(trip)
        await db.flush()
        for leg_in in sorted(legs_in, key=lambda leg: leg.seq):
            db.add(MultiCityLeg(trip_id=trip.id, **leg_in.model_dump()))
        await db.flush()
        await db.refresh(trip, attribute_names=["legs"])
        trip.total_price_paisa = trip_total_paisa(trip.legs)
        await MultiCityService._save_version(db, trip)
        await db.commit()
        await db.refresh(trip, attribute_names=["legs"])
        return trip

    @staticmethod
    async def get_trip(db: AsyncSession, trip_id: uuid.UUID, user_id: uuid.UUID) -> MultiCityTrip:
        trip = (
            await db.execute(
                select(MultiCityTrip)
                .where(MultiCityTrip.id == trip_id, MultiCityTrip.user_id == user_id)
                .options(selectinload(MultiCityTrip.legs))
            )
        ).scalar_one_or_none()
        if trip is None:
            raise NotFoundError("MultiCityTrip", str(trip_id))
        return trip

    @staticmethod
    async def list_trips(db: AsyncSession, user_id: uuid.UUID) -> List[MultiCityTrip]:
        stmt = (
            select(MultiCityTrip)
            .where(MultiCityTrip.user_id == user_id)
            .options(selectinload(MultiCityTrip.legs))
            .order_by(MultiCityTrip.created_at.desc())
        )
        return list((await db.execute(stmt)).scalars().all())

    @staticmethod
    async def update_trip(
        db: AsyncSession, trip: MultiCityTrip, title=None, status=None,
        legs_in: List[MultiCityLegIn] | None = None,
    ) -> MultiCityTrip:
        if title is not None:
            trip.title = title
        if status is not None:
            if status not in ("draft", "confirmed", "cancelled"):
                raise BadRequestError(f"Unknown status '{status}'.")
            trip.status = status
        if legs_in is not None:
            validate_legs(legs_in)
            for leg in list(trip.legs):
                await db.delete(leg)
            await db.flush()
            for leg_in in sorted(legs_in, key=lambda leg: leg.seq):
                db.add(MultiCityLeg(trip_id=trip.id, **leg_in.model_dump()))
            await db.flush()
            await db.refresh(trip, attribute_names=["legs"])
        trip.total_price_paisa = trip_total_paisa(trip.legs)
        trip.version_no += 1
        await MultiCityService._save_version(db, trip)
        await db.commit()
        await db.refresh(trip, attribute_names=["legs"])
        return trip

    @staticmethod
    def optimize(legs, options) -> dict:
        """Cheapest transport option per leg; ties broken by provider name.

        ``options``: list of dicts {leg_seq, transport_type, provider,
        price_paisa}. A leg with no option keeps its stored price.
        """
        by_leg: Dict[int, list] = {}
        for opt in options:
            by_leg.setdefault(int(opt["leg_seq"]), []).append(opt)
        chosen, transport_total = [], 0
        for leg in sorted(legs, key=lambda leg: leg.seq):
            candidates = by_leg.get(leg.seq, [])
            if candidates:
                best = sorted(
                    candidates, key=lambda o: (int(o["price_paisa"]), str(o["provider"]))
                )[0]
                chosen.append(
                    {
                        "leg_seq": leg.seq,
                        "transport_type": best["transport_type"],
                        "provider": best["provider"],
                        "price_paisa": int(best["price_paisa"]),
                    }
                )
                transport_total += int(best["price_paisa"])
            else:
                chosen.append(
                    {
                        "leg_seq": leg.seq,
                        "transport_type": leg.transport_type,
                        "provider": leg.transport_provider,
                        "price_paisa": int(leg.transport_price_paisa),
                    }
                )
                transport_total += int(leg.transport_price_paisa)
        hotel_total = sum(
            int(leg.hotel_price_paisa_per_night) * int(leg.nights) for leg in legs
        )
        return {
            "chosen": chosen,
            "total_transport_paisa": transport_total,
            "total_price_paisa": transport_total + hotel_total,
        }

    @staticmethod
    async def list_versions(db: AsyncSession, trip_id: uuid.UUID) -> List[MultiCityTripVersion]:
        stmt = (
            select(MultiCityTripVersion)
            .where(MultiCityTripVersion.trip_id == trip_id)
            .order_by(MultiCityTripVersion.version_no.asc())
        )
        return list((await db.execute(stmt)).scalars().all())
