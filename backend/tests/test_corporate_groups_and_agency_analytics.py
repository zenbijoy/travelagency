"""Tests for Corporate & Group Travel and Agency Analytics.

Covers the admin corporate-group workflow end to end (create -> members ->
approval state machine -> group booking -> invoice -> split payment) and
the agency analytics endpoints (summary, top sellers, retention, agency
comparison, CSV export), all against an in-memory SQLite database with a
standalone FastAPI app mounting only the two new routers.
"""

import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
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
from app.api.v1.endpoints.admin_agency_analytics import (
    router as agency_analytics_router,
)
from app.api.v1.endpoints.admin_corporate_groups import (
    router as corporate_groups_router,
)
from app.core.config import settings
from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.models.agency import AgencyCommission
from app.models.booking import Booking, BookingItem
from app.models.user import AdminUser, Agency, UserProfile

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
    app.include_router(corporate_groups_router, prefix=settings.API_V1_PREFIX)
    app.include_router(agency_analytics_router, prefix=settings.API_V1_PREFIX)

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


def _group_payload(**overrides):
    payload = {
        "name": "ABC Garments Annual Tour",
        "group_type": "office",
        "organisation_name": "ABC Garments Ltd",
        "contact_name": "Rahim Uddin",
        "contact_email": "rahim@abcgarments.example",
        "contact_phone": "01711000000",
        "destination": "Cox's Bazar",
        "start_date": "2026-12-20",
        "end_date": "2026-12-23",
        "expected_members": 2,
        "currency": "BDT",
    }
    payload.update(overrides)
    return payload


@pytest.mark.asyncio
async def test_corporate_group_full_lifecycle(test_app_and_client, db_session: AsyncSession):
    _, client = test_app_and_client
    _, headers = await _seed_super_admin(db_session)

    # 1. Create group -> requested, with an empty invoice.
    res = await client.post("/api/v1/admin/corporate-groups", json=_group_payload(), headers=headers)
    assert res.status_code == 201, res.text
    group = res.json()["data"]
    group_id = group["id"]
    assert group["status"] == "requested"
    assert group["invoices"][0]["status"] == "unpaid"
    assert group["invoices"][0]["total_bdt"] == "0.00"

    # 2. Add two members with identity + meal details.
    member_ids = []
    for name, passport in (("Karim Ahmed", "AB1234567"), ("Nusrat Jahan", None)):
        m = await client.post(
            f"/api/v1/admin/corporate-groups/{group_id}/members",
            json={
                "full_name": name,
                "age": 32,
                "role": "member",
                "passport_number": passport,
                "nid_number": None if passport else "1234567890",
                "meal_preference": "vegetarian",
            },
            headers=headers,
        )
        assert m.status_code == 201, m.text
        member_ids.append(m.json()["data"]["id"])

    # 3. Booking before approval must fail.
    early = await client.post(
        f"/api/v1/admin/corporate-groups/{group_id}/bookings",
        json={"product_type": "hotel", "product_name": "Sea View Resort", "per_member_price_bdt": 5000.0},
        headers=headers,
    )
    assert early.status_code == 400, early.text

    # 4. Approval state machine: requested -> manager -> agency.
    for decision, expected in (("approve_manager", "manager_approved"), ("approve_agency", "agency_approved")):
        dec = await client.post(
            f"/api/v1/admin/corporate-groups/{group_id}/approvals",
            json={"decision": decision, "note": f"{decision} by test"},
            headers=headers,
        )
        assert dec.status_code == 200, dec.text
        assert dec.json()["data"]["status"] == expected
    # Skipping a step is rejected: confirm is valid now, approve_manager is not.
    bad = await client.post(
        f"/api/v1/admin/corporate-groups/{group_id}/approvals",
        json={"decision": "approve_manager"},
        headers=headers,
    )
    assert bad.status_code == 400, bad.text

    # 5. Group booking: 5,000 BDT x 2 members = 10,000 BDT total.
    booking = await client.post(
        f"/api/v1/admin/corporate-groups/{group_id}/bookings",
        json={
            "product_type": "hotel",
            "product_name": "Sea View Resort",
            "provider_name": "Sea View Resort Ltd",
            "per_member_price_bdt": 5000.0,
        },
        headers=headers,
    )
    assert booking.status_code == 201, booking.text
    booking_data = booking.json()["data"]
    assert booking_data["member_count"] == 2
    assert booking_data["total_price_bdt"] == "10000.00"

    # 6. Invoice reflects the booking; split payment of 4,000 BDT.
    inv = await client.get(f"/api/v1/admin/corporate-groups/{group_id}/invoice", headers=headers)
    assert inv.status_code == 200, inv.text
    assert inv.json()["data"]["total_bdt"] == "10000.00"
    assert inv.json()["data"]["balance_bdt"] == "10000.00"

    pay = await client.post(
        f"/api/v1/admin/corporate-groups/{group_id}/payments",
        json={
            "amount_bdt": 4000.0,
            "payment_method": "bkash",
            "paid_by_member_id": member_ids[0],
            "transaction_reference": "TRX-TEST-001",
            "split_shares_bdt": {member_ids[0]: 2000.0, member_ids[1]: 2000.0},
        },
        headers=headers,
    )
    assert pay.status_code == 201, pay.text
    assert pay.json()["data"]["amount_bdt"] == "4000.00"

    inv2 = await client.get(f"/api/v1/admin/corporate-groups/{group_id}/invoice", headers=headers)
    assert inv2.json()["data"]["paid_bdt"] == "4000.00"
    assert inv2.json()["data"]["balance_bdt"] == "6000.00"
    assert inv2.json()["data"]["status"] == "partially_paid"

    # 7. Overpayment is rejected; confirm closes the workflow.
    over = await client.post(
        f"/api/v1/admin/corporate-groups/{group_id}/payments",
        json={"amount_bdt": 7000.0, "payment_method": "bkash"},
        headers=headers,
    )
    assert over.status_code == 400, over.text

    confirm = await client.post(
        f"/api/v1/admin/corporate-groups/{group_id}/approvals",
        json={"decision": "confirm"},
        headers=headers,
    )
    assert confirm.status_code == 200, confirm.text
    assert confirm.json()["data"]["status"] == "confirmed"
    assert len(confirm.json()["data"]["approvals"]) == 3


@pytest.mark.asyncio
async def test_corporate_group_requires_admin(test_app_and_client, db_session: AsyncSession):
    _, client = test_app_and_client
    # No token at all -> 401.
    res = await client.post("/api/v1/admin/corporate-groups", json=_group_payload())
    assert res.status_code == 401, res.text
    # A plain user (no AdminUser row) -> 403.
    user_id = uuid.uuid4()
    token = make_test_jwt(user_id, "user@shopnojatra.com")
    res2 = await client.post(
        "/api/v1/admin/corporate-groups",
        json=_group_payload(),
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res2.status_code == 403, res2.text


@pytest.mark.asyncio
async def test_agency_analytics_summary_top_retention_csv(
    test_app_and_client, db_session: AsyncSession
):
    _, client = test_app_and_client
    _, headers = await _seed_super_admin(db_session)

    owner_id = uuid.uuid4()
    agency = Agency(
        owner_user_id=owner_id,
        name="Test Travel Agency",
        status="active",
        verification_status="verified",
    )
    db_session.add(agency)
    await db_session.flush()

    now = datetime.now(timezone.utc)
    old_customer = uuid.uuid4()
    new_customer = uuid.uuid4()

    def _booking(user_id, created_at, price, destination="Cox's Bazar", product="hotel"):
        return Booking(
            user_id=user_id,
            agency_id=agency.id,
            booking_reference=f"BK-{uuid.uuid4().hex[:10].upper()}",
            product_type=product,
            status="confirmed",
            destination_city=destination,
            final_price=price,
            total_price=price,
            created_at=created_at,
        )

    old_booking = _booking(old_customer, now - timedelta(days=40), 8000.0)
    recent_old = _booking(old_customer, now - timedelta(days=2), 12000.0)
    recent_new = _booking(new_customer, now - timedelta(days=1), 15000.0, destination="Sajek Valley")
    db_session.add_all([old_booking, recent_old, recent_new])
    await db_session.flush()
    db_session.add_all(
        [
            BookingItem(
                booking_id=recent_old.id,
                product_type="hotel",
                product_name="Sea View Resort",
                quantity=1,
                unit_price=12000.0,
                line_total=12000.0,
            ),
            BookingItem(
                booking_id=recent_new.id,
                product_type="hotel",
                product_name="Sajek Hill Resort",
                quantity=1,
                unit_price=15000.0,
                line_total=15000.0,
            ),
            AgencyCommission(
                agency_id=agency.id, booking_id=recent_old.id, amount=600.0, status="credited"
            ),
            AgencyCommission(
                agency_id=agency.id, booking_id=recent_new.id, amount=750.0, status="credited"
            ),
        ]
    )
    await db_session.commit()

    date_from = (now - timedelta(days=7)).date().isoformat()
    date_to = now.date().isoformat()

    summary = await client.get(
        f"/api/v1/admin/agency-analytics/summary?granularity=daily&date_from={date_from}&date_to={date_to}",
        headers=headers,
    )
    assert summary.status_code == 200, summary.text
    sdata = summary.json()["data"]
    assert sdata["total_bookings"] == 2
    assert sdata["gross_revenue_bdt"] == 27000.0
    assert sdata["total_commission_bdt"] == 1350.0
    assert sdata["unique_customers"] == 2
    assert len(sdata["series"]) >= 1

    top = await client.get(
        f"/api/v1/admin/agency-analytics/top?date_from={date_from}&date_to={date_to}",
        headers=headers,
    )
    assert top.status_code == 200, top.text
    top_data = top.json()["data"]
    assert top_data["top_destinations"][0]["name"] in ("Cox's Bazar", "Sajek Valley")
    assert any(i["name"].startswith("hotel:") for i in top_data["top_items"])

    retention = await client.get(
        f"/api/v1/admin/agency-analytics/retention?date_from={date_from}&date_to={date_to}",
        headers=headers,
    )
    assert retention.status_code == 200, retention.text
    rdata = retention.json()["data"]
    assert rdata["total_customers"] == 2
    assert rdata["new_customers"] == 1
    assert rdata["returning_customers"] == 1
    assert rdata["repeat_booking_rate_pct"] == 0.0

    agencies = await client.get(
        f"/api/v1/admin/agency-analytics/agencies?date_from={date_from}&date_to={date_to}",
        headers=headers,
    )
    assert agencies.status_code == 200, agencies.text
    adata = agencies.json()["data"]
    assert adata["total_agencies"] == 1
    assert adata["best_performer"]["agency_name"] == "Test Travel Agency"
    assert adata["best_performer"]["revenue_bdt"] == 27000.0
    assert adata["best_performer"]["commission_bdt"] == 1350.0

    csv_res = await client.get(
        "/api/v1/admin/agency-analytics/export.csv?dataset=summary&granularity=daily"
        f"&date_from={date_from}&date_to={date_to}",
        headers=headers,
    )
    assert csv_res.status_code == 200, csv_res.text
    assert "text/csv" in csv_res.headers.get("content-type", "")
    assert "period" in csv_res.text
    assert "bookings" in csv_res.text
