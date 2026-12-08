"""
Dynamic bundles (Feature 13): flight + hotel + tour combos with
integer-paisa pricing. The final price is always recomputed server-side
from components — the client-submitted price is never trusted.
"""

import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.core.exceptions import BadRequestError, NotFoundError
from app.models.growth_commerce import BundlePurchase, TravelBundle
from app.schemas.common import StandardResponse
from app.schemas.user import CurrentUser
from app.services.growth_service import bundle_is_bookable, price_bundle

router = APIRouter(prefix="/bundles", tags=["Dynamic Bundles"])


class BundleComponentRequest(BaseModel):
    type: str = Field(..., pattern="^(flight|hotel|tour|transport)$")
    ref_id: Optional[str] = None
    label: str = Field(..., min_length=1, max_length=200)
    price_paisa: int = Field(..., ge=0)


class BundleCreateRequest(BaseModel):
    name_bn: str = Field(..., min_length=1, max_length=200)
    name_en: Optional[str] = None
    description_bn: Optional[str] = None
    description_en: Optional[str] = None
    components: List[BundleComponentRequest] = Field(..., min_length=2)
    discount_paisa: int = Field(0, ge=0)
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    max_seats: Optional[int] = Field(None, ge=1)


def _to_dict(b: TravelBundle) -> Dict[str, Any]:
    return {
        "id": str(b.id), "agency_id": str(b.agency_id) if b.agency_id else None,
        "name_bn": b.name_bn, "name_en": b.name_en,
        "description_bn": b.description_bn, "description_en": b.description_en,
        "components": b.components or [],
        "base_price_paisa": b.base_price_paisa, "discount_paisa": b.discount_paisa,
        "final_price_paisa": b.final_price_paisa, "currency": b.currency,
        "valid_from": b.valid_from.isoformat() if b.valid_from else None,
        "valid_until": b.valid_until.isoformat() if b.valid_until else None,
        "max_seats": b.max_seats, "seats_sold": b.seats_sold,
        "is_active": b.is_active, "bookable": bundle_is_bookable(b),
    }


@router.get("", response_model=StandardResponse[List[Dict[str, Any]]])
async def list_bundles(db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(TravelBundle).where(TravelBundle.is_active.is_(True))
            .order_by(TravelBundle.created_at.desc())
        )
    ).scalars().all()
    return StandardResponse[List[Dict[str, Any]]](
        success=True, message="Bundles listed", data=[_to_dict(b) for b in rows]
    )


@router.get("/{bundle_id}", response_model=StandardResponse[Dict[str, Any]])
async def get_bundle(bundle_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    bundle = await db.get(TravelBundle, bundle_id)
    if bundle is None:
        raise NotFoundError("Bundle not found")
    return StandardResponse[Dict[str, Any]](
        success=True, message="Bundle found", data=_to_dict(bundle)
    )


@router.post("", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def create_bundle(
    payload: BundleCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(require_admin),
):
    pricing = price_bundle(
        [c.model_dump() for c in payload.components], payload.discount_paisa
    )
    bundle = TravelBundle(
        agency_id=current_user.agency_id,
        name_bn=payload.name_bn, name_en=payload.name_en,
        description_bn=payload.description_bn, description_en=payload.description_en,
        components=[c.model_dump() for c in payload.components],
        base_price_paisa=pricing["base_price_paisa"],
        discount_paisa=pricing["discount_paisa"],
        final_price_paisa=pricing["final_price_paisa"],
        valid_from=payload.valid_from, valid_until=payload.valid_until,
        max_seats=payload.max_seats, created_by=current_user.id,
    )
    db.add(bundle)
    await db.commit()
    await db.refresh(bundle)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Bundle created", data=_to_dict(bundle)
    )


@router.post("/{bundle_id}/purchase", response_model=StandardResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def purchase_bundle(
    bundle_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    bundle = await db.get(TravelBundle, bundle_id)
    if bundle is None:
        raise NotFoundError("Bundle not found")
    if not bundle_is_bookable(bundle):
        raise BadRequestError("Bundle is not bookable (inactive, expired or sold out)")
    purchase = BundlePurchase(
        bundle_id=bundle.id, user_id=current_user.id,
        amount_paisa=bundle.final_price_paisa, currency=bundle.currency,
        status="pending",
        booking_reference=f"BUN-{uuid.uuid4().hex[:8].upper()}",
    )
    bundle.seats_sold = (bundle.seats_sold or 0) + 1
    db.add(purchase)
    await db.commit()
    await db.refresh(purchase)
    return StandardResponse[Dict[str, Any]](
        success=True, message="Bundle purchase created (pending payment)",
        data={"id": str(purchase.id), "bundle_id": str(purchase.bundle_id),
              "amount_paisa": purchase.amount_paisa, "currency": purchase.currency,
              "status": purchase.status, "booking_reference": purchase.booking_reference},
    )
