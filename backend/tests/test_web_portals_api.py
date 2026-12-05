"""
Comprehensive API & Security Test Suite for Web Portal Endpoints:
- Public quote & server-authoritative booking/payment integrity
- Agency B2B Portal (/api/v1/agency/...)
- Hotel PMS extensions (/api/v1/hotel-pms/...)
- Admin Control Center (/api/v1/admin/...)
"""

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_ops import RefundRequestRecord
from app.models.booking import Booking
from app.models.flight import Airline, Airport, Flight
from app.models.hotel import Hotel, HotelRoom
from app.models.hotel_pms import HotelHousekeepingTask, HotelRoomUnit
from app.models.payment import Payment
from app.models.tenant import Tenant, TenantMembership
from app.models.user import AdminUser, Agency, HotelStaff, UserProfile
from tests.conftest import make_test_jwt


@pytest.mark.asyncio
async def test_public_quote_and_authoritative_booking_payment(
    client: AsyncClient,
    db_session: AsyncSession,
):
    user_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    token = make_test_jwt(user_id)
    other_token = make_test_jwt(other_user_id)

    tenant = Tenant(id=uuid.uuid4(), name="Public Tenant", slug=f"pub-{uuid.uuid4().hex[:6]}", status="active")
    db_session.add(tenant)
    db_session.add(TenantMembership(tenant_id=tenant.id, user_id=user_id, role="member", status="active"))

    airline = Airline(code=f"BG{uuid.uuid4().hex[:3].upper()}", name="Biman Test")
    orig = Airport(code=f"D{uuid.uuid4().hex[:2].upper()}", name="Dhaka", city="Dhaka")
    dest = Airport(code=f"C{uuid.uuid4().hex[:2].upper()}", name="Coxs Bazar", city="Cox's Bazar")
    db_session.add_all([airline, orig, dest])
    await db_session.flush()

    flight = Flight(
        flight_number="BG-431",
        airline_id=airline.id,
        origin_airport_id=orig.id,
        destination_airport_id=dest.id,
        departure_time=datetime.now(timezone.utc) + timedelta(days=2),
        arrival_time=datetime.now(timezone.utc) + timedelta(days=2, hours=1),
        duration_minutes=60,
        base_price=5500.00,
        currency="BDT",
        available_seats=20,
    )
    db_session.add(flight)
    await db_session.commit()

    # 1. Server quote creation + retrieval (authoritative flight base_price)
    auth_q_resp = await client.post(
        "/api/v1/bookings/quotes",
        json={"product_type": "flight", "product_id": str(flight.id), "quantity": 2},
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert auth_q_resp.status_code == 201, auth_q_resp.text
    q_data = auth_q_resp.json()["data"]
    assert q_data["unit_price"] == 5500.0
    assert q_data["subtotal"] == 11000.0
    quote_id = q_data["quote_id"]

    get_q = await client.get(f"/api/v1/bookings/quotes/{quote_id}", headers={"Authorization": f"Bearer {token}"})
    assert get_q.status_code == 200
    assert get_q.json()["data"]["quote_id"] == quote_id

    bk_resp = await client.post(
        "/api/v1/bookings",
        json={
            "quote_id": quote_id,
            "product_type": "flight",
            "destination_city": "Cox's Bazar",
            "number_of_guests": 2,
            "items": [
                {
                    "product_type": "flight",
                    "product_id": str(flight.id),
                    "product_name": "BG-431 DAC->CXB",
                    "quantity": 2,
                    "unit_price": 1.0,
                }
            ],
            "passengers": [{"first_name": "Tariq", "last_name": "Hasan", "email": "tariq@example.com"}],
        },
        headers={"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant.id)},
    )
    assert bk_resp.status_code == 201, bk_resp.text
    booking = bk_resp.json()["data"]
    assert booking["total_price"] == 11000.0
    assert booking["final_price"] > 11000.0

    # 3. Payment initiation rejects non-owner and enforces authoritative booking.final_price
    forbidden_pay = await client.post(
        "/api/v1/payments/initiate",
        json={"booking_id": booking["id"], "amount": 1.0, "currency": "BDT", "method": "bkash"},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden_pay.status_code in (401, 403)

    pay_resp = await client.post(
        "/api/v1/payments/initiate",
        json={"booking_id": booking["id"], "amount": 1.0, "currency": "BDT", "method": "bkash"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert pay_resp.status_code == 201, pay_resp.text
    assert pay_resp.json()["data"]["amount"] == booking["final_price"]


@pytest.mark.asyncio
async def test_agency_portal_endpoints_and_isolation(
    client: AsyncClient,
    db_session: AsyncSession,
):
    owner_id = uuid.uuid4()
    outsider_id = uuid.uuid4()
    owner_token = make_test_jwt(owner_id, email="owner@agency.bd")
    outsider_token = make_test_jwt(outsider_id, email="outsider@user.bd")

    agency = Agency(
        owner_user_id=owner_id,
        name="Green Holidays BD",
        slug=f"green-holidays-{uuid.uuid4().hex[:6]}",
        email="ops@greenholidays.bd",
        phone="+8801711000000",
        verification_status="verified",
        status="active",
    )
    db_session.add(agency)
    await db_session.commit()

    # Outsider blocked
    denied = await client.get("/api/v1/agency/dashboard", headers={"Authorization": f"Bearer {outsider_token}"})
    assert denied.status_code == 403

    headers = {"Authorization": f"Bearer {owner_token}"}

    # Profile GET & PATCH
    prof_res = await client.get("/api/v1/agency/profile", headers=headers)
    assert prof_res.status_code == 200
    assert prof_res.json()["data"]["name"] == "Green Holidays BD"

    patch_res = await client.patch(
        "/api/v1/agency/profile",
        json={"flight_markup_percent": 5.5, "hotel_markup_percent": 9.0},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["data"]["flight_markup_percent"] == 5.5

    # Issue booking -> shows up in bookings, customers, commissions, and dashboard
    bk_res = await client.post(
        "/api/v1/agency/bookings",
        json={
            "customer_name": "Nusrat Jahan",
            "customer_email": "nusrat@corp.bd",
            "customer_phone": "+8801811223344",
            "service_type": "flight",
            "title": "DAC -> DXB Emirates",
            "destination_city": "Dubai",
            "origin_city": "Dhaka",
            "travel_date": date.today().isoformat(),
            "guests_count": 2,
            "total_price_bdt": 120000,
        },
        headers=headers,
    )
    assert bk_res.status_code == 201, bk_res.text

    list_bk = await client.get("/api/v1/agency/bookings", headers=headers)
    assert list_bk.status_code == 200
    assert list_bk.json()["data"]["total"] == 1

    cust_res = await client.get("/api/v1/agency/customers", headers=headers)
    assert cust_res.status_code == 200
    assert len(cust_res.json()["data"]) == 1
    assert cust_res.json()["data"][0]["name"] == "Nusrat Jahan"

    comm_res = await client.get("/api/v1/agency/commissions", headers=headers)
    assert comm_res.status_code == 200
    assert len(comm_res.json()["data"]) == 1

    dash_res = await client.get("/api/v1/agency/dashboard", headers=headers)
    assert dash_res.status_code == 200
    assert dash_res.json()["data"]["total_bookings"] == 1

    # Team invite & update
    inv_res = await client.post(
        "/api/v1/agency/team/invite",
        json={"email": "agent1@greenholidays.bd", "name": "Kazi Farhan", "role": "AGENCY_AGENT"},
        headers=headers,
    )
    assert inv_res.status_code == 201
    member_id = inv_res.json()["data"]["id"]
    upd_team = await client.patch(
        f"/api/v1/agency/team/{member_id}",
        json={"role": "AGENCY_MANAGER"},
        headers=headers,
    )
    assert upd_team.status_code == 200
    assert upd_team.json()["data"]["role"] == "AGENCY_MANAGER"

    # Bank account + Payout request
    bank_res = await client.post(
        "/api/v1/agency/bank-accounts",
        json={
            "bank_name": "BRAC Bank PLC",
            "branch_name": "Gulshan",
            "account_number": "1501204891001003",
            "routing_number": "060261144",
        },
        headers=headers,
    )
    assert bank_res.status_code == 201
    bank_id = bank_res.json()["data"]["id"]

    po_res = await client.post(
        "/api/v1/agency/earnings/payouts/request",
        json={"amount_bdt": 5000, "bank_account_id": bank_id},
        headers=headers,
    )
    assert po_res.status_code == 201
    assert po_res.json()["data"]["bank_name"] == "BRAC Bank PLC"


@pytest.mark.asyncio
async def test_hotel_pms_extensions_blocks_assign_and_payouts(
    client: AsyncClient,
    db_session: AsyncSession,
):
    staff_user_id = uuid.uuid4()
    outsider_id = uuid.uuid4()
    staff_headers = {"Authorization": f"Bearer {make_test_jwt(staff_user_id)}"}
    outsider_headers = {"Authorization": f"Bearer {make_test_jwt(outsider_id)}"}

    hotel = Hotel(name="Ocean Grand", slug=f"ocean-{uuid.uuid4().hex[:6]}", city="Cox's Bazar", star_rating=5)
    db_session.add(hotel)
    await db_session.flush()

    room_type = HotelRoom(hotel_id=hotel.id, name="Deluxe", base_price_per_night=Decimal("6000.00"))
    db_session.add(room_type)
    await db_session.flush()

    unit = HotelRoomUnit(
        hotel_id=hotel.id,
        room_type_id=room_type.id,
        room_number="501",
        floor_number=5,
        occupancy_status="vacant",
        housekeeping_status="dirty",
    )
    db_session.add(unit)
    staff = HotelStaff(hotel_id=hotel.id, user_id=staff_user_id, role="hotel_admin", status="active")
    db_session.add(staff)
    await db_session.flush()

    hk_task = HotelHousekeepingTask(hotel_id=hotel.id, room_unit_id=unit.id, status="dirty")
    db_session.add(hk_task)
    await db_session.commit()

    # Assign staff
    assign_res = await client.patch(
        f"/api/v1/hotel-pms/housekeeping/{hk_task.id}/assign",
        json={"staff_id": str(staff.id)},
        headers=staff_headers,
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["assigned_staff_id"] == str(staff.id)

    # Create & release room block
    blk_res = await client.post(
        f"/api/v1/hotel-pms/{hotel.id}/blocks",
        json={
            "room_unit_id": str(unit.id),
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=2)).isoformat(),
            "reason": "AC Maintenance",
        },
        headers=staff_headers,
    )
    assert blk_res.status_code == 201
    block_id = blk_res.json()["id"]

    # Outsider cannot list blocks or submit payout
    assert (await client.get(f"/api/v1/hotel-pms/{hotel.id}/blocks", headers=outsider_headers)).status_code == 403
    assert (
        await client.post(
            f"/api/v1/hotel-pms/{hotel.id}/payouts",
            json={"amount_bdt": 10000, "channel": "bkash", "account_reference": "01711111111"},
            headers=outsider_headers,
        )
    ).status_code == 403

    # Release block
    rel_res = await client.delete(f"/api/v1/hotel-pms/blocks/{block_id}", headers=staff_headers)
    assert rel_res.status_code == 200

    # Create & list payouts
    pay_res = await client.post(
        f"/api/v1/hotel-pms/{hotel.id}/payouts",
        json={"amount_bdt": 25000, "channel": "bank", "account_reference": "City Bank ••4492"},
        headers=staff_headers,
    )
    assert pay_res.status_code == 201
    list_pay = await client.get(f"/api/v1/hotel-pms/{hotel.id}/payouts", headers=staff_headers)
    assert list_pay.status_code == 200
    assert len(list_pay.json()) == 1


@pytest.mark.asyncio
async def test_admin_portal_endpoints_and_audit_logs(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_id = uuid.uuid4()
    regular_id = uuid.uuid4()
    admin_headers = {"Authorization": f"Bearer {make_test_jwt(admin_id, email='root@shopnojatra.com', role='admin')}"}
    user_headers = {"Authorization": f"Bearer {make_test_jwt(regular_id, email='user@shopnojatra.com')}"}

    db_session.add(UserProfile(id=admin_id, display_name="Super Admin", email="root@shopnojatra.com", role="admin"))
    db_session.add(AdminUser(id=uuid.uuid4(), user_id=admin_id, role="super_admin", status="active"))

    agency = Agency(
        owner_user_id=uuid.uuid4(),
        name="Bengal Voyage",
        slug=f"bengal-{uuid.uuid4().hex[:6]}",
        verification_status="pending",
        status="active",
    )
    hotel = Hotel(name="Sayeman Resort", slug=f"sayeman-{uuid.uuid4().hex[:6]}", city="Cox's Bazar", star_rating=5)
    db_session.add_all([agency, hotel])
    await db_session.flush()

    booking = Booking(
        user_id=regular_id,
        booking_reference=f"SJ-{uuid.uuid4().hex[:6].upper()}",
        product_type="hotel",
        status="confirmed",
        destination_city="Cox's Bazar",
        final_price=Decimal("15000.00"),
    )
    db_session.add(booking)
    await db_session.flush()

    refund = RefundRequestRecord(
        booking_id=booking.id,
        user_id=regular_id,
        customer_name="Rahim Karim",
        customer_email="rahim@example.com",
        requested_amount=15000.0,
        refund_fee=500.0,
        net_refund_amount=14500.0,
        gateway="bkash",
        reason="Flight rescheduled",
        status="requested",
    )
    payment = Payment(
        user_id=regular_id,
        amount=15000.0,
        original_amount=15000.0,
        method="bkash",
        status="completed",
        reference=booking.booking_reference,
        transaction_id=f"TXN-{uuid.uuid4().hex[:8].upper()}",
    )
    db_session.add_all([refund, payment])
    await db_session.commit()

    # Regular user denied
    assert (await client.get("/api/v1/admin/metrics", headers=user_headers)).status_code == 403

    # Metrics & Health
    m_res = await client.get("/api/v1/admin/metrics", headers=admin_headers)
    assert m_res.status_code == 200
    assert m_res.json()["data"]["total_bookings"] >= 1

    h_res = await client.get("/api/v1/admin/system-health", headers=admin_headers)
    assert h_res.status_code == 200
    assert len(h_res.json()["data"]) >= 3

    # Agencies & Hotels status mutations generate real SHA-256 audit log
    ag_upd = await client.patch(
        f"/api/v1/admin/agencies/{agency.id}/status",
        json={"status": "verified", "reason": "Trade license verified"},
        headers=admin_headers,
    )
    assert ag_upd.status_code == 200

    ht_upd = await client.patch(
        f"/api/v1/admin/hotels/{hotel.id}/status",
        json={"status": "suspended", "reason": "Compliance check"},
        headers=admin_headers,
    )
    assert ht_upd.status_code == 200

    # Refunds decision
    rf_res = await client.post(
        f"/api/v1/admin/refunds/{refund.id}/decision",
        json={"action": "approve", "note": "Verified airline schedule change"},
        headers=admin_headers,
    )
    assert rf_res.status_code == 200
    assert rf_res.json()["data"]["status"] == "approved"

    # Transactions, Reconcile, Gateways, RBAC, Suppliers, Audit Logs
    assert (await client.get("/api/v1/admin/transactions", headers=admin_headers)).status_code == 200
    assert (await client.post(f"/api/v1/admin/transactions/{payment.id}/reconcile", headers=user_headers)).status_code == 403
    rec_res = await client.post(f"/api/v1/admin/transactions/{payment.id}/reconcile", headers=admin_headers)
    assert rec_res.status_code == 200
    assert rec_res.json()["data"]["reconciled"] is True

    assert (await client.get("/api/v1/admin/gateways", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/rbac/users", headers=admin_headers)).status_code == 200
    assert (await client.get("/api/v1/admin/suppliers", headers=admin_headers)).status_code == 200

    audit_res = await client.get("/api/v1/admin/audit-logs", headers=admin_headers)
    assert audit_res.status_code == 200
    logs = audit_res.json()["data"]
    assert len(logs) == 4
    assert len(logs[0]["integrity_hash"]) == 64
