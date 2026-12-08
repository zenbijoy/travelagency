"""
Analytics forecast (Feature 17): deterministic demand/revenue forecast on
top of the existing agency analytics (bookings history). Method is a
least-squares linear trend — explainable, no ML accuracy claims.
"""

import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin
from app.models.growth_commerce import DemandForecast
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.growth_service import forecast_demand

router = APIRouter(prefix="/analytics/forecast", tags=["Analytics Forecast"])


def _to_dict(f: DemandForecast) -> Dict[str, Any]:
    return {
        "id": str(f.id), "scope_type": f.scope_type, "scope_id": f.scope_id,
        "scope_label": f.scope_label,
        "period_start": f.period_start.isoformat(), "period_end": f.period_end.isoformat(),
        "predicted_bookings": float(f.predicted_bookings),
        "predicted_revenue_paisa": f.predicted_revenue_paisa,
        "method": f.method, "confidence": float(f.confidence),
        "input_summary": f.input_summary or {},
        "created_at": f.created_at.isoformat() if f.created_at else None,
    }


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def generate_forecast(
    scope_type: str = Query("platform", pattern="^(agency|destination|product_type|platform)$"),
    scope_id: str = Query("all"),
    scope_label: Optional[str] = None,
    days_ahead: int = Query(30, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    forecast = await forecast_demand(
        db, scope_type=scope_type, scope_id=scope_id, scope_label=scope_label,
        days_ahead=days_ahead, generated_by=current_user.id,
    )
    await db.commit()
    await db.refresh(forecast)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Demand forecast generated (deterministic linear trend)",
        data=_to_dict(forecast),
    )


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_forecasts(
    scope_type: Optional[str] = Query(None, pattern="^(agency|destination|product_type|platform)$"),
    scope_id: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    stmt = select(DemandForecast).order_by(DemandForecast.created_at.desc()).limit(20)
    if scope_type:
        stmt = stmt.where(DemandForecast.scope_type == scope_type)
    if scope_id:
        stmt = stmt.where(DemandForecast.scope_id == scope_id)
    rows = (await db.execute(stmt)).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Forecasts listed", data=[_to_dict(f) for f in rows]
    )
