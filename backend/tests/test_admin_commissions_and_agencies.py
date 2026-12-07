"""
Comprehensive Tests for Day 8:
- Admin Commission Rules CRUD, Version History, Priority Resolution & Reports (/api/v1/admin/commissions/*)
- Admin Agency Creation, Profile/Branch/Commission Update & 360 Wallet Statement (/api/v1/admin/agencies/*)
- Payout Batches Lifecycle (create, maker-checker approve, BEFTN/bKash CSV export, mark-paid)
"""

import os
import secrets
import uuid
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
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401 - register all SQLAlchemy tables on Base.metadata
from app.api.deps import get_db
from app.api.v1.endpoints.admin_commissions import router as admin_commissions_router
from app.api.v1.endpoints.admin_payouts import router as admin_payouts_router
from app.api.v1.endpoints.admin_portal import router as admin_portal_router
from app.core.config import settings
from app.core.database import Base
from app.core.exceptions import register_exception_handlers
from app.models.admin_ops import AdminAuditLog
from app.models.agency import AgencyBankAccount, AgencyCommission
from app.models.booking import Booking
from app.models.ledger import LedgerAccount, LedgerEntry
from app.models.user import AdminUser, Agency, AgencyTeamMember, UserProfile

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
        if t.name not in ("promo_codes", "marketing_campaigns", "coupon_redemptions")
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
    test_app.include_router(admin_portal_router, prefix=settings.API_V1_PREFIX)
    test_app.include_router(admin_commissions_router, prefix=settings.API_V1_PREFIX)
    test_app.include_router(admin_payouts_router, prefix=settings.API_V1_PREFIX)

    async def override_get_db():
        yield db_session

    test_app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=test_app), base_url="http://test") as ac:
        yield ac
    test_app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_commission_rules_versions_priority_and_reports(
    client: AsyncClient,
    db_session: AsyncSession,
):
    admin_uid = uuid.uuid4()
    admin_token = make_test_jwt(admin_uid, email="comm-admin@shopnojatra.com")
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
        name="Sundarbans Horizon Ltd",
        verification_status="verified",
        status="active",
        verified_at=datetime.now(timezone.utc),
    )
    db_session.add(agency)
    await db_session.flush()

    # Seed an AgencyCommission record for /reports aggregation
    booking = Booking(
        id=uuid.uuid4(),
        booking_reference="SJ-COMM-101",
        user_id=uuid.uuid4(),
        agency_id=agency.id,
        product_type="flight",
        destination_city="Cox's Bazar",
        total_price=Decimal("25000.00"),
        final_price=Decimal("25000.00"),
        status="confirmed",
        currency="BDT",
    )
    db_session.add(booking)
    await db_session.flush()

    db_session.add(
        AgencyCommission(
            id=uuid.uuid4(),
            agency_id=agency.id,
            booking_id=booking.id,
            amount=Decimal("2000.00"),
            commission_rate=Decimal("8.00"),
            status="pending",
            transaction_reference="COMM-101",
        )
    )
    await db_session.commit()

    # Non-admin denied
    denied = await client.get(
        "/api/v1/admin/commissions/rules",
        headers={"Authorization": f"Bearer {traveler_token}"},
    )
    assert denied.status_code == 403

    # 1. Create Global rule (5%)
    r_global = await client.post(
        "/api/v1/admin/commissions/rules",
        json={
            "name": "Global Base Rate",
            "rule_scope": "global",
            "commission_mode": "percentage",
            "percentage_rate": 5.0,
            "priority": 10,
            "is_active": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r_global.status_code == 201, r_global.text
    global_id = r_global.json()["data"]["id"]
    assert r_global.json()["data"]["version"] == 1

    # 2. Create Service rule (flight 8%, min 50000 paisa, max 500000 paisa)
    r_flight = await client.post(
        "/api/v1/admin/commissions/rules",
        json={
            "name": "Flight Domestic Split",
            "rule_scope": "service",
            "service_type": "flight",
            "commission_mode": "percentage",
            "percentage_rate": 8.0,
            "min_commission_paisa": 50000,
            "max_commission_paisa": 500000,
            "priority": 50,
            "is_active": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r_flight.status_code == 201, r_flight.text

    # 3. Create Promotional rule (higher priority 300, active window)
    now = datetime.now(timezone.utc)
    r_promo = await client.post(
        "/api/v1/admin/commissions/rules",
        json={
            "name": "Winter Eid Promo",
            "rule_scope": "promotional",
            "service_type": "hotel",
            "destination": "Cox's Bazar",
            "season_tag": "winter",
            "promo_code": "EID12",
            "commission_mode": "percentage",
            "percentage_rate": 12.0,
            "min_commission_paisa": 10000,
            "max_commission_paisa": 200000,
            "priority": 300,
            "effective_from": (now - timedelta(days=1)).isoformat(),
            "effective_until": (now + timedelta(days=10)).isoformat(),
            "is_active": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r_promo.status_code == 201, r_promo.text

    # 4. Create expired Seasonal rule (should NOT win resolution)
    r_expired = await client.post(
        "/api/v1/admin/commissions/rules",
        json={
            "name": "Expired Monsoon Rule",
            "rule_scope": "seasonal",
            "service_type": "flight",
            "season_tag": "monsoon",
            "commission_mode": "percentage",
            "percentage_rate": 25.0,
            "priority": 999,
            "effective_from": (now - timedelta(days=30)).isoformat(),
            "effective_until": (now - timedelta(days=1)).isoformat(),
            "is_active": True,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert r_expired.status_code == 201

    # 5. Update Global rule -> version should become 2 and retain 2 immutable snapshots
    patch_global = await client.patch(
        f"/api/v1/admin/commissions/rules/{global_id}",
        json={"percentage_rate": 6.0, "change_reason": "Quarterly tariff adjustment"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert patch_global.status_code == 200, patch_global.text
    assert patch_global.json()["data"]["version"] == 2
    assert patch_global.json()["data"]["percentage_rate"] == 6.0

    ver_resp = await client.get(
        f"/api/v1/admin/commissions/rules/{global_id}/versions",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ver_resp.status_code == 200
    versions = ver_resp.json()["data"]
    assert len(versions) == 2
    assert versions[0]["version"] == 2
    assert versions[1]["version"] == 1

    # 6. Priority & Min/Max Cap Calculation Previews
    # (a) Flight with small amount -> hits Flight rule (8%) and clamps to min 50000 paisa
    prev_min = await client.post(
        "/api/v1/admin/commissions/calculate-preview",
        json={"base_amount_paisa": 200000, "service_type": "flight", "season_tag": "monsoon"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prev_min.status_code == 200
    d_min = prev_min.json()["data"]
    assert d_min["applied_rule_name"] == "Flight Domestic Split"
    assert d_min["commission_paisa"] == 50000  # clamped up from 16000 to min_commission_paisa

    # (b) Promo code match with large amount -> hits Winter Eid Promo & clamps down to max 200000 paisa
    prev_max = await client.post(
        "/api/v1/admin/commissions/calculate-preview",
        json={
            "base_amount_paisa": 5000000,
            "service_type": "hotel",
            "destination": "Cox's Bazar",
            "season_tag": "winter",
            "promo_code": "EID12",
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert prev_max.status_code == 200
    d_max = prev_max.json()["data"]
    assert d_max["applied_rule_name"] == "Winter Eid Promo"
    assert d_max["commission_paisa"] == 200000

    # 7. Commission Analytics Report
    rep_resp = await client.get(
        "/api/v1/admin/commissions/reports",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert rep_resp.status_code == 200
    rep = rep_resp.json()["data"]
    assert rep["summary"]["pending_bdt"] >= 2000.0
    assert rep["summary"]["total_records"] >= 1
    assert len(rep["by_agency"]) >= 1
    assert len(rep["by_service"]) >= 1

    # Audit entries written
    audits = (
        await db_session.execute(
            select(AdminAuditLog).where(AdminAuditLog.module == "COMMISSION")
        )
    ).scalars().all()
    assert len(audits) >= 5


@pytest.mark.asyncio
async def test_admin_agency_create_update_wallet_and_payout_batch_lifecycle(
    client: AsyncClient,
    db_session: AsyncSession,
):
    maker_uid = uuid.uuid4()
    checker_uid = uuid.uuid4()
    staff_uid = uuid.uuid4()

    maker_token = make_test_jwt(maker_uid, email="maker@shopnojatra.com")
    checker_token = make_test_jwt(checker_uid, email="checker@shopnojatra.com")

    db_session.add_all(
        [
            AdminUser(
                id=uuid.uuid4(),
                user_id=maker_uid,
                role="super_admin",
                status="active",
                permissions={},
            ),
            AdminUser(
                id=uuid.uuid4(),
                user_id=checker_uid,
                role="finance_admin",
                status="active",
                permissions={},
            ),
            UserProfile(
                id=staff_uid,
                display_name="Tariqul Hasan",
                email="tariqul@padma.example.com",
            ),
        ]
    )
    await db_session.commit()

    # 1. Create agency from Admin portal
    create_resp = await client.post(
        "/api/v1/admin/agencies",
        json={
            "name": "Padma Horizon Tours",
            "owner_name": "Mahmudul Haque",
            "email": "info@padmahorizon.example.com",
            "phone": "01711223344",
            "trade_license_number": "TL-DHK-9941",
            "city": "Dhaka",
            "country": "Bangladesh",
            "branches": [{"name": "Banani HQ", "city": "Dhaka", "phone": "01711223344"}],
            "operating_countries": ["Bangladesh", "Thailand"],
            "services_offered": ["flights", "hotels", "tours"],
            "tier": "Gold",
            "commission_rate": 8.5,
            "verification_status": "verified",
        },
        headers={"Authorization": f"Bearer {maker_token}"},
    )
    assert create_resp.status_code == 201, create_resp.text
    agency_id = uuid.UUID(create_resp.json()["data"]["id"])

    # 2. Update profile, add second branch, update commission rate
    patch_resp = await client.patch(
        f"/api/v1/admin/agencies/{agency_id}",
        json={
            "city": "Chattogram",
            "branches": [
                {"name": "Banani HQ", "city": "Dhaka", "phone": "01711223344"},
                {"name": "GEC Branch", "city": "Chattogram", "phone": "01811223344"},
            ],
            "commission_rate": 7.5,
            "tier": "Platinum",
            "reason": "Partner tier upgrade after quarterly volume review",
        },
        headers={"Authorization": f"Bearer {maker_token}"},
    )
    assert patch_resp.status_code == 200, patch_resp.text
    assert patch_resp.json()["data"]["commission_rate"] == 7.5
    assert patch_resp.json()["data"]["tier"] == "Platinum"
    assert len(patch_resp.json()["data"]["branches"]) == 2

    # 3. Seed staff, bank account, and agency ledger credit (500,000 paisa = 5,000 BDT)
    db_session.add(
        AgencyTeamMember(
            id=uuid.uuid4(),
            agency_id=agency_id,
            user_id=staff_uid,
            role="agent",
            status="active",
        )
    )
    db_session.add(
        AgencyBankAccount(
            id=uuid.uuid4(),
            agency_id=agency_id,
            bank_name="BRAC Bank PLC",
            branch_name="Banani",
            account_number="150120304050",
            routing_number="060261234",
            is_primary=True,
        )
    )
    ag_ledger = LedgerAccount(
        id=uuid.uuid4(),
        owner_type="agency",
        owner_id=agency_id,
        currency="BDT",
    )
    platform_ledger = LedgerAccount(
        id=uuid.uuid4(),
        owner_type="platform",
        owner_id=None,
        currency="BDT",
    )
    db_session.add_all([ag_ledger, platform_ledger])
    await db_session.flush()

    tx_group = uuid.uuid4()
    db_session.add_all(
        [
            LedgerEntry(
                id=uuid.uuid4(),
                transaction_group=tx_group,
                account_id=platform_ledger.id,
                direction="debit",
                amount_paisa=500000,
                memo="Agency settlement credit",
            ),
            LedgerEntry(
                id=uuid.uuid4(),
                transaction_group=tx_group,
                account_id=ag_ledger.id,
                direction="credit",
                amount_paisa=500000,
                memo="Available agency earnings",
            ),
        ]
    )
    await db_session.commit()

    # 4. 360 Wallet Statement check
    stmt_resp = await client.get(
        f"/api/v1/admin/agencies/{agency_id}/wallet-statement",
        headers={"Authorization": f"Bearer {maker_token}"},
    )
    assert stmt_resp.status_code == 200, stmt_resp.text
    stmt_data = stmt_resp.json()["data"]
    assert stmt_data["agency"]["commission_rate"] == 7.5
    assert len(stmt_data["staff"]) == 2
    assert stmt_data["wallet"]["available_bdt"] == 5000.0
    assert len(stmt_data["statement"]) >= 1

    # 5. Payout Batch Lifecycle with Maker-Checker + CSV Export + Mark Paid
    batch_create = await client.post(
        "/api/v1/admin/payouts/batches/create",
        headers={"Authorization": f"Bearer {maker_token}"},
    )
    assert batch_create.status_code == 201, batch_create.text
    batch_id = batch_create.json()["data"]["id"]
    assert batch_create.json()["data"]["total_paisa"] == 500000

    # Same maker trying to approve -> 400 Maker-checker violation
    self_approve = await client.post(
        f"/api/v1/admin/payouts/batches/{batch_id}/approve",
        headers={"Authorization": f"Bearer {maker_token}"},
    )
    assert self_approve.status_code == 400

    # Checker admin approves batch -> 200
    checker_approve = await client.post(
        f"/api/v1/admin/payouts/batches/{batch_id}/approve",
        headers={"Authorization": f"Bearer {checker_token}"},
    )
    assert checker_approve.status_code == 200, checker_approve.text
    assert checker_approve.json()["data"]["status"] == "approved"

    # Export BEFTN & bKash CSVs
    csv_bank = await client.get(
        f"/api/v1/admin/payouts/batches/{batch_id}/export-csv?format=bank",
        headers={"Authorization": f"Bearer {checker_token}"},
    )
    assert csv_bank.status_code == 200
    assert "BRAC Bank PLC" in csv_bank.text

    csv_bkash = await client.get(
        f"/api/v1/admin/payouts/batches/{batch_id}/export-csv?format=bkash",
        headers={"Authorization": f"Bearer {checker_token}"},
    )
    assert csv_bkash.status_code == 200
    assert "01711223344" in csv_bkash.text

    # Mark Batch Paid
    mark_paid = await client.post(
        f"/api/v1/admin/payouts/batches/{batch_id}/mark-paid",
        headers={"Authorization": f"Bearer {checker_token}"},
    )
    assert mark_paid.status_code == 200, mark_paid.text
    assert mark_paid.json()["data"]["status"] == "paid"
