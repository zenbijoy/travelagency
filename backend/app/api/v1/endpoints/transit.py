"""
Transit API Endpoints (/api/v1/transit/...).
Handles Bangladesh Railway timetables, Live Train Tracking, and Intercity Bus & Launch schedules.
"""

import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_admin
from app.schemas.common import StandardResponse
from app.schemas.transit import (
    IntercityTransitResponse,
    TrainLiveStatusResponse,
    TrainScheduleResponse,
)
from app.schemas.user import CurrentUser
from app.services.transit_service import transit_service

router = APIRouter(prefix="/transit", tags=["Railway & Transit Tracking"])
logger = logging.getLogger(__name__)


@router.get(
    "/railway/schedules",
    response_model=StandardResponse[List[TrainScheduleResponse]],
    status_code=status.HTTP_200_OK,
    summary="Bangladesh Railway Train Timetable & Search",
)
async def search_railway_schedules(
    origin: str = Query("Dhaka", description="Origin city, e.g. Dhaka, Chittagong, Cox's Bazar"),
    destination: str = Query("Cox's Bazar", description="Destination city"),
    travel_date: Optional[str] = Query(None, description="Travel date YYYY-MM-DD"),
    db: AsyncSession = Depends(get_db),
):
    """
    Search official Bangladesh Railway trains with accurate departure/arrival times,
    stoppage timetable, distance, classes, and base fares.
    """
    trains = await transit_service.search_railway_trains(
        db=db,
        origin=origin,
        destination=destination,
        travel_date=travel_date,
    )
    return StandardResponse[List[TrainScheduleResponse]](
        success=True,
        message=f"{len(trains)} টি বাংলাদেশ রেলওয়ে আন্তঃনগর ট্রেন পাওয়া গেছে।",
        data=trains,
    )


@router.get(
    "/railway/trains/{train_number}/live",
    response_model=StandardResponse[TrainLiveStatusResponse],
    status_code=status.HTTP_200_OK,
    summary="Live Train Running Status & Tracking",
)
async def get_train_live_tracking(
    train_number: str,
    db: AsyncSession = Depends(get_db),
):
    """
    Returns live running status, next stoppage station, ETA, platform, speed,
    and delay for the specified Bangladesh Railway train number.
    """
    live_status = await transit_service.get_train_live_status(db=db, train_number=train_number)
    return StandardResponse[TrainLiveStatusResponse](
        success=True,
        message="ট্রেনের লাইভ লোকেশন ও শিডিউল পাওয়া গেছে।",
        data=live_status,
    )


@router.post(
    "/railway/sync",
    response_model=StandardResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Sync Bangladesh Railway Master Timetable Feed",
)
async def sync_railway_schedule_feed(
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Admin / background sync to refresh official Bangladesh Railway intercity timetables."""
    result = await transit_service.sync_railway_database(db=db)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="বাংলাদেশ রেলওয়ের শিডিউল ডেটাবেসে সফলভাবে সিঙ্ক হয়েছে।",
        data=result,
    )


@router.get(
    "/intercity/search",
    response_model=StandardResponse[List[IntercityTransitResponse]],
    status_code=status.HTTP_200_OK,
    summary="Intercity Bus & Launch Real-Time Search",
)
async def search_intercity_transits(
    service_type: Optional[str] = Query(None, description="'bus' or 'launch'"),
    origin: Optional[str] = Query(None, description="Origin city"),
    destination: Optional[str] = Query(None, description="Destination city"),
    db: AsyncSession = Depends(get_db),
):
    """
    Search verified intercity buses (Green Line, Shohag, Shyamoli) and launches (MV Sundarban 10, MV Manami)
    with real-time GPS telemetry and highway traffic status.
    """
    transits = await transit_service.search_intercity_transits(
        db=db,
        service_type=service_type,
        origin_city=origin,
        destination_city=destination,
    )
    return StandardResponse[List[IntercityTransitResponse]](
        success=True,
        message=f"{len(transits)} টি পরিবহন রুট পাওয়া গেছে।",
        data=transits,
    )


@router.post(
    "/intercity/sync",
    response_model=StandardResponse[Dict[str, Any]],
    status_code=status.HTTP_200_OK,
    summary="Sync Intercity Bus & Launch Telemetry",
)
async def sync_intercity_transit_feed(
    current_user: CurrentUser = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Syncs verified bus and launch active fleets and live GPS coordinates."""
    result = await transit_service.sync_intercity_transits(db=db)
    return StandardResponse[Dict[str, Any]](
        success=True,
        message="বাস ও লঞ্চের লাইভ জিপিএস রুট সিঙ্ক হয়েছে।",
        data=result,
    )
