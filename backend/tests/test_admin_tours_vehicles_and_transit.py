"""
Comprehensive Integration Tests for:
1. Admin Tour Management (/api/v1/admin/tours/*)
   - CRUD, Duplicate, Publish, Itinerary Builder, Departures (capacity/booked/waitlist),
     Pricing Tiers, Inclusions/Exclusions, Participants & Guide/Vehicle Assignment,
     ReportLab Itinerary PDF, and Tour Analytics
2. Admin Vehicle Fleet & Drivers (/api/v1/admin/vehicles/*, /api/v1/admin/drivers/*)
   - Vehicles (car..motorcycle) & Drivers CRUD + License Expiry Alerts
   - Compliance Documents + Expiry Alerts
   - Schedule Availability Conflict Detection (409 Conflict)
   - Charter Bookings (airport/city/intercity/rental + driver assign + conflict block)
   - Pricing Matrix, Maintenance/Downtime Logs, Live GPS Telemetry + Geofence/SOS Alerts
3. Transit Security Fix (/api/v1/transit/railway/sync & /intercity/sync require Admin RBAC)
"""

import os
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import AsyncGenerator

os.environ.setdefault("ENVIRONMENT", "testing")
os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SECRET_KEY", secrets.token_hex(32))
os.environ.setdefault("SUPABASE_JWT_SECRET", "test-secret-key-with-at-least-32-characters")

import jwt
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import get_db
from app.api.v1.endpoints.admin_tours import router as admin_tours_router
from app.api.v1.endpoints.admin_vehicles import (
    drivers_router as admin_drivers_router,
    router as admin_vehicles_router,
)
from app.api.v1.endpoints.transit import router as transit_router
from app.core.config import settings
from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.models.admin_ops import AdminAuditLog
from app.models.booking import Booking, BookingItem, BookingPassenger
from app.models.marketplace import ProviderProfileModel
from app.models.user import AdminUser

_test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSessionLocal = async_sessionmaker(
    bind=_test_engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def make_test_jwt(user_id: uuid.UUID, email: str = "admin@shopnojatra.com", role: str = "user") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iss": settings.expected_jwt_issuer,
        "aud": settings.SUPABASE_JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
        "app_metadata": {"role": role},
        "user_metadata": {"full_name": "Test Admin"},
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    tables = [
        t
        for t in Base.metadata.sorted_tables
        if t.name not in ("promo_codes", "marketing_campaigns", "coupon_redemptions", "settlement_records")
    ]
    async with _test_engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))
    try:
        async with _TestSessionLocal() as session:
            yield session
            await session.rollback()
    finally:
        async with _test_engine.begin() as conn:
            await conn.run_sync(lambda sync_conn: Base.metadata.drop_all(sync_conn, tables=list(reversed(tables))))


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(admin_tours_router, prefix=settings.API_V1_PREFIX)
    test_app.include_router(admin_vehicles_router, prefix=settings.API_V1_PREFIX)
    test_app.include_router(admin_drivers_router, prefix=settings.API_V1_PREFIX)
    test_app.include_router(transit_router, prefix=settings.API_V1_PREFIX)

    async def override_get_db():
        yield db_session

    test_app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as ac:
        yield ac
    test_app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_admin_tours_full_lifecycle_pdf_and_assignment(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_uid = uuid.uuid4()
    admin_token = make_test_jwt(admin_uid, email="tour-admin@shopnojatra.com")
    traveler_token = make_test_jwt(uuid.uuid4(), email="user@shopnojatra.com")

    db_session.add(
        AdminUser(
            id=uuid.uuid4(),
            user_id=admin_uid,
            role="tour_admin",
            status="active",
            permissions={},
        )
    )
    guide = ProviderProfileModel(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        provider_category="local_guide",
        full_name="Ariful Islam",
        phone="01711334455",
        primary_destination="Sajek",
        verification_status="verified",
        is_available=True,
    )
    db_session.add(guide)
    await db_session.commit()

    # RBAC check
    denied = await client.get("/api/v1/admin/tours", headers={"Authorization": f"Bearer {traveler_token}"})
    assert denied.status_code == 403

    # 1. Create enriched Tour Package
    create_resp = await client.post(
        "/api/v1/admin/tours",
        json={
            "title": "Sajek Clouds Expedition",
            "category": "hill_tracks",
            "destination": "Sajek Valley",
            "duration_days": 3,
            "duration_nights": 2,
            "base_price_bdt": 8500,
            "min_group_size": 2,
            "max_group_size": 24,
            "meeting_point": "Arambagh Terminal, Dhaka",
            "highlights": ["Konglak Hill", "Helipad Sunset"],
            "pricing_tiers": [
                {"tier_type": "adult", "label": "Adult", "price_bdt": 8500, "min_pax": 1, "is_active": True},
                {"tier_type": "child", "label": "Child", "price_bdt": 5500, "min_pax": 1, "is_active": True},
                {"tier_type": "single_supplement", "label": "Single Room", "price_bdt": 2500, "min_pax": 1, "is_active": True},
            ],
            "inclusions_exclusions": [
                {"item_type": "inclusion", "category": "transport", "title": "Chander Gari 4x4", "sort_order": 1},
                {"item_type": "exclusion", "category": "personal", "title": "Tips", "sort_order": 2},
            ],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert create_resp.status_code == 201, create_resp.text
    tour_id = create_resp.json()["data"]["id"]
    assert len(create_resp.json()["data"]["pricing_tiers"]) == 3
    assert len(create_resp.json()["data"]["inclusions_exclusions"]) == 2

    # 2. Save Day-by-Day Itinerary + Coordinates
    itin_resp = await client.post(
        f"/api/v1/admin/tours/{tour_id}/itinerary",
        json={
            "replace_existing": True,
            "days": [
                {
                    "day_number": 1,
                    "title": "Khagrachhari to Sajek Ruilui Para",
                    "description": "4x4 ascent to Ruilui Para.",
                    "meals": ["Breakfast", "Lunch", "Dinner"],
                    "location_name": "Ruilui Para",
                    "latitude": 23.3818,
                    "longitude": 92.2939,
                },
                {
                    "day_number": 2,
                    "title": "Konglak Hill Trek",
                    "description": "Sunrise above the cloud sea.",
                    "meals": ["Breakfast", "Dinner"],
                    "location_name": "Konglak Hill",
                    "latitude": 23.3905,
                    "longitude": 92.2975,
                },
            ],
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert itin_resp.status_code == 200, itin_resp.text
    assert len(itin_resp.json()["data"]) == 2

    # 3. Add Departure (capacity, booked, waitlist)
    dep_resp = await client.post(
        f"/api/v1/admin/tours/{tour_id}/departures",
        json={
            "departure_date": (date.today() + timedelta(days=15)).isoformat(),
            "return_date": (date.today() + timedelta(days=18)).isoformat(),
            "seat_capacity": 20,
            "booked_seats": 16,
            "waitlist_count": 2,
            "status": "open",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dep_resp.status_code == 201, dep_resp.text
    assert dep_resp.json()["data"]["available_seats"] == 4

    # 4. Publish & Duplicate
    pub_resp = await client.patch(
        f"/api/v1/admin/tours/{tour_id}/publish",
        json={"is_published": True},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert pub_resp.status_code == 200
    assert pub_resp.json()["data"]["is_published"] is True

    dup_resp = await client.post(
        f"/api/v1/admin/tours/{tour_id}/duplicate",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert dup_resp.status_code == 201
    dup_id = dup_resp.json()["data"]["id"]
    assert "(Copy)" in dup_resp.json()["data"]["title"]
    assert dup_resp.json()["data"]["is_published"] is False

    # 5. Download Real Itinerary PDF
    pdf_resp = await client.get(
        f"/api/v1/admin/tours/{tour_id}/itinerary.pdf",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"].startswith("application/pdf")
    assert pdf_resp.content[:4] == b"%PDF"

    # 6. Participants + Booking Resource Assignment (Guide + Vehicle)
    booking_id = uuid.uuid4()
    vehicle_uuid = uuid.uuid4()
    db_session.add(
        Booking(
            id=booking_id,
            booking_reference="SJ-TR-8801",
            user_id=uuid.uuid4(),
            product_type="tour",
            destination_city="Sajek Valley",
            number_of_guests=2,
            total_price=Decimal("17000.00"),
            final_price=Decimal("17000.00"),
            status="confirmed",
            currency="BDT",
            booking_metadata={"tour_id": tour_id},
        )
    )
    await db_session.flush()
    db_session.add(
        BookingItem(
            booking_id=booking_id,
            product_id=uuid.UUID(tour_id),
            product_type="tour",
            product_name="Sajek Clouds Expedition",
            quantity=2,
            unit_price=Decimal("8500.00"),
            line_total=Decimal("17000.00"),
        )
    )
    db_session.add(
        BookingPassenger(
            booking_id=booking_id,
            passenger_type="adult",
            first_name="Nadia",
            last_name="Rahman",
            phone="01811223344",
        )
    )
    await db_session.commit()

    part_resp = await client.get(
        f"/api/v1/admin/tours/{tour_id}/participants",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert part_resp.status_code == 200
    assert len(part_resp.json()["data"]["bookings"]) == 1
    assert len(part_resp.json()["data"]["participants"]) == 1

    assign_resp = await client.post(
        f"/api/v1/admin/tours/bookings/{booking_id}/assign",
        json={"guide_id": str(guide.id), "vehicle_id": str(vehicle_uuid), "note": "Lead hill guide"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["data"]["assigned_guide_id"] == str(guide.id)
    assert assign_resp.json()["data"]["assigned_vehicle_id"] == str(vehicle_uuid)

    # 7. Tour Analytics & Delete Copy
    ana_resp = await client.get(
        "/api/v1/admin/tours/analytics",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ana_resp.status_code == 200
    ana = ana_resp.json()["data"]
    assert ana["total_tours"] == 2
    assert ana["published_tours"] == 1
    assert ana["total_booked_seats"] == 16
    assert ana["total_waitlist"] == 2

    del_resp = await client.delete(
        f"/api/v1/admin/tours/{dup_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert del_resp.status_code == 200


@pytest.mark.asyncio
async def test_admin_vehicles_fleet_conflicts_telemetry_and_transit_auth(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_uid = uuid.uuid4()
    admin_token = make_test_jwt(admin_uid, email="fleet@shopnojatra.com")
    traveler_token = make_test_jwt(uuid.uuid4(), email="user@shopnojatra.com")

    db_session.add(
        AdminUser(
            id=uuid.uuid4(),
            user_id=admin_uid,
            role="ops_admin",
            status="active",
            permissions={},
        )
    )
    await db_session.commit()

    # 1. Transit security fix verification
    for path in ("/api/v1/transit/railway/sync", "/api/v1/transit/intercity/sync"):
        no_auth = await client.post(path)
        assert no_auth.status_code in (401, 403)
        user_denied = await client.post(path, headers={"Authorization": f"Bearer {traveler_token}"})
        assert user_denied.status_code == 403
        admin_ok = await client.post(path, headers={"Authorization": f"Bearer {admin_token}"})
        assert admin_ok.status_code == 200, admin_ok.text

    # 2. Onboard Driver with Expiring License Alert
    drv_resp = await client.post(
        "/api/v1/admin/drivers",
        json={
            "full_name": "Sohel Rana",
            "phone": "01755667788",
            "license_number": "DL-BD-889012",
            "license_expiry": (date.today() + timedelta(days=10)).isoformat(),
            "home_city": "Dhaka",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert drv_resp.status_code == 201, drv_resp.text
    driver_id = drv_resp.json()["data"]["id"]
    assert drv_resp.json()["data"]["license_alert"] == "expiring_soon"

    # 3. Create Fleet Vehicle (SUV, 7 seats)
    veh_resp = await client.post(
        "/api/v1/admin/vehicles",
        json={
            "driver_id": driver_id,
            "vehicle_type": "suv",
            "make_model": "Toyota Prado TX",
            "registration_number": "REG-DHK-5501",
            "plate_number": "DHAKA-METRO-GHA-15-5501",
            "seat_capacity": 7,
            "home_hub": "Dhaka",
            "base_daily_rate_bdt": 8000,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert veh_resp.status_code == 201, veh_resp.text
    vehicle_id = veh_resp.json()["data"]["id"]

    # 4. Upload Vehicle Document (expired route_permit alert)
    doc_resp = await client.post(
        f"/api/v1/admin/vehicles/{vehicle_id}/documents",
        json={
            "document_type": "route_permit",
            "document_number": "RP-99812",
            "expiry_date": (date.today() - timedelta(days=2)).isoformat(),
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert doc_resp.status_code == 201
    assert doc_resp.json()["data"]["alert_level"] == "expired"

    docs_list = await client.get(
        f"/api/v1/admin/vehicles/{vehicle_id}/documents",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert docs_list.status_code == 200
    assert len(docs_list.json()["data"]["expiry_alerts"]) == 1

    # 5. Pricing Matrix Upsert
    price_put = await client.put(
        "/api/v1/admin/vehicles/pricing",
        json={
            "rules": [
                {
                    "vehicle_type": "suv",
                    "service_mode": "airport",
                    "base_fare_bdt": 1500,
                    "per_km_bdt": 45,
                    "per_hour_bdt": 500,
                    "daily_rate_bdt": 8000,
                    "airport_surcharge_bdt": 300,
                    "night_multiplier": 1.25,
                    "is_active": True,
                }
            ]
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert price_put.status_code == 200

    # 6. Create Charter Booking + Verify Conflict Detection (409)
    t_start = datetime.now(timezone.utc) + timedelta(days=2)
    t_end = t_start + timedelta(hours=6)
    bk_resp = await client.post(
        "/api/v1/admin/vehicles/bookings",
        json={
            "vehicle_id": vehicle_id,
            "driver_id": driver_id,
            "service_mode": "airport",
            "customer_name": "Farhana Kabir",
            "customer_phone": "01911223344",
            "pickup_location": "Hazrat Shahjalal Airport",
            "dropoff_location": "Banani",
            "pickup_at": t_start.isoformat(),
            "return_at": t_end.isoformat(),
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert bk_resp.status_code == 201, bk_resp.text

    # Overlapping availability lock or second booking must raise 409 Conflict
    overlap_slot = await client.put(
        f"/api/v1/admin/vehicles/{vehicle_id}/availability",
        json={
            "start_at": (t_start + timedelta(hours=1)).isoformat(),
            "end_at": (t_end - timedelta(hours=1)).isoformat(),
            "status": "maintenance",
            "reason": "Scheduled inspection",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert overlap_slot.status_code == 409

    # 7. Maintenance Log (sets vehicle status -> maintenance)
    maint_resp = await client.post(
        f"/api/v1/admin/vehicles/{vehicle_id}/maintenance",
        json={
            "log_type": "repair",
            "title": "AC Compressor Service",
            "cost_bdt": 6500,
            "odometer_km": 41200,
            "downtime_hours": 5.5,
            "status": "in_progress",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert maint_resp.status_code == 201
    assert maint_resp.json()["data"]["vehicle_status"] == "maintenance"

    # 8. Live GPS Telemetry Ping with Geofence Breach & SOS
    ping_resp = await client.post(
        f"/api/v1/admin/vehicles/{vehicle_id}/telemetry",
        json={
            "latitude": 21.4272,  # Cox's Bazar (> 300km from Dhaka hub -> breaches 65km geofence)
            "longitude": 92.0058,
            "speed_kmh": 78.5,
            "heading": 140.0,
            "sos_triggered": True,
            "geofence_radius_km": 65.0,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ping_resp.status_code == 200
    assert ping_resp.json()["data"]["geofence_alert"] is True
    assert ping_resp.json()["data"]["sos_active"] is True

    live_resp = await client.get(
        "/api/v1/admin/vehicles/live-telemetry",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert live_resp.status_code == 200
    live = live_resp.json()["data"]
    assert len(live["sos_alerts"]) == 1
    assert len(live["geofence_alerts"]) == 1
    assert len(live["vehicles"][0]["route_history"]) == 1

    audits = (await db_session.execute(select(AdminAuditLog))).scalars().all()
    assert len(audits) >= 4
