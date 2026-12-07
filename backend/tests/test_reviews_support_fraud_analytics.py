"""
Comprehensive Integration Tests for:
1. Admin Reviews & VibeAnalyzerService Analytics (/api/v1/admin/reviews/*)
2. Admin Support Center, 12 Categories, R2 Attachments, SLA Timers, CSAT & WebSocket (/api/v1/admin/support/*, /ws/support/{id})
3. Fraud Engine (0-100 Risk Scoring, Booking/Payment/Account-Agency Risk, Automatic On-Hold) & Admin Fraud API (/api/v1/admin/fraud/*)
4. 9-Domain Analytics, Custom Report Builder, CSV/XLSX/PDF Export, Scheduled Email Reports (/api/v1/admin/analytics/*, /api/v1/admin/reports/*)
5. ML Admin Guards (/api/v1/ml/metrics/summary, /api/v1/ml/bandit-arms, /api/v1/ml/sync-catalog)
"""

import io
import os
import secrets
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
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
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.api.deps import get_db
from app.api.v1.endpoints.admin_analytics import router as admin_analytics_router
from app.api.v1.endpoints.admin_fraud import router as admin_fraud_router
from app.api.v1.endpoints.admin_reviews import router as admin_reviews_router
from app.api.v1.endpoints.admin_support import router as admin_support_router
from app.api.v1.endpoints.ml import router as ml_router
from app.core.config import settings
from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.models.booking import Booking, BookingPassenger, BookingQuote
from app.models.coupon import CouponRedemption, MarketingCampaign, PromoCode
from app.models.discovery import Destination, DiscoverySearchHistory
from app.models.fraud import FraudCase, FraudDetectionLog, FraudRule, SuspiciousActivity
from app.models.hotel import Hotel, HotelRoom
from app.models.payment import Payment
from app.models.review import REVIEW_ENTITY_TYPES
from app.models.support import SUPPORT_CATEGORIES, SupportTicket
from app.models.user import AdminUser, Agency, UserProfile
from app.services.fraud_engine import FraudEngine
from app.tasks.report_tasks import dispatch_due_scheduled_reports_async
from app.tasks.support_tasks import check_support_sla_timers_async
from app.websockets.routes import ws_router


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


def make_test_jwt(user_id: uuid.UUID, email: str = "admin@shopnojatra.com") -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iss": settings.expected_jwt_issuer,
        "aud": settings.SUPABASE_JWT_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=1)).timestamp()),
        "app_metadata": {"role": "authenticated"},
        "user_metadata": {"full_name": "Test Admin"},
    }
    return jwt.encode(payload, settings.SUPABASE_JWT_SECRET, algorithm="HS256")


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    # Deduplicate any duplicate index names across legacy models for SQLite in-memory DDL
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
            await conn.run_sync(lambda sync_conn: Base.metadata.drop_all(sync_conn, tables=list(reversed(tables))))


@pytest_asyncio.fixture
async def test_app_and_client(db_session: AsyncSession):
    app = FastAPI()
    register_exception_handlers(app)
    app.include_router(admin_reviews_router, prefix=settings.API_V1_PREFIX)
    app.include_router(admin_support_router, prefix=settings.API_V1_PREFIX)
    app.include_router(admin_fraud_router, prefix=settings.API_V1_PREFIX)
    app.include_router(admin_analytics_router, prefix=settings.API_V1_PREFIX)
    app.include_router(ml_router, prefix=settings.API_V1_PREFIX)
    app.include_router(ws_router)

    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield app, ac
    app.dependency_overrides.clear()


async def _seed_super_admin(db: AsyncSession) -> tuple[uuid.UUID, dict]:
    uid = uuid.uuid4()
    db.add(UserProfile(id=uid, email="super@shopnojatra.com", display_name="Super Admin", role="admin"))
    db.add(AdminUser(user_id=uid, role="super_admin", status="active", permissions={}))
    await db.commit()
    token = make_test_jwt(uid, "super@shopnojatra.com")
    return uid, {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_admin_reviews_filters_actions_and_vibe_analytics(test_app_and_client, db_session: AsyncSession):
    _, client = test_app_and_client
    _, headers = await _seed_super_admin(db_session)

    # Create reviews across all 7 entity types (including verified and unverified)
    created_ids = []
    for idx, etype in enumerate(REVIEW_ENTITY_TYPES):
        res = await client.post(
            "/api/v1/admin/reviews",
            headers=headers,
            json={
                "entity_type": etype,
                "entity_name": f"Test {etype.title()} #{idx+1}",
                "user_name": f"Traveler {idx+1}",
                "is_verified_booking": idx % 2 == 0,
                "rating": (idx % 5) + 1,
                "title": f"Experience on {etype}",
                "content": "The staff was very friendly and spotless clean, great value and fast wifi with scenic ocean view!",
            },
        )
        assert res.status_code == 201, res.text
        created_ids.append(res.json()["data"]["id"])

    # Filter by entity_type=flight and verified=true
    flight_res = await client.get("/api/v1/admin/reviews?entity_type=flight&verified=true", headers=headers)
    assert flight_res.status_code == 200
    assert flight_res.json()["data"]["total"] == 1
    assert flight_res.json()["data"]["items"][0]["entity_type"] == "flight"

    # Moderation actions: approve, reject, hide, flag, spam, reply
    target_id = created_ids[0]
    for action in ("approve", "reject", "hide", "flag", "spam"):
        act_res = await client.post(
            f"/api/v1/admin/reviews/{target_id}/{action}",
            headers=headers,
            json={"reason": f"Test {action}"},
        )
        assert act_res.status_code == 200
        expected_status = {
            "approve": "approved",
            "reject": "rejected",
            "hide": "hidden",
            "flag": "flagged",
            "spam": "spam",
        }[action]
        assert act_res.json()["data"]["status"] == expected_status

    reply_res = await client.post(
        f"/api/v1/admin/reviews/{target_id}/reply",
        headers=headers,
        json={"reply_text": "Thank you for your verified feedback!"},
    )
    assert reply_res.status_code == 200
    assert reply_res.json()["data"]["admin_reply"] == "Thank you for your verified feedback!"

    # Analytics (1-5 star distribution + VibeAnalyzerService)
    ana_res = await client.get("/api/v1/admin/reviews/analytics", headers=headers)
    assert ana_res.status_code == 200
    ana = ana_res.json()["data"]
    assert ana["total_reviews"] == len(REVIEW_ENTITY_TYPES)
    assert len(ana["star_distribution"]) == 5
    assert "vibe_analyzer" in ana
    assert "average_spam_score" in ana["vibe_analyzer"]
    assert "Cleanliness" in ana["vibe_analyzer"]["dimensions"]

    # Delete review
    del_res = await client.delete(f"/api/v1/admin/reviews/{created_ids[-1]}", headers=headers)
    assert del_res.status_code == 200


@pytest.mark.asyncio
async def test_admin_support_12_categories_actions_sla_csat_r2_and_ws(test_app_and_client, db_session: AsyncSession):
    app, client = test_app_and_client
    admin_uid, headers = await _seed_super_admin(db_session)

    # Seed a dedicated support_admin for auto-assignment
    support_uid = uuid.uuid4()
    db_session.add(UserProfile(id=support_uid, email="agent@shopnojatra.com", display_name="Support Agent 1", role="admin"))
    db_session.add(AdminUser(user_id=support_uid, role="support_admin", status="active", permissions={}))
    await db_session.commit()

    assert len(SUPPORT_CATEGORIES) == 12

    # Create ticket (triggers auto-assignment + SLA timers)
    t1_res = await client.post(
        "/api/v1/admin/support/tickets",
        headers=headers,
        json={
            "user_name": "Rahim Ahmed",
            "user_email": "rahim@example.com",
            "subject": "Payment charged twice on bKash",
            "description": "Please verify duplicate transaction.",
            "category": "payment_billing",
            "priority": "urgent",
            "auto_assign": True,
        },
    )
    assert t1_res.status_code == 201, t1_res.text
    t1 = t1_res.json()["data"]
    assert t1["assigned_to"] == str(support_uid)
    assert t1["sla_resolution_due_at"] is not None

    # Create second ticket to test merge
    t2_res = await client.post(
        "/api/v1/admin/support/tickets",
        headers=headers,
        json={
            "user_name": "Rahim Ahmed",
            "subject": "Follow-up on payment",
            "category": "refund_cancellation",
            "priority": "normal",
            "auto_assign": False,
        },
    )
    assert t2_res.status_code == 201
    t2_id = t2_res.json()["data"]["id"]

    # R2 presign & multipart upload
    presign_res = await client.post(
        f"/api/v1/admin/support/tickets/{t1['id']}/attachments/presign",
        headers=headers,
        json={
            "file_name": "receipt.pdf",
            "mime_type": "application/pdf",
            "size_bytes": 1024,
            "entity_type": "ticket_attachment",
        },
    )
    assert presign_res.status_code == 200
    assert "ticket_attachment/" in presign_res.json()["data"]["key"]

    upload_res = await client.post(
        f"/api/v1/admin/support/tickets/{t1['id']}/attachments/upload",
        headers=headers,
        files={"file": ("evidence.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert upload_res.status_code == 200
    att_meta = upload_res.json()["data"]

    # Reply, internal-note, assign, forward, escalate, merge, close (CSAT), reopen
    rep = await client.post(
        f"/api/v1/admin/support/tickets/{t1['id']}/reply",
        headers=headers,
        json={"message": "We received your receipt and initiated refund.", "attachments": [att_meta]},
    )
    assert rep.status_code == 200
    assert len(rep.json()["data"]["attachments"]) == 1

    note = await client.post(
        f"/api/v1/admin/support/tickets/{t1['id']}/internal-note",
        headers=headers,
        json={"message": "Checked bKash settlement log."},
    )
    assert note.status_code == 200
    assert note.json()["data"]["is_internal"] is True

    assert (await client.post(f"/api/v1/admin/support/tickets/{t1['id']}/assign", headers=headers, json={"assigned_to": str(admin_uid)})).status_code == 200
    assert (await client.post(f"/api/v1/admin/support/tickets/{t1['id']}/forward", headers=headers, json={"forward_to": "finance@shopnojatra.com"})).status_code == 200
    esc = await client.post(f"/api/v1/admin/support/tickets/{t1['id']}/escalate", headers=headers, json={"reason": "VIP traveler"})
    assert esc.status_code == 200
    assert esc.json()["data"]["escalation_level"] == 1

    # Merge t2 into t1
    merge_res = await client.post(f"/api/v1/admin/support/tickets/{t2_id}/merge", headers=headers, json={"target_ticket_id": t1["id"]})
    assert merge_res.status_code == 200

    # SLA timer sweep on expired ticket
    t_row = (await db_session.execute(select(SupportTicket).where(SupportTicket.id == uuid.UUID(t1["id"])))).scalar_one()
    t_row.sla_resolution_due_at = datetime.now(timezone.utc) - timedelta(minutes=10)
    await db_session.commit()
    sla_summary = await check_support_sla_timers_async(db=db_session)
    assert sla_summary["breached_count"] >= 1

    # Close (triggers CSAT survey) + record CSAT + reopen
    close_res = await client.post(f"/api/v1/admin/support/tickets/{t1['id']}/close", headers=headers, json={"send_csat": True})
    assert close_res.status_code == 200
    assert close_res.json()["data"]["csat_sent"] is True

    csat_res = await client.post(f"/api/v1/admin/support/tickets/{t1['id']}/csat", headers=headers, json={"score": 5, "comment": "Very fast!"})
    assert csat_res.status_code == 200
    assert csat_res.json()["data"]["csat_score"] == 5

    reopen_res = await client.post(f"/api/v1/admin/support/tickets/{t1['id']}/reopen", headers=headers, json={"reason": "Extra invoice needed"})
    assert reopen_res.status_code == 200
    assert reopen_res.json()["data"]["status"] == "in_progress"

    # Support analytics
    s_ana = await client.get("/api/v1/admin/support/analytics", headers=headers)
    assert s_ana.status_code == 200
    assert s_ana.json()["data"]["csat_average"] == 5.0
    assert len(s_ana.json()["data"]["by_category"]) == 12

    # WebSocket live chat endpoint (/ws/support/{ticket_id})
    with TestClient(app) as sync_client:
        with sync_client.websocket_connect(f"/ws/support/{t1['id']}") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "connection_established"
            ws.send_text("ping")
            assert ws.receive_text() == "pong"


@pytest.mark.asyncio
async def test_fraud_engine_scoring_on_hold_and_admin_endpoints(test_app_and_client, db_session: AsyncSession):
    _, client = test_app_and_client
    _, headers = await _seed_super_admin(db_session)

    suspect_uid = uuid.uuid4()
    db_session.add(
        UserProfile(
            id=suspect_uid,
            email="realuser@example.com",
            phone="+8801700000001",
            display_name="Suspect User",
            role="user",
            is_verified=False,
        )
    )
    # Seed 3 failed payments + 2 refund requests + 3 recent bookings
    for i in range(3):
        db_session.add(
            Payment(
                user_id=suspect_uid,
                amount=50000,
                original_amount=50000,
                method="card",
                status="failed",
                transaction_id=f"FAIL-{i}-{uuid.uuid4().hex[:6]}",
            )
        )
        b = Booking(
            user_id=suspect_uid,
            booking_reference=f"SJ-RAPID-{i}-{uuid.uuid4().hex[:4]}",
            product_type="flight",
            status="pending_payment",
            destination_city="Dhaka",
            total_price=300000,
            final_price=300000,
        )
        db_session.add(b)
    await db_session.commit()

    # High-risk booking evaluated by FraudEngine -> MUST be placed in `on_hold` (NOT cancelled)
    high_risk_booking = Booking(
        user_id=suspect_uid,
        booking_reference=f"SJ-HIGH-{uuid.uuid4().hex[:6]}",
        product_type="flight",
        status="pending_payment",
        destination_city="Cox's Bazar",
        total_price=350000,
        final_price=350000,
    )
    high_risk_booking.passengers.append(
        BookingPassenger(
            first_name="John",
            last_name="Doe",
            email="mismatch@fraud-domain.com",
            phone="+8801999999999",
            passport_number="P999888",
        )
    )
    db_session.add(high_risk_booking)
    await db_session.flush()

    eval_res = await FraudEngine.evaluate_booking(
        db_session,
        high_risk_booking,
        ip_address="185.220.101.1",
        user_agent="python-requests/2.31",
    )
    await db_session.commit()

    assert eval_res.score >= 50.0
    assert eval_res.risk_level in ("high", "critical")
    assert eval_res.placed_on_hold is True
    assert high_risk_booking.status == "on_hold"  # NOT cancelled directly!
    assert eval_res.case_id is not None

    # User risk score endpoint for Expo UserManagementScreen
    user_score_res = await client.get(f"/api/v1/admin/fraud/users/{suspect_uid}/score", headers=headers)
    assert user_score_res.status_code == 200
    assert user_score_res.json()["data"]["risk_score"] >= 50.0
    assert "HIGH" in user_score_res.json()["data"]["badge_label"] or "CRITICAL" in user_score_res.json()["data"]["badge_label"]

    # Alerts, cases, actions & rules
    alerts_res = await client.get("/api/v1/admin/fraud/alerts", headers=headers)
    assert alerts_res.status_code == 200
    assert alerts_res.json()["data"]["summary"]["on_hold_queue"] >= 1

    cases_res = await client.get("/api/v1/admin/fraud/cases", headers=headers)
    assert cases_res.status_code == 200
    assert len(cases_res.json()["data"]["items"]) >= 1

    case_id = str(eval_res.case_id)
    for action in ("hold", "escalate", "block-payment", "suspend-account", "approve"):
        res = await client.post(f"/api/v1/admin/fraud/cases/{case_id}/{action}", headers=headers, json={"notes": f"Test {action}"})
        assert res.status_code == 200, res.text

    rules_get = await client.get("/api/v1/admin/fraud/rules", headers=headers)
    assert rules_get.status_code == 200
    rules_list = rules_get.json()["data"]
    assert len(rules_list) >= 9
    rules_list[0]["weight"] = 25.0
    rules_put = await client.put("/api/v1/admin/fraud/rules", headers=headers, json=rules_list)
    assert rules_put.status_code == 200


@pytest.mark.asyncio
async def test_analytics_9_domains_reports_export_schedule_and_ml_guards(test_app_and_client, db_session: AsyncSession):
    _, client = test_app_and_client
    admin_uid, headers = await _seed_super_admin(db_session)

    # Seed sample data for analytics
    agency = Agency(owner_user_id=admin_uid, name="Bengal Voyages", verification_status="verified", status="active")
    db_session.add(agency)
    await db_session.flush()

    db_session.add(
        Destination(
            slug="coxs-bazar",
            name="Cox's Bazar",
            division="Chittagong",
            category="Beach",
            tagline="Longest Sea Beach",
            overview="Scenic coastal hub",
            best_time_to_visit="Nov-Feb",
            hero_image="https://example.com/cxb.jpg",
            popularity_score=120,
        )
    )
    hotel = Hotel(name="Sea Pearl", city="Cox's Bazar", address="Inani", star_rating=5)
    db_session.add(hotel)
    await db_session.flush()
    db_session.add(HotelRoom(hotel_id=hotel.id, name="Deluxe", base_price_per_night=8500))
    db_session.add(DiscoverySearchHistory(user_id=admin_uid, search_type="hotel", query="Cox's Bazar", result_count=12))
    db_session.add(
        Booking(
            user_id=admin_uid,
            agency_id=agency.id,
            booking_reference=f"SJ-ANA-{uuid.uuid4().hex[:6]}",
            product_type="hotel",
            status="confirmed",
            destination_city="Cox's Bazar",
            total_price=15000,
            tax_amount=750,
            service_fee=50,
            final_price=15800,
        )
    )
    db_session.add(
        Payment(
            user_id=admin_uid,
            amount=15800,
            original_amount=15800,
            method="bkash",
            status="completed",
            transaction_id=f"TX-{uuid.uuid4().hex[:8]}",
        )
    )
    await db_session.commit()

    # Test all 9 analytics endpoints + overview
    for path in (
        "/api/v1/admin/analytics/overview",
        "/api/v1/admin/analytics/revenue-pnl",
        "/api/v1/admin/analytics/booking-funnel",
        "/api/v1/admin/analytics/service-breakdown",
        "/api/v1/admin/analytics/customer-metrics",
        "/api/v1/admin/analytics/agency-ranking",
        "/api/v1/admin/analytics/destination-demand",
        "/api/v1/admin/analytics/marketing-roi",
        "/api/v1/admin/analytics/telemetry",
        "/api/v1/admin/analytics/financial-statements",
    ):
        resp = await client.get(path, headers=headers)
        assert resp.status_code == 200, f"{path} failed: {resp.text}"

    # Custom Report Builder
    build_res = await client.post(
        "/api/v1/admin/reports/build",
        headers=headers,
        json={"dataset": "bookings", "limit": 50},
    )
    assert build_res.status_code == 200
    assert build_res.json()["data"]["row_count"] >= 1

    # CSV, Excel (.xlsx), PDF exports
    csv_res = await client.post("/api/v1/admin/reports/export", headers=headers, json={"dataset": "bookings", "export_format": "csv"})
    assert csv_res.status_code == 200
    assert "booking_reference" in csv_res.text

    xlsx_res = await client.post("/api/v1/admin/reports/export", headers=headers, json={"dataset": "bookings", "export_format": "excel"})
    assert xlsx_res.status_code == 200
    zf = zipfile.ZipFile(io.BytesIO(xlsx_res.content))
    assert "xl/worksheets/sheet1.xml" in zf.namelist()

    pdf_res = await client.post("/api/v1/admin/reports/export", headers=headers, json={"dataset": "bookings", "export_format": "pdf"})
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"

    # Scheduled Email Report + Celery dispatcher
    sched_res = await client.post(
        "/api/v1/admin/reports/schedules",
        headers=headers,
        json={
            "name": "Daily Revenue Summary",
            "report_type": "revenue_pnl",
            "export_format": "pdf",
            "frequency": "daily",
            "recipients": ["ops@shopnojatra.com"],
        },
    )
    assert sched_res.status_code == 201
    sched_id = sched_res.json()["data"]["id"]
    run_res = await client.post(f"/api/v1/admin/reports/schedules/{sched_id}/run", headers=headers)
    assert run_res.status_code == 200
    assert "ops@shopnojatra.com" in run_res.json()["data"]["delivered_to"]

    # ML require_admin guard checks
    non_admin_uid = uuid.uuid4()
    non_admin_headers = {"Authorization": f"Bearer {make_test_jwt(non_admin_uid, 'user@example.com')}"}
    for ep_method, ep_path in (
        ("GET", "/api/v1/ml/metrics/summary"),
        ("GET", "/api/v1/ml/bandit-arms"),
        ("POST", "/api/v1/ml/sync-catalog"),
    ):
        unauth = await client.request(ep_method, ep_path)
        assert unauth.status_code == 401
        forbidden = await client.request(ep_method, ep_path, headers=non_admin_headers)
        assert forbidden.status_code == 403
        allowed = await client.request(ep_method, ep_path, headers=headers)
        assert allowed.status_code == 200
