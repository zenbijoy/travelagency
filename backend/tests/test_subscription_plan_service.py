"""
Unit and Integration Tests for SubscriptionPlanService.
"""

from decimal import Decimal
import uuid
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, BadRequestError
from app.models.subscription_plan import SubscriptionPlan, SubscriptionPlanVersion
from app.schemas.subscription import PlanCreate, PlanUpdate, PlanVersionCreate
from app.services.subscription_plan_service import SubscriptionPlanService


@pytest.mark.asyncio
async def test_create_plan_success_with_version_one(db_session: AsyncSession):
    """Creating a new plan automatically creates Version 1 snapshot."""
    payload = PlanCreate(
        name="Agency Starter",
        slug="agency-starter",
        description="Starter tier for boutique travel agencies",
        plan_type="agency",
        price_monthly_cents=500000,  # 5,000.00 BDT
        price_annual_cents=5000000,  # 50,000.00 BDT
        currency="BDT",
        trial_duration_days=14,
        features={"white_label": False, "priority_support": False},
        limits={"max_monthly_bookings": 100, "max_staff_members": 3},
        sort_order=10,
    )

    admin_id = uuid.uuid4()
    plan = await SubscriptionPlanService.create_plan(
        db=db_session,
        payload=payload,
        created_by_user_id=admin_id,
    )

    assert plan is not None
    assert plan.id is not None
    assert plan.name == "Agency Starter"
    assert plan.slug == "agency-starter"
    assert plan.price_monthly_cents == 500000
    assert plan.price_monthly == Decimal("5000.00")
    assert plan.price_annual == Decimal("50000.00")
    assert plan.currency == "BDT"
    assert plan.is_active is True
    assert plan.is_public is True

    # Verify Version 1 snapshot
    assert len(plan.versions) == 1
    v1 = plan.versions[0]
    assert v1.version == 1
    assert v1.price_monthly_cents == 500000
    assert v1.price_annual_cents == 5000000
    assert v1.is_default is True
    assert v1.effective_at is not None
    assert v1.expires_at is None
    assert v1.features == {"white_label": False, "priority_support": False}


@pytest.mark.asyncio
async def test_duplicate_slug_raises_conflict_error(db_session: AsyncSession):
    """Enforce unique slug constraint across subscription plans."""
    payload = PlanCreate(
        name="Pro Agency",
        slug="agency-pro",
        price_monthly_cents=1000000,
        currency="BDT",
    )
    await SubscriptionPlanService.create_plan(db=db_session, payload=payload)

    # Attempt duplicate creation
    duplicate_payload = PlanCreate(
        name="Another Pro Agency",
        slug="agency-pro",
        price_monthly_cents=1200000,
        currency="BDT",
    )
    with pytest.raises(ConflictError) as exc_info:
        await SubscriptionPlanService.create_plan(db=db_session, payload=duplicate_payload)

    assert "already exists" in str(exc_info.value.detail)


@pytest.mark.asyncio
async def test_list_plans_with_filters(db_session: AsyncSession):
    """Test plan listing with pagination, public and active filters."""
    p1 = PlanCreate(
        name="Active Public Agency",
        slug="agency-active-pub",
        plan_type="agency",
        price_monthly_cents=200000,
        status="active",
        trial_duration_locked=False,
    )
    p2 = PlanCreate(
        name="Inactive Agency",
        slug="agency-inactive",
        plan_type="agency",
        price_monthly_cents=400000,
        status="inactive",
    )
    p3 = PlanCreate(
        name="Hotel Pro",
        slug="hotel-pro",
        plan_type="hotel",
        price_monthly_cents=800000,
        status="active",
    )

    await SubscriptionPlanService.create_plan(db=db_session, payload=p1)
    await SubscriptionPlanService.create_plan(db=db_session, payload=p2)
    await SubscriptionPlanService.create_plan(db=db_session, payload=p3)

    # 1. Public active only
    pub_plans, total = await SubscriptionPlanService.list_plans(
        db=db_session,
        is_public_only=True,
    )
    assert total == 2
    slugs = [p.slug for p in pub_plans]
    assert "agency-active-pub" in slugs
    assert "hotel-pro" in slugs
    assert "agency-inactive" not in slugs

    # 2. Filter by plan_type
    hotel_plans, hotel_total = await SubscriptionPlanService.list_plans(
        db=db_session,
        plan_type="hotel",
    )
    assert hotel_total == 1
    assert hotel_plans[0].slug == "hotel-pro"


@pytest.mark.asyncio
async def test_update_plan_metadata(db_session: AsyncSession):
    """Non-commercial metadata updates modify descriptive fields without mutating versions."""
    plan = await SubscriptionPlanService.create_plan(
        db=db_session,
        payload=PlanCreate(
            name="Original Name",
            slug="orig-slug",
            price_monthly_cents=300000,
            currency="BDT",
        ),
    )

    updated = await SubscriptionPlanService.update_plan_metadata(
        db=db_session,
        plan_id=plan.id,
        payload=PlanUpdate(
            name="Renamed Agency Plan",
            description="Updated description",
            sort_order=50,
        ),
    )

    assert updated.name == "Renamed Agency Plan"
    assert updated.description == "Updated description"
    assert updated.sort_order == 50
    assert updated.price_monthly_cents == 300000
    assert len(updated.versions) == 1


@pytest.mark.asyncio
async def test_create_new_version_preserves_historical_pricing(db_session: AsyncSession):
    """Creating version 2 updates plan pricing and preserves immutable historical version 1."""
    plan = await SubscriptionPlanService.create_plan(
        db=db_session,
        payload=PlanCreate(
            name="Evolving Plan",
            slug="evolving-plan",
            price_monthly_cents=500000,
            price_annual_cents=5000000,
            currency="BDT",
            features={"tier": 1},
        ),
    )

    v1_id = plan.versions[0].id

    # Create new commercial version
    new_v_payload = PlanVersionCreate(
        price_monthly_cents=750000,  # Price increase to 7,500.00 BDT
        price_annual_cents=7500000,
        currency="BDT",
        features={"tier": 2, "added_feature": True},
        is_default=True,
    )

    v2 = await SubscriptionPlanService.create_new_version(
        db=db_session,
        plan_id=plan.id,
        payload=new_v_payload,
    )

    assert v2.version == 2
    assert v2.price_monthly_cents == 750000
    assert v2.price_monthly == Decimal("7500.00")
    assert v2.is_default is True
    assert v2.expires_at is None

    # Fetch updated plan with all versions
    reloaded_plan = await SubscriptionPlanService.get_plan_by_id(db=db_session, plan_id=plan.id)
    assert reloaded_plan is not None
    assert reloaded_plan.price_monthly_cents == 750000
    assert len(reloaded_plan.versions) == 2

    # Verify version 1 was expired and preserved with historical price
    versions_by_num = {v.version: v for v in reloaded_plan.versions}
    v1_hist = versions_by_num[1]
    assert v1_hist.id == v1_id
    assert v1_hist.price_monthly_cents == 500000  # UNTOUCHED 5,000.00 BDT
    assert v1_hist.expires_at is not None  # Successfully expired
    assert v1_hist.features == {"tier": 1}


@pytest.mark.asyncio
async def test_archive_plan_and_block_new_versions(db_session: AsyncSession):
    """Archiving a plan sets status to archived and blocks future version mutations."""
    plan = await SubscriptionPlanService.create_plan(
        db=db_session,
        payload=PlanCreate(
            name="Legacy Tier",
            slug="legacy-tier",
            price_monthly_cents=100000,
            currency="BDT",
        ),
    )

    archived = await SubscriptionPlanService.archive_plan(db=db_session, plan_id=plan.id)
    assert archived.status == "archived"
    assert archived.is_active is False
    assert archived.is_public is False

    # Attempting to create new version on archived plan raises BadRequestError
    with pytest.raises(BadRequestError) as exc_info:
        await SubscriptionPlanService.create_new_version(
            db=db_session,
            plan_id=plan.id,
            payload=PlanVersionCreate(
                price_monthly_cents=150000,
                currency="BDT",
            ),
        )
    assert "archived" in str(exc_info.value.detail)
