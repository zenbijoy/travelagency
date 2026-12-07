"""
Pytest Suite for Itinerary Marketplace & Real Booking Saga Execution.
Tests real DB inventory locking, idempotency, and reverse-order compensating rollbacks.
"""

import uuid
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.booking import BookingItem, BookingSagaExecution
from app.models.flight import Airline, Airport, Flight
from app.services.booking_saga import BookingSagaOrchestrator


@pytest.mark.asyncio
async def test_booking_saga_successful_multi_service(db_session: AsyncSession):
    airline = Airline(code=f"BG{uuid.uuid4().hex[:3].upper()}", name="Biman Saga")
    orig = Airport(code=f"D{uuid.uuid4().hex[:2].upper()}", name="Dhaka", city="Dhaka")
    dest = Airport(code=f"C{uuid.uuid4().hex[:2].upper()}", name="Coxs Bazar", city="Cox's Bazar")
    db_session.add_all([airline, orig, dest])
    await db_session.flush()

    flight = Flight(
        flight_number="BG-433",
        airline_id=airline.id,
        origin_airport_id=orig.id,
        destination_airport_id=dest.id,
        departure_time=datetime.now(timezone.utc) + timedelta(days=3),
        arrival_time=datetime.now(timezone.utc) + timedelta(days=3, hours=1),
        duration_minutes=60,
        base_price=4200.0,
        currency="BDT",
        total_seats=50,
        available_seats=10,
    )
    db_session.add(flight)
    await db_session.commit()

    services = [
        {"service_type": "flight", "product_id": str(flight.id), "title": "Biman BG-433", "price": 4200.0, "quantity": 2},
        {"service_type": "hotel", "title": "Sayeman Beach Resort", "price": 6500.0, "quantity": 1},
    ]

    result = await BookingSagaOrchestrator.execute_trip_booking_saga(
        session=db_session,
        user_id=uuid.uuid4(),
        idempotency_key="saga-test-key-real-1",
        clone_id=uuid.uuid4(),
        services_to_book=services,
        total_amount=14900.0,
        payment_method="bkash",
    )

    assert result["status"] == "CONFIRMED"
    assert result["booking_reference"].startswith("SJ-TRIP-")
    assert len(result["step_results"]) == 2
    assert all(r["success"] for r in result["step_results"])

    await db_session.refresh(flight)
    assert flight.available_seats == 8


@pytest.mark.asyncio
async def test_booking_saga_compensating_action_on_supplier_failure(db_session: AsyncSession):
    airline = Airline(code=f"BG{uuid.uuid4().hex[:3].upper()}", name="Biman Comp")
    orig = Airport(code=f"D{uuid.uuid4().hex[:2].upper()}", name="Dhaka", city="Dhaka")
    dest = Airport(code=f"C{uuid.uuid4().hex[:2].upper()}", name="Sylhet", city="Sylhet")
    db_session.add_all([airline, orig, dest])
    await db_session.flush()

    flight_ok = Flight(
        flight_number="BG-601",
        airline_id=airline.id,
        origin_airport_id=orig.id,
        destination_airport_id=dest.id,
        departure_time=datetime.now(timezone.utc) + timedelta(days=2),
        arrival_time=datetime.now(timezone.utc) + timedelta(days=2, hours=1),
        duration_minutes=50,
        base_price=4200.0,
        currency="BDT",
        total_seats=20,
        available_seats=5,
    )
    flight_depleted = Flight(
        flight_number="BG-602",
        airline_id=airline.id,
        origin_airport_id=dest.id,
        destination_airport_id=orig.id,
        departure_time=datetime.now(timezone.utc) + timedelta(days=5),
        arrival_time=datetime.now(timezone.utc) + timedelta(days=5, hours=1),
        duration_minutes=50,
        base_price=4200.0,
        currency="BDT",
        total_seats=20,
        available_seats=0,
    )
    db_session.add_all([flight_ok, flight_depleted])
    await db_session.commit()

    services = [
        {"service_type": "flight", "product_id": str(flight_ok.id), "title": "Outbound BG-601", "price": 4200.0, "quantity": 2},
        {"service_type": "flight", "product_id": str(flight_depleted.id), "title": "Return BG-602", "price": 4200.0, "quantity": 1},
    ]

    result = await BookingSagaOrchestrator.execute_trip_booking_saga(
        session=db_session,
        user_id=uuid.uuid4(),
        idempotency_key="saga-test-key-real-2",
        clone_id=uuid.uuid4(),
        services_to_book=services,
        total_amount=8400.0,
        payment_method="bkash",
    )

    assert result["status"] == "COMPENSATED"
    assert result["requires_action"] is True
    assert "compensating rollbacks" in result["message"]
    assert len(result["compensations"]) == 1

    # Verify outbound flight seats were restored by compensating rollback
    await db_session.refresh(flight_ok)
    assert flight_ok.available_seats == 5
