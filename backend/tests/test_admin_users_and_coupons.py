"""
Integration tests for Customer Directory (/api/v1/admin/users) and
Coupons & Marketing Campaigns (/api/v1/admin/coupons) route ordering & toggle.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.admin_ops import AdminAuditLog
from app.models.booking import Booking
from app.models.user import AdminUser, UserProfile
from tests.conftest import make_test_jwt


async def _seed_super_admin(db_session: AsyncSession) -> dict[str, str]:
    admin_id = uuid.uuid4()
    db_session.add(
        UserProfile(
            id=admin_id,
            email="superadmin@shopnojatra.com",
            display_name="Super Admin",
            role="admin",
            is_verified=True,
        )
    )
    db_session.add(
        AdminUser(
            user_id=admin_id,
            role="super_admin",
            status="active",
            permissions={},
        )
    )
    await db_session.commit()
    token = make_test_jwt(admin_id, email="superadmin@shopnojatra.com", role="admin")
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_admin_customer_directory_crm_and_export(
    client: AsyncClient, db_session: AsyncSession
):
    headers = await _seed_super_admin(db_session)

    # 1. Create a customer via CRM endpoint
    create_res = await client.post(
        "/api/v1/admin/users",
        headers=headers,
        json={
            "email": "rafiq.traveler@example.com",
            "first_name": "Rafiq",
            "last_name": "Ahmed",
            "phone": "+8801711000111",
            "nationality": "Bangladesh",
            "vip_tier": "gold",
            "is_verified": False,
        },
    )
    assert create_res.status_code == 201, create_res.text
    customer = create_res.json()["data"]
    customer_id = uuid.UUID(customer["id"])
    assert customer["full_name"] == "Rafiq Ahmed"
    assert customer["vip_tier"] == "gold"

    # Seed a booking for this customer to test booking history & spend aggregation
    db_session.add(
        Booking(
            user_id=customer_id,
            booking_reference="SJ-CRM-001",
            product_type="tour",
            status="confirmed",
            destination_city="Cox's Bazar",
            final_price=15500.0,
            total_price=15500.0,
            currency="BDT",
        )
    )
    await db_session.commit()

    # 2. List & filter customers
    list_res = await client.get(
        "/api/v1/admin/users",
        headers=headers,
        params={"search": "Rafiq", "country": "Bangladesh"},
    )
    assert list_res.status_code == 200, list_res.text
    list_data = list_res.json()["data"]
    assert list_data["total"] == 1
    assert list_data["items"][0]["total_bookings"] == 1
    assert list_data["items"][0]["total_spend_bdt"] == 15500.0

    # 3. Get Customer 360 detail
    detail_res = await client.get(f"/api/v1/admin/users/{customer_id}", headers=headers)
    assert detail_res.status_code == 200, detail_res.text
    detail = detail_res.json()["data"]
    assert detail["booking_summary"]["confirmed"] == 1
    assert detail["booking_history"][0]["booking_reference"] == "SJ-CRM-001"

    # 4. Verify + add CRM note + upgrade VIP tier
    patch_res = await client.patch(
        f"/api/v1/admin/users/{customer_id}",
        headers=headers,
        json={
            "action": "verify",
            "vip_tier": "diamond",
            "crm_note": "Frequent Cox's Bazar corporate flyer.",
        },
    )
    assert patch_res.status_code == 200, patch_res.text
    updated = patch_res.json()["data"]
    assert updated["is_verified"] is True
    assert updated["vip_tier"] == "diamond"
    assert len(updated["crm_notes"]) == 1

    # 5. Bulk suspend & verify audit log
    bulk_res = await client.post(
        "/api/v1/admin/users/bulk-action",
        headers=headers,
        json={"user_ids": [str(customer_id)], "action": "suspend", "reason": "Review check"},
    )
    assert bulk_res.status_code == 200, bulk_res.text
    assert bulk_res.json()["data"]["updated_count"] == 1

    # 6. Export CSV
    csv_res = await client.get("/api/v1/admin/users/export.csv", headers=headers)
    assert csv_res.status_code == 200
    assert "text/csv" in csv_res.headers["content-type"]
    assert "rafiq.traveler@example.com" in csv_res.text

    logs = (
        await db_session.execute(
            select(AdminAuditLog).where(AdminAuditLog.module == "users")
        )
    ).scalars().all()
    assert len(logs) >= 3


@pytest.mark.asyncio
async def test_admin_coupons_routes_and_campaign_toggle(
    client: AsyncClient, db_session: AsyncSession
):
    headers = await _seed_super_admin(db_session)
    now = datetime.now(timezone.utc)

    # Static routes (/analytics, /campaigns, /redemptions) must NOT collide with /{promo_code_id}
    analytics_res = await client.get("/api/v1/admin/coupons/analytics", headers=headers)
    assert analytics_res.status_code == 200, analytics_res.text

    redemptions_res = await client.get("/api/v1/admin/coupons/redemptions", headers=headers)
    assert redemptions_res.status_code == 200, redemptions_res.text

    # Create campaign
    camp_res = await client.post(
        "/api/v1/admin/coupons/campaigns",
        headers=headers,
        json={
            "name": "Winter Cox's Bazar Campaign",
            "slug": "winter-cox-2026",
            "channel": "app",
            "budget_paisa": 500000,
            "starts_at": now.isoformat(),
            "expires_at": (now + timedelta(days=30)).isoformat(),
            "is_active": True,
        },
    )
    assert camp_res.status_code == 201, camp_res.text
    camp_id = camp_res.json()["data"]["id"]

    # List campaigns
    list_camp_res = await client.get("/api/v1/admin/coupons/campaigns", headers=headers)
    assert list_camp_res.status_code == 200, list_camp_res.text
    assert len(list_camp_res.json()["data"]) == 1

    # Toggle campaign status via PATCH /campaigns/{id}
    toggle_camp_res = await client.patch(
        f"/api/v1/admin/coupons/campaigns/{camp_id}",
        headers=headers,
        json={"is_active": False},
    )
    assert toggle_camp_res.status_code == 200, toggle_camp_res.text
    assert toggle_camp_res.json()["data"]["is_active"] is False

    # Create promo code linked to campaign + list filtered by service
    promo_res = await client.post(
        "/api/v1/admin/coupons",
        headers=headers,
        json={
            "code": "WINTER20",
            "description": "20% winter promo",
            "discount_type": "percentage",
            "discount_amount": 20,
            "applicable_services": ["tour", "hotel"],
            "starts_at": now.isoformat(),
            "is_active": True,
            "campaign_id": camp_id,
        },
    )
    assert promo_res.status_code == 201, promo_res.text
    promo_id = promo_res.json()["data"]["id"]

    filter_res = await client.get(
        "/api/v1/admin/coupons",
        headers=headers,
        params={"service": "tour"},
    )
    assert filter_res.status_code == 200, filter_res.text
    assert filter_res.json()["data"]["total"] == 1

    toggle_promo_res = await client.post(
        f"/api/v1/admin/coupons/{promo_id}/toggle",
        headers=headers,
    )
    assert toggle_promo_res.status_code == 200
    assert toggle_promo_res.json()["data"]["is_active"] is False
