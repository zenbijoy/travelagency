"""
Admin Coupon / Promo Code / Marketing Campaign Endpoints.
Prefix /admin/coupons. Protected by RBAC (`require_admin`,
`require_admin_permission("marketing.campaigns")`) with SHA-256 audit logging.
"""

import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin, require_admin_permission
from app.core.exceptions import ConflictError, NotFoundError
from app.models.admin_ops import AdminAuditLog
from app.models.coupon import CouponRedemption, MarketingCampaign, PromoCode
from app.schemas.common import PaginatedResponse, StandardResponse
from app.schemas.coupon import (
    BulkGenerateRequest,
    BulkGenerateResult,
    CouponAnalytics,
    CouponRedemptionOut,
    DiscountType,
    MarketingCampaignCreate,
    MarketingCampaignOut,
    MarketingCampaignUpdate,
    PromoCodeCreate,
    PromoCodeListQuery,
    PromoCodeOut,
    PromoCodeUpdate,
    PromoCodeValidateRequest,
    PromoCodeValidateResult,
)
from app.services.coupon_service import CouponService

router = APIRouter(prefix="/admin/coupons", tags=["Admin Coupons & Campaigns"])


# ---------------------------------------------------------------------------
# Audit helper
# ---------------------------------------------------------------------------
async def write_coupon_audit_log(
    db: AsyncSession,
    *,
    actor,
    action: str,
    module: str,
    entity_type: str,
    entity_id: str,
    details: Dict[str, Any],
    request: Optional[Request] = None,
) -> None:
    timestamp = datetime.now(timezone.utc)
    canonical = json.dumps(
        {
            "actor_id": str(actor.id),
            "action": action,
            "module": module,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "details": details,
            "timestamp": timestamp.isoformat(),
        },
        sort_keys=True,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    ip_addr = request.client.host if request and request.client else "unknown"
    ua = request.headers.get("user-agent", "unknown") if request else "system"
    db.add(
        AdminAuditLog(
            actor_id=actor.id,
            actor_name=actor.full_name or actor.email or "Platform Admin",
            actor_role=actor.admin_role or "admin",
            action=action,
            module=module,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
            ip_address=ip_addr,
            user_agent=ua,
            integrity_hash=digest,
            created_at=timestamp,
        )
    )


def _promo_code_out(promo: PromoCode) -> PromoCodeOut:
    return PromoCodeOut.model_validate(promo)


# ---------------------------------------------------------------------------
# List promo codes
# ---------------------------------------------------------------------------
@router.get("", response_model=StandardResponse[PaginatedResponse[PromoCodeOut]])
async def list_promo_codes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    is_active: Optional[bool] = Query(None),
    code: Optional[str] = Query(None),
    service: Optional[str] = Query(None),
    campaign_id: Optional[uuid.UUID] = Query(None),
    current_user=Depends(require_admin_permission("marketing.view")),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(PromoCode)
    if is_active is not None:
        stmt = stmt.where(PromoCode.is_active.is_(is_active))
    if code:
        stmt = stmt.where(PromoCode.code.ilike(f"%{code}%"))
    if service:
        stmt = stmt.where(cast(PromoCode.applicable_services, String).ilike(f'%"{service}"%'))
    if campaign_id is not None:
        stmt = stmt.where(PromoCode.campaign_id == campaign_id)

    total = (
        await db.execute(select(func.count()).select_from(stmt.subquery()))
    ).scalar() or 0

    stmt = (
        stmt.order_by(PromoCode.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = (await db.execute(stmt)).scalars().all()

    total_pages = max(1, -(-total // page_size))
    return StandardResponse[PaginatedResponse[PromoCodeOut]](
        success=True,
        message="Promo codes listed",
        data=PaginatedResponse[PromoCodeOut](
            items=[_promo_code_out(p) for p in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_prev=page > 1,
        ),
    )


# ---------------------------------------------------------------------------
# Bulk generate, Validate, Analytics, Campaigns & Redemptions (MUST precede /{promo_code_id})
# ---------------------------------------------------------------------------
@router.post("/bulk-generate", response_model=StandardResponse[BulkGenerateResult])
async def bulk_generate_promo_codes(
    payload: BulkGenerateRequest,
    request: Request,
    current_user=Depends(require_admin_permission("marketing.campaigns")),
    db: AsyncSession = Depends(get_db),
):
    service = CouponService(db)
    result = await service.bulk_generate_codes(payload, current_user.id)
    await write_coupon_audit_log(
        db,
        actor=current_user,
        action="bulk_generate",
        module="coupons",
        entity_type="promo_code",
        entity_id="bulk",
        details={"count": result.generated, "prefix": payload.prefix},
        request=request,
    )
    await db.commit()
    return StandardResponse[BulkGenerateResult](
        success=True, message=f"Generated {result.generated} promo codes", data=result
    )


class _ValidateWrapper(BaseModel):
    result: PromoCodeValidateResult


@router.post("/validate", response_model=StandardResponse[PromoCodeValidateResult])
async def validate_promo_code(
    payload: PromoCodeValidateRequest,
    current_user=Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    service = CouponService(db)
    result = await service.validate_promo_code(payload)
    return StandardResponse[PromoCodeValidateResult](
        success=True,
        message="Promo code validated",
        data=result,
    )


@router.get("/analytics", response_model=StandardResponse[CouponAnalytics])
async def coupon_analytics(
    days: int = Query(30, ge=1, le=365),
    current_user=Depends(require_admin_permission("marketing.view")),
    db: AsyncSession = Depends(get_db),
):
    since = datetime.now(timezone.utc) - timedelta(days=days)

    total_codes = (
        await db.execute(select(func.count(PromoCode.id)))
    ).scalar() or 0
    active_codes = (
        await db.execute(select(func.count(PromoCode.id)).where(PromoCode.is_active.is_(True)))
    ).scalar() or 0
    total_campaigns = (
        await db.execute(select(func.count(MarketingCampaign.id)))
    ).scalar() or 0
    active_campaigns = (
        await db.execute(select(func.count(MarketingCampaign.id)).where(MarketingCampaign.is_active.is_(True)))
    ).scalar() or 0

    redemptions = (
        await db.execute(
            select(
                func.count(CouponRedemption.id).label("cnt"),
                func.coalesce(func.sum(CouponRedemption.discount_paisa), 0).label("total_disc"),
            ).where(CouponRedemption.redeemed_at >= since)
        )
    ).one()
    total_redemptions = redemptions.cnt or 0
    total_discount_paisa = int(redemptions.total_disc or 0)

    campaign_rows = (
        await db.execute(
            select(
                MarketingCampaign.id,
                MarketingCampaign.name,
                MarketingCampaign.budget_paisa,
                MarketingCampaign.spent_paisa,
                func.count(CouponRedemption.id).label("redemptions"),
                func.coalesce(func.sum(CouponRedemption.discount_paisa), 0).label("discount"),
            )
            .outerjoin(CouponRedemption, CouponRedemption.campaign_id == MarketingCampaign.id)
            .group_by(
                MarketingCampaign.id,
                MarketingCampaign.name,
                MarketingCampaign.budget_paisa,
                MarketingCampaign.spent_paisa,
            )
            .order_by(func.count(CouponRedemption.id).desc())
            .limit(10)
        )
    ).all()
    top_codes = [
        {
            "campaign_id": str(r.id),
            "campaign_name": r.name,
            "redemptions": int(r.redemptions or 0),
            "discount_paisa": int(r.discount or 0),
            "budget_paisa": r.budget_paisa,
            "spent_paisa": r.spent_paisa,
        }
        for r in campaign_rows
    ]

    total_spent_paisa = (
        await db.execute(select(func.coalesce(func.sum(MarketingCampaign.spent_paisa), 0)))
    ).scalar() or 0

    roi_percent = 0.0
    if total_spent_paisa > 0:
        roi_percent = round((total_discount_paisa / total_spent_paisa) * 100, 2)

    conversion_rate_percent = 0.0
    if active_codes > 0:
        conversion_rate_percent = round((total_redemptions / active_codes) * 100, 2)

    return StandardResponse[CouponAnalytics](
        success=True,
        message="Coupon analytics computed",
        data=CouponAnalytics(
            total_campaigns=total_campaigns,
            active_campaigns=active_campaigns,
            total_promo_codes=total_codes,
            active_promo_codes=active_codes,
            total_redemptions=total_redemptions,
            total_discount_paisa=total_discount_paisa,
            total_spent_paisa=int(total_spent_paisa),
            roi_percent=roi_percent,
            conversion_rate_percent=conversion_rate_percent,
            top_codes=top_codes,
            redemptions_by_day=[],
        ),
    )


@router.get("/campaigns", response_model=StandardResponse[List[MarketingCampaignOut]])
async def list_marketing_campaigns(
    current_user=Depends(require_admin_permission("marketing.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(MarketingCampaign).order_by(MarketingCampaign.created_at.desc())
        )
    ).scalars().all()
    return StandardResponse[List[MarketingCampaignOut]](
        success=True, message="Marketing campaigns listed", data=[MarketingCampaignOut.model_validate(c) for c in rows]
    )


@router.post(
    "/campaigns",
    response_model=StandardResponse[MarketingCampaignOut],
    status_code=status.HTTP_201_CREATED,
)
async def create_marketing_campaign(
    payload: MarketingCampaignCreate,
    request: Request,
    current_user=Depends(require_admin_permission("marketing.campaigns")),
    db: AsyncSession = Depends(get_db),
):
    existing = (
        await db.execute(select(MarketingCampaign.id).where(MarketingCampaign.slug == payload.slug))
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Campaign slug '{payload.slug}' already exists")

    campaign = MarketingCampaign(
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
        channel=payload.channel.value,
        target_audience=payload.target_audience,
        budget_paisa=payload.budget_paisa,
        starts_at=payload.starts_at,
        expires_at=payload.expires_at,
        is_active=payload.is_active,
        created_by=current_user.id,
    )
    db.add(campaign)
    await write_coupon_audit_log(
        db,
        actor=current_user,
        action="create",
        module="campaigns",
        entity_type="marketing_campaign",
        entity_id=str(campaign.id),
        details={"slug": campaign.slug},
        request=request,
    )
    await db.commit()
    await db.refresh(campaign)
    return StandardResponse[MarketingCampaignOut](
        success=True, message="Marketing campaign created", data=MarketingCampaignOut.model_validate(campaign)
    )


@router.patch("/campaigns/{campaign_id}", response_model=StandardResponse[MarketingCampaignOut])
async def update_marketing_campaign(
    campaign_id: uuid.UUID,
    payload: MarketingCampaignUpdate,
    request: Request,
    current_user=Depends(require_admin_permission("marketing.campaigns")),
    db: AsyncSession = Depends(get_db),
):
    campaign = (
        await db.execute(select(MarketingCampaign).where(MarketingCampaign.id == campaign_id))
    ).scalar_one_or_none()
    if not campaign:
        raise NotFoundError("MarketingCampaign", campaign_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if isinstance(value, Enum):
            value = value.value
        setattr(campaign, field, value)

    await write_coupon_audit_log(
        db,
        actor=current_user,
        action="update",
        module="campaigns",
        entity_type="marketing_campaign",
        entity_id=str(campaign.id),
        details=update_data,
        request=request,
    )
    await db.commit()
    await db.refresh(campaign)
    return StandardResponse[MarketingCampaignOut](
        success=True, message="Marketing campaign updated", data=MarketingCampaignOut.model_validate(campaign)
    )


@router.get("/redemptions", response_model=StandardResponse[List[CouponRedemptionOut]])
async def list_coupon_redemptions(
    limit: int = Query(50, ge=1, le=200),
    current_user=Depends(require_admin_permission("marketing.view")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        await db.execute(
            select(CouponRedemption)
            .order_by(CouponRedemption.redeemed_at.desc())
            .limit(limit)
        )
    ).scalars().all()
    return StandardResponse[List[CouponRedemptionOut]](
        success=True,
        message="Coupon redemptions listed",
        data=[CouponRedemptionOut.model_validate(r) for r in rows],
    )


# ---------------------------------------------------------------------------
# Single promo code CRUD & toggle (parameterized routes MUST come last)
# ---------------------------------------------------------------------------
@router.get("/{promo_code_id}", response_model=StandardResponse[PromoCodeOut])
async def get_promo_code(
    promo_code_id: uuid.UUID,
    current_user=Depends(require_admin_permission("marketing.view")),
    db: AsyncSession = Depends(get_db),
):
    promo = (
        await db.execute(select(PromoCode).where(PromoCode.id == promo_code_id))
    ).scalar_one_or_none()
    if not promo:
        raise NotFoundError("PromoCode", promo_code_id)
    return StandardResponse[PromoCodeOut](
        success=True, message="Promo code fetched", data=_promo_code_out(promo)
    )


# ---------------------------------------------------------------------------
# Create promo code
# ---------------------------------------------------------------------------
@router.post("", response_model=StandardResponse[PromoCodeOut], status_code=status.HTTP_201_CREATED)
async def create_promo_code(
    payload: PromoCodeCreate,
    request: Request,
    current_user=Depends(require_admin_permission("marketing.campaigns")),
    db: AsyncSession = Depends(get_db),
):
    existing = (
        await db.execute(select(PromoCode.id).where(PromoCode.code == payload.code.upper()))
    ).scalar_one_or_none()
    if existing:
        raise ConflictError(f"Promo code '{payload.code}' already exists")

    promo = PromoCode(
        code=payload.code.upper(),
        description=payload.description,
        discount_type=payload.discount_type.value,
        discount_amount=payload.discount_amount,
        max_discount_paisa=payload.max_discount_paisa,
        min_order_value_paisa=payload.min_order_value_paisa,
        min_passenger_count=payload.min_passenger_count,
        max_uses_total=payload.max_uses_total,
        max_uses_per_user=payload.max_uses_per_user,
        applicable_user_type=payload.applicable_user_type.value,
        applicable_agencies=payload.applicable_agencies,
        applicable_services=payload.applicable_services,
        applicable_destinations=payload.applicable_destinations,
        applicable_countries=payload.applicable_countries,
        applicable_payment_methods=payload.applicable_payment_methods,
        stacking_allowed=payload.stacking_allowed,
        max_stack_count=payload.max_stack_count,
        starts_at=payload.starts_at,
        expires_at=payload.expires_at,
        is_active=payload.is_active,
        created_by=current_user.id,
        campaign_id=payload.campaign_id,
    )
    db.add(promo)
    await write_coupon_audit_log(
        db,
        actor=current_user,
        action="create",
        module="coupons",
        entity_type="promo_code",
        entity_id=str(promo.id),
        details={"code": promo.code},
        request=request,
    )
    await db.commit()
    await db.refresh(promo)
    return StandardResponse[PromoCodeOut](
        success=True, message="Promo code created", data=_promo_code_out(promo)
    )


# ---------------------------------------------------------------------------
# Update promo code
# ---------------------------------------------------------------------------
@router.patch("/{promo_code_id}", response_model=StandardResponse[PromoCodeOut])
async def update_promo_code(
    promo_code_id: uuid.UUID,
    payload: PromoCodeUpdate,
    request: Request,
    current_user=Depends(require_admin_permission("marketing.campaigns")),
    db: AsyncSession = Depends(get_db),
):
    promo = (
        await db.execute(select(PromoCode).where(PromoCode.id == promo_code_id))
    ).scalar_one_or_none()
    if not promo:
        raise NotFoundError("PromoCode", promo_code_id)

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        if isinstance(value, Enum):
            value = value.value
        setattr(promo, field, value)

    await write_coupon_audit_log(
        db,
        actor=current_user,
        action="update",
        module="coupons",
        entity_type="promo_code",
        entity_id=str(promo.id),
        details=update_data,
        request=request,
    )
    await db.commit()
    await db.refresh(promo)
    return StandardResponse[PromoCodeOut](
        success=True, message="Promo code updated", data=_promo_code_out(promo)
    )


# ---------------------------------------------------------------------------
# Delete promo code
# ---------------------------------------------------------------------------
@router.delete("/{promo_code_id}", response_model=StandardResponse[dict])
async def delete_promo_code(
    promo_code_id: uuid.UUID,
    request: Request,
    current_user=Depends(require_admin_permission("marketing.campaigns")),
    db: AsyncSession = Depends(get_db),
):
    promo = (
        await db.execute(select(PromoCode).where(PromoCode.id == promo_code_id))
    ).scalar_one_or_none()
    if not promo:
        raise NotFoundError("PromoCode", promo_code_id)

    await write_coupon_audit_log(
        db,
        actor=current_user,
        action="delete",
        module="coupons",
        entity_type="promo_code",
        entity_id=str(promo.id),
        details={"code": promo.code},
        request=request,
    )
    await db.delete(promo)
    await db.commit()
    return StandardResponse[dict](success=True, message="Promo code deleted", data={})


# ---------------------------------------------------------------------------
# Toggle active
# ---------------------------------------------------------------------------
@router.post("/{promo_code_id}/toggle", response_model=StandardResponse[PromoCodeOut])
async def toggle_promo_code(
    promo_code_id: uuid.UUID,
    request: Request,
    current_user=Depends(require_admin_permission("marketing.campaigns")),
    db: AsyncSession = Depends(get_db),
):
    promo = (
        await db.execute(select(PromoCode).where(PromoCode.id == promo_code_id))
    ).scalar_one_or_none()
    if not promo:
        raise NotFoundError("PromoCode", promo_code_id)

    promo.is_active = not promo.is_active
    await write_coupon_audit_log(
        db,
        actor=current_user,
        action="toggle",
        module="coupons",
        entity_type="promo_code",
        entity_id=str(promo.id),
        details={"is_active": promo.is_active},
        request=request,
    )
    await db.commit()
    await db.refresh(promo)
    return StandardResponse[PromoCodeOut](
        success=True, message=f"Promo code {'activated' if promo.is_active else 'deactivated'}",
        data=_promo_code_out(promo),
    )
