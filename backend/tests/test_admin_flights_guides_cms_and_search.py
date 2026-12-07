"""
Integration tests for:
- Module 5: Admin Flights, Airlines, Airports, Pricing Rules, PNR Ops & Disruptions (/api/v1/admin/flights)
- Module 8: Admin Local Guides, Bookings & SOS Console (/api/v1/admin/guides)
- Module 16: Admin Full CMS, SEO, Blogs, Destinations & EN/BN Localization (/api/v1/admin/cms)
- Module 21: Unified Global Admin Command Search (/api/v1/admin/search)
"""

import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_ops import AdminAuditLog
from app.models.flight_gds import FlightGdsBooking
from app.models.marketplace import (
    MarketplaceBookingModel,
    ProviderProfileModel,
    ProviderServiceModel,
    TripEmergencyEventModel,
    TripSessionModel,
)
from app.models.user import AdminUser, UserProfile
from tests.conftest import make_test_jwt


async def _seed_super_admin(db_session: AsyncSession) -> dict[str, str]:
    admin_id = uuid.uuid4()
    db_session.add(
        UserProfile(
            id=admin_id,
            email="ops-superadmin@shopnojatra.com",
            display_name="Ops Super Admin",
            role="admin",
            is_verified=True,
        )
    )
    db_session.add(
        AdminUser(user_id=admin_id, role="super_admin", status="active", permissions={})
    )
    await db_session.commit()
    token = make_test_jwt(admin_id, email="ops-superadmin@shopnojatra.com", role="admin")
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_admin_flights_full_lifecycle(client: AsyncClient, db_session: AsyncSession):
    headers = await _seed_super_admin(db_session)
    traveler_headers = {"Authorization": f"Bearer {make_test_jwt(uuid.uuid4())}"}

    # RBAC denial for regular user
    denied = await client.get("/api/v1/admin/flights", headers=traveler_headers)
    assert denied.status_code == 403

    # Create Airline & Airports
    al_res = await client.post(
        "/api/v1/admin/flights/airlines",
        headers=headers,
        json={"code": "BG", "name": "Biman Bangladesh Airlines", "country": "Bangladesh"},
    )
    assert al_res.status_code == 201, al_res.text
    airline_id = al_res.json()["data"]["id"]

    dac_res = await client.post(
        "/api/v1/admin/flights/airports",
        headers=headers,
        json={"code": "DAC", "name": "Hazrat Shahjalal Intl", "city": "Dhaka"},
    )
    assert dac_res.status_code == 201, dac_res.text
    dac_id = dac_res.json()["data"]["id"]

    cxb_res = await client.post(
        "/api/v1/admin/flights/airports",
        headers=headers,
        json={"code": "CXB", "name": "Cox's Bazar Airport", "city": "Cox's Bazar"},
    )
    assert cxb_res.status_code == 201, cxb_res.text
    cxb_id = cxb_res.json()["data"]["id"]

    # Create Flight
    dep = datetime.now(timezone.utc) + timedelta(days=2)
    arr = dep + timedelta(minutes=65)
    fl_res = await client.post(
        "/api/v1/admin/flights",
        headers=headers,
        json={
            "flight_number": "BG-433",
            "airline_id": airline_id,
            "origin_airport_id": dac_id,
            "destination_airport_id": cxb_id,
            "departure_time": dep.isoformat(),
            "arrival_time": arr.isoformat(),
            "duration_minutes": 65,
            "base_price": 5200,
            "total_seats": 162,
        },
    )
    assert fl_res.status_code == 201, fl_res.text
    flight_id = fl_res.json()["data"]["id"]
    assert fl_res.json()["data"]["origin_code"] == "DAC"

    # Pricing rules
    rules_res = await client.put(
        "/api/v1/admin/flights/pricing-rules",
        headers=headers,
        json={
            "rules": [
                {
                    "name": "Domestic Biman Markup",
                    "airline_code": "BG",
                    "route_pattern": "DAC-CXB",
                    "cabin_class": "economy",
                    "markup_percent": 4.0,
                    "fixed_fee_bdt": 300,
                    "cancellation_fee_bdt": 900,
                    "priority": 10,
                }
            ]
        },
    )
    assert rules_res.status_code == 200
    assert len(rules_res.json()["data"]) == 1

    # GDS PNR issue
    db_session.add(
        FlightGdsBooking(
            user_id=uuid.uuid4(),
            pnr_code="SJPNR9",
            gds_provider="amadeus",
            airline_code="BG",
            airline_name="Biman Bangladesh Airlines",
            flight_number="BG-433",
            origin_iata="DAC",
            destination_iata="CXB",
            departure_time=dep,
            arrival_time=arr,
            pnr_status="confirmed",
            fare_details={"total_bdt": 5500},
        )
    )
    await db_session.commit()

    pnr_action = await client.post(
        "/api/v1/admin/flights/pnr/SJPNR9/action",
        headers=headers,
        json={"action": "issue", "note": "Verified payment"},
    )
    assert pnr_action.status_code == 200
    assert pnr_action.json()["data"]["pnr_status"] == "ticketed"
    assert pnr_action.json()["data"]["ticket_number"].startswith("997-")

    # Disruption log + auto status + resolve
    dis_res = await client.post(
        "/api/v1/admin/flights/disruptions",
        headers=headers,
        json={
            "flight_id": flight_id,
            "flight_number": "BG-433",
            "airline_code": "BG",
            "disruption_type": "delay",
            "severity": "high",
            "delay_minutes": 40,
            "reason": "Fog at DAC",
            "affected_passengers": 140,
        },
    )
    assert dis_res.status_code == 201
    dis_id = dis_res.json()["data"]["id"]

    ana_res = await client.get("/api/v1/admin/flights/analytics", headers=headers)
    assert ana_res.status_code == 200
    assert ana_res.json()["data"]["delayed_flights"] == 1
    assert ana_res.json()["data"]["ticketed_pnrs"] == 1

    res_dis = await client.patch(
        f"/api/v1/admin/flights/disruptions/{dis_id}",
        headers=headers,
        json={"status": "resolved"},
    )
    assert res_dis.status_code == 200
    assert res_dis.json()["data"]["status"] == "resolved"

    # Global Search finds BG airline
    search_res = await client.get("/api/v1/admin/search", headers=headers, params={"q": "Biman"})
    assert search_res.status_code == 200
    assert any(item["kind"] == "airline" for item in search_res.json()["data"])


@pytest.mark.asyncio
async def test_admin_guides_bookings_and_sos_console(
    client: AsyncClient, db_session: AsyncSession
):
    headers = await _seed_super_admin(db_session)

    # Create Guide
    g_res = await client.post(
        "/api/v1/admin/guides",
        headers=headers,
        json={
            "full_name": "Kamrul Hasan",
            "phone": "+8801812345678",
            "provider_category": "local_guide",
            "primary_destination": "Bandarban",
            "daily_rate": 2200,
            "hourly_rate": 350,
        },
    )
    assert g_res.status_code == 201, g_res.text
    guide_id = uuid.UUID(g_res.json()["data"]["id"])

    # Seed Service, Booking, TripSession & SOS alert
    svc = ProviderServiceModel(
        provider_id=guide_id,
        title="Boga Lake Trek Guide",
        description="Full day trekking escort",
        category="trekking",
        destination="Bandarban",
        price=Decimal("2200.00"),
        meeting_point="Ruma Bazar",
    )
    db_session.add(svc)
    await db_session.flush()

    bk = MarketplaceBookingModel(
        booking_reference="SJ-MKT-9001",
        traveler_id=uuid.uuid4(),
        provider_id=guide_id,
        service_id=svc.id,
        tour_date=date.today() + timedelta(days=3),
        total_price=Decimal("2200.00"),
        provider_earnings=Decimal("1980.00"),
        meeting_point="Ruma Bazar",
        otp_code="482910",
    )
    db_session.add(bk)
    await db_session.flush()

    sess = TripSessionModel(
        booking_id=bk.id,
        provider_id=guide_id,
        traveler_id=bk.traveler_id,
        status="in_progress",
    )
    db_session.add(sess)
    await db_session.flush()

    sos = TripEmergencyEventModel(
        session_id=sess.id,
        triggered_by=bk.traveler_id,
        event_type="sos_panic",
        latitude=21.978,
        longitude=92.469,
        address_context="Ruma Trail",
        status="active",
    )
    db_session.add(sos)
    await db_session.commit()

    # Confirm guide booking
    bk_res = await client.post(
        f"/api/v1/admin/guides/bookings/{bk.id}/confirm", headers=headers
    )
    assert bk_res.status_code == 200
    assert bk_res.json()["data"]["status"] == "confirmed"

    # List & resolve SOS alert
    sos_list = await client.get("/api/v1/admin/guides/sos", headers=headers)
    assert sos_list.status_code == 200
    assert len(sos_list.json()["data"]) == 1

    sos_resolve = await client.post(
        f"/api/v1/admin/guides/sos/{sos.id}/resolve",
        headers=headers,
        json={"notes": "Confirmed safe via phone check"},
    )
    assert sos_resolve.status_code == 200
    assert sos_resolve.json()["data"]["status"] == "resolved"

    ana_res = await client.get("/api/v1/admin/guides/analytics", headers=headers)
    assert ana_res.status_code == 200
    assert ana_res.json()["data"]["total_guides"] == 1
    assert ana_res.json()["data"]["active_sos_alerts"] == 0


@pytest.mark.asyncio
async def test_admin_cms_sections_pages_blogs_and_translations(
    client: AsyncClient, db_session: AsyncSession
):
    headers = await _seed_super_admin(db_session)

    # Homepage section
    sec_res = await client.post(
        "/api/v1/admin/cms/sections",
        headers=headers,
        json={
            "section_key": "hero_featured",
            "title": "Top Bangladesh Destinations",
            "title_bn": "বাংলাদেশের সেরা গন্তব্যসমূহ",
            "sort_order": 1,
            "is_visible": True,
        },
    )
    assert sec_res.status_code == 201, sec_res.text

    # Page create & update (version increments)
    pg_res = await client.post(
        "/api/v1/admin/cms/pages",
        headers=headers,
        json={
            "slug": "about-shopnojatra",
            "title": "About ShopnoJatra",
            "seo_title": "ShopnoJatra — Travel Bangladesh",
            "body_markdown": "# Welcome to ShopnoJatra",
        },
    )
    assert pg_res.status_code == 201
    pg_id = pg_res.json()["data"]["id"]

    pg_upd = await client.patch(
        f"/api/v1/admin/cms/pages/{pg_id}",
        headers=headers,
        json={"title": "About Us (Updated)"},
    )
    assert pg_upd.status_code == 200
    assert pg_upd.json()["data"]["version"] == 2

    # Blog & Translation
    blog_res = await client.post(
        "/api/v1/admin/cms/blogs",
        headers=headers,
        json={
            "slug": "saint-martin-coral-guide",
            "title": "Saint Martin Travel Guide",
            "content": "Ferry schedules and eco rules.",
        },
    )
    assert blog_res.status_code == 201

    tr_res = await client.post(
        "/api/v1/admin/cms/translations",
        headers=headers,
        json={
            "locale": "bn",
            "namespace": "home",
            "key": "hero.cta",
            "value": "এখনই বুক করুন",
        },
    )
    assert tr_res.status_code == 201

    logs = (
        await db_session.execute(
            select(AdminAuditLog).where(AdminAuditLog.module == "cms")
        )
    ).scalars().all()
    assert len(logs) >= 4
