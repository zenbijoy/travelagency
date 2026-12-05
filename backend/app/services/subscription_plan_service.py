"""
Subscription Plan Engine Service Layer.

Handles transactionally secure plan creation, versioning, metadata updates,
and archival. Preserves historical pricing models for active and past subscriptions.
"""

from datetime import datetime, timezone
import logging
from typing import List, Optional, Tuple
import uuid
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import ConflictError, NotFoundError, BadRequestError
from app.models.subscription_plan import SubscriptionPlan, SubscriptionPlanVersion
from app.schemas.subscription import PlanCreate, PlanUpdate, PlanVersionCreate

logger = logging.getLogger(__name__)


class SubscriptionPlanService:
    """Enterprise SaaS Subscription Plan Management Service."""

    @staticmethod
    async def create_plan(
        db: AsyncSession,
        payload: PlanCreate,
        created_by_user_id: Optional[uuid.UUID] = None,
    ) -> SubscriptionPlan:
        """
        Create a new commercial plan and its initial Version 1 snapshot.
        Enforces slug uniqueness and atomicity.
        """
        # 1. Enforce unique slug
        existing = await SubscriptionPlanService.get_plan_by_slug(db, payload.slug)
        if existing:
            raise ConflictError(
                f"Subscription plan with slug '{payload.slug}' already exists",
                code="PLAN_SLUG_CONFLICT",
            )

        # 2. Instantiate Plan
        plan = SubscriptionPlan(
            name=payload.name,
            slug=payload.slug,
            description=payload.description,
            plan_type=payload.plan_type,
            price_monthly_cents=payload.price_monthly_cents,
            price_annual_cents=payload.price_annual_cents,
            currency=payload.currency,
            trial_duration_days=payload.trial_duration_days,
            trial_duration_locked=payload.trial_duration_locked,
            status=payload.status,
            features=payload.features,
            limits=payload.limits,
            commission_config=payload.commission_config,
            sort_order=payload.sort_order,
        )
        db.add(plan)
        await db.flush()

        # 3. Instantiate Version 1
        now = datetime.now(timezone.utc)
        initial_version = SubscriptionPlanVersion(
            plan_id=plan.id,
            version=1,
            price_monthly_cents=payload.price_monthly_cents,
            price_annual_cents=payload.price_annual_cents,
            currency=payload.currency,
            features=payload.features,
            limits=payload.limits,
            commission_config=payload.commission_config,
            effective_at=now,
            is_default=True,
        )
        db.add(initial_version)
        await db.commit()

        # 4. Refresh plan with versions loaded
        return await SubscriptionPlanService.get_plan_by_id(db, plan.id)  # type: ignore

    @staticmethod
    async def get_plan_by_id(
        db: AsyncSession,
        plan_id: uuid.UUID,
    ) -> Optional[SubscriptionPlan]:
        """Fetch plan by UUID with preloaded version history."""
        stmt = (
            select(SubscriptionPlan)
            .where(SubscriptionPlan.id == plan_id)
            .options(selectinload(SubscriptionPlan.versions))
            .execution_options(populate_existing=True)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_plan_by_slug(
        db: AsyncSession,
        slug: str,
    ) -> Optional[SubscriptionPlan]:
        """Fetch plan by URL slug with preloaded version history."""
        stmt = (
            select(SubscriptionPlan)
            .where(SubscriptionPlan.slug == slug.strip().lower())
            .options(selectinload(SubscriptionPlan.versions))
            .execution_options(populate_existing=True)
        )
        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def list_plans(
        db: AsyncSession,
        plan_type: Optional[str] = None,
        status: Optional[str] = None,
        is_public_only: bool = False,
        is_active_only: bool = False,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[SubscriptionPlan], int]:
        """
        List plans with optional filters and pagination.
        Returns (items, total_count).
        """
        stmt = select(SubscriptionPlan)

        if plan_type:
            stmt = stmt.where(SubscriptionPlan.plan_type == plan_type.lower())

        if status:
            stmt = stmt.where(SubscriptionPlan.status == status.lower())
        elif is_active_only:
            stmt = stmt.where(SubscriptionPlan.status == "active")

        if is_public_only:
            stmt = stmt.where(
                SubscriptionPlan.status == "active",
                SubscriptionPlan.trial_duration_locked.is_(False),
            )

        # Count total
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = (await db.execute(count_stmt)).scalar() or 0

        # Order and paginate
        stmt = (
            stmt.order_by(SubscriptionPlan.sort_order.asc(), SubscriptionPlan.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .options(selectinload(SubscriptionPlan.versions))
        )
        result = await db.execute(stmt)
        plans = list(result.scalars().all())

        return plans, total

    @staticmethod
    async def update_plan_metadata(
        db: AsyncSession,
        plan_id: uuid.UUID,
        payload: PlanUpdate,
    ) -> SubscriptionPlan:
        """
        Update non-commercial metadata or status of a plan.
        Price/quota changes must go through create_new_version to preserve audit history.
        """
        plan = await SubscriptionPlanService.get_plan_by_id(db, plan_id)
        if not plan:
            raise NotFoundError("SubscriptionPlan", plan_id)

        update_data = payload.model_dump(exclude_unset=True)
        for key, value in update_data.items():
            setattr(plan, key, value)

        plan.updated_at = datetime.now(timezone.utc)
        await db.commit()
        return await SubscriptionPlanService.get_plan_by_id(db, plan.id)  # type: ignore

    @staticmethod
    async def create_new_version(
        db: AsyncSession,
        plan_id: uuid.UUID,
        payload: PlanVersionCreate,
    ) -> SubscriptionPlanVersion:
        """
        Create a new commercial terms version for a plan.
        Atomically sets expires_at on previous version and updates current plan pricing.
        """
        plan = await SubscriptionPlanService.get_plan_by_id(db, plan_id)
        if not plan:
            raise NotFoundError("SubscriptionPlan", plan_id)

        if plan.status == "archived":
            raise BadRequestError(
                "Cannot create new versions for an archived subscription plan",
                code="ARCHIVED_PLAN_MODIFICATION_BLOCKED",
            )

        # 1. Fetch latest version number with row lock
        latest_stmt = (
            select(SubscriptionPlanVersion)
            .where(SubscriptionPlanVersion.plan_id == plan_id)
            .order_by(SubscriptionPlanVersion.version.desc())
            .limit(1)
            .with_for_update()
        )
        latest_res = await db.execute(latest_stmt)
        latest_version = latest_res.scalar_one_or_none()

        next_version_num = (latest_version.version + 1) if latest_version else 1
        now = datetime.now(timezone.utc)

        # 2. Expire old version
        if latest_version:
            latest_version.expires_at = now
            if payload.is_default:
                latest_version.is_default = False

        # 3. Create new version
        new_version = SubscriptionPlanVersion(
            plan_id=plan.id,
            version=next_version_num,
            price_monthly_cents=payload.price_monthly_cents,
            price_annual_cents=payload.price_annual_cents,
            currency=payload.currency,
            features=payload.features or plan.features,
            limits=payload.limits or plan.limits,
            commission_config=payload.commission_config or plan.commission_config,
            effective_at=now,
            is_default=payload.is_default or (latest_version is None),
        )
        db.add(new_version)
        if plan.versions is not None:
            plan.versions.insert(0, new_version)

        # 4. Mirror active pricing on parent plan for fast lookups
        plan.price_monthly_cents = payload.price_monthly_cents
        plan.price_annual_cents = payload.price_annual_cents
        plan.currency = payload.currency
        if payload.features:
            plan.features = payload.features
        if payload.limits:
            plan.limits = payload.limits
        if payload.commission_config:
            plan.commission_config = payload.commission_config
        plan.updated_at = now

        await db.commit()
        return new_version

    @staticmethod
    async def archive_plan(
        db: AsyncSession,
        plan_id: uuid.UUID,
    ) -> SubscriptionPlan:
        """
        Soft-deactivate and archive a subscription plan.
        Prevents new subscription creation while preserving all billing and historical integrity.
        """
        plan = await SubscriptionPlanService.get_plan_by_id(db, plan_id)
        if not plan:
            raise NotFoundError("SubscriptionPlan", plan_id)

        plan.status = "archived"
        plan.updated_at = datetime.now(timezone.utc)
        await db.commit()
        return await SubscriptionPlanService.get_plan_by_id(db, plan.id)  # type: ignore

    @staticmethod
    async def get_plan_versions(
        db: AsyncSession,
        plan_id: uuid.UUID,
    ) -> List[SubscriptionPlanVersion]:
        """Fetch chronological list of plan versions."""
        plan = await SubscriptionPlanService.get_plan_by_id(db, plan_id)
        if not plan:
            raise NotFoundError("SubscriptionPlan", plan_id)

        stmt = (
            select(SubscriptionPlanVersion)
            .where(SubscriptionPlanVersion.plan_id == plan_id)
            .order_by(SubscriptionPlanVersion.version.desc())
        )
        result = await db.execute(stmt)
        return list(result.scalars().all())
