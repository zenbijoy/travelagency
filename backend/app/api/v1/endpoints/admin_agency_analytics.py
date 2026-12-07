"""Agency Analytics endpoints (/api/v1/admin/agency-analytics/...).

Focused companion to the 9-domain enterprise analytics: totals by day /
week / month, top packages / destinations / flights / hotels, customer
retention (new vs returning, repeat-booking rate), per-agency comparison
with the best performer, and a CSV export.

All figures are computed live from Booking / BookingItem /
AgencyCommission rows by ``agency_analytics_service``. Cancelled
bookings never count as revenue. RBAC: ``reports.view`` to read,
``reports.export`` for the CSV download.
"""

from datetime import date
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_permission
from app.core.exceptions import BadRequestError
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services import agency_analytics_service as analytics
from app.services.report_export_service import build_csv_bytes

router = APIRouter(prefix="/admin/agency-analytics", tags=["Admin Agency Analytics"])

_GRANULARITIES = ("daily", "weekly", "monthly")
_DATASETS = ("summary", "top_destinations", "top_items", "retention", "agencies")


def _common_params(
    date_from: Optional[date],
    date_to: Optional[date],
    agency_id: Optional[str],
) -> Dict[str, Any]:
    if date_from and date_to and date_to < date_from:
        raise BadRequestError("date_to must be on or after date_from")
    return {"date_from": date_from, "date_to": date_to, "agency_id": agency_id}


@router.get(
    "/summary",
    response_model=StandardResponse[Dict[str, Any]],
    summary="Totals, revenue, commission and a day / week / month time series",
)
async def get_agency_analytics_summary(
    granularity: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    agency_id: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("reports.view")),
    db: AsyncSession = Depends(get_db),
):
    params = _common_params(date_from, date_to, agency_id)
    data = await analytics.compute_summary(db, granularity=granularity, **params)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Agency analytics summary computed", data=data
    )


@router.get(
    "/top",
    response_model=StandardResponse[Dict[str, Any]],
    summary="Top destinations, product types, items, flights and hotels",
)
async def get_agency_analytics_top(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    agency_id: Optional[str] = Query(None),
    limit: int = Query(10, ge=1, le=50),
    current_user: CurrentUser = Depends(require_admin_permission("reports.view")),
    db: AsyncSession = Depends(get_db),
):
    params = _common_params(date_from, date_to, agency_id)
    data = await analytics.compute_top_lists(db, limit=limit, **params)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Top sellers computed", data=data
    )


@router.get(
    "/retention",
    response_model=StandardResponse[Dict[str, Any]],
    summary="New vs returning customers and the repeat-booking rate",
)
async def get_agency_analytics_retention(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    agency_id: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("reports.view")),
    db: AsyncSession = Depends(get_db),
):
    params = _common_params(date_from, date_to, agency_id)
    data = await analytics.compute_retention(db, **params)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Customer retention computed", data=data
    )


@router.get(
    "/agencies",
    response_model=StandardResponse[Dict[str, Any]],
    summary="Per-agency comparison ranked by revenue, with the best performer",
)
async def get_agency_analytics_agencies(
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    agency_id: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    current_user: CurrentUser = Depends(require_admin_permission("reports.view")),
    db: AsyncSession = Depends(get_db),
):
    params = _common_params(date_from, date_to, agency_id)
    data = await analytics.compute_agency_comparison(db, limit=limit, **params)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Agency comparison computed", data=data
    )


@router.get(
    "/export.csv",
    summary="Download the agency analytics dataset as CSV",
)
async def export_agency_analytics_csv(
    dataset: str = Query("summary", pattern="^(summary|top_destinations|top_items|retention|agencies)$"),
    granularity: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    agency_id: Optional[str] = Query(None),
    current_user: CurrentUser = Depends(require_admin_permission("reports.export")),
    db: AsyncSession = Depends(get_db),
):
    params = _common_params(date_from, date_to, agency_id)
    columns: List[str]
    rows: List[Dict[str, Any]]
    if dataset == "summary":
        summary = await analytics.compute_summary(db, granularity=granularity, **params)
        columns = ["period", "bookings", "revenue_bdt", "commission_bdt"]
        rows = list(summary["series"])
    elif dataset == "top_destinations":
        top = await analytics.compute_top_lists(db, **params)
        columns = ["name", "bookings", "revenue_bdt"]
        rows = list(top["top_destinations"])
    elif dataset == "top_items":
        top = await analytics.compute_top_lists(db, **params)
        columns = ["name", "bookings", "revenue_bdt"]
        rows = list(top["top_items"])
    elif dataset == "retention":
        retention = await analytics.compute_retention(db, **params)
        columns = [
            "total_customers",
            "new_customers",
            "returning_customers",
            "repeat_customers_in_range",
            "new_customer_share_pct",
            "returning_customer_share_pct",
            "repeat_booking_rate_pct",
            "bookings_in_range",
        ]
        rows = [retention]
    else:  # agencies
        comparison = await analytics.compute_agency_comparison(db, **params)
        columns = [
            "rank",
            "agency_name",
            "agency_id",
            "bookings",
            "revenue_bdt",
            "commission_bdt",
            "unique_customers",
            "repeat_customers",
            "average_booking_value_bdt",
        ]
        rows = list(comparison["agencies"])
    content = build_csv_bytes(columns, rows, title=f"Agency analytics - {dataset}")
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="agency-analytics-{dataset}.csv"'
        },
    )
