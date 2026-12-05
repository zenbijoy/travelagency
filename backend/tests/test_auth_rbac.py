"""
Test Zero-Trust JWT Authentication and RBAC Role Enforcement.
"""

import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.hotel import Hotel
from app.models.tenant import Tenant, TenantMembership
from app.models.user import AdminUser, Agency, HotelStaff, UserProfile
from tests.conftest import make_test_jwt


@pytest.mark.asyncio
async def test_auth_me_unauthorized(client: AsyncClient):
    """Accessing /me without Authorization header returns 401."""
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    data = resp.json()
    assert data["code"] == "UNAUTHORIZED"
    assert "correlation_id" in data


@pytest.mark.asyncio
async def test_auth_me_valid_jwt(client: AsyncClient):
    """Accessing /me with valid Supabase JWT returns resolved CurrentUser profile."""
    user_id = uuid.uuid4()
    token = make_test_jwt(user_id, email="guest@shopnojatra.com", role="user")

    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    res_json = resp.json()
    assert res_json["success"] is True
    assert res_json["data"]["email"] == "guest@shopnojatra.com"
    assert res_json["data"]["role"] == "user"
    assert res_json["data"]["is_active_admin"] is False
    assert res_json["data"]["effective_permissions"] == []
    assert res_json["data"]["tenant_memberships"] == []


@pytest.mark.asyncio
async def test_auth_admin_role_resolution(client: AsyncClient, db_session: AsyncSession):
    """User registered in admin_users table is elevated to ADMIN role with server permissions."""
    admin_uuid = uuid.uuid4()
    admin_entry = AdminUser(
        user_id=admin_uuid,
        role="finance_admin",
        permissions={"audit.view": True, "refunds.reject": False},
        status="active",
    )
    db_session.add(admin_entry)
    await db_session.commit()

    token = make_test_jwt(admin_uuid, email="superadmin@shopnojatra.com", role="user")
    resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["role"] == "admin"
    assert data["admin_role"] == "finance_admin"
    assert data["is_active_admin"] is True
    assert "admin" in data["roles"]
    assert "refunds.approve" in data["effective_permissions"]
    assert "refunds.reject" not in data["effective_permissions"]


@pytest.mark.asyncio
async def test_auth_agency_hotel_and_tenant_memberships_resolved(
    client: AsyncClient, db_session: AsyncSession
):
    """/me resolves agency, hotel, and tenant memberships from DB and blocks profile spoofing."""
    agency_user_id = uuid.uuid4()
    hotel_user_id = uuid.uuid4()

    db_session.add(
        UserProfile(
            id=agency_user_id,
            email="owner@dhakatours.com",
            display_name="Tariqul Agency",
            role="admin",  # Untrusted profile tag must NEVER grant admin
        )
    )
    agency = Agency(
        owner_user_id=agency_user_id,
        name="Dhaka Heritage Tours",
        slug=f"dhaka-heritage-{uuid.uuid4().hex[:6]}",
        email="owner@dhakatours.com",
        status="active",
    )
    tenant = Tenant(
        name="Dhaka Heritage Tenant",
        slug=f"dhaka-tenant-{uuid.uuid4().hex[:6]}",
        status="active",
    )
    hotel = Hotel(
        name="Cox Bay Resort",
        slug=f"cox-bay-{uuid.uuid4().hex[:6]}",
        city="Cox's Bazar",
        country="Bangladesh",
    )
    db_session.add_all([agency, tenant, hotel])
    await db_session.flush()

    db_session.add(
        TenantMembership(
            tenant_id=tenant.id,
            user_id=agency_user_id,
            role="owner",
            status="active",
        )
    )
    db_session.add(
        HotelStaff(
            hotel_id=hotel.id,
            user_id=hotel_user_id,
            role="hotel_admin",
            status="active",
        )
    )
    await db_session.commit()

    # Agency user
    agency_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {make_test_jwt(agency_user_id, email='owner@dhakatours.com')}"},
    )
    assert agency_resp.status_code == 200
    a_data = agency_resp.json()["data"]
    assert a_data["role"] == "agency"
    assert a_data["is_active_admin"] is False
    assert a_data["agency_id"] == str(agency.id)
    assert a_data["agency_name"] == "Dhaka Heritage Tours"
    assert a_data["agency_role"] == "AGENCY_OWNER"
    assert a_data["active_tenant_id"] == str(tenant.id)
    assert len(a_data["tenant_memberships"]) == 1
    assert a_data["full_name"] == "Tariqul Agency"

    # Hotel staff user
    hotel_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {make_test_jwt(hotel_user_id, email='gm@coxbay.com')}"},
    )
    assert hotel_resp.status_code == 200
    h_data = hotel_resp.json()["data"]
    assert h_data["role"] == "hotel_staff"
    assert h_data["hotel_id"] == str(hotel.id)
    assert h_data["hotel_name"] == "Cox Bay Resort"
    assert h_data["hotel_role"] == "hotel_admin"


@pytest.mark.asyncio
async def test_auth_inspect_claims(client: AsyncClient):
    """Accessing /inspect-claims returns decoded JWT metadata and zero-trust security claims."""
    user_id = uuid.uuid4()
    token = make_test_jwt(user_id, email="dev@shopnojatra.com", role="user")

    resp = await client.get("/api/v1/auth/inspect-claims", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    res_json = resp.json()
    assert res_json["success"] is True
    assert res_json["data"]["subject"] == str(user_id)
    assert res_json["data"]["email"] == "dev@shopnojatra.com"
    assert res_json["data"]["resolved_role"] == "user"
    assert "token_audience" in res_json["data"]
