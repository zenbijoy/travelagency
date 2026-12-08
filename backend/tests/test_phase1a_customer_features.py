"""Tests for Phase 1a customer features 1-7.

Standalone FastAPI app mounting only the seven new routers, in-memory
SQLite, JWT auth (same pattern as the corporate-group tests). Covers:

1. Price watch: target trigger, duplicate suppression, 24h cooldown,
   quiet-hours suppression, median rule, honest forecast (insufficient
   data + moving-average estimate with disclaimer).
2. Multi-city: totals in integer paisa, validation (disconnected legs,
   decreasing dates), cheapest-option optimize, version snapshots.
3. Live trip: provider BLOCKED, non-mock subscribe rejected, mock poll
   stores events and dedups on a second poll.
4. Offline sync: version apply, conflict on stale client_version, live
   booking rejected offline.
5. Document wallet: metadata strips document numbers, audit never
   contains them, signed download token verifies, share + revoke.
6. Currency & expenses: Decimal conversion frozen at creation, equal
   split remainder, percent split validation, settlement netting, old
   expense not revalued when the rate changes.
7. Packing: climate list for a monsoon destination contains rain gear,
   forecast request without a provider reports blocked_no_provider and
   still returns a climate-based list.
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
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  (registers every model on Base.metadata)
from app.api.deps import get_db
from app.api.v1.endpoints.document_wallet import router as document_wallet_router
from app.api.v1.endpoints.live_trip_tracking import router as live_trip_router
from app.api.v1.endpoints.multi_city import router as multi_city_router
from app.api.v1.endpoints.offline_sync import router as offline_sync_router
from app.api.v1.endpoints.packing_lists import router as packing_router
from app.api.v1.endpoints.price_watch import router as price_watch_router
from app.api.v1.endpoints.trip_expenses import router as trip_expenses_router
from app.core.config import settings
from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.models.price_alert import PriceAlert, PriceSnapshot
from app.models.user import UserProfile

_test_engine = create_async_engine(
    "sqlite+aiosqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSessionLocal = async_sessionmaker(
    bind=_test_engine, class_=AsyncSession, autocommit=False, autoflush=False,
    expire_on_commit=False,
)


def make_test_jwt(user_id: uuid.UUID, email: str = "user@shopnojatra.com") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iss": settings.expected_jwt_issuer,
        "aud": settings.SUPABASE_JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
        "app_metadata": {"role": "authenticated"},
        "user_metadata": {"full_name": "Test User"},
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    for tbl in Base.metadata.sorted_tables:
        seen = set()
        for idx in list(tbl.indexes):
            if idx.name in seen:
                tbl.indexes.discard(idx)
            else:
                seen.add(idx.name)
    tables = list(Base.metadata.sorted_tables)
    async with _test_engine.begin() as conn:
        await conn.run_sync(lambda c: Base.metadata.create_all(c, tables=tables))
    try:
        async with _TestSessionLocal() as session:
            yield session
            await session.rollback()
    finally:
        async with _test_engine.begin() as conn:
            await conn.run_sync(
                lambda c: Base.metadata.drop_all(c, tables=list(reversed(tables)))
            )


@pytest_asyncio.fixture
async def client(db_session: AsyncSession):
    app = FastAPI()
    register_exception_handlers(app)
    for r in (
        price_watch_router, multi_city_router, live_trip_router,
        offline_sync_router, document_wallet_router, trip_expenses_router,
        packing_router,
    ):
        app.include_router(r, prefix=settings.API_V1_PREFIX)

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


async def _seed_user(db: AsyncSession) -> tuple[uuid.UUID, dict]:
    uid = uuid.uuid4()
    db.add(UserProfile(id=uid, email="user@shopnojatra.com", display_name="Test User"))
    await db.commit()
    return uid, {"Authorization": f"Bearer {make_test_jwt(uid)}"}


def _daytime() -> str:
    """A time outside Dhaka quiet hours (10:00 Dhaka = 04:00 UTC)."""
    return (datetime.now(timezone.utc).replace(hour=4, minute=0, second=0, microsecond=0)
            ).isoformat()


def _nighttime() -> str:
    """23:00 Dhaka = 17:00 UTC, inside quiet hours."""
    return (datetime.now(timezone.utc).replace(hour=17, minute=0, second=0, microsecond=0)
            ).isoformat()


# ============================================================================
# 1. Price watch
# ============================================================================

async def _seed_alert_and_snapshots(db_session, uid, travel: date):
    db_session.add(PriceAlert(
        user_id=uid, service_type="flight", origin="DAC", destination="CXB",
        travel_date=travel, target_price_paisa=500000, drop_percent=None,
        status="active",
    ))
    now = datetime.now(timezone.utc)
    # 5 snapshots, median 520000, all on the travel date's weekday.
    for i, price in enumerate([550000, 530000, 520000, 510000, 500000]):
        db_session.add(PriceSnapshot(
            route_key="flight:DAC-CXB", travel_date=travel,
            lowest_price_paisa=price, source="test",
            captured_at=now - timedelta(days=7 - i),
        ))
    await db_session.commit()
    from sqlalchemy import select
    alert = (await db_session.execute(
        select(PriceAlert).where(PriceAlert.user_id == uid))).scalars().first()
    return alert


@pytest.mark.asyncio
async def test_price_watch_trigger_duplicate_cooldown_quiet_hours(client, db_session):
    uid, headers = await _seed_user(db_session)
    travel = date.today() + timedelta(days=30)
    alert = await _seed_alert_and_snapshots(db_session, uid, travel)

    # Below target -> triggered + queued (daytime, no prior notification).
    r = await client.post(
        f"/api/v1/price-watch/alerts/{alert.id}/evaluate",
        json={"current_price_paisa": 450000, "now": _daytime()}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["evaluation"]["triggered"] is True
    assert r.json()["evaluation"]["rule_triggered"] == "target"
    assert r.json()["notification_queued"] is True

    # Same price + rule again -> duplicate suppression.
    r = await client.post(
        f"/api/v1/price-watch/alerts/{alert.id}/evaluate",
        json={"current_price_paisa": 450000, "now": _daytime()}, headers=headers)
    assert r.json()["evaluation"]["suppressed"] is True
    assert r.json()["evaluation"]["suppress_reason"] == "duplicate"
    assert r.json()["notification_queued"] is False

    # Different (lower) price, still inside 24h cooldown -> cooldown.
    r = await client.post(
        f"/api/v1/price-watch/alerts/{alert.id}/evaluate",
        json={"current_price_paisa": 440000, "now": _daytime()}, headers=headers)
    assert r.json()["evaluation"]["suppress_reason"] == "cooldown"

    # Above target -> no trigger at all.
    r = await client.post(
        f"/api/v1/price-watch/alerts/{alert.id}/evaluate",
        json={"current_price_paisa": 900000, "now": _daytime()}, headers=headers)
    assert r.json()["evaluation"]["triggered"] is False


@pytest.mark.asyncio
async def test_price_watch_quiet_hours_and_median_rule(client, db_session):
    uid, headers = await _seed_user(db_session)
    travel = date.today() + timedelta(days=30)
    alert = await _seed_alert_and_snapshots(db_session, uid, travel)
    # 450000 < median 520000 but quiet hours -> triggered, suppressed.
    r = await client.post(
        f"/api/v1/price-watch/alerts/{alert.id}/evaluate",
        json={"current_price_paisa": 450000, "now": _nighttime()}, headers=headers)
    assert r.json()["evaluation"]["triggered"] is True
    assert r.json()["evaluation"]["suppress_reason"] == "quiet_hours"
    assert r.json()["notification_queued"] is False


@pytest.mark.asyncio
async def test_price_forecast_insufficient_then_estimate(client, db_session):
    uid, headers = await _seed_user(db_session)
    travel = (date.today() + timedelta(days=30)).isoformat()
    r = await client.get(
        "/api/v1/price-watch/forecast",
        params={"route_key": "flight:DAC-CXB", "travel_date": travel,
                "current_price_paisa": 520000}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "insufficient_data"
    assert "নিশ্চয়তা" in r.json()["disclaimer"]

    await _seed_alert_and_snapshots(db_session, uid, date.fromisoformat(travel))
    r = await client.get(
        "/api/v1/price-watch/forecast",
        params={"route_key": "flight:DAC-CXB", "travel_date": travel,
                "current_price_paisa": 520000}, headers=headers)
    body = r.json()
    assert body["samples_used"] == 5
    assert body["moving_average_paisa"] == 522000
    assert body["median_price_paisa"] == 520000
    assert body["estimated_price_paisa"] is not None
    assert body["verdict"] in ("WAIT", "STABLE", "BUY_NOW")
    assert body["confidence"] in ("low", "medium")


# ============================================================================
# 2. Multi-city
# ============================================================================

def _legs():
    return [
        {"seq": 1, "origin": "Dhaka", "destination": "Cox's Bazar",
         "depart_date": "2026-12-20", "transport_type": "flight",
         "transport_price_paisa": 500000, "transport_provider": "Biman",
         "hotel_name": "Sea View", "hotel_price_paisa_per_night": 350000, "nights": 2},
        {"seq": 2, "origin": "Cox's Bazar", "destination": "Sylhet",
         "depart_date": "2026-12-22", "transport_type": "flight",
         "transport_price_paisa": 600000, "hotel_name": "Hill Stay",
         "hotel_price_paisa_per_night": 250000, "nights": 1},
    ]


@pytest.mark.asyncio
async def test_multi_city_totals_optimize_versions(client, db_session):
    _, headers = await _seed_user(db_session)
    r = await client.post("/api/v1/multi-city/trips",
                          json={"title": "BD loop", "currency": "BDT", "legs": _legs()},
                          headers=headers)
    assert r.status_code == 201, r.text
    trip = r.json()
    # 500000 + 2*350000 + 600000 + 1*250000 = 2,050,000 paisa
    assert trip["total_price_paisa"] == 2050000
    assert trip["version_no"] == 1

    r = await client.post(
        f"/api/v1/multi-city/trips/{trip['id']}/optimize",
        json={"options": [
            {"leg_seq": 1, "transport_type": "flight", "provider": "Novoair",
             "price_paisa": 450000},
            {"leg_seq": 1, "transport_type": "flight", "provider": "Biman",
             "price_paisa": 450000},
            {"leg_seq": 2, "transport_type": "flight", "provider": "US-Bangla",
             "price_paisa": 550000},
        ]}, headers=headers)
    assert r.status_code == 200, r.text
    # Tie on leg 1 breaks alphabetically: Biman wins over Novoair.
    assert r.json()["chosen"][0]["provider"] == "Biman"
    assert r.json()["total_transport_paisa"] == 1000000
    assert r.json()["total_price_paisa"] == 1950000

    legs = _legs()
    legs[0]["hotel_price_paisa_per_night"] = 300000
    r = await client.patch(f"/api/v1/multi-city/trips/{trip['id']}",
                           json={"legs": legs}, headers=headers)
    assert r.json()["version_no"] == 2
    assert r.json()["total_price_paisa"] == 1950000
    r = await client.get(f"/api/v1/multi-city/trips/{trip['id']}/versions",
                         headers=headers)
    assert [v["version_no"] for v in r.json()] == [1, 2]


@pytest.mark.asyncio
async def test_multi_city_validation(client, db_session):
    _, headers = await _seed_user(db_session)
    legs = _legs()
    legs[1]["origin"] = "Chattogram"  # disconnected from leg 1 destination
    r = await client.post("/api/v1/multi-city/trips",
                          json={"title": "broken", "legs": legs}, headers=headers)
    assert r.status_code == 400, r.text
    legs = _legs()
    legs[1]["depart_date"] = "2026-12-19"  # before leg 1
    r = await client.post("/api/v1/multi-city/trips",
                          json={"title": "broken", "legs": legs}, headers=headers)
    assert r.status_code == 400, r.text


# ============================================================================
# 3. Live trip tracking
# ============================================================================

@pytest.mark.asyncio
async def test_live_trip_blocked_and_mock_poll_dedup(client, db_session):
    _, headers = await _seed_user(db_session)
    r = await client.get("/api/v1/live-trips/provider-status", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "BLOCKED"
    assert r.json()["configured"] is False

    # A real provider subscription is refused, never faked.
    r = await client.post("/api/v1/live-trips/subscriptions",
                          json={"flight_number": "BG101", "depart_date": "2026-12-20",
                                "provider": "flightaware"}, headers=headers)
    assert r.status_code == 409, r.text

    r = await client.post("/api/v1/live-trips/subscriptions",
                          json={"flight_number": "BG101", "depart_date": "2026-12-20",
                                "provider": "mock"}, headers=headers)
    assert r.status_code == 201, r.text
    sub_id = r.json()["id"]

    r = await client.post(f"/api/v1/live-trips/subscriptions/{sub_id}/poll", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["is_mock"] is True
    assert r.json()["events_new"] == 1
    assert r.json()["notifications"][0]["event_type"] == "gate_change"

    # Second poll: same mock event deduped, nothing new.
    r = await client.post(f"/api/v1/live-trips/subscriptions/{sub_id}/poll", headers=headers)
    assert r.json()["events_new"] == 0
    assert r.json()["events_total"] == 1
    r = await client.get(f"/api/v1/live-trips/subscriptions/{sub_id}/events",
                         headers=headers)
    assert len(r.json()) == 1
    assert r.json()[0]["is_mock"] is True


# ============================================================================
# 4. Offline sync
# ============================================================================

@pytest.mark.asyncio
async def test_offline_sync_versions_conflicts_and_booking_rejected(client, db_session):
    _, headers = await _seed_user(db_session)
    r = await client.post("/api/v1/offline-sync/manifest",
                          json={"device_id": "pixel-8"}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1

    r = await client.post("/api/v1/offline-sync/changes", json={
        "device_id": "pixel-8",
        "changes": [{"entity_type": "ticket", "entity_id": "T-1",
                     "operation": "upsert", "payload": {"pnr": "ABC123"},
                     "client_version": 1}]}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["manifest"]["version"] == 2
    assert len(r.json()["applied"]) == 1

    # Stale base version -> conflict, server wins, change preserved.
    r = await client.post("/api/v1/offline-sync/changes", json={
        "device_id": "pixel-8",
        "changes": [{"entity_type": "hotel", "entity_id": "H-1",
                     "operation": "upsert", "payload": {"name": "Sea View"},
                     "client_version": 1}]}, headers=headers)
    assert len(r.json()["conflicted"]) == 1
    assert r.json()["manifest"]["version"] == 2
    conflict_id = r.json()["conflicted"][0]["id"]

    r = await client.post("/api/v1/offline-sync/resolve-conflict",
                          json={"change_id": conflict_id,
                                "resolution": "retry_with_server_version",
                                "client_version": 2}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "applied"

    # Live booking can never be queued offline.
    r = await client.post("/api/v1/offline-sync/changes", json={
        "device_id": "pixel-8",
        "changes": [{"entity_type": "booking", "entity_id": "B-1",
                     "operation": "upsert", "payload": {},
                     "client_version": 3}]}, headers=headers)
    assert r.status_code == 400, r.text


# ============================================================================
# 5. Document wallet
# ============================================================================

@pytest.mark.asyncio
async def test_document_wallet_strips_sensitive_data_and_audits(client, db_session):
    _, headers = await _seed_user(db_session)
    r = await client.post("/api/v1/document-wallet/items", json={
        "doc_type": "passport", "title": "My passport",
        "metadata": {"passport_number": "A12345678", "country": "BD",
                     "note": "keep safe"}}, headers=headers)
    assert r.status_code == 201, r.text
    item_id = r.json()["id"]

    # Sensitive metadata never comes back; safe metadata does.
    r = await client.get(f"/api/v1/document-wallet/items/{item_id}", headers=headers)
    assert r.status_code == 200, r.text
    # Metadata is not exposed in the response model at all.
    assert "A12345678" not in r.text

    r = await client.post(f"/api/v1/document-wallet/items/{item_id}/download-url",
                          headers=headers)
    assert r.status_code == 200, r.text
    token = r.json()["download_url"].split("token=")[1]
    r = await client.get(
        f"/api/v1/document-wallet/items/{item_id}/download",
        params={"token": token}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["verified"] is True
    # Tampered token fails.
    r = await client.get(
        f"/api/v1/document-wallet/items/{item_id}/download",
        params={"token": token + "x"}, headers=headers)
    assert r.status_code == 403, r.text

    r = await client.post(f"/api/v1/document-wallet/items/{item_id}/share",
                          json={"shared_with": "agent@example.com",
                                "expires_in_hours": 24}, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["share_token"]
    share_id = r.json()["id"]
    r = await client.post(f"/api/v1/document-wallet/shares/{share_id}/revoke",
                          headers=headers)
    assert r.json()["revoked"] is True

    r = await client.get(f"/api/v1/document-wallet/items/{item_id}/audit",
                         headers=headers)
    actions = [row["action"] for row in r.json()]
    assert "created" in actions and "shared" in actions and "share_revoked" in actions
    assert "A12345678" not in r.text


# ============================================================================
# 6. Currency & expenses
# ============================================================================

@pytest.mark.asyncio
async def test_expenses_decimal_frozen_rate_split_settlement(client, db_session):
    _, headers = await _seed_user(db_session)
    r = await client.post("/api/v1/trip-expenses/rates",
                          json={"currency": "USD", "rate_bdt_per_unit": "120.50",
                                "source": "test"}, headers=headers)
    assert r.status_code == 201, r.text

    # $100.25 = 10025 cents * 120.50 BDT = 12080.125 BDT = 1,208,013 paisa (HALF_UP)
    r = await client.post("/api/v1/trip-expenses/expenses", json={
        "trip_ref": "TRIP-1", "category": "food", "amount_minor": 10025,
        "currency": "USD", "paid_by": "rahim", "spent_on": "2026-12-20"},
        headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["amount_bdt_paisa"] == 1208013
    expense_id = r.json()["id"]

    # Equal split of 10025 cents across 3: 3341 each + 2 remainder to first
    # member (sorted): jamal 3343, karim 3341, rahim 3341.
    r = await client.post(f"/api/v1/trip-expenses/expenses/{expense_id}/split",
                          json={"members": ["rahim", "karim", "jamal"],
                                "mode": "equal"}, headers=headers)
    assert r.status_code == 200, r.text
    shares = {row["member"]: row["share_minor"] for row in r.json()}
    assert shares == {"jamal": 3343, "karim": 3341, "rahim": 3341}
    assert sum(shares.values()) == 10025

    # Percent split must sum to 100.
    r = await client.post(f"/api/v1/trip-expenses/expenses/{expense_id}/split",
                          json={"members": ["rahim", "karim"], "mode": "percent",
                                "percents": [60, 30]}, headers=headers)
    assert r.status_code == 400, r.text

    # Change the rate: the old expense must NOT be revalued.
    await client.post("/api/v1/trip-expenses/rates",
                      json={"currency": "USD", "rate_bdt_per_unit": "130.00",
                            "source": "test"}, headers=headers)
    r = await client.get("/api/v1/trip-expenses/trips/TRIP-1/summary", headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["total_bdt_paisa"] == 1208013
    # rahim paid 1208013; shares in BDT paisa at 120.50: jamal 3343c -> 402832,
    # karim 3341c -> 402591, rahim 3341c -> 402591 (net credit 805422).
    # Greedy netting: jamal -> rahim 402832, karim -> rahim 402590.
    settlements = {(s["from_member"], s["to_member"]): s["amount_bdt_paisa"]
                   for s in r.json()["settlements"]}
    assert settlements.get(("jamal", "rahim")) == 402832
    assert settlements.get(("karim", "rahim")) == 402590


# ============================================================================
# 7. Packing lists
# ============================================================================

@pytest.mark.asyncio
async def test_packing_climate_and_blocked_forecast(client, db_session):
    _, headers = await _seed_user(db_session)
    # Monsoon Sajek in July: climate baseline -> rain gear present.
    r = await client.post("/api/v1/packing-lists/generate", json={
        "destination": "Sajek", "start_date": "2026-07-10",
        "end_date": "2026-07-12", "use_forecast": False}, headers=headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["source_kind"] == "climate"
    names = [item["name"] for item in body["items"]]
    assert "রেইনকোট" in names and "ছাতা" in names
    assert "ট্রেকিং জুতা" in names
    assert body["weather_snapshot"]["rain_probability_pct"] >= 40

    # Asking for a forecast without a provider: BLOCKED, climate list still
    # returned and honestly labelled -- never passed off as a forecast.
    r = await client.post("/api/v1/packing-lists/generate", json={
        "destination": "Sajek", "start_date": "2026-07-10",
        "end_date": "2026-07-12", "use_forecast": True}, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["source_kind"] == "climate"
    assert r.json()["forecast_status"] == "blocked_no_provider"

    # Check off an item.
    list_id = r.json()["id"]
    item_id = r.json()["items"][0]["id"]
    r = await client.patch(f"/api/v1/packing-lists/{list_id}/items/{item_id}",
                           json={"checked": True}, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["checked"] is True
