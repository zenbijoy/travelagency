"""
Platform Admin Commission Rules & Financial Reporting Endpoints (/api/v1/admin/commissions/...).
Supports Global, Agency, Service, Destination, Seasonal, and Promotional commission rules
with priority resolution, min/max caps, effective/expiry dates, version history, and reporting.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_permission
from app.api.v1.endpoints.admin_portal import write_admin_audit_log
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.commission_service import CommissionService

router = APIRouter(prefix="/admin/commissions", tags=["Admin Commissions & Rules"])


class CommissionRuleCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    rule_scope: str = Field("global", pattern="^(global|agency|service|destination|seasonal|promotional)$")
    agency_id: Optional[uuid.UUID] = None
    service_type: Optional[str] = None
    destination: Optional[str] = None
    season_tag: Optional[str] = None
    promo_code: Optional[str] = None
    commission_mode: str = Field("percentage", pattern="^(percentage|fixed)$")
    percentage_rate: float = Field(5.0, ge=0.0, le=100.0)
    fixed_amount_paisa: int = Field(0, ge=0)
    min_commission_paisa: int = Field(0, ge=0)
    max_commission_paisa: Optional[int] = Field(None, ge=0)
    priority: int = Field(100, ge=1, le=10000)
    effective_from: Optional[datetime] = None
    effective_until: Optional[datetime] = None
    is_active: bool = True
    notes: Optional[str] = None
    change_reason: Optional[str] = None


class CommissionRuleUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=150)
    rule_scope: Optional[str] = Field(None, pattern="^(global|agency|service|destination|seasonal|promotional)$")
    agency_id: Optional[uuid.UUID] = None
    service_type: Optional[str] = None
    destination: Optional[str] = None
    season_tag: Optional[str] = None
    promo_code: Optional[str] = None
    commission_mode: Optional[str] = Field(None, pattern="^(percentage|fixed)$")
    percentage_rate: Optional[float] = Field(None, ge=0.0, le=100.0)
    fixed_amount_paisa: Optional[int] = Field(None, ge=0)
    min_commission_paisa: Optional[int] = Field(None, ge=0)
    max_commission_paisa: Optional[int] = Field(None, ge=0)
    priority: Optional[int] = Field(None, ge=1, le=10000)
    effective_from: Optional[datetime] = None
    effective_until: Optional[datetime] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None
    change_reason: Optional[str] = None


class CommissionPreviewRequest(BaseModel):
    base_amount_paisa: int = Field(..., ge=0)
    service_type: str = Field(..., min_length=2, max_length=40)
    agency_id: Optional[uuid.UUID] = None
    destination: Optional[str] = None
    season_tag: Optional[str] = None
    promo_code: Optional[str] = None


@router.get("/rules", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_commission_rules(
    scope: Optional[str] = Query(None),
    service_type: Optional[str] = Query(None),
    agency_id: Optional[uuid.UUID] = Query(None),
    active_only: Optional[bool] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("commissions.view")),
    db: AsyncSession = Depends(get_db),
):
    """List versioned commission rules ordered by priority."""
    rules = await CommissionService.list_rules(
        db,
        scope=scope,
        service_type=service_type,
        agency_id=agency_id,
        active_only=active_only,
    )
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(rules)} commission rule(s)",
        data=rules,
    )


@router.post("/rules", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_commission_rule(
    payload: CommissionRuleCreateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("commissions.update")),
    db: AsyncSession = Depends(get_db),
):
    """Create a new versioned commission rule and initial history snapshot."""
    rule = await CommissionService.create_rule(
        db, data=payload.model_dump(), actor_id=current_user.id
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="COMMISSION_RULE_CREATED",
        module="COMMISSION",
        entity_type="commission_rule",
        entity_id=rule["id"],
        details={"name": rule["name"], "scope": rule["rule_scope"], "priority": rule["priority"], "rate": rule["percentage_rate"]},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Commission rule '{rule['name']}' created (v1)",
        data=rule,
    )


@router.patch("/rules/{rule_id}", response_model=StandardResponse[Dict[str, Any]])
async def update_commission_rule(
    rule_id: uuid.UUID,
    payload: CommissionRuleUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(require_admin_permission("commissions.update")),
    db: AsyncSession = Depends(get_db),
):
    """Update a commission rule, incrementing its version and recording a snapshot."""
    rule = await CommissionService.update_rule(
        db, rule_id=rule_id, data=payload.model_dump(exclude_unset=True), actor_id=current_user.id
    )
    await write_admin_audit_log(
        db,
        actor=current_user,
        action="COMMISSION_RULE_UPDATED",
        module="COMMISSION",
        entity_type="commission_rule",
        entity_id=rule["id"],
        details={"name": rule["name"], "version": rule["version"], "change_reason": payload.change_reason},
        request=request,
    )
    await db.commit()
    return StandardResponse[Dict[str, Any]](
        success=True,
        message=f"Commission rule updated to v{rule['version']}",
        data=rule,
    )


@router.get("/rules/{rule_id}/versions", response_model=StandardResponse[List[Dict[str, Any]]])
async def get_commission_rule_versions(
    rule_id: uuid.UUID,
    current_user: CurrentUser = Depends(require_admin_permission("commissions.view")),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve immutable version history snapshots for a commission rule."""
    versions = await CommissionService.get_rule_versions(db, rule_id)
    return StandardResponse[List[Dict[str, Any]]](
        success=True,
        message=f"Retrieved {len(versions)} rule version(s)",
        data=versions,
    )


@router.post("/calculate-preview", response_model=StandardResponse[Dict[str, Any]])
async def preview_commission_calculation(
    payload: CommissionPreviewRequest,
    current_user: CurrentUser = Depends(require_admin_permission("commissions.view")),
    db: AsyncSession = Depends(get_db),
):
    """Preview which commission rule wins by priority and compute exact paisa/BDT payout."""
    result = await CommissionService.resolve_commission_paisa(
        db,
        base_amount_paisa=payload.base_amount_paisa,
        service_type=payload.service_type,
        agency_id=payload.agency_id,
        destination=payload.destination,
        season_tag=payload.season_tag,
        promo_code=payload.promo_code,
    )
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Commission calculation preview computed",
        data=result,
    )


@router.get("/reports", response_model=StandardResponse[Dict[str, Any]])
async def get_commission_reports(
    agency_id: Optional[uuid.UUID] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("commissions.view")),
    db: AsyncSession = Depends(get_db),
):
    """Return agency-wise, service-wise, and monthly commission analytics & payout totals."""
    report = await CommissionService.get_commission_reports(db, agency_id=agency_id)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="Commission reports generated",
        data=report,
    )
