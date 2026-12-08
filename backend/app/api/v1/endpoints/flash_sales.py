"""
Flash sales / promos (Feature 14) on top of the existing promo_codes and
marketing_campaigns tables. A flash sale is a time-boxed, stock-capped
price cut; claiming one checks the live window + stock server-side.
"""

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.growth_commerce import FlashSale
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.growth_service import flash_sale_discount_pct, flash_sale_is_live

router = APIRouter(prefix="/flash-sales", tags=["Flash Sales & Promos"])


class FlashSaleCreateRequest(BaseModel):
    name_bn: str = Field(..., min_length=1, max_length=200)
    name_en: Optional[str] = None
    entity_type: str = Field(..., pattern="^(hotel|tour|flight|package|bundle)$")
    entity_id: Optional[uuid.UUID] = None
    entity_name: str = Field(..., min_length=1, max_length=200)
    original_price_paisa: int = Field(..., ge=0)
    sale_price_paisa: int = Field(..., ge=0)
    stock_cap: Optional[int] = Field(None, ge=1)
    promo_code_id: Optional[uuid.UUID] = None
    starts_at: datetime
    ends_at: datetime


def _to_dict(s: FlashSale) -> Dict[str, Any]:
    live = flash_sale_is_live(s)
    return {
        "id": str(s.id), "name_bn": s.name_bn, "name_en": s.name_en,
        "entity_type": s.entity_type,
        "entity_id": str(s.entity_id) if s.entity_id else None,
        "entity_name": s.entity_name,
        "original_price_paisa": s.original_price_paisa,
        "sale_price_paisa": s.sale_price_paisa,
        "discount_pct": flash_sale_discount_pct(s),
        "stock_cap": s.stock_cap, "sold_count": s.sold_count,
        "remaining": (s.stock_cap - s.sold_count) if s.stock_cap is not None else None,
        "starts_at": s.starts_at.isoformat(), "ends_at": s.ends_at.isoformat(),
        "is_active": s.is_active, "is_live": live,
    }


@router.get("/live", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_live_sales(db: AsyncSession = Depends(get_db)):
    # Time-window filtering happens in Python (flash_sale_is_live) because
    # SQLite stores datetimes without tzinfo.
    now = datetime.now(timezone.utc)
    rows = (
        await db.execute(
            select(FlashSale).where(FlashSale.is_active.is_(True))
            .order_by(FlashSale.ends_at.asc())
        )
    ).scalars().all()
    live = [s for s in rows if flash_sale_is_live(s, now)]
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Live flash sales listed", data=[_to_dict(s) for s in live]
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_flash_sale(
    payload: FlashSaleCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    if payload.sale_price_paisa > payload.original_price_paisa:
        raise BadRequestError("Sale price cannot exceed original price")
    if payload.ends_at <= payload.starts_at:
        raise BadRequestError("ends_at must be after starts_at")
    sale = FlashSale(
        name_bn=payload.name_bn, name_en=payload.name_en,
        entity_type=payload.entity_type, entity_id=payload.entity_id,
        entity_name=payload.entity_name,
        original_price_paisa=payload.original_price_paisa,
        sale_price_paisa=payload.sale_price_paisa,
        stock_cap=payload.stock_cap, promo_code_id=payload.promo_code_id,
        starts_at=payload.starts_at, ends_at=payload.ends_at,
        created_by=current_user.id,
    )
    db.add(sale)
    await db.commit()
    await db.refresh(sale)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Flash sale created", data=_to_dict(sale)
    )


@router.post("/{sale_id}/claim", response_model=StandardResponse[Dict[str, Any]])
async def claim_flash_sale(
    sale_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Claim one unit of a live flash sale. Stock is decremented here;
    payment/booking is completed by the owning domain flow."""
    sale = await db.get(FlashSale, sale_id)
    if sale is None:
        raise NotFoundError("Flash sale not found")
    if not flash_sale_is_live(sale):
        raise BadRequestError("Flash sale is not live or is sold out")
    sale.sold_count = (sale.sold_count or 0) + 1
    await db.commit()
    await db.refresh(sale)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Flash sale claimed",
        data={**_to_dict(sale), "claimed_by": str(current_user.id)},
    )
