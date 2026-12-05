"""
Flight GDS API Endpoints (/api/v1/flights/gds/...).
Provides live Amadeus & Travelport GDS flight search, passenger order booking,
and authentic PNR management with e-ticket issuance.
"""

import logging
from typing import List
from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.rate_limit import limiter
from app.schemas.common import StandardResponse
from app.schemas.flight_gds import (
    FlightGdsBookingResponse,
    FlightGdsBookRequest,
    FlightGdsOffer,
    FlightGdsSearchRequest,
)
from app.schemas.user import CurrentUser
from app.services.flight_gds_service import FlightGdsService

router = APIRouter(prefix="/flights/gds", tags=["Flight GDS & Airline PNR"])
logger = logging.getLogger(__name__)


@router.post(
    "/search",
    response_model=StandardResponse[List[FlightGdsOffer]],
    status_code=status.HTTP_200_OK,
    summary="Live Flight GDS Search (Amadeus / Travelport)",
)
@limiter.limit("60/minute")
async def search_flights_gds(
    request: Request,
    payload: FlightGdsSearchRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Search real-time airline flight offers directly via Amadeus GDS.
    Returns live seat availability, cabin class, duration, and BDT fare breakdowns.
    """
    service = FlightGdsService(db)
    offers = await service.search_flights(payload)
    return StandardResponse[List[FlightGdsOffer]](
        success=True,
        message=f"{len(offers)} টি লাইভ ফ্লাইট পাওয়া গেছে।",
        data=offers,
    )


@router.post(
    "/book",
    response_model=StandardResponse[FlightGdsBookingResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Direct Airline Booking & Real PNR Generation",
)
@limiter.limit("20/minute")
async def book_flight_and_issue_pnr(
    request: Request,
    payload: FlightGdsBookRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Submits passenger details directly to airline GDS, issues authentic 6-character PNR code
    and 13-digit e-ticket document number, and creates booking record.
    """
    service = FlightGdsService(db)
    res = await service.book_flight_and_generate_pnr(current_user.id, payload)
    return StandardResponse[FlightGdsBookingResponse](
        success=True,
        message=f"ফ্লাইট সফলভাবে বুক করা হয়েছে! আপনার এয়ারলাইন PNR: {res.pnr_code}",
        data=res,
    )


@router.get(
    "/pnr/{pnr_code}",
    response_model=StandardResponse[FlightGdsBookingResponse],
    status_code=status.HTTP_200_OK,
    summary="Retrieve Flight Itinerary by Airline PNR",
)
async def get_booking_by_pnr(
    pnr_code: str,
    db: AsyncSession = Depends(get_db),
):
    """Inspects live PNR details, flight times, e-ticket number, and passenger manifest."""
    service = FlightGdsService(db)
    res = await service.get_booking_by_pnr(pnr_code)
    return StandardResponse[FlightGdsBookingResponse](
        success=True,
        message="PNR তথ্য সফলভাবে পাওয়া গেছে।",
        data=res,
    )


@router.post(
    "/pnr/{pnr_code}/cancel",
    response_model=StandardResponse[FlightGdsBookingResponse],
    status_code=status.HTTP_200_OK,
    summary="Cancel Flight Reservation by PNR",
)
async def cancel_pnr_booking(
    pnr_code: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cancels airline GDS flight reservation and sets PNR status to cancelled."""
    service = FlightGdsService(db)
    res = await service.cancel_pnr(pnr_code, current_user.id)
    return StandardResponse[FlightGdsBookingResponse](
        success=True,
        message=f"PNR {pnr_code} সফলভাবে বাতিল করা হয়েছে।",
        data=res,
    )
