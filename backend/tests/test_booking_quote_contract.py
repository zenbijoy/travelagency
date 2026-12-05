"""
Regression Tests for the P1 Secure Booking Quote Contract.

Covers:
1. Authoritative server-side quote generation & exact integer-paisa calculation
2. Rejecting unauthenticated quote creation and missing quote_id on POST /api/v1/bookings
3. Completely ignoring client-submitted BookingItemCreate.unit_price tampering
4. Quote expiration enforcement (410 QUOTE_EXPIRED)
5. Quote ownership and tenant isolation enforcement (403)
6. Atomic quote replay protection (409 on double redemption)
7. Idempotent booking creation (duplicate idempotency_key returns existing booking)
8. Inventory revalidation at redemption time (409 when inventory becomes unavailable)
9. Payment initiation authorization & server-authoritative booking amount enforcement
10. Verified HMAC webhook confirmation (payment_pending -> confirmed)
"""

import hashlib
import hmac
import json
import uuid
from decimal import Decimal, ROUND_HALF_UP
from datetime import date, datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.booking import Booking, BookingQuote
from app.models.flight import Airline, Airport, Flight, FlightSeat
from app.models.hotel import Hotel, HotelRoom
from app.models.payment import Payment
from app.models.tenant import Tenant, TenantMembership
from app.models.user import UserProfile
from tests.conftest import make_test_jwt


async def _seed_user_and_tenant(db: AsyncSession, email_prefix: str = "quote"):
    uid = uuid.uuid4()
    db.add(
        UserProfile(
            id=uid,
            email=f"{email_prefix}-{uid.hex[:6]}@shopnojatra.com",
            display_name=f"{email_prefix} User",
            role="customer",
            is_verified=False,
        )
    )
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"Tenant {uid.hex[:6]}",
        slug=f"tenant-{uid.hex[:8]}",
        status="active",
    )
    membership = TenantMembership(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        user_id=uid,
        role="owner",
        status="active",
    )
    db.add_all([tenant, membership])
    await db.flush()
    return uid, tenant, make_test_jwt(uid)


async def _seed_hotel_room(db: AsyncSession, price_bdt: float = 5555.55) -> tuple[Hotel, HotelRoom]:
    hotel = Hotel(
        id=uuid.uuid4(),
        name="Pacific Grand Hotel",
        city="Cox's Bazar",
        star_rating=5,
        is_active=True,
    )
    room = HotelRoom(
        id=uuid.uuid4(),
        hotel_id=hotel.id,
        name="Emerald Deluxe",
        base_price_per_night=price_bdt,
        currency="BDT",
        is_available=True,
    )
    hotel.rooms.append(room)
    db.add(hotel)
    await db.flush()
    return hotel, room


@pytest.mark.asyncio
async def test_quote_generation_exact_paisa_and_ignores_client_tampered_price(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Server calculates exact integer paisa from DB and ignores client unit_price=1.0."""
    uid, tenant, token = await _seed_user_and_tenant(db_session, "exact")
    hotel, room = await _seed_hotel_room(db_session, price_bdt=5000.25)
    await db_session.commit()

    # Unauthenticated quote request rejected
    unauth = await client.post(
        "/api/v1/bookings/quotes",
        json={"product_type": "hotel", "product_id": str(hotel.id), "room_id": str(room.id), "quantity": 1},
    )
    assert unauth.status_code == 401

    # Missing product -> 404
    missing = await client.post(
        "/api/v1/bookings/quotes",
        json={"product_type": "hotel", "product_id": str(uuid.uuid4()), "quantity": 1},
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert missing.status_code == 404

    # Valid 2-night hotel quote
    q_resp = await client.post(
        "/api/v1/bookings/quotes",
        json={
            "product_type": "hotel",
            "product_id": str(hotel.id),
            "room_id": str(room.id),
            "quantity": 1,
            "start_date": "2026-12-10",
            "end_date": "2026-12-12",
        },
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert q_resp.status_code == 201, q_resp.text
    quote = q_resp.json()["data"]
    assert quote["nights"] == 2
    assert quote["unit_price_paisa"] == 500025
    assert quote["subtotal_paisa"] == 1000050
    expected_tax_paisa = int(
        (Decimal(1000050) * Decimal(str(settings.VAT_TAX_PERCENTAGE)) / Decimal("100")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    expected_fee_paisa = int(
        (Decimal(str(settings.BOOKING_SERVICE_FEE)) * Decimal("100")).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    assert quote["tax_paisa"] == expected_tax_paisa
    assert quote["service_fee_paisa"] == expected_fee_paisa
    assert quote["total_paisa"] == 1000050 + expected_tax_paisa + expected_fee_paisa
    assert quote["status"] == "active"

    # Attempt booking without quote_id -> 400
    no_quote_resp = await client.post(
        "/api/v1/bookings",
        json={
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
            "items": [
                {
                    "product_type": "hotel",
                    "product_id": str(room.id),
                    "product_name": "Tampered",
                    "quantity": 1,
                    "unit_price": 1.0,
                }
            ],
        },
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert no_quote_resp.status_code == 400

    # Redeem valid quote while attempting to tamper unit_price to 1.0 BDT -> server ignores 1.0
    book_resp = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": quote["quote_id"],
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 2,
            "items": [
                {
                    "product_type": "hotel",
                    "product_id": str(room.id),
                    "product_name": "Tampered Item",
                    "quantity": 1,
                    "unit_price": 1.0,
                }
            ],
            "passengers": [{"first_name": "Nadia", "last_name": "Islam"}],
            "idempotency_key": f"idem-{uuid.uuid4().hex[:8]}",
        },
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert book_resp.status_code == 201, book_resp.text
    booking = book_resp.json()["data"]
    assert booking["total_price"] == quote["subtotal"]
    assert booking["tax_amount"] == quote["taxes"]
    assert booking["service_fee"] == quote["service_fee"]
    assert booking["final_price"] == quote["total_price"]


@pytest.mark.asyncio
async def test_quote_expiration_ownership_and_replay_protection(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """Expired quotes return 410, cross-user/tenant redemption returns 403, replay returns 409."""
    uid1, tenant1, token1 = await _seed_user_and_tenant(db_session, "owner")
    uid2, tenant2, token2 = await _seed_user_and_tenant(db_session, "other")
    hotel, room = await _seed_hotel_room(db_session, price_bdt=4200.00)
    await db_session.commit()

    # Create quote as user 1 in tenant 1
    q_resp = await client.post(
        "/api/v1/bookings/quotes",
        json={"product_type": "hotel", "product_id": str(hotel.id), "room_id": str(room.id), "quantity": 1},
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert q_resp.status_code == 201
    quote_id = q_resp.json()["data"]["quote_id"]

    # Cross-user GET quote -> 403
    get_other = await client.get(
        f"/api/v1/bookings/quotes/{quote_id}",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert get_other.status_code == 403

    # Cross-user redeem -> 403
    redeem_other = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": quote_id,
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
        },
        headers={"Authorization": f"Bearer {token2}", "X-Tenant-Id": str(tenant2.id)},
    )
    assert redeem_other.status_code == 403

    # Force expiry in DB and verify 410 QUOTE_EXPIRED
    q_row = await db_session.get(BookingQuote, uuid.UUID(quote_id))
    assert q_row is not None
    q_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    await db_session.commit()

    expired_resp = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": quote_id,
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
        },
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert expired_resp.status_code == 410
    assert expired_resp.json()["code"] == "QUOTE_EXPIRED"

    # Fresh quote -> redeem once (201) -> replay with new idempotency key (409 Conflict)
    fresh_resp = await client.post(
        "/api/v1/bookings/quotes",
        json={"product_type": "hotel", "product_id": str(hotel.id), "room_id": str(room.id), "quantity": 1},
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert fresh_resp.status_code == 201
    fresh_quote_id = fresh_resp.json()["data"]["quote_id"]

    idem_key = f"idem-first-{uuid.uuid4().hex[:6]}"
    first_booking = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": fresh_quote_id,
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
            "idempotency_key": idem_key,
        },
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert first_booking.status_code == 201

    # Duplicate request with same idempotency_key -> returns identical booking (201, same reference)
    idem_replay = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": fresh_quote_id,
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
            "idempotency_key": idem_key,
        },
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert idem_replay.status_code == 201
    assert idem_replay.json()["data"]["id"] == first_booking.json()["data"]["id"]

    # Replay same quote_id with a different/no idempotency_key -> 409 Conflict
    quote_replay = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": fresh_quote_id,
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
            "idempotency_key": f"idem-second-{uuid.uuid4().hex[:6]}",
        },
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert quote_replay.status_code == 409


@pytest.mark.asyncio
async def test_quote_revalidates_inventory_on_redemption(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """If inventory sells out between quote generation and redemption, redemption returns 409."""
    uid, tenant, token = await _seed_user_and_tenant(db_session, "inv")
    airline = Airline(id=uuid.uuid4(), code="BG", name="Biman")
    origin = Airport(id=uuid.uuid4(), code="DACQ", name="Dhaka", city="Dhaka")
    dest = Airport(id=uuid.uuid4(), code="CXBQ", name="Cox's Bazar", city="Cox's Bazar")
    db_session.add_all([airline, origin, dest])
    await db_session.flush()

    flight = Flight(
        id=uuid.uuid4(),
        flight_number="BG-147",
        airline_id=airline.id,
        origin_airport_id=origin.id,
        destination_airport_id=dest.id,
        departure_time=datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc),
        arrival_time=datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc),
        duration_minutes=60,
        base_price=4800.0,
        available_seats=1,
    )
    seat = FlightSeat(
        id=uuid.uuid4(),
        flight_id=flight.id,
        seat_number="2A",
        price=4800.0,
        is_available=True,
    )
    flight.seats.append(seat)
    db_session.add(flight)
    await db_session.commit()

    q_resp = await client.post(
        "/api/v1/bookings/quotes",
        json={"product_type": "flight", "product_id": str(flight.id), "quantity": 1},
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert q_resp.status_code == 201
    quote_id = q_resp.json()["data"]["quote_id"]

    # Exhaust seats before redemption
    flight.available_seats = 0
    await db_session.commit()

    redeem_resp = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": quote_id,
            "product_type": "flight",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
            "passengers": [{"first_name": "Tariq", "last_name": "Ahmed", "seat_id": str(seat.id)}],
        },
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert redeem_resp.status_code == 409


@pytest.mark.asyncio
async def test_payment_initiation_and_verified_webhook_booking_confirmation(
    client: AsyncClient,
    db_session: AsyncSession,
):
    """
    End-to-end flow:
    Quote -> Redeem Booking (payment_pending) -> Payment Initiate (enforces booking.final_price
    and rejects non-owner with 403) -> Verified bKash HMAC Webhook confirms booking -> Confirmed.
    """
    uid1, tenant1, token1 = await _seed_user_and_tenant(db_session, "payer")
    uid2, tenant2, token2 = await _seed_user_and_tenant(db_session, "intruder")
    hotel, room = await _seed_hotel_room(db_session, price_bdt=8000.00)
    await db_session.commit()

    q_resp = await client.post(
        "/api/v1/bookings/quotes",
        json={"product_type": "hotel", "product_id": str(hotel.id), "room_id": str(room.id), "quantity": 1},
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert q_resp.status_code == 201
    quote = q_resp.json()["data"]

    b_resp = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": quote["quote_id"],
            "product_type": "hotel",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 1,
            "passengers": [{"first_name": "Farhana", "last_name": "Karim"}],
        },
        headers={"Authorization": f"Bearer {token1}", "X-Tenant-Id": str(tenant1.id)},
    )
    assert b_resp.status_code == 201
    booking = b_resp.json()["data"]
    assert booking["status"] == "payment_pending"

    # Cross-user payment initiation rejected with 403
    intruder_pay = await client.post(
        "/api/v1/payments/initiate",
        json={"booking_id": booking["id"], "amount": 1.0, "currency": "BDT", "method": "bkash"},
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert intruder_pay.status_code == 403

    # Owner initiates payment with tampered amount=1.0 -> Payment persists booking.final_price
    pay_resp = await client.post(
        "/api/v1/payments/initiate",
        json={"booking_id": booking["id"], "amount": 1.0, "currency": "BDT", "method": "bkash"},
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert pay_resp.status_code == 201, pay_resp.text
    payment_data = pay_resp.json()["data"]
    assert payment_data["amount"] == booking["final_price"]

    spoof_payload = {
        "paymentID": f"BKASH-BAD-{uuid.uuid4().hex[:6].upper()}",
        "trxID": f"TRX-BAD-{uuid.uuid4().hex[:8].upper()}",
        "amount": str(booking["final_price"]),
        "currency": "BDT",
        "transactionStatus": "Completed",
        "merchantInvoiceNumber": booking["booking_reference"],
    }
    bad_wh = await client.post(
        "/api/v1/payments/webhook/bkash",
        content=json.dumps(spoof_payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-bKash-Signature": "deadbeef"},
    )
    assert bad_wh.status_code == 401

    webhook_payload = {
        "paymentID": f"BKASH-{uuid.uuid4().hex[:8].upper()}",
        "trxID": f"TRX-{uuid.uuid4().hex[:10].upper()}",
        "amount": str(booking["final_price"]),
        "currency": "BDT",
        "transactionStatus": "Completed",
        "merchantInvoiceNumber": booking["booking_reference"],
    }
    raw_body = json.dumps(webhook_payload).encode("utf-8")

    # Valid HMAC signature confirms booking
    sig = hmac.new(
        settings.BKASH_WEBHOOK_SECRET.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    good_wh = await client.post(
        "/api/v1/payments/webhook/bkash",
        content=raw_body,
        headers={"Content-Type": "application/json", "X-bKash-Signature": sig},
    )
    assert good_wh.status_code == 200, good_wh.text
    wh_data = good_wh.json()
    assert wh_data["success"] is True
    assert wh_data["booking_reference"] == booking["booking_reference"]

    # Booking is now confirmed in DB
    db_booking = (
        await db_session.execute(select(Booking).where(Booking.id == uuid.UUID(booking["id"])))
    ).scalar_one()
    assert db_booking.status == "confirmed"
