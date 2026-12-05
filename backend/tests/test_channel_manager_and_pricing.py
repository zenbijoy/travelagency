"""
Test suite for Hotel Channel Manager & AI Dynamic Pricing API (/api/v1/channel-manager/...).
Covers:
1. OTA channel connection upsert, listing, toggle-sync, credential redaction, and overview health.
2. Room unit mapping & atomic double-booking lock acquisition / conflict detection.
3. AI Dynamic Pricing rules, recommendations, and one-click rate application.
4. Security & Zero-Trust Authorization regression suite across ALL 22 routes:
   - Unauthenticated requests -> 401
   - Authenticated unauthorized users (traveler / unrelated agency) -> 403
   - Cross-hotel access & cross-hotel resource IDORs -> 403
   - Valid authorized hotel member & admin -> allowed
   - Invalid hotel ID -> safe 404 / 422 error
   - Token-authenticated iCal feed -> 200 for valid active token, 404 for invalid/inactive token
"""

from datetime import date, timedelta
from decimal import Decimal
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hotel import Hotel, HotelRoom
from app.models.hotel_channel_manager import (
    HotelAiPricingRule,
    HotelIcalFeed,
    HotelOtaConnection,
)
from app.models.hotel_pms import HotelRoomUnit
from app.models.user import AdminUser, Agency, HotelStaff
from tests.conftest import make_test_jwt


@pytest.fixture
async def setup_channel_hotel(db_session: AsyncSession):
    """Seed two isolated hotels, staff members, an outsider, an agency user, and an admin."""
    staff_a_id = uuid.uuid4()
    staff_b_id = uuid.uuid4()
    outsider_id = uuid.uuid4()
    agency_user_id = uuid.uuid4()
    admin_id = uuid.uuid4()

    db_session.add(
        AdminUser(
            id=admin_id,
            user_id=admin_id,
            role="super_admin",
            status="active",
        )
    )

    agency = Agency(
        owner_user_id=agency_user_id,
        name="Dhaka Travel Partners",
        slug=f"dhaka-agency-{uuid.uuid4().hex[:6]}",
        email="ops@dhakapartners.com",
        status="active",
    )
    db_session.add(agency)

    hotel_a = Hotel(
        name="Sylhet Tea Valley Resort",
        slug=f"sylhet-tea-{uuid.uuid4().hex[:6]}",
        city="Sylhet",
        country="Bangladesh",
        star_rating=4,
    )
    hotel_b = Hotel(
        name="Cox's Bazar Coral Palace",
        slug=f"coxs-coral-{uuid.uuid4().hex[:6]}",
        city="Cox's Bazar",
        country="Bangladesh",
        star_rating=5,
    )
    db_session.add_all([hotel_a, hotel_b])
    await db_session.flush()

    room_type_a = HotelRoom(
        hotel_id=hotel_a.id,
        name="Hilltop Suite",
        room_type="suite",
        max_occupancy=3,
        bed_type="King",
        base_price_per_night=Decimal("5000.00"),
        currency="BDT",
    )
    room_type_b = HotelRoom(
        hotel_id=hotel_b.id,
        name="Ocean Suite",
        room_type="suite",
        max_occupancy=2,
        bed_type="King",
        base_price_per_night=Decimal("8000.00"),
        currency="BDT",
    )
    db_session.add_all([room_type_a, room_type_b])
    await db_session.flush()

    room_unit_a = HotelRoomUnit(
        hotel_id=hotel_a.id,
        room_type_id=room_type_a.id,
        room_number="301",
        floor_number=3,
        housekeeping_status="clean",
        occupancy_status="vacant",
    )
    room_unit_b = HotelRoomUnit(
        hotel_id=hotel_b.id,
        room_type_id=room_type_b.id,
        room_number="501",
        floor_number=5,
        housekeeping_status="clean",
        occupancy_status="vacant",
    )
    db_session.add_all([room_unit_a, room_unit_b])

    db_session.add_all([
        HotelStaff(hotel_id=hotel_a.id, user_id=staff_a_id, role="hotel_admin", status="active"),
        HotelStaff(hotel_id=hotel_b.id, user_id=staff_b_id, role="hotel_admin", status="active"),
    ])

    conn_a = HotelOtaConnection(
        hotel_id=hotel_a.id,
        provider="booking_com",
        external_hotel_id="BDC-A-100",
        status="active",
        config={"api_key": "super-secret-ota-key", "property_code": "SYL100"},
    )
    conn_b = HotelOtaConnection(
        hotel_id=hotel_b.id,
        provider="airbnb",
        external_hotel_id="ABNB-B-200",
        status="active",
        config={"api_secret": "other-hotel-secret", "listing_group": "CXB200"},
    )
    db_session.add_all([conn_a, conn_b])

    rule_a = HotelAiPricingRule(
        hotel_id=hotel_a.id,
        room_type_id=room_type_a.id,
        rule_name="Tea Season Surge",
        rule_category="seasonal",
        multiplier=Decimal("1.150"),
        is_active=True,
    )
    rule_b = HotelAiPricingRule(
        hotel_id=hotel_b.id,
        room_type_id=room_type_b.id,
        rule_name="Beach Peak Surge",
        rule_category="seasonal",
        multiplier=Decimal("1.250"),
        is_active=True,
    )
    db_session.add_all([rule_a, rule_b])

    ical_a = HotelIcalFeed(
        hotel_id=hotel_a.id,
        room_unit_id=room_unit_a.id,
        feed_token="valid_secure_ical_feed_token_hotel_a_0001",
        feed_direction="export",
        channel_name="booking_com",
        is_active=True,
    )
    ical_inactive = HotelIcalFeed(
        hotel_id=hotel_a.id,
        room_unit_id=room_unit_a.id,
        feed_token="revoked_secure_ical_feed_token_hotel_a_0002",
        feed_direction="export",
        channel_name="airbnb",
        is_active=False,
    )
    db_session.add_all([ical_a, ical_inactive])
    await db_session.commit()

    return {
        "hotel": hotel_a,
        "room_type": room_type_a,
        "room_unit": room_unit_a,
        "conn_a": conn_a,
        "rule_a": rule_a,
        "ical_a": ical_a,
        "ical_inactive": ical_inactive,
        "hotel_b": hotel_b,
        "room_type_b": room_type_b,
        "room_unit_b": room_unit_b,
        "conn_b": conn_b,
        "rule_b": rule_b,
        "staff_a_headers": {"Authorization": f"Bearer {make_test_jwt(staff_a_id, email='staffa@hotel.com')}"},
        "staff_b_headers": {"Authorization": f"Bearer {make_test_jwt(staff_b_id, email='staffb@hotel.com')}"},
        "outsider_headers": {"Authorization": f"Bearer {make_test_jwt(outsider_id, email='outsider@travel.com')}"},
        "agency_headers": {"Authorization": f"Bearer {make_test_jwt(agency_user_id, email='ops@dhakapartners.com')}"},
        "admin_headers": {"Authorization": f"Bearer {make_test_jwt(admin_id, email='admin@shopnojatra.com', role='admin')}"},
    }


@pytest.mark.asyncio
async def test_ota_channel_lifecycle_and_credential_redaction(
    client: AsyncClient, setup_channel_hotel
):
    hotel_id = setup_channel_hotel["hotel"].id
    headers = setup_channel_hotel["staff_a_headers"]

    # Upsert Booking.com channel with sensitive config credentials
    resp = await client.post(
        f"/api/v1/channel-manager/{hotel_id}/channels",
        headers=headers,
        json={
            "provider": "booking_com",
            "external_hotel_id": "BDC-SYL-991",
            "status": "active",
            "auto_sync_enabled": True,
            "sync_interval_minutes": 5,
            "sync_direction": "two_way",
            "config": {
                "api_key": "raw-ota-api-key-991",
                "client_secret": "raw-ota-secret-991",
                "property_code": "SYL-991",
            },
        },
    )
    assert resp.status_code == 200
    channel = resp.json()
    assert channel["provider"] == "booking_com"
    assert channel["auto_sync_enabled"] is True
    # Credentials must never leak in API responses
    assert channel["config"]["api_key"] == "***REDACTED***"
    assert channel["config"]["client_secret"] == "***REDACTED***"
    assert channel["config"]["property_code"] == "SYL-991"

    # List channels also redacts credentials
    list_resp = await client.get(
        f"/api/v1/channel-manager/{hotel_id}/channels",
        headers=headers,
    )
    assert list_resp.status_code == 200
    for item in list_resp.json():
        for k, v in item.get("config", {}).items():
            if "key" in k or "secret" in k:
                assert v == "***REDACTED***"

    # Toggle sync
    toggle_resp = await client.patch(
        f"/api/v1/channel-manager/{hotel_id}/channels/{channel['id']}/toggle-sync",
        headers=headers,
    )
    assert toggle_resp.status_code == 200
    assert toggle_resp.json()["auto_sync_enabled"] is False

    # Overview health
    overview_resp = await client.get(
        f"/api/v1/channel-manager/{hotel_id}/overview",
        headers=headers,
    )
    assert overview_resp.status_code == 200
    overview = overview_resp.json()
    assert overview["hotel_id"] == str(hotel_id)
    assert overview["total_channels_connected"] >= 1


@pytest.mark.asyncio
async def test_double_booking_lock_and_conflict_detection(
    client: AsyncClient, setup_channel_hotel
):
    hotel_id = setup_channel_hotel["hotel"].id
    room_unit_id = setup_channel_hotel["room_unit"].id
    headers = setup_channel_hotel["staff_a_headers"]

    check_in = date.today() + timedelta(days=5)
    check_out = check_in + timedelta(days=2)

    # Initially available
    avail_resp = await client.post(
        f"/api/v1/channel-manager/{hotel_id}/check-conflict",
        headers=headers,
        json={
            "room_unit_id": str(room_unit_id),
            "check_in_date": check_in.isoformat(),
            "check_out_date": check_out.isoformat(),
            "requesting_channel": "airbnb",
        },
    )
    assert avail_resp.status_code == 200
    assert avail_resp.json()["is_available"] is True

    # Acquire lock from Booking.com
    lock_resp = await client.post(
        f"/api/v1/channel-manager/{hotel_id}/acquire-lock",
        headers=headers,
        json={
            "room_unit_id": str(room_unit_id),
            "check_in_date": check_in.isoformat(),
            "check_out_date": check_out.isoformat(),
            "locked_by_channel": "booking_com",
            "external_booking_ref": "BDC-RES-1001",
            "guest_name": "Tariq Rahman",
            "total_amount_bdt": "10000.00",
        },
    )
    assert lock_resp.status_code == 201
    assert lock_resp.json()["lock_status"] == "active"

    # Overlapping check from Airbnb must detect conflict
    conflict_resp = await client.post(
        f"/api/v1/channel-manager/{hotel_id}/check-conflict",
        headers=headers,
        json={
            "room_unit_id": str(room_unit_id),
            "check_in_date": check_in.isoformat(),
            "check_out_date": check_out.isoformat(),
            "requesting_channel": "airbnb",
        },
    )
    assert conflict_resp.status_code == 200
    conflict = conflict_resp.json()
    assert conflict["is_available"] is False
    assert conflict["conflicting_channel"] == "booking_com"


@pytest.mark.asyncio
async def test_ai_dynamic_pricing_recommendations_and_apply(
    client: AsyncClient, setup_channel_hotel
):
    hotel_id = setup_channel_hotel["hotel"].id
    room_type_id = setup_channel_hotel["room_type"].id
    headers = setup_channel_hotel["staff_a_headers"]

    # Create a pricing rule
    rule_resp = await client.post(
        f"/api/v1/channel-manager/{hotel_id}/dynamic-pricing/rules",
        headers=headers,
        json={
            "room_type_id": str(room_type_id),
            "rule_name": "Eid Surge",
            "rule_category": "eid_holiday",
            "multiplier": "1.250",
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=10)).isoformat(),
            "auto_apply": True,
            "auto_sync_channels": True,
            "is_active": True,
        },
    )
    assert rule_resp.status_code == 201
    assert rule_resp.json()["rule_name"] == "Eid Surge"

    # Fetch 7-day recommendations
    rec_resp = await client.get(
        f"/api/v1/channel-manager/{hotel_id}/dynamic-pricing/recommendations?days=7",
        headers=headers,
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()
    assert len(rec_data["recommendations"]) == 7

    # Apply rates for the first two recommended dates
    target_dates = [r["stay_date"] for r in rec_data["recommendations"][:2]]
    apply_resp = await client.post(
        f"/api/v1/channel-manager/{hotel_id}/dynamic-pricing/apply",
        headers=headers,
        json={
            "stay_dates": target_dates,
            "room_type_id": str(room_type_id),
            "broadcast_to_channels": True,
        },
    )
    assert apply_resp.status_code == 200
    assert apply_resp.json()["success"] is True
    assert apply_resp.json()["applied_dates_count"] == 2


@pytest.mark.asyncio
async def test_all_21_management_routes_enforce_auth_and_hotel_isolation(
    client: AsyncClient, setup_channel_hotel
):
    """
    Exhaustive route-by-route regression test across all 21 management routes:
    1. Unauthenticated -> 401
    2. Authenticated outsider -> 403
    3. Authenticated agency user without hotel staff membership -> 403
    4. Cross-hotel staff (Hotel B accessing Hotel A) -> 403
    5. Authorized Hotel A staff -> allowed (200/201)
    6. Active platform Admin -> allowed (200/201)
    7. Invalid hotel UUID -> safe 404 (or 422 for malformed UUID)
    """
    hotel_id = setup_channel_hotel["hotel"].id
    conn_a_id = setup_channel_hotel["conn_a"].id
    room_unit_a_id = setup_channel_hotel["room_unit"].id
    room_type_a_id = setup_channel_hotel["room_type"].id
    rule_a_id = setup_channel_hotel["rule_a"].id
    check_in = (date.today() + timedelta(days=15)).isoformat()
    check_out = (date.today() + timedelta(days=17)).isoformat()

    routes = [
        ("GET", f"/api/v1/channel-manager/{hotel_id}/overview", None),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/channels", None),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/channels", {
            "provider": "airbnb",
            "external_hotel_id": "ABNB-SYL-01",
            "status": "active",
        }),
        ("PATCH", f"/api/v1/channel-manager/{hotel_id}/channels/{conn_a_id}/toggle-sync", None),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/sync", None),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/mappings", None),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/mappings", {
            "connection_id": str(conn_a_id),
            "room_unit_id": str(room_unit_a_id),
            "room_type_id": str(room_type_a_id),
            "channel_room_id": "EXT-301",
        }),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/check-conflict", {
            "room_unit_id": str(room_unit_a_id),
            "check_in_date": check_in,
            "check_out_date": check_out,
            "requesting_channel": "booking_com",
        }),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/acquire-lock", {
            "room_unit_id": str(room_unit_a_id),
            "check_in_date": check_in,
            "check_out_date": check_out,
            "locked_by_channel": "booking_com",
            "external_booking_ref": "BDC-AUTH-01",
        }),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/locks", None),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/simulate-booking", {
            "room_number": "301",
            "origin_channel": "airbnb",
            "guest_name": "Authorized Sim Guest",
            "nights": 1,
            "check_in_date": (date.today() + timedelta(days=25)).isoformat(),
        }),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/dynamic-pricing/recommendations?days=7", None),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/dynamic-pricing/apply", {
            "stay_dates": [date.today().isoformat()],
            "broadcast_to_channels": True,
        }),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/dynamic-pricing/rules", None),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/dynamic-pricing/rules", {
            "room_type_id": str(room_type_a_id),
            "rule_name": "Weekend Yield",
            "rule_category": "long_weekend",
            "multiplier": "1.150",
        }),
        ("PATCH", f"/api/v1/channel-manager/{hotel_id}/rules/{rule_a_id}/toggle", None),
        ("PATCH", f"/api/v1/channel-manager/rules/{rule_a_id}/toggle", None),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/holidays", None),
        ("POST", f"/api/v1/channel-manager/{hotel_id}/holidays", {
            "name_bn": "বিজয় দিবস",
            "name_en": "Victory Day",
            "category": "national_holiday",
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=1)).isoformat(),
            "default_multiplier": "1.200",
        }),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/ical/feeds", None),
        ("GET", f"/api/v1/channel-manager/{hotel_id}/ical/feed-url", None),
    ]
    assert len(routes) == 21

    for method, url, payload in routes:
        # 1. Unauthenticated -> 401
        r_unauth = await client.request(method, url, json=payload)
        assert r_unauth.status_code == 401, f"{method} {url} expected 401, got {r_unauth.status_code}"

        # 2. Authenticated outsider -> 403
        r_outsider = await client.request(
            method, url, headers=setup_channel_hotel["outsider_headers"], json=payload
        )
        assert r_outsider.status_code == 403, f"{method} {url} expected 403 for outsider, got {r_outsider.status_code}"

        # 3. Authenticated unrelated agency -> 403
        r_agency = await client.request(
            method, url, headers=setup_channel_hotel["agency_headers"], json=payload
        )
        assert r_agency.status_code == 403, f"{method} {url} expected 403 for agency, got {r_agency.status_code}"

        # 4. Cross-hotel staff B -> 403
        r_cross = await client.request(
            method, url, headers=setup_channel_hotel["staff_b_headers"], json=payload
        )
        assert r_cross.status_code == 403, f"{method} {url} expected 403 for Hotel B staff, got {r_cross.status_code}"

        # 5. Valid authorized Hotel A staff -> 200/201
        r_ok = await client.request(
            method, url, headers=setup_channel_hotel["staff_a_headers"], json=payload
        )
        assert r_ok.status_code in (200, 201), f"{method} {url} expected 200/201 for staff A, got {r_ok.status_code}: {r_ok.text}"

    # 6. Admin user also allowed on management endpoints
    r_admin = await client.get(
        f"/api/v1/channel-manager/{hotel_id}/overview",
        headers=setup_channel_hotel["admin_headers"],
    )
    assert r_admin.status_code == 200

    # 7. Invalid hotel ID -> safe 404 / 422
    nonexistent_id = uuid.uuid4()
    r_missing = await client.get(
        f"/api/v1/channel-manager/{nonexistent_id}/overview",
        headers=setup_channel_hotel["staff_a_headers"],
    )
    assert r_missing.status_code == 404

    r_malformed = await client.get(
        "/api/v1/channel-manager/not-a-uuid/overview",
        headers=setup_channel_hotel["staff_a_headers"],
    )
    assert r_malformed.status_code == 422


@pytest.mark.asyncio
async def test_cross_hotel_resource_idor_prevention(
    client: AsyncClient, setup_channel_hotel
):
    """
    Prevent Staff A (authenticated for Hotel A) from referencing Hotel B's
    connections, room units, room types, or pricing rules inside Hotel A endpoints.
    """
    hotel_a_id = setup_channel_hotel["hotel"].id
    conn_a_id = setup_channel_hotel["conn_a"].id
    conn_b_id = setup_channel_hotel["conn_b"].id
    room_unit_b_id = setup_channel_hotel["room_unit_b"].id
    room_type_b_id = setup_channel_hotel["room_type_b"].id
    rule_b_id = setup_channel_hotel["rule_b"].id
    headers_a = setup_channel_hotel["staff_a_headers"]

    # Toggle Hotel B's connection via Hotel A URL -> 403
    r1 = await client.patch(
        f"/api/v1/channel-manager/{hotel_a_id}/channels/{conn_b_id}/toggle-sync",
        headers=headers_a,
    )
    assert r1.status_code == 403

    # Map using Hotel B's connection -> 403
    r2 = await client.post(
        f"/api/v1/channel-manager/{hotel_a_id}/mappings",
        headers=headers_a,
        json={
            "connection_id": str(conn_b_id),
            "channel_room_id": "HIJACK-1",
        },
    )
    assert r2.status_code == 403

    # Map using Hotel A's connection but Hotel B's room unit -> 403
    r3 = await client.post(
        f"/api/v1/channel-manager/{hotel_a_id}/mappings",
        headers=headers_a,
        json={
            "connection_id": str(conn_a_id),
            "room_unit_id": str(room_unit_b_id),
            "channel_room_id": "HIJACK-2",
        },
    )
    assert r3.status_code == 403

    # Check conflict / acquire lock on Hotel B's room unit via Hotel A URL -> 403
    r4 = await client.post(
        f"/api/v1/channel-manager/{hotel_a_id}/check-conflict",
        headers=headers_a,
        json={
            "room_unit_id": str(room_unit_b_id),
            "check_in_date": date.today().isoformat(),
            "check_out_date": (date.today() + timedelta(days=1)).isoformat(),
            "requesting_channel": "booking_com",
        },
    )
    assert r4.status_code == 403

    r5 = await client.post(
        f"/api/v1/channel-manager/{hotel_a_id}/acquire-lock",
        headers=headers_a,
        json={
            "room_unit_id": str(room_unit_b_id),
            "check_in_date": date.today().isoformat(),
            "check_out_date": (date.today() + timedelta(days=1)).isoformat(),
            "locked_by_channel": "booking_com",
            "external_booking_ref": "HIJACK-LOCK",
        },
    )
    assert r5.status_code == 403

    # Toggle Hotel B's AI pricing rule via Hotel A URL -> 403
    r6 = await client.patch(
        f"/api/v1/channel-manager/{hotel_a_id}/rules/{rule_b_id}/toggle",
        headers=headers_a,
    )
    assert r6.status_code == 403

    # Create pricing rule referencing Hotel B's room_type_id -> 403
    r7 = await client.post(
        f"/api/v1/channel-manager/{hotel_a_id}/dynamic-pricing/rules",
        headers=headers_a,
        json={
            "room_type_id": str(room_type_b_id),
            "rule_name": "Hijack Rule",
            "rule_category": "custom",
            "multiplier": "1.200",
        },
    )
    assert r7.status_code == 403

    # Request iCal feed URL for Hotel B's room unit -> 403
    r8 = await client.get(
        f"/api/v1/channel-manager/{hotel_a_id}/ical/feed-url?room_unit_id={room_unit_b_id}",
        headers=headers_a,
    )
    assert r8.status_code == 403


@pytest.mark.asyncio
async def test_public_ical_feed_route_22_token_authentication(
    client: AsyncClient, setup_channel_hotel
):
    """Route 22 (/ical/{feed_token}.ics) validates active high-entropy feed tokens."""
    valid_token = setup_channel_hotel["ical_a"].feed_token
    inactive_token = setup_channel_hotel["ical_inactive"].feed_token

    # Valid active token -> 200 text/calendar
    ok_resp = await client.get(f"/api/v1/channel-manager/ical/{valid_token}.ics")
    assert ok_resp.status_code == 200
    assert "text/calendar" in ok_resp.headers["content-type"]
    assert "BEGIN:VCALENDAR" in ok_resp.text

    # Inactive/revoked token -> 404
    revoked_resp = await client.get(f"/api/v1/channel-manager/ical/{inactive_token}.ics")
    assert revoked_resp.status_code == 404

    # Short/invalid token -> 404
    bad_resp = await client.get("/api/v1/channel-manager/ical/short.ics")
    assert bad_resp.status_code == 404
