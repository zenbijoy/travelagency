"""
Integration and RBAC Security Tests for Subscription Plan API Endpoints.
"""

import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import AdminUser, UserProfile
from tests.conftest import make_test_jwt


async def _create_admin(db: AsyncSession, email: str = "superadmin@shopnojatra.com") -> str:
    """Create active admin record and return valid authorization Bearer token."""
    admin_id = uuid.uuid4()
    admin_user = AdminUser(
        user_id=admin_id,
        role="super_admin",
        status="active",
        permissions={"all": True},
    )
    db.add(admin_user)
    await db.commit()
    return make_test_jwt(admin_id, email=email, role="user")


@pytest.mark.asyncio
async def test_public_plans_catalog_list_and_slug(client: AsyncClient, db_session: AsyncSession):
    """Public catalog provides read-only plan discovery and suppresses non-public/archived tiers."""
    admin_token = await _create_admin(db_session)

    # 1. Admin creates public active plan
    pub_payload = {
        "name": "Standard Agency",
        "slug": "standard-agency",
        "description": "Public agency tier",
        "plan_type": "agency",
        "price_monthly_cents": 500000,
        "price_annual_cents": 5000000,
        "currency": "BDT",
        "trial_duration_days": 14,
        "trial_duration_locked": False,
        "features": {"api_access": True},
        "limits": {"max_listings": 50},
        "sort_order": 1,
    }
    create_res = await client.post(
        "/api/v1/admin/plans",
        json=pub_payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert create_res.status_code == 201

    # 2. Admin creates inactive private plan
    priv_payload = {
        "name": "Private Enterprise",
        "slug": "private-enterprise",
        "plan_type": "enterprise",
        "price_monthly_cents": 2500000,
        "status": "inactive",
    }
    await client.post(
        "/api/v1/admin/plans",
        json=priv_payload,
        headers={"Authorization": f"Bearer {admin_token}"},
    )

    # 3. Anonymous public client retrieves catalog
    pub_res = await client.get("/api/v1/plans")
    assert pub_res.status_code == 200
    pub_data = pub_res.json()
    assert pub_data["total"] == 1
    assert len(pub_data["items"]) == 1

    item = pub_data["items"][0]
    assert item["slug"] == "standard-agency"
    assert item["price_monthly_cents"] == 500000
    assert item["currency"] == "BDT"
    assert "status" not in item  # No internal administrative field leakage
    assert "trial_duration_locked" not in item

    # 4. Anonymous lookup by slug
    slug_res = await client.get("/api/v1/plans/standard-agency")
    assert slug_res.status_code == 200
    assert slug_res.json()["data"]["name"] == "Standard Agency"

    # 5. Lookup inactive slug returns 404
    priv_slug_res = await client.get("/api/v1/plans/private-enterprise")
    assert priv_slug_res.status_code == 404


@pytest.mark.asyncio
async def test_admin_create_plan_unauthorized_and_forbidden(client: AsyncClient):
    """Enforce Zero-Trust RBAC: Unauthenticated and non-admin requests are blocked."""
    payload = {
        "name": "Attacker Tier",
        "slug": "attacker-tier",
        "price_monthly_cents": 100,
    }

    # 1. Unauthenticated -> 401
    res_unauth = await client.post("/api/v1/admin/plans", json=payload)
    assert res_unauth.status_code == 401

    # 2. Authenticated as standard consumer user -> 403
    user_token = make_test_jwt(uuid.uuid4(), email="consumer@gmail.com", role="user")
    res_forbidden = await client.post(
        "/api/v1/admin/plans",
        json=payload,
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert res_forbidden.status_code == 403


@pytest.mark.asyncio
async def test_admin_full_lifecycle_and_versioning(client: AsyncClient, db_session: AsyncSession):
    """Admin creates plan, updates metadata, creates version 2, and archives plan."""
    admin_token = await _create_admin(db_session)
    auth_headers = {"Authorization": f"Bearer {admin_token}"}

    # 1. Create plan
    create_payload = {
        "name": "Hotel Master",
        "slug": "hotel-master",
        "description": "Flagship hotel management plan",
        "plan_type": "hotel",
        "price_monthly_cents": 800000,
        "price_annual_cents": 8000000,
        "currency": "BDT",
        "trial_duration_days": 30,
        "features": {"channel_manager": True},
        "limits": {"max_rooms": 100},
    }
    create_res = await client.post("/api/v1/admin/plans", json=create_payload, headers=auth_headers)
    assert create_res.status_code == 201
    plan_data = create_res.json()["data"]
    plan_id = plan_data["id"]
    assert plan_data["name"] == "Hotel Master"
    assert plan_data["active_version"]["version"] == 1

    # 2. Update metadata
    patch_payload = {
        "description": "Updated flagship hotel tier description",
        "sort_order": 99,
    }
    patch_res = await client.patch(f"/api/v1/admin/plans/{plan_id}", json=patch_payload, headers=auth_headers)
    assert patch_res.status_code == 200
    assert patch_res.json()["data"]["description"] == "Updated flagship hotel tier description"
    assert patch_res.json()["data"]["sort_order"] == 99

    # 3. Create commercial Version 2
    v2_payload = {
        "price_monthly_cents": 1000000,  # Price adjustment
        "price_annual_cents": 10000000,
        "currency": "BDT",
        "features": {"channel_manager": True, "ai_concierge": True},
        "limits": {"max_rooms": 150},
        "is_default": True,
    }
    v2_res = await client.post(f"/api/v1/admin/plans/{plan_id}/versions", json=v2_payload, headers=auth_headers)
    assert v2_res.status_code == 201
    assert v2_res.json()["data"]["version"] == 2
    assert v2_res.json()["data"]["price_monthly_cents"] == 1000000

    # 4. List versions
    versions_res = await client.get(f"/api/v1/admin/plans/{plan_id}/versions", headers=auth_headers)
    assert versions_res.status_code == 200
    versions_data = versions_res.json()["data"]
    assert len(versions_data) == 2
    assert versions_data[0]["version"] == 2
    assert versions_data[1]["version"] == 1

    # 5. Archive plan
    archive_res = await client.post(f"/api/v1/admin/plans/{plan_id}/archive", headers=auth_headers)
    assert archive_res.status_code == 200
    assert archive_res.json()["data"]["status"] == "archived"

    # 6. Verify public catalog no longer lists archived plan
    pub_res = await client.get("/api/v1/plans")
    assert pub_res.status_code == 200
    assert pub_res.json()["total"] == 0


@pytest.mark.asyncio
async def test_input_validation_errors(client: AsyncClient, db_session: AsyncSession):
    """Enforce strict Pydantic payload validation."""
    admin_token = await _create_admin(db_session)
    auth_headers = {"Authorization": f"Bearer {admin_token}"}

    # Invalid slug (spaces and capitals)
    res1 = await client.post(
        "/api/v1/admin/plans",
        json={"name": "Bad", "slug": "Invalid Slug", "price_monthly_cents": 1000},
        headers=auth_headers,
    )
    assert res1.status_code == 422

    # Negative price
    res2 = await client.post(
        "/api/v1/admin/plans",
        json={"name": "Bad Price", "slug": "bad-price", "price_monthly_cents": -500},
        headers=auth_headers,
    )
    assert res2.status_code == 422

    # Unsupported currency
    res3 = await client.post(
        "/api/v1/admin/plans",
        json={"name": "Bad Curr", "slug": "bad-curr", "price_monthly_cents": 500, "currency": "XYZ"},
        headers=auth_headers,
    )
    assert res3.status_code == 422
