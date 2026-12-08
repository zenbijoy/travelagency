"""Feature 3 endpoints -- live trip tracking (mock only until a provider is configured)."""

import uuid
from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.schemas.live_trip import (
    LiveTripEventOut,
    LiveTripSubscribeIn,
    LiveTripSubscriptionOut,
    PollOut,
    ProviderStatusOut,
)
from app.schemas.user import CurrentUser
from app.services.live_trip_service import LiveTripService, get_provider_status

router = APIRouter(tags=["Live Trip Tracking"])


@router.get("/live-trips/provider-status", response_model=ProviderStatusOut)
async def provider_status(
    current_user: CurrentUser = Depends(get_current_user),
) -> ProviderStatusOut:
    return ProviderStatusOut(**get_provider_status())


@router.post("/live-trips/subscriptions", response_model=LiveTripSubscriptionOut,
             status_code=status.HTTP_201_CREATED)
async def subscribe(
    payload: LiveTripSubscribeIn,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LiveTripSubscriptionOut:
    sub = await LiveTripService.subscribe(
        db, current_user.id, payload.flight_number, payload.depart_date,
        trip_ref=payload.trip_ref, provider=payload.provider,
    )
    return LiveTripSubscriptionOut.model_validate(sub)


@router.post("/live-trips/subscriptions/{subscription_id}/poll", response_model=PollOut)
async def poll_subscription(
    subscription_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PollOut:
    sub = await LiveTripService.get_subscription(db, subscription_id, current_user.id)
    result = await LiveTripService.poll(db, sub)
    return PollOut(**result)


@router.get("/live-trips/subscriptions/{subscription_id}/events",
            response_model=List[LiveTripEventOut])
async def list_events(
    subscription_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[LiveTripEventOut]:
    await LiveTripService.get_subscription(db, subscription_id, current_user.id)
    events = await LiveTripService.list_events(db, subscription_id)
    return [LiveTripEventOut.model_validate(e) for e in events]
