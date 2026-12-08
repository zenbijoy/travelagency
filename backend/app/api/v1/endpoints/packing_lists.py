"""Feature 7 endpoints -- weather-based packing lists."""

import uuid
from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.schemas.packing import PackingCheckIn, PackingGenerateIn, PackingItemOut, PackingListOut
from app.schemas.user import CurrentUser
from app.services.packing_service import PackingService

router = APIRouter(tags=["Packing Lists"])


@router.post("/packing-lists/generate", response_model=PackingListOut,
             status_code=status.HTTP_201_CREATED)
async def generate_list(
    payload: PackingGenerateIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PackingListOut:
    packing_list = await PackingService.generate(
        db, current_user.id, payload.destination, payload.start_date,
        payload.end_date, trip_ref=payload.trip_ref, use_forecast=payload.use_forecast,
    )
    items = await PackingService.list_items(db, packing_list.id)
    out = PackingListOut.model_validate(packing_list)
    out.items = [PackingItemOut.model_validate(i) for i in items]
    return out


@router.get("/packing-lists/{list_id}", response_model=PackingListOut)
async def get_list(
    list_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PackingListOut:
    packing_list = await PackingService.get_list(db, list_id, current_user.id)
    items = await PackingService.list_items(db, packing_list.id)
    out = PackingListOut.model_validate(packing_list)
    out.items = [PackingItemOut.model_validate(i) for i in items]
    return out


@router.patch("/packing-lists/{list_id}/items/{item_id}", response_model=PackingItemOut)
async def check_item(
    list_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: PackingCheckIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PackingItemOut:
    item = await PackingService.set_checked(
        db, list_id, item_id, current_user.id, payload.checked
    )
    return PackingItemOut.model_validate(item)
