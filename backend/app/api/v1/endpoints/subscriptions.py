"""
Subscription Plans API Endpoints.

Provides:
- Public catalog routes for tier discovery (/api/v1/plans)
- Zero-Trust protected Administrator routes for plan creation, versioning, and lifecycle (/api/v1/admin/plans)
"""

import math
from typing import List, Optional
import uuid
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin
from app.core.exceptions import NotFoundError
from app.models.subscription_plan import SubscriptionPlan, SubscriptionPlanVersion
from app.schemas.common import PaginatedResponse, StandardResponse
from app.schemas.subscription import (
    PlanCreate,
    PlanPublicResponse,
    PlanResponse,
    PlanUpdate,
    PlanVersionCreate,
    PlanVersionResponse,
)
from app.schemas.user import CurrentUser
from app.services.subscription_plan_service import SubscriptionPlanService

router = APIRouter()


def map_plan_to_response(plan: SubscriptionPlan) -> PlanResponse:
    """Format full internal/admin plan representation with version details."""
    versions = [PlanVersionResponse.model_validate(v) for v in (plan.versions or [])]
    active_version = versions[0] if versions else None
    return PlanResponse(
        id=plan.id,
        name=plan.name,
        slug=plan.slug,
        description=plan.description,
        plan_type=plan.plan_type,
        price_monthly_cents=plan.price_monthly_cents,
        price_annual_cents=plan.price_annual_cents,
        price_monthly=plan.price_monthly,
        price_annual=plan.price_annual,
        currency=plan.currency,
        trial_duration_days=plan.trial_duration_days,
        trial_duration_locked=plan.trial_duration_locked,
        status=plan.status,
        is_active=plan.is_active,
        is_public=plan.is_public,
        features=plan.features or {},
        limits=plan.limits or {},
        commission_config=plan.commission_config or {},
        sort_order=plan.sort_order,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        active_version=active_version,
        versions=versions,
    )


def map_plan_to_public_response(plan: SubscriptionPlan) -> PlanPublicResponse:
    """Sanitize plan response for public catalog viewing."""
    active_ver = plan.versions[0] if plan.versions else None
    return PlanPublicResponse(
        id=plan.id,
        name=plan.name,
        slug=plan.slug,
        description=plan.description,
        plan_type=plan.plan_type,
        price_monthly_cents=plan.price_monthly_cents,
        price_annual_cents=plan.price_annual_cents,
        price_monthly=plan.price_monthly,
        price_annual=plan.price_annual,
        currency=plan.currency,
        trial_duration_days=plan.trial_duration_days,
        features=plan.features or {},
        limits=plan.limits or {},
        sort_order=plan.sort_order,
        active_version_number=active_ver.version if active_ver else None,
    )


# ============================================================================
# PUBLIC PLAN CATALOG (Read-Only)
# ============================================================================

@router.get(
    "/plans",
    response_model=PaginatedResponse[PlanPublicResponse],
    tags=["Public Subscription Catalog"],
)
async def list_public_plans(
    plan_type: Optional[str] = Query(None, description="Filter by tenant type (agency, hotel, merchant, enterprise)"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Page size"),
    db: AsyncSession = Depends(get_db),
):
    """
    Public discovery endpoint listing active commercial plans.
    Guarantees no administrative data or internal settings leakage.
    """
    plans, total = await SubscriptionPlanService.list_plans(
        db=db,
        plan_type=plan_type,
        is_public_only=True,
        is_active_only=True,
        page=page,
        page_size=page_size,
    )

    items = [map_plan_to_public_response(p) for p in plans]
    total_pages = math.ceil(total / page_size) if total > 0 else 1

    return PaginatedResponse[PlanPublicResponse](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1,
    )


@router.get(
    "/plans/{slug}",
    response_model=StandardResponse[PlanPublicResponse],
    tags=["Public Subscription Catalog"],
)
async def get_public_plan_by_slug(
    slug: str,
    db: AsyncSession = Depends(get_db),
):
    """Retrieve public plan details by unique URL slug."""
    plan = await SubscriptionPlanService.get_plan_by_slug(db=db, slug=slug)
    if not plan or not plan.is_public:
        raise NotFoundError("SubscriptionPlan", slug)

    return StandardResponse[PlanPublicResponse](
        success=True,
        message="Plan retrieved successfully",
        data=map_plan_to_public_response(plan),
    )


# ============================================================================
# ADMINISTRATIVE PLAN ENGINE (Zero-Trust RBAC: Requires require_admin)
# ============================================================================

@router.post(
    "/admin/plans",
    response_model=StandardResponse[PlanResponse],
    status_code=status.HTTP_201_CREATED,
    tags=["Admin Subscription Plans"],
)
async def create_plan(
    payload: PlanCreate,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new commercial plan and its initial Version 1 snapshot.
    Protected by server-side Admin verification.
    """
    plan = await SubscriptionPlanService.create_plan(
        db=db,
        payload=payload,
        created_by_user_id=current_user.id,
    )
    return StandardResponse[PlanResponse](
        success=True,
        message="Subscription plan created successfully with initial Version 1 snapshot",
        data=map_plan_to_response(plan),
    )


@router.get(
    "/admin/plans",
    response_model=PaginatedResponse[PlanResponse],
    tags=["Admin Subscription Plans"],
)
async def list_admin_plans(
    plan_type: Optional[str] = Query(None, description="Filter by tenant type"),
    status: Optional[str] = Query(None, description="Filter by status (active, inactive, archived)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all commercial plans including inactive and archived."""
    plans, total = await SubscriptionPlanService.list_plans(
        db=db,
        plan_type=plan_type,
        status=status,
        is_public_only=False,
        is_active_only=False,
        page=page,
        page_size=page_size,
    )

    items = [map_plan_to_response(p) for p in plans]
    total_pages = math.ceil(total / page_size) if total > 0 else 1

    return PaginatedResponse[PlanResponse](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        has_next=page < total_pages,
        has_prev=page > 1,
    )


@router.get(
    "/admin/plans/{plan_id}",
    response_model=StandardResponse[PlanResponse],
    tags=["Admin Subscription Plans"],
)
async def get_admin_plan(
    plan_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve full plan entity by UUID."""
    plan = await SubscriptionPlanService.get_plan_by_id(db=db, plan_id=plan_id)
    if not plan:
        raise NotFoundError("SubscriptionPlan", plan_id)

    return StandardResponse[PlanResponse](
        success=True,
        message="Plan retrieved successfully",
        data=map_plan_to_response(plan),
    )


@router.patch(
    "/admin/plans/{plan_id}",
    response_model=StandardResponse[PlanResponse],
    tags=["Admin Subscription Plans"],
)
async def update_admin_plan(
    plan_id: uuid.UUID,
    payload: PlanUpdate,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Update non-commercial metadata or status of an existing plan."""
    plan = await SubscriptionPlanService.update_plan_metadata(
        db=db,
        plan_id=plan_id,
        payload=payload,
    )
    return StandardResponse[PlanResponse](
        success=True,
        message="Plan metadata updated successfully",
        data=map_plan_to_response(plan),
    )


@router.post(
    "/admin/plans/{plan_id}/versions",
    response_model=StandardResponse[PlanVersionResponse],
    status_code=status.HTTP_201_CREATED,
    tags=["Admin Subscription Plans"],
)
async def create_plan_version(
    plan_id: uuid.UUID,
    payload: PlanVersionCreate,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Create a new pricing and terms version for an active plan.
    Preserves historical billing contracts without mutating past records.
    """
    version = await SubscriptionPlanService.create_new_version(
        db=db,
        plan_id=plan_id,
        payload=payload,
    )
    return StandardResponse[PlanVersionResponse](
        success=True,
        message="New plan version created and activated successfully",
        data=PlanVersionResponse.model_validate(version),
    )


@router.post(
    "/admin/plans/{plan_id}/archive",
    response_model=StandardResponse[PlanResponse],
    tags=["Admin Subscription Plans"],
)
async def archive_admin_plan(
    plan_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """
    Archive a plan to prevent new sign-ups while maintaining active contracts.
    """
    plan = await SubscriptionPlanService.archive_plan(db=db, plan_id=plan_id)
    return StandardResponse[PlanResponse](
        success=True,
        message="Plan successfully archived",
        data=map_plan_to_response(plan),
    )


@router.get(
    "/admin/plans/{plan_id}/versions",
    response_model=StandardResponse[List[PlanVersionResponse]],
    tags=["Admin Subscription Plans"],
)
async def get_plan_version_history(
    plan_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve full chronological version history of plan terms."""
    versions = await SubscriptionPlanService.get_plan_versions(db=db, plan_id=plan_id)
    data = [PlanVersionResponse.model_validate(v) for v in versions]
    return StandardResponse[List[PlanVersionResponse]](
        success=True,
        message=f"Retrieved {len(data)} plan versions",
        data=data,
    )
