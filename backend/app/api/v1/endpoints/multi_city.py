"""Feature 2 endpoints -- multi-city itineraries."""

import uuid
from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.schemas.multi_city import (
    MultiCityTripCreate,
    MultiCityTripOut,
    MultiCityTripUpdate,
    OptimizeIn,
    OptimizeOut,
    TripVersionOut,
)
from app.schemas.user import CurrentUser
from app.services.multi_city_service import MultiCityService

router = APIRouter(tags=["Multi-City Trips"])


@router.post("/multi-city/trips", response_model=MultiCityTripOut, status_code=status.HTTP_201_CREATED)
async def create_trip(
    payload: MultiCityTripCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MultiCityTripOut:
    trip = await MultiCityService.create_trip(
        db, current_user.id, payload.title, payload.currency, payload.legs
    )
    return MultiCityTripOut.model_validate(trip)


@router.get("/multi-city/trips", response_model=List[MultiCityTripOut])
async def list_trips(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[MultiCityTripOut]:
    trips = await MultiCityService.list_trips(db, current_user.id)
    return [MultiCityTripOut.model_validate(t) for t in trips]


@router.get("/multi-city/trips/{trip_id}", response_model=MultiCityTripOut)
async def get_trip(
    trip_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MultiCityTripOut:
    trip = await MultiCityService.get_trip(db, trip_id, current_user.id)
    return MultiCityTripOut.model_validate(trip)


@router.patch("/multi-city/trips/{trip_id}", response_model=MultiCityTripOut)
async def update_trip(
    trip_id: uuid.UUID,
    payload: MultiCityTripUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MultiCityTripOut:
    trip = await MultiCityService.get_trip(db, trip_id, current_user.id)
    updated = await MultiCityService.update_trip(
        db, trip, title=payload.title, status=payload.status, legs_in=payload.legs
    )
    return MultiCityTripOut.model_validate(updated)


@router.post("/multi-city/trips/{trip_id}/optimize", response_model=OptimizeOut)
async def optimize_trip(
    trip_id: uuid.UUID,
    payload: OptimizeIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> OptimizeOut:
    trip = await MultiCityService.get_trip(db, trip_id, current_user.id)
    result = MultiCityService.optimize(trip.legs, [o.model_dump() for o in payload.options])
    return OptimizeOut(
        trip_id=trip.id, chosen=result["chosen"],
        total_transport_paisa=result["total_transport_paisa"],
        total_price_paisa=result["total_price_paisa"], currency=trip.currency,
    )


@router.get("/multi-city/trips/{trip_id}/versions", response_model=List[TripVersionOut])
async def list_versions(
    trip_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[TripVersionOut]:
    await MultiCityService.get_trip(db, trip_id, current_user.id)
    versions = await MultiCityService.list_versions(db, trip_id)
    return [TripVersionOut.model_validate(v) for v in versions]
