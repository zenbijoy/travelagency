"""
Test Suite for SaaS Subscription Lifecycle, Entitlement Engine & Usage Metering.
"""

import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.subscription_plan import SubscriptionPlan, SubscriptionPlanVersion
from app.models.user import AdminUser, Agency, AgencyTeamMember
from tests.conftest import make_test_jwt


@pytest.fixture
async def setup_saas_entities(db_session: AsyncSession):
    admin_id = uuid.uuid4()
    owner_id = uuid.uuid4()
    outsider_id = uuid.uuid4()

    db_session.add(AdminUser(id=admin_id, user_id=admin_id, role="super_admin", status="active"))

    agency = Agency(
        owner_user_id=owner_id,
        name="Dhaka Explorers Ltd",
        slug=f"dhaka-exp-{uuid.uuid4().hex[:6]}",
        email="ops@dhakaexplorers.com",
        status="active",
    )
    db_session.add(agency)
    await db_session.flush()

    db_session.add(
        AgencyTeamMember(
            agency_id=agency.id,
            user_id=owner_id,
            role="owner",
            status="active",
        )
    )

    starter = SubscriptionPlan(
        name="Starter Agency",
        slug=f"starter-{uuid.uuid4().hex[:6]}",
        plan_type="agency",
        price_monthly_cents=250000,
        price_annual_cents=2500000,
        trial_duration_days=14,
        status="active",
        features={"ai_itinerary": True, "white_label": False},
        limits={"monthly_bookings": 2},
    )
    pro = SubscriptionPlan(
        name="Pro Agency",
        slug=f"pro-{uuid.uuid4().hex[:6]}",
        plan_type="agency",
        price_monthly_cents=750000,
        price_annual_cents=7500000,
        trial_duration_days=0,
        status="active",
        features={"ai_itinerary": True, "white_label": True},
        limits={"monthly_bookings": 5},
    )
    db_session.add_all([starter, pro])
    await db_session.flush()

    v_starter = SubscriptionPlanVersion(
        plan_id=starter.id,
        version=1,
        price_monthly_cents=250000,
        price_annual_cents=2500000,
        features=starter.features,
        limits=starter.limits,
        is_default=True,
    )
    v_pro = SubscriptionPlanVersion(
        plan_id=pro.id,
        version=1,
        price_monthly_cents=750000,
        price_annual_cents=7500000,
        features=pro.features,
        limits=pro.limits,
        is_default=True,
    )
    db_session.add_all([v_starter, v_pro])
    await db_session.commit()

    return {
        "admin_id": admin_id,
        "owner_id": owner_id,
        "outsider_id": outsider_id,
        "agency_id": agency.id,
        "starter_id": starter.id,
        "pro_id": pro.id,
    }


@pytest.mark.asyncio
async def test_subscription_lifecycle_entitlements_and_usage(
    client: AsyncClient, setup_saas_entities
):
    owner_headers = {
        "Authorization": f"Bearer {make_test_jwt(setup_saas_entities['owner_id'], role='authenticated')}"
    }
    admin_headers = {
        "Authorization": f"Bearer {make_test_jwt(setup_saas_entities['admin_id'], role='authenticated')}"
    }
    outsider_headers = {
        "Authorization": f"Bearer {make_test_jwt(setup_saas_entities['outsider_id'], role='authenticated')}"
    }

    # Outsider with no agency/hotel membership must get 403
    denied = await client.get("/api/v1/subscriptions/current", headers=outsider_headers)
    assert denied.status_code == 403

    # 1. Start trial subscription (idempotent)
    idem_key = f"sub-start-{uuid.uuid4().hex[:8]}"
    r_start = await client.post(
        "/api/v1/subscriptions/start",
        json={
            "plan_id": str(setup_saas_entities["starter_id"]),
            "billing_cycle": "monthly",
            "start_trial": True,
            "idempotency_key": idem_key,
        },
        headers=owner_headers,
    )
    assert r_start.status_code == 201, r_start.text
    sub = r_start.json()["data"]
    assert sub["status"] == "trialing"

    # Retry with same idempotency_key returns same subscription
    r_retry = await client.post(
        "/api/v1/subscriptions/start",
        json={
            "plan_id": str(setup_saas_entities["starter_id"]),
            "billing_cycle": "monthly",
            "start_trial": True,
            "idempotency_key": idem_key,
        },
        headers=owner_headers,
    )
    assert r_retry.status_code == 201
    assert r_retry.json()["data"]["id"] == sub["id"]

    # 2. Check entitlement before upgrade (white_label should be False)
    r_wl = await client.get("/api/v1/subscriptions/entitlements/white_label", headers=owner_headers)
    assert r_wl.status_code == 200
    assert r_wl.json()["data"]["allowed"] is False

    # 3. Upgrade to Pro plan -> transitions to active & enables white_label
    r_up = await client.post(
        "/api/v1/subscriptions/change-plan",
        json={"new_plan_id": str(setup_saas_entities["pro_id"])},
        headers=owner_headers,
    )
    assert r_up.status_code == 200, r_up.text
    assert r_up.json()["data"]["status"] == "active"

    r_wl2 = await client.get("/api/v1/subscriptions/entitlements/white_label", headers=owner_headers)
    assert r_wl2.status_code == 200
    assert r_wl2.json()["data"]["allowed"] is True

    # 4. Admin override lowers monthly_bookings limit to 1
    r_ov = await client.post(
        f"/api/v1/admin/subscriptions/{setup_saas_entities['agency_id']}/overrides",
        json={"feature_key": "monthly_bookings", "enabled": True, "limit_value": 1, "reason": "Pilot cap"},
        headers=admin_headers,
    )
    assert r_ov.status_code == 200, r_ov.text

    # Record idempotent usage = 1 -> hits cap
    usage_key = f"use-{uuid.uuid4().hex[:8]}"
    r_use = await client.post(
        "/api/v1/subscriptions/usage",
        json={"metric_key": "monthly_bookings", "quantity": 1, "idempotency_key": usage_key},
        headers=owner_headers,
    )
    assert r_use.status_code == 200
    assert r_use.json()["data"]["total_period_usage"] == 1

    # Duplicate usage event must NOT double count
    r_use_dup = await client.post(
        "/api/v1/subscriptions/usage",
        json={"metric_key": "monthly_bookings", "quantity": 1, "idempotency_key": usage_key},
        headers=owner_headers,
    )
    assert r_use_dup.status_code == 200
    assert r_use_dup.json()["data"]["total_period_usage"] == 1

    # Entitlement check now shows allowed=False, remaining=0, source='override'
    r_chk = await client.get("/api/v1/subscriptions/entitlements/monthly_bookings", headers=owner_headers)
    assert r_chk.status_code == 200
    chk = r_chk.json()["data"]
    assert chk["allowed"] is False
    assert chk["remaining"] == 0
    assert chk["source"] == "override"

    # 5. Cancel & Reactivate
    r_cancel = await client.post(
        "/api/v1/subscriptions/cancel",
        json={"immediate": True, "reason": "Seasonal pause"},
        headers=owner_headers,
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["data"]["status"] == "cancelled"

    r_react = await client.post("/api/v1/subscriptions/reactivate", headers=owner_headers)
    assert r_react.status_code == 200
    assert r_react.json()["data"]["status"] == "active"
