"""Tests for Phase 1b features 8-12 and 13, 14, 17, 18, 20, 28, 36, 42, 45.

Standalone FastAPI app mounting only the new routers, in-memory SQLite,
real JWT auth (same pattern as test_corporate_groups_and_agency_analytics).
Money assertions use integer paisa.
"""

import os
import secrets
import uuid
from datetime import date, datetime, timedelta, timezone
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
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import get_db
from app.api.v1.endpoints.accessibility import router as accessibility_router
from app.api.v1.endpoints.bundles import router as bundles_router
from app.api.v1.endpoints.demand_forecast import router as demand_forecast_router
from app.api.v1.endpoints.emergency import router as emergency_router
from app.api.v1.endpoints.flash_sales import router as flash_sales_router
from app.api.v1.endpoints.fraud_detection import router as fraud_detection_router
from app.api.v1.endpoints.local_experiences import router as local_experiences_router
from app.api.v1.endpoints.localization import router as localization_router
from app.api.v1.endpoints.payment_gateways import router as payment_gateways_router
from app.api.v1.endpoints.public_reviews import router as public_reviews_router
from app.api.v1.endpoints.support_center import router as support_center_router
from app.api.v1.endpoints.voice_assistant import router as voice_assistant_router
from app.api.v1.endpoints.virtual_tours import router as virtual_tours_router
from app.api.v1.endpoints.waitlist import router as waitlist_router
from app.core.config import settings
from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.models.booking import Booking
from app.models.customer_experience import EmergencyContact
from app.models.user import AdminUser, UserProfile

_test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSessionLocal = async_sessionmaker(
    bind=_test_engine, class_=AsyncSession, autocommit=False, autoflush=False, expire_on_commit=False,
)


def make_test_jwt(user_id: uuid.UUID, email: str = "user@shopnojatra.com") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id), "email": email,
        "iss": settings.expected_jwt_issuer,
        "aud": settings.SUPABASE_JWT_AUDIENCE,
        "iat": int(now.timestamp()), "exp": int((now + timedelta(hours=1)).timestamp()),
        "app_metadata": {"role": "authenticated"},
        "user_metadata": {"full_name": "Test User"},
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    # Drop duplicate-named indexes (a column index=True plus an explicit
    # Index with the same auto name) — same guard as the corporate test.
    for tbl in Base.metadata.sorted_tables:
        seen_names = set()
        for idx in list(tbl.indexes):
            if idx.name in seen_names:
                tbl.indexes.discard(idx)
            else:
                seen_names.add(idx.name)
    tables = list(Base.metadata.sorted_tables)
    async with _test_engine.begin() as conn:
        await conn.run_sync(lambda sync_conn: Base.metadata.create_all(sync_conn, tables=tables))
    try:
        async with _TestSessionLocal() as session:
            yield session
            await session.rollback()
    finally:
        async with _test_engine.begin() as conn:
            await conn.run_sync(
                lambda sync_conn: Base.metadata.drop_all(sync_conn, tables=list(reversed(tables)))
            )


@pytest_asyncio.fixture
async def test_app_and_client(db_session: AsyncSession):
    app = FastAPI()
    register_exception_handlers(app)
    for r in (
        virtual_tours_router, public_reviews_router, emergency_router,
        voice_assistant_router, accessibility_router, bundles_router,
        flash_sales_router, demand_forecast_router, fraud_detection_router,
        support_center_router, payment_gateways_router, localization_router,
        local_experiences_router, waitlist_router,
    ):
        app.include_router(r, prefix=settings.API_V1_PREFIX)

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield app, ac
    app.dependency_overrides.clear()


async def _seed_user(db: AsyncSession, admin: bool = False):
    uid = uuid.uuid4()
    db.add(UserProfile(
        id=uid, email=("admin@shopnojatra.com" if admin else "user@shopnojatra.com"),
        display_name="Test Admin" if admin else "Test User",
        role="admin" if admin else "user",
    ))
    if admin:
        db.add(AdminUser(user_id=uid, role="super_admin", status="active", permissions={}))
    await db.commit()
    return uid, {"Authorization": f"Bearer {make_test_jwt(uid, 'admin@shopnojatra.com' if admin else 'user@shopnojatra.com')}"}


async def _seed_booking(db: AsyncSession, user_id: uuid.UUID, status="completed", payment_status="completed"):
    booking = Booking(
        user_id=user_id, booking_reference=f"SJ-{uuid.uuid4().hex[:8].upper()}",
        product_type="hotel", status=status, destination_city="Cox's Bazar",
        total_price=5000.0, final_price=5000.0, currency="BDT",
    )
    booking.payment_status = payment_status
    db.add(booking)
    await db.commit()
    await db.refresh(booking)
    return booking


async def _seed_emergency_contacts(db: AsyncSession):
    db.add(EmergencyContact(
        country_code="BD", country_name_en="Bangladesh", country_name_bn="বাংলাদেশ",
        service="general", number="999", source_name="Bangladesh National Emergency Service",
        source_url="https://www.thedailystar.net/country/bangladesh-emergency-call-service-helpline-dial-999-1503907",
        verified_at=date(2026, 12, 8), is_active=True,
    ))
    await db.commit()


# ---------------------------------------------------------------- F8
@pytest.mark.asyncio
async def test_virtual_tour_moderation_flow(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    _, admin_h = await _seed_user(db_session, admin=True)
    payload = {
        "entity_type": "hotel", "entity_name": "Sea View Resort",
        "media_type": "pano_360", "cdn_url": "https://cdn.example/sample-pano.jpg",
        "is_sample": True, "title_bn": "নমুনা ৩৬০ ভিউ",
    }
    res = await client.post("/api/v1/virtual-tours", json=payload, headers=user_h)
    assert res.status_code == 201, res.text
    media_id = res.json()["data"]["id"]
    assert res.json()["data"]["moderation_status"] == "pending"
    # Not public before approval.
    listed = await client.get("/api/v1/virtual-tours", params={"entity_type": "hotel"})
    assert listed.json()["data"] == []
    mod = await client.post(f"/api/v1/virtual-tours/{media_id}/moderate",
                            json={"action": "approve"}, headers=admin_h)
    assert mod.status_code == 200, mod.text
    listed = await client.get("/api/v1/virtual-tours", params={"entity_type": "hotel"})
    assert len(listed.json()["data"]) == 1
    assert listed.json()["data"][0]["is_sample"] is True  # sample flag survives moderation


# ---------------------------------------------------------------- F9
@pytest.mark.asyncio
async def test_review_verified_booking_only(test_app_and_client, db_session):
    _, client = test_app_and_client
    user_id, user_h = await _seed_user(db_session)
    completed = await _seed_booking(db_session, user_id, "completed", "completed")
    draft = await _seed_booking(db_session, user_id, "draft", "pending")
    base = {"entity_type": "hotel", "entity_name": "Sea View Resort", "rating": 5,
            "content": "দারুণ অভিজ্ঞতা ছিল।"}
    r1 = await client.post("/api/v1/reviews", json={**base, "booking_id": str(completed.id)}, headers=user_h)
    assert r1.status_code == 201, r1.text
    assert r1.json()["data"]["is_verified_booking"] is True
    r2 = await client.post("/api/v1/reviews", json={**base, "booking_id": str(draft.id)}, headers=user_h)
    assert r2.status_code == 201, r2.text
    assert r2.json()["data"]["is_verified_booking"] is False  # draft booking != verified
    # Client cannot force the verified flag: no such field is accepted.
    r3 = await client.post("/api/v1/reviews",
                           json={**base, "booking_id": str(draft.id), "is_verified_booking": True},
                           headers=user_h)
    assert r3.status_code in (201, 422)
    if r3.status_code == 201:
        assert r3.json()["data"]["is_verified_booking"] is False


@pytest.mark.asyncio
async def test_travel_story_verified(test_app_and_client, db_session):
    _, client = test_app_and_client
    user_id, user_h = await _seed_user(db_session)
    booking = await _seed_booking(db_session, user_id, "completed", "completed")
    res = await client.post("/api/v1/reviews/stories", json={
        "title": "সাজেক ভ্রমণ", "content": "মেঘের উপরে একদিন।",
        "destination": "Sajek", "booking_id": str(booking.id),
    }, headers=user_h)
    assert res.status_code == 201, res.text
    assert res.json()["data"]["is_verified_booking"] is True
    assert res.json()["data"]["status"] == "pending"


# ---------------------------------------------------------------- F10
@pytest.mark.asyncio
async def test_emergency_contacts_and_sos(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    await _seed_emergency_contacts(db_session)
    bd = await client.get("/api/v1/emergency/contacts/BD")
    assert bd.status_code == 200
    assert bd.json()["data"]["verified"] is True
    assert any(c["number"] == "999" for c in bd.json()["data"]["contacts"])
    assert bd.json()["data"]["contacts"][0]["verified_at"] == "2026-12-08"
    # Unknown country: honest "not verified", never an invented number.
    xx = await client.get("/api/v1/emergency/contacts/XX")
    assert xx.json()["data"]["verified"] is False
    assert xx.json()["data"]["contacts"] == []
    sos = await client.post("/api/v1/emergency/sos",
                            json={"country_code": "BD", "notes": "Need help"}, headers=user_h)
    assert sos.status_code == 201, sos.text
    assert sos.json()["data"]["call_now"] == "999"
    assert sos.json()["data"]["status"] == "active"


# ---------------------------------------------------------------- F11
@pytest.mark.asyncio
async def test_voice_assistant_intents_and_approval_gate(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    search = await client.post("/api/v1/voice/command",
                               json={"transcript": "ঢাকা থেকে কক্সবাজার ফ্লাইট খুঁজুন", "language": "bn"},
                               headers=user_h)
    assert search.status_code == 201, search.text
    data = search.json()["data"]
    assert data["intent"] == "search_flights"
    assert data["approval_status"] == "not_required"
    assert data["response_text_bn"]
    # Sensitive intent stays pending until approved.
    book = await client.post("/api/v1/voice/command",
                             json={"transcript": "ফ্লাইট বুক করতে চাই", "language": "bn"},
                             headers=user_h)
    assert book.status_code == 201, book.text
    assert book.json()["data"]["intent"] == "book_flight"
    assert book.json()["data"]["requires_approval"] is True
    assert book.json()["data"]["approval_status"] == "pending_approval"
    sid = book.json()["data"]["id"]
    ok = await client.post(f"/api/v1/voice/{sid}/approve", json={"approve": True}, headers=user_h)
    assert ok.status_code == 200, ok.text
    assert ok.json()["data"]["approval_status"] == "approved"


# ---------------------------------------------------------------- F12
@pytest.mark.asyncio
async def test_accessibility_verified_vs_unverified(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    _, admin_h = await _seed_user(db_session, admin=True)
    res = await client.post("/api/v1/accessibility", json={
        "entity_type": "hotel", "entity_name": "Sea View Resort",
        "wheelchair_accessible": True, "child_friendly": True,
    }, headers=user_h)
    assert res.status_code == 201, res.text
    assert res.json()["data"]["verification_status"] == "unverified"
    pid = res.json()["data"]["id"]
    ver = await client.post(f"/api/v1/accessibility/{pid}/verify",
                            json={"verification_source": "On-site check by ShopnoJatra staff, Dec 2026"},
                            headers=admin_h)
    assert ver.status_code == 200, ver.text
    assert ver.json()["data"]["verification_status"] == "verified"
    listed = await client.get("/api/v1/accessibility", params={"verified_only": True})
    assert len(listed.json()["data"]) == 1


# ---------------------------------------------------------------- F13
@pytest.mark.asyncio
async def test_bundle_paisa_pricing(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, admin_h = await _seed_user(db_session, admin=True)
    _, user_h = await _seed_user(db_session)
    res = await client.post("/api/v1/bundles", json={
        "name_bn": "কক্সবাজার কম্বো",
        "components": [
            {"type": "flight", "label": "ঢাকা–কক্সবাজার ফ্লাইট", "price_paisa": 1000000},
            {"type": "hotel", "label": "২ রাত হোটেল", "price_paisa": 500000},
        ],
        "discount_paisa": 200000,
    }, headers=admin_h)
    assert res.status_code == 201, res.text
    data = res.json()["data"]
    assert data["base_price_paisa"] == 1500000
    assert data["discount_paisa"] == 200000
    assert data["final_price_paisa"] == 1300000
    buy = await client.post(f"/api/v1/bundles/{data['id']}/purchase", headers=user_h)
    assert buy.status_code == 201, buy.text
    assert buy.json()["data"]["amount_paisa"] == 1300000


# ---------------------------------------------------------------- F14
@pytest.mark.asyncio
async def test_flash_sale_live_and_claim(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, admin_h = await _seed_user(db_session, admin=True)
    _, user_h = await _seed_user(db_session)
    now = datetime.now(timezone.utc)
    res = await client.post("/api/v1/flash-sales", json={
        "name_bn": "শীতের ফ্ল্যাশ সেল", "entity_type": "tour", "entity_name": "Sajek Tour",
        "original_price_paisa": 1000000, "sale_price_paisa": 700000, "stock_cap": 2,
        "starts_at": (now - timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(hours=1)).isoformat(),
    }, headers=admin_h)
    assert res.status_code == 201, res.text
    assert res.json()["data"]["discount_pct"] == 30
    sale_id = res.json()["data"]["id"]
    live = await client.get("/api/v1/flash-sales/live")
    assert any(s["id"] == sale_id for s in live.json()["data"])
    claim = await client.post(f"/api/v1/flash-sales/{sale_id}/claim", headers=user_h)
    assert claim.status_code == 200, claim.text
    assert claim.json()["data"]["sold_count"] == 1
    assert claim.json()["data"]["remaining"] == 1


# ---------------------------------------------------------------- F17
@pytest.mark.asyncio
async def test_demand_forecast_deterministic(test_app_and_client, db_session):
    _, client = test_app_and_client
    user_id, admin_h = await _seed_user(db_session, admin=True)
    await _seed_booking(db_session, user_id, "completed", "completed")
    res = await client.post("/api/v1/analytics/forecast",
                            params={"scope_type": "platform", "days_ahead": 30}, headers=admin_h)
    assert res.status_code == 201, res.text
    data = res.json()["data"]
    assert data["method"] == "deterministic_linear_trend"
    assert data["predicted_bookings"] >= 0
    assert data["predicted_revenue_paisa"] >= 0
    assert data["input_summary"]["history_days"] == 90


# ---------------------------------------------------------------- F18
@pytest.mark.asyncio
async def test_fraud_deterministic_evaluation(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, admin_h = await _seed_user(db_session, admin=True)
    clean = await client.post("/api/v1/fraud-evaluate", json={}, headers=admin_h)
    assert clean.status_code == 200, clean.text
    assert clean.json()["data"]["risk_score"] == 0
    assert clean.json()["data"]["risk_level"] == "low"
    risky = await client.post("/api/v1/fraud-evaluate", json={
        "failed_payments_10m": 4, "bookings_15m": 3, "account_age_hours": 5,
        "booking_amount_bdt": 120000, "hours_before_travel": 10,
    }, headers=admin_h)
    assert risky.status_code == 200, risky.text
    data = risky.json()["data"]
    assert data["risk_score"] == 80  # 25 + 20 + 20 + 15
    assert data["risk_level"] == "critical"
    assert data["action"] == "route_to_manual_review"


# ---------------------------------------------------------------- F20
@pytest.mark.asyncio
async def test_support_ticket_sla_and_csat(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    res = await client.post("/api/v1/support/tickets", json={
        "subject": "বুকিং সমস্যা", "description": "পেমেন্ট কেটেছে কিন্তু বুকিং হয়নি",
        "category": "payment_billing", "priority": "urgent",
    }, headers=user_h)
    assert res.status_code == 201, res.text
    ticket = res.json()["data"]
    assert ticket["ticket_number"].startswith("SJ-")
    assert ticket["sla_first_response_due_at"] is not None
    assert ticket["sla_resolution_due_at"] is not None
    tid = ticket["id"]
    reply = await client.post(f"/api/v1/support/tickets/{tid}/replies",
                              json={"message": "আরও তথ্য দিচ্ছি"}, headers=user_h)
    assert reply.status_code == 201, reply.text
    # CSAT before resolution must fail.
    bad = await client.post(f"/api/v1/support/tickets/{tid}/csat",
                            json={"score": 5}, headers=user_h)
    assert bad.status_code == 400


# ---------------------------------------------------------------- F28
@pytest.mark.asyncio
async def test_gateway_mock_charge_idempotent(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    listed = await client.get("/api/v1/payment-gateways")
    assert listed.status_code == 200
    providers = {g["provider"] for g in listed.json()["data"]}
    assert {"bkash", "nagad", "sslcommerz"} <= providers
    assert all(g["is_mock"] is True for g in listed.json()["data"])
    payload = {"provider": "bkash", "amount_paisa": 500000, "currency": "BDT",
               "idempotency_key": "test-key-001"}
    c1 = await client.post("/api/v1/payment-gateways/charge", json=payload, headers=user_h)
    assert c1.status_code == 201, c1.text
    assert c1.json()["data"]["mode"] == "mock"
    assert c1.json()["data"]["provider_ref"].startswith("MOCK-BKASH-")
    c2 = await client.post("/api/v1/payment-gateways/charge", json=payload, headers=user_h)
    assert c2.status_code == 201
    assert c2.json()["data"]["id"] == c1.json()["data"]["id"]  # idempotent replay
    verify = await client.post(
        f"/api/v1/payment-gateways/transactions/{c1.json()['data']['id']}/verify", headers=user_h)
    assert verify.status_code == 200, verify.text
    assert verify.json()["data"]["status"] == "success"


# ---------------------------------------------------------------- F36
@pytest.mark.asyncio
async def test_localization_bundle(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, admin_h = await _seed_user(db_session, admin=True)
    up = await client.post("/api/v1/localization", json={
        "namespace": "common", "key": "search", "locale": "bn",
        "value": "খুঁজুন", "is_reviewed": True,
    }, headers=admin_h)
    assert up.status_code == 201, up.text
    bundle = await client.get("/api/v1/localization/bn")
    assert bundle.status_code == 200
    assert bundle.json()["data"]["strings"]["common"]["search"] == "খুঁজুন"


# ---------------------------------------------------------------- F42
@pytest.mark.asyncio
async def test_local_experience_booking_paisa(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    _, admin_h = await _seed_user(db_session, admin=True)
    res = await client.post("/api/v1/local-experiences", json={
        "title_bn": "জামদানি বুনন কর্মশালা", "category": "craft",
        "location": "নারায়ণগঞ্জ", "price_paisa": 150000, "max_guests": 5,
    }, headers=user_h)
    assert res.status_code == 201, res.text
    assert res.json()["data"]["status"] == "pending"
    assert res.json()["data"]["is_verified_host"] is False
    exp_id = res.json()["data"]["id"]
    act = await client.post(f"/api/v1/local-experiences/{exp_id}/activate",
                            params={"verify_host": True, "verification_note": "ID checked"},
                            headers=admin_h)
    assert act.status_code == 200, act.text
    assert act.json()["data"]["is_verified_host"] is True
    book = await client.post(f"/api/v1/local-experiences/{exp_id}/book",
                             json={"experience_date": "2026-12-25", "guests": 2},
                             headers=user_h)
    assert book.status_code == 201, book.text
    assert book.json()["data"]["amount_paisa"] == 300000  # 150000 x 2


# ---------------------------------------------------------------- F45
@pytest.mark.asyncio
async def test_waitlist_fifo_notify(test_app_and_client, db_session):
    _, client = test_app_and_client
    _, user_h = await _seed_user(db_session)
    _, admin_h = await _seed_user(db_session, admin=True)
    j1 = await client.post("/api/v1/waitlist", json={
        "entity_type": "tour", "entity_name": "Sajek Tour", "email": "a@example.com",
    }, headers=user_h)
    assert j1.status_code == 201, j1.text
    j2 = await client.post("/api/v1/waitlist", json={
        "entity_type": "tour", "entity_name": "Sajek Tour", "email": "a@example.com",
    }, headers=user_h)
    assert j2.json()["data"]["id"] == j1.json()["data"]["id"]  # duplicate -> same entry
    notified = await client.post("/api/v1/waitlist/notify-next",
                                 params={"entity_type": "tour"}, headers=admin_h)
    assert notified.status_code == 200, notified.text
    assert len(notified.json()["data"]) == 1
    assert notified.json()["data"][0]["status"] == "notified"
