"""
Comprehensive Tests for Admin Booking Operations (/api/v1/admin/bookings)
and BookingSagaOrchestrator Provider Callbacks & Compensation.
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_ops import AdminAuditLog
from app.models.flight import Airline, Airport, Flight
from app.models.marketplace import ProviderProfileModel
from app.models.ride import RiderProfile, RiderVehicle
from app.models.user import AdminUser, Agency
from app.services.booking_saga import BookingSagaOrchestrator, compute_saga_callback_signature
from tests.conftest import make_test_jwt


@pytest.mark.asyncio
async def test_admin_bookings_full_lifecycle_and_pdfs(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_uid = uuid.uuid4()
    admin_token = make_test_jwt(admin_uid, email="ops@shopnojatra.com")
    traveler_token = make_test_jwt(uuid.uuid4(), email="user@shopnojatra.com")

    db_session.add(
        AdminUser(
            id=uuid.uuid4(),
            user_id=admin_uid,
            role="super_admin",
            status="active",
            permissions={},
        )
    )
    agency = Agency(
        id=uuid.uuid4(),
        owner_user_id=uuid.uuid4(),
        name="Bengal Horizons Travels",
        verification_status="verified",
        status="active",
    )
    guide = ProviderProfileModel(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        provider_category="local_guide",
        full_name="Rafiqul Islam",
        phone="+8801711000111",
        primary_destination="Sylhet",
        verification_status="verified",
        is_available=True,
    )
    rider = RiderProfile(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        full_name="Kamal Uddin",
        phone="+8801722000222",
        kyc_status="verified",
        brta_verified=True,
    )
    db_session.add_all([agency, guide, rider])
    await db_session.flush()

    vehicle = RiderVehicle(
        id=uuid.uuid4(),
        rider_id=rider.id,
        vehicle_mode="suv",
        make_model="Toyota Noah",
        plate_number="DHAKA-METRO-GA-11-2233",
        seat_capacity=7,
        is_verified=True,
    )
    db_session.add(vehicle)
    await db_session.commit()

    # Non-admin denied
    forbidden = await client.get("/api/v1/admin/bookings", headers={"Authorization": f"Bearer {traveler_token}"})
    assert forbidden.status_code == 403

    # 1. Create manual Visa booking
    create_resp = await client.post(
        "/api/v1/admin/bookings",
        json={
            "customer_name": "Nusrat Jahan",
            "customer_email": "nusrat@example.com",
            "customer_phone": "+8801812345678",
            "product_type": "visa",
            "status": "awaiting_payment",
            "origin_city": "Dhaka",
            "destination_city": "Bangkok",
            "destination_country": "Thailand",
            "start_date": (date.today() + timedelta(days=10)).isoformat(),
            "end_date": (date.today() + timedelta(days=15)).isoformat(),
            "number_of_guests": 2,
            "total_price": 12000.0,
            "discount_amount": 500.0,
            "tax_amount": 600.0,
            "service_fee": 100.0,
            "commission_amount": 700.0,
            "currency": "BDT",
            "payment_method": "bkash",
            "notes": "Express tourist visa",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert create_resp.status_code == 201, create_resp.text
    booking = create_resp.json()["data"]
    booking_id = booking["id"]
    assert booking["product_type"] == "visa"
    assert booking["status"] == "awaiting_payment"
    assert booking["final_price"] == 12200.0

    # 2. List with vertical + status + country filters
    list_resp = await client.get(
        "/api/v1/admin/bookings",
        params={"vertical": "visa", "status": "awaiting_payment", "country": "Thailand", "search": "Nusrat"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert list_resp.status_code == 200
    assert list_resp.json()["data"]["total"] == 1

    # 3. Controlled Edit
    edit_resp = await client.patch(
        f"/api/v1/admin/bookings/{booking_id}",
        json={"discount_amount": 1000.0, "edit_reason": "VIP promo adjustment"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["data"]["final_price"] == 11700.0

    # 4. Assign Agency / Agent / Guide / Vehicle
    assign_resp = await client.post(
        f"/api/v1/admin/bookings/{booking_id}/assign",
        json={
            "agency_id": str(agency.id),
            "assigned_agent_id": str(admin_uid),
            "assigned_guide_id": str(guide.id),
            "assigned_vehicle_id": str(vehicle.id),
            "note": "Assigned priority team",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["data"]["agency_name"] == "Bengal Horizons Travels"
    assert assign_resp.json()["data"]["assigned_guide_name"] == "Rafiqul Islam"

    # 5. Lifecycle transitions: Hold -> Confirm -> Reschedule -> Note -> Doc -> Resend
    hold_resp = await client.post(
        f"/api/v1/admin/bookings/{booking_id}/hold",
        json={"reason": "Waiting passport scan"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert hold_resp.status_code == 200
    assert hold_resp.json()["data"]["status"] == "on_hold"

    confirm_resp = await client.post(
        f"/api/v1/admin/bookings/{booking_id}/confirm",
        json={"reason": "Documents verified"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["data"]["status"] == "confirmed"

    resched_resp = await client.post(
        f"/api/v1/admin/bookings/{booking_id}/reschedule",
        json={
            "start_date": (date.today() + timedelta(days=12)).isoformat(),
            "end_date": (date.today() + timedelta(days=18)).isoformat(),
            "reason": "Customer requested 2-day shift",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resched_resp.status_code == 200
    assert resched_resp.json()["data"]["rescheduled_at"] is not None

    note_resp = await client.post(
        f"/api/v1/admin/bookings/{booking_id}/notes",
        json={"note": "Passport verified at counter"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert note_resp.status_code == 200

    doc_resp = await client.post(
        f"/api/v1/admin/bookings/{booking_id}/documents",
        json={"document_type": "visa", "title": "Thailand E-Visa PDF", "document_url": "https://cdn.example.com/visa.pdf"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert doc_resp.status_code == 200
    assert len(doc_resp.json()["data"]["documents"]) == 1

    # 6. Real Binary PDF Invoice & Voucher Generation
    inv_pdf = await client.get(
        f"/api/v1/admin/bookings/{booking_id}/invoice.pdf",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert inv_pdf.status_code == 200
    assert inv_pdf.headers["content-type"] == "application/pdf"
    assert inv_pdf.content.startswith(b"%PDF")

    vch_pdf = await client.get(
        f"/api/v1/admin/bookings/{booking_id}/voucher.pdf",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert vch_pdf.status_code == 200
    assert vch_pdf.headers["content-type"] == "application/pdf"
    assert vch_pdf.content.startswith(b"%PDF")

    # 7. Bulk Cancel
    bulk_resp = await client.post(
        "/api/v1/admin/bookings/bulk",
        json={"booking_ids": [booking_id], "action": "cancel", "reason": "Test bulk cancel"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert bulk_resp.status_code == 200
    assert bulk_resp.json()["data"]["updated_count"] == 1

    # Verify audit logs recorded
    audits = (await db_session.execute(select(AdminAuditLog).where(AdminAuditLog.module == "BOOKING"))).scalars().all()
    assert len(audits) >= 6


@pytest.mark.asyncio
async def test_saga_async_provider_callback_and_rejection_compensation(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    airline = Airline(code=f"BS{uuid.uuid4().hex[:3].upper()}", name="US-Bangla")
    orig = Airport(code=f"D{uuid.uuid4().hex[:2].upper()}", name="Dhaka", city="Dhaka")
    dest = Airport(code=f"C{uuid.uuid4().hex[:2].upper()}", name="Cox's Bazar", city="Cox's Bazar")
    db_session.add_all([airline, orig, dest])
    await db_session.flush()

    flight = Flight(
        flight_number="BS-141",
        airline_id=airline.id,
        origin_airport_id=orig.id,
        destination_airport_id=dest.id,
        departure_time=datetime.now(timezone.utc) + timedelta(days=4),
        arrival_time=datetime.now(timezone.utc) + timedelta(days=4, hours=1),
        duration_minutes=60,
        base_price=4800.0,
        currency="BDT",
        total_seats=100,
        available_seats=10,
    )
    db_session.add(flight)
    await db_session.commit()

    # Mock external provider webhook returning pending callback
    class _MockHttpResp:
        status_code = 202
        content = b'{"status":"awaiting_callback","provider_reference":"EXT-PNR-7788"}'

        def json(self):
            return {"status": "awaiting_callback", "provider_reference": "EXT-PNR-7788"}

    class _MockAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, json=None):
            return _MockHttpResp()

    import app.services.booking_saga as saga_mod
    monkeypatch.setattr(saga_mod.httpx, "AsyncClient", _MockAsyncClient)

    res = await BookingSagaOrchestrator.execute_trip_booking_saga(
        session=db_session,
        user_id=uuid.uuid4(),
        idempotency_key="saga-callback-test-1",
        clone_id=None,
        services_to_book=[
            {
                "service_type": "flight",
                "product_id": str(flight.id),
                "title": "US-Bangla BS-141",
                "price": 4800.0,
                "quantity": 2,
                "provider_callback_url": "https://supplier.example.com/reserve",
            }
        ],
        total_amount=9600.0,
    )
    assert res["status"] == "AWAITING_CALLBACK"
    await db_session.refresh(flight)
    assert flight.available_seats == 8

    # Signed supplier callback rejecting reservation triggers automatic compensation rollback
    saga_id = res["saga_id"]
    item_ref = res["step_results"][0]["reference"]
    sig = compute_saga_callback_signature(saga_id, item_ref)

    cb_resp = await client.post(
        "/api/v1/admin/bookings/saga/provider-callback",
        json={
            "saga_id": saga_id,
            "item_reference": item_ref,
            "status": "rejected",
            "reason": "Airline inventory closed",
        },
        headers={"X-Saga-Signature": sig},
    )
    assert cb_resp.status_code == 200, cb_resp.text
    assert cb_resp.json()["data"]["status"] == "COMPENSATED"

    await db_session.refresh(flight)
    assert flight.available_seats == 10
