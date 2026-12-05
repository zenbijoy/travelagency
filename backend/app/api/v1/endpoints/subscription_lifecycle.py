"""
SaaS Subscription Lifecycle, Entitlements & Usage Metering Endpoints (/api/v1/subscriptions/...).
"""

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import PermissionDeniedError
from app.schemas.common import StandardResponse
from app.schemas.subscription_lifecycle import (
    CancelSubscriptionRequest,
    ChangePlanRequest,
    EntitlementCheckResponse,
    EntitlementOverrideRequest,
    StartSubscriptionRequest,
    TenantEntitlementsSummaryResponse,
    TenantSubscriptionResponse,
    UsageRecordRequest,
    UsageRecordResponse,
)
from app.schemas.user import CurrentUser
from app.services.entitlement_service import EntitlementService
from app.services.subscription_lifecycle_service import SubscriptionLifecycleService

router = APIRouter(tags=["SaaS Subscriptions & Entitlements"])


def _resolve_tenant_id(current_user: CurrentUser) -> uuid.UUID:
    tenant_id = (
        getattr(current_user, "tenant_id", None)
        or getattr(current_user, "agency_id", None)
        or getattr(current_user, "hotel_id", None)
    )
    if not tenant_id:
        raise PermissionDeniedError(
            "An active tenant, agency, or hotel membership is required for subscription operations."
        )
    return tenant_id


@router.get(
    "/subscriptions/current",
    response_model=StandardResponse[Optional[TenantSubscriptionResponse]],
)
async def get_current_subscription(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = SubscriptionLifecycleService(db)
    sub = await service.get_current_subscription(tenant_id)
    return StandardResponse(
        success=True,
        message="Subscription retrieved successfully" if sub else "No active subscription found",
        data=sub,
    )


@router.post(
    "/subscriptions/start",
    response_model=StandardResponse[TenantSubscriptionResponse],
    status_code=status.HTTP_201_CREATED,
)
async def start_subscription(
    payload: StartSubscriptionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = SubscriptionLifecycleService(db)
    sub = await service.start_subscription(tenant_id, current_user.id, payload)
    return StandardResponse(success=True, message="Subscription started", data=sub)


@router.post(
    "/subscriptions/change-plan",
    response_model=StandardResponse[TenantSubscriptionResponse],
)
async def change_subscription_plan(
    payload: ChangePlanRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = SubscriptionLifecycleService(db)
    sub = await service.change_plan(tenant_id, current_user.id, payload)
    return StandardResponse(success=True, message="Subscription plan updated", data=sub)


@router.post(
    "/subscriptions/cancel",
    response_model=StandardResponse[TenantSubscriptionResponse],
)
async def cancel_subscription(
    payload: CancelSubscriptionRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = SubscriptionLifecycleService(db)
    sub = await service.cancel_subscription(tenant_id, current_user.id, payload)
    return StandardResponse(success=True, message="Subscription cancelled", data=sub)


@router.post(
    "/subscriptions/reactivate",
    response_model=StandardResponse[TenantSubscriptionResponse],
)
async def reactivate_subscription(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = SubscriptionLifecycleService(db)
    sub = await service.reactivate_subscription(tenant_id, current_user.id)
    return StandardResponse(success=True, message="Subscription reactivated", data=sub)


@router.get(
    "/subscriptions/entitlements",
    response_model=StandardResponse[TenantEntitlementsSummaryResponse],
)
async def get_tenant_entitlements(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = EntitlementService(db)
    summary = await service.get_summary(tenant_id)
    return StandardResponse(success=True, message="Entitlements resolved", data=summary)


@router.get(
    "/subscriptions/entitlements/{feature_key}",
    response_model=StandardResponse[EntitlementCheckResponse],
)
async def check_tenant_entitlement(
    feature_key: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = EntitlementService(db)
    check = await service.check_entitlement(tenant_id, feature_key)
    return StandardResponse(success=True, message="Entitlement checked", data=check)


@router.post(
    "/subscriptions/usage",
    response_model=StandardResponse[UsageRecordResponse],
)
async def record_tenant_usage(
    payload: UsageRecordRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    tenant_id = _resolve_tenant_id(current_user)
    service = EntitlementService(db)
    usage = await service.record_usage(tenant_id, payload)
    return StandardResponse(success=True, message="Usage recorded", data=usage)


@router.post(
    "/admin/subscriptions/{tenant_id}/overrides",
    response_model=StandardResponse[dict],
)
async def upsert_tenant_entitlement_override(
    tenant_id: uuid.UUID,
    payload: EntitlementOverrideRequest,
    admin_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    service = EntitlementService(db)
    ov = await service.upsert_override(tenant_id, admin_user.id, payload)
    return StandardResponse(
        success=True,
        message="Tenant entitlement override saved",
        data={
            "id": str(ov.id),
            "tenant_id": str(ov.tenant_id),
            "feature_key": ov.feature_key,
            "enabled": ov.enabled,
            "limit_value": ov.limit_value,
        },
    )
