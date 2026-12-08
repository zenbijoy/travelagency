"""
Phase 0 foundation tests (ShopnoJatra).

Runs on the existing async-SQLite conftest fixtures (client, db_session).
No live database, no gateway credentials, no network: every test here
proves a server-side guarantee with local data only.

Covers the Phase 0 fixes:
  1. pricing: exact integer-paisa math; amount verification (exact match,
     off-by-one paisa rejected, missing amount rejected).
  2. payment_verification: fake verifier behaviour; live verifier BLOCKED.
  3. booking: create_booking without a quote is refused (legacy
     client-priced path is gone); expired quote redeem -> 410.
  4. payment confirmation: webhook amount != booking final_price -> 409
     and the booking stays payment_pending; a replayed valid webhook
     credits commission + loyalty exactly once.
  5. transition_status: CONFIRMED without a verified completed payment
     is refused, even with an arbitrary transaction id; with a verified
     payment it succeeds. PATCH /bookings/{id}/status as a plain owner
     to CONFIRMED -> 403.
  6. ledger: record_payment with the same (booking, payment) twice
     writes one pair of entries only.
  7. config: production Settings refuse to start when a webhook secret
     is missing.
"""

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, settings
from app.core.exceptions import AppException, BadRequestError, ConflictError
from app.models.agency import AgencyCommission
from app.models.user import Agency
from app.models.booking import Booking, BookingPayment, BookingQuote
from app.models.loyalty import LoyaltyAccount
from app.models.payment import PaymentWebhookLog
from app.models.ledger import LedgerEntry
from app.schemas.booking import BookingCreateRequest, BookingStatus, BookingStatusUpdateRequest, ProductType
from app.services.booking_service import BookingService
from app.services.ledger_service import LedgerService
from app.services.payment_verification import (
    FakeGatewayVerifier,
    GatewayVerificationBlocked,
    LiveGatewayVerifier,
)
from app.services.pricing import (
    PaymentAmountMismatchError,
    compute_quote_totals,
    to_paisa,
    verify_paid_amount_paisa,
)
from tests.conftest import make_test_jwt


def _hmac(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


# ---------------------------------------------------------------- pricing
def test_pricing_exact_paisa_totals():
    totals = compute_quote_totals(
        unit_price_paisa=500_025, units=2, vat_percentage=15, service_fee_bdt=50
    )
    assert totals.subtotal_paisa == 1_000_050
    assert totals.tax_paisa == 150_008  # 15% of 1,000,050 = 150,007.5 -> HALF_UP
    assert totals.service_fee_paisa == 5_000
    assert totals.total_paisa == 1_155_058


def test_pricing_float_boundary_not_silent():
    # 0.1 BDT must be exactly 10 paisa, not 10.000000000000002.
    assert to_paisa(0.1) == 10
    assert to_paisa("100.005") == 10_001  # HALF_UP, not banker's/float
    with pytest.raises(ValueError):
        to_paisa(-5)
    with pytest.raises(ValueError):
        compute_quote_totals(0, 1, 15, 0)
    with pytest.raises(ValueError):
        compute_quote_totals(100, 0, 15, 0)


def test_verify_paid_amount_exact_only():
    assert verify_paid_amount_paisa(1_000_000, "10000.00") == 1_000_000
    assert verify_paid_amount_paisa(1_000_000, 10_000.0) == 1_000_000
    with pytest.raises(PaymentAmountMismatchError):
        verify_paid_amount_paisa(1_000_000, "9999.99")  # 1 paisa short
    with pytest.raises(PaymentAmountMismatchError):
        verify_paid_amount_paisa(1_000_000, "1.00")  # the old 1-BDT attack
    with pytest.raises(PaymentAmountMismatchError):
        verify_paid_amount_paisa(1_000_000, None)


# ------------------------------------------------- gateway verification
@pytest.mark.asyncio
async def test_fake_gateway_verifier_matches_and_mismatches():
    ok = FakeGatewayVerifier(amount_paisa=500_000)
    res = await ok.verify("bkash", "TRX-1", 500_000)
    assert res.reverified_via_api is True and res.amount_paisa == 500_000
    assert len(ok.calls) == 1
    with pytest.raises(ValueError):
        await ok.verify("bkash", "TRX-1", 500_001)
    missing = FakeGatewayVerifier(amount_paisa=None)
    with pytest.raises(ValueError):
        await missing.verify("bkash", "TRX-404", 100)


@pytest.mark.asyncio
async def test_live_gateway_verifier_is_blocked_not_fake_success():
    verifier = LiveGatewayVerifier("bkash")
    with pytest.raises(GatewayVerificationBlocked):
        await verifier.verify("bkash", "TRX-1", 100)


# ---------------------------------------------------------------- booking
@pytest.mark.asyncio
async def test_create_booking_without_quote_is_refused(db_session: AsyncSession):
    """Quote-less creation with NO items is refused (no price to trust)."""
    req = BookingCreateRequest(
        quote_id=None,
        product_type=ProductType.HOTEL,
        destination_city="Dhaka",
        items=[],
        passengers=[],
    )
    with pytest.raises(BadRequestError, match="quote"):
        await BookingService.create_booking(
            db=db_session, user_id=uuid.uuid4(), request=req
        )


@pytest.mark.asyncio
async def test_catalog_priced_booking_ignores_client_unit_price(db_session: AsyncSession):
    """Quote-less creation still works for catalog items — but the price
    comes from the DB room (5000 BDT), never the client's unit_price=1."""
    from app.models.hotel import Hotel, HotelRoom
    from app.schemas.booking import BookingItemCreate

    hotel = Hotel(id=uuid.uuid4(), name="Phase0 Inn", city="Dhaka", is_active=True)
    room = HotelRoom(
        id=uuid.uuid4(), hotel_id=hotel.id, name="Standard",
        base_price_per_night=5000.0, currency="BDT", is_available=True,
    )
    db_session.add_all([hotel, room])
    await db_session.commit()
    req = BookingCreateRequest(
        quote_id=None,
        product_type=ProductType.HOTEL,
        destination_city="Dhaka",
        items=[
            BookingItemCreate(
                product_type=ProductType.HOTEL, product_id=room.id,
                product_name="Standard", quantity=1, unit_price=1.0,  # tampered
            )
        ],
        passengers=[],
    )
    created = await BookingService.create_booking(
        db=db_session, user_id=uuid.uuid4(), request=req
    )
    # 5000 + 5% VAT (250) + 50 service fee = 5300 BDT, not 1 BDT.
    assert created.final_price == 5300.0
    assert created.items[0].unit_price == 5000.0


@pytest.mark.asyncio
async def test_expired_quote_redeem_is_410(db_session: AsyncSession):
    user_id = uuid.uuid4()
    quote = BookingQuote(
        id=uuid.uuid4(),
        user_id=user_id,
        product_type="hotel",
        product_id=uuid.uuid4(),
        product_name="Test Hotel - Deluxe",
        destination_city="Dhaka",
        quantity=1,
        nights=1,
        unit_price_paisa=500_000,
        subtotal_paisa=500_000,
        tax_paisa=75_000,
        service_fee_paisa=5_000,
        total_paisa=580_000,
        currency="BDT",
        status="active",
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
    )
    db_session.add(quote)
    await db_session.commit()
    req = BookingCreateRequest(
        quote_id=quote.id,
        product_type=ProductType.HOTEL,
        destination_city="Dhaka",
        items=[],
        passengers=[],
    )
    with pytest.raises(AppException) as exc_info:
        await BookingService.redeem_quote_and_create_booking(
            db=db_session, user_id=user_id, request=req
        )
    assert exc_info.value.status_code == 410


# ---------------------------------------------------------------- payments
async def _seed_booking(db_session, final_price=10_000.0, agency=None):
    booking = Booking(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        agency_id=agency.id if agency else None,
        booking_reference=f"SJ-PHASE0-{uuid.uuid4().hex[:6].upper()}",
        product_type="hotel",
        status=BookingStatus.PENDING_PAYMENT.value,
        flow_step="payment",
        destination_city="Sylhet",
        final_price=final_price,
        currency="BDT",
    )
    db_session.add(booking)
    await db_session.commit()
    return booking


@pytest.mark.asyncio
async def test_bkash_webhook_amount_mismatch_does_not_confirm(
    client: AsyncClient, db_session: AsyncSession
):
    """A validly-signed webhook claiming 1 BDT must NOT confirm a 10,000 BDT booking."""
    agency_owner = uuid.uuid4()
    agency = Agency(id=uuid.uuid4(), owner_user_id=agency_owner, name="Phase0 Travels", status="active")
    db_session.add(agency)
    await db_session.flush()
    booking = await _seed_booking(db_session, final_price=10_000.0, agency=agency)

    payload = {
        "paymentID": "BKASH-PHASE0-1",
        "trxID": "TRX-PHASE0-MISMATCH",
        "transactionStatus": "Completed",
        "merchantInvoiceNumber": booking.booking_reference,
        "amount": "1.00",
    }
    raw = json.dumps(payload).encode()
    resp = await client.post(
        "/api/v1/payments/webhook/bkash",
        content=raw,
        headers={"Content-Type": "application/json", "X-bKash-Signature": _hmac(settings.BKASH_WEBHOOK_SECRET, raw)},
    )
    assert resp.status_code == 409
    await db_session.refresh(booking)
    assert booking.status == BookingStatus.PENDING_PAYMENT.value
    assert (await db_session.execute(select(AgencyCommission).where(AgencyCommission.booking_id == booking.id))).scalars().all() == []
    log = (await db_session.execute(select(PaymentWebhookLog).where(PaymentWebhookLog.provider == "bkash"))).scalar_one()
    assert log.status == "failed"


@pytest.mark.asyncio
async def test_bkash_webhook_replay_credits_once(
    client: AsyncClient, db_session: AsyncSession
):
    """Valid webhook + immediate replay: commission + loyalty exactly once."""
    agency = Agency(id=uuid.uuid4(), owner_user_id=uuid.uuid4(), name="Phase0 Travels 2", status="active")
    db_session.add(agency)
    await db_session.flush()
    booking = await _seed_booking(db_session, final_price=10_000.0, agency=agency)

    payload = {
        "paymentID": "BKASH-PHASE0-2",
        "trxID": "TRX-PHASE0-REPLAY",
        "transactionStatus": "Completed",
        "merchantInvoiceNumber": booking.booking_reference,
        "amount": "10000.00",
    }
    raw = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json", "X-bKash-Signature": _hmac(settings.BKASH_WEBHOOK_SECRET, raw)}
    first = await client.post("/api/v1/payments/webhook/bkash", content=raw, headers=headers)
    assert first.status_code == 200
    assert first.json()["success"] is True
    second = await client.post("/api/v1/payments/webhook/bkash", content=raw, headers=headers)
    assert second.status_code == 200
    assert "already processed" in second.json()["message"]

    commissions = (await db_session.execute(select(AgencyCommission).where(AgencyCommission.booking_id == booking.id))).scalars().all()
    assert len(commissions) == 1
    assert commissions[0].amount == 500.0  # 5% of 10,000, once
    account = (await db_session.execute(select(LoyaltyAccount).where(LoyaltyAccount.user_id == booking.user_id))).scalar_one()
    assert account.points_balance == 1000.0  # not 2000
    payments = (await db_session.execute(select(BookingPayment).where(BookingPayment.booking_id == booking.id))).scalars().all()
    assert len(payments) == 1
    entries = (await db_session.execute(select(LedgerEntry).where(LedgerEntry.booking_id == booking.id))).scalars().all()
    assert len(entries) == 2  # one debit + one credit, not four


# ------------------------------------------------------- status transitions
@pytest.mark.asyncio
async def test_owner_cannot_confirm_via_status_endpoint(
    client: AsyncClient, db_session: AsyncSession
):
    user_id = uuid.uuid4()
    booking = Booking(
        id=uuid.uuid4(),
        user_id=user_id,
        booking_reference=f"SJ-PHASE0-{uuid.uuid4().hex[:6].upper()}",
        product_type="hotel",
        status=BookingStatus.PENDING_PAYMENT.value,
        flow_step="payment",
        destination_city="Dhaka",
        final_price=5_000.0,
        currency="BDT",
    )
    db_session.add(booking)
    await db_session.commit()
    token = make_test_jwt(user_id)
    resp = await client.patch(
        f"/api/v1/bookings/{booking.id}/status",
        json={"target_status": "confirmed", "payment_transaction_id": "FAKE-TXN-123"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    await db_session.refresh(booking)
    assert booking.status == BookingStatus.PENDING_PAYMENT.value


@pytest.mark.asyncio
async def test_transition_to_confirmed_requires_verified_payment(db_session: AsyncSession):
    booking = await _seed_booking(db_session, final_price=5_000.0)
    req = BookingStatusUpdateRequest(
        target_status=BookingStatus.CONFIRMED, payment_transaction_id="FAKE-TXN-999"
    )
    with pytest.raises(ConflictError, match="verified"):
        await BookingService.transition_status(db=db_session, booking_id=booking.id, request=req)

    # Now record a real completed payment for the exact amount: confirmation works.
    db_session.add(
        BookingPayment(
            booking_id=booking.id,
            payment_method="bkash",
            payment_status="completed",
            amount=5_000.0,
            currency="BDT",
            transaction_id="REAL-TXN-1",
        )
    )
    await db_session.commit()
    req = BookingStatusUpdateRequest(
        target_status=BookingStatus.CONFIRMED, payment_transaction_id="REAL-TXN-1"
    )
    updated = await BookingService.transition_status(db=db_session, booking_id=booking.id, request=req)
    assert updated.status == BookingStatus.CONFIRMED.value


# ------------------------------------------------------------------ ledger
@pytest.mark.asyncio
async def test_ledger_record_payment_is_idempotent(db_session: AsyncSession):
    booking = await _seed_booking(db_session, final_price=2_000.0)
    payment_id = uuid.uuid4()
    payload = {
        "id": payment_id,
        "booking_id": booking.id,
        "amount": 2_000.0,
        "currency": "BDT",
        "agency_id": None,
    }
    group1, entries1 = await LedgerService.record_payment(db=db_session, payment=payload, booking=booking)
    group2, entries2 = await LedgerService.record_payment(db=db_session, payment=payload, booking=booking)
    assert group1 == group2
    assert len(entries1) == 2 and len(entries2) == 2
    stored = (await db_session.execute(select(LedgerEntry).where(LedgerEntry.booking_id == booking.id))).scalars().all()
    assert len(stored) == 2


# ------------------------------------------------------------------ config
def test_production_requires_all_webhook_secrets():
    """Missing webhook secret in production must fail startup, not stay silent."""
    with pytest.raises(ValueError, match="BKASH_WEBHOOK_SECRET"):
        Settings(
            ENVIRONMENT="production",
            DEBUG=False,
            SERVICE_ROLE="api",
            SECRET_KEY="a" * 64,
            SUPABASE_JWT_SECRET="b" * 64,
            TICKET_SIGNING_PRIVATE_KEY="c" * 64,
            DATABASE_URL="postgresql+asyncpg://shopno:secret@db.internal:5432/shopno",
            ALLOWED_ORIGINS=["https://shopnojatra.com"],
            BKASH_WEBHOOK_SECRET="",
            NAGAD_WEBHOOK_SECRET="",
            ROCKET_WEBHOOK_SECRET="",
            STRIPE_WEBHOOK_SECRET="",
            CARD_WEBHOOK_SECRET="",
        )
