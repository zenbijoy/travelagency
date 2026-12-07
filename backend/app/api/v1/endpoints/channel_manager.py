"""
Hotel Channel Manager & AI Dynamic Pricing Endpoints (/api/v1/channel-manager/...).
Covers:
- Multi-channel sync health & status (Booking.com, Airbnb, ShopnoJatra)
- Cross-channel double-booking prevention locks & conflict checks
- Interactive booking simulation test bench
- AI Dynamic Pricing recommendations for Eid, Puja, long weekends & occupancy spikes
- Dynamic rate application & OTA broadcasting
- RFC-5545 iCalendar export feeds

Security:
- All 21 hotel-management routes require authenticated Supabase JWT (`get_current_user`)
  and strict server-side hotel ownership verification (`HotelStaff` membership for
  the target `hotel_id` or active `AdminUser`).
- Route 22 (`/ical/{feed_token}.ics`) is token-authenticated for external OTA
  calendars using high-entropy active `feed_token` credentials without exposing PII.
"""

import logging
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.schemas.hotel_channel_manager import (
    AcquireBookingLockRequest,
    AiPricingRuleCreateRequest,
    AiPricingRuleResponse,
    ApplyDynamicRatesRequest,
    ApplyDynamicRatesResponse,
    BookingSimulationRequest,
    BookingSimulationResponse,
    ChannelMappingCreateRequest,
    ChannelMappingResponse,
    ChannelSyncHealthOverview,
    DoubleBookingCheckRequest,
    DoubleBookingCheckResponse,
    DoubleBookingLockResponse,
    DynamicPricingRecommendationsResponse,
    HolidayEventCreateRequest,
    HolidayEventResponse,
    IcalFeedResponse,
    OtaConnectionCreateRequest,
    OtaConnectionResponse,
)
from app.schemas.user import CurrentUser
from app.services.ai_dynamic_pricing_service import AiDynamicPricingService
from app.services.channel_manager_service import ChannelManagerService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/channel-manager", tags=["Hotel Channel Manager & Dynamic Pricing"])


# ============================================================================
# 1. OVERVIEW & HEALTH STATUS
# ============================================================================

@router.get(
    "/{hotel_id}/overview",
    response_model=ChannelSyncHealthOverview,
    summary="Get comprehensive multi-channel sync health and double-booking shield status",
)
async def get_channel_sync_overview(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.get_sync_health_overview(hotel_id, current_user=current_user)


# ============================================================================
# 2. OTA CONNECTIONS & MAPPINGS
# ============================================================================

@router.get(
    "/{hotel_id}/channels",
    response_model=List[OtaConnectionResponse],
    summary="List all connected channels (Booking.com, Airbnb, ShopnoJatra)",
)
async def list_ota_channels(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.list_connections(hotel_id, current_user=current_user)


@router.post(
    "/{hotel_id}/channels",
    response_model=OtaConnectionResponse,
    status_code=status.HTTP_200_OK,
    summary="Connect or reconfigure an OTA provider channel",
)
async def upsert_ota_channel(
    hotel_id: uuid.UUID,
    payload: OtaConnectionCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.upsert_connection(hotel_id, payload, current_user=current_user)


@router.patch(
    "/{hotel_id}/channels/{connection_id}/toggle-sync",
    response_model=OtaConnectionResponse,
    summary="Toggle automatic synchronization for a specific OTA connection",
)
async def toggle_channel_auto_sync(
    hotel_id: uuid.UUID,
    connection_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.toggle_connection_sync(hotel_id, connection_id, current_user=current_user)


@router.post(
    "/{hotel_id}/sync",
    summary="Trigger immediate inventory and rate synchronization across all connected OTAs",
)
async def force_sync_all_channels(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.force_sync_all(hotel_id, current_user=current_user)


@router.get(
    "/{hotel_id}/sync-logs",
    summary="List durable OTA inventory synchronization results and errors",
)
async def list_ota_sync_logs(
    hotel_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=200),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    jobs = await service.list_sync_logs(hotel_id, limit=limit, current_user=current_user)
    return [
        {
            "id": str(job.id),
            "connection_id": str(job.connection_id),
            "job_type": job.job_type,
            "status": job.status,
            "attempts": job.attempts,
            "payload": job.payload,
            "error_message": job.error_message,
            "created_at": job.created_at,
            "completed_at": job.completed_at,
        }
        for job in jobs
    ]


@router.get(
    "/{hotel_id}/mappings",
    response_model=List[ChannelMappingResponse],
    summary="List all room unit to OTA listing mappings for a hotel",
)
async def list_channel_mappings(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.list_channel_mappings(hotel_id, current_user=current_user)


@router.post(
    "/{hotel_id}/mappings",
    response_model=ChannelMappingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Map local room unit or room type to an OTA channel listing ID",
)
async def create_channel_mapping(
    hotel_id: uuid.UUID,
    payload: ChannelMappingCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.create_channel_mapping(hotel_id, payload, current_user=current_user)


# ============================================================================
# 3. DOUBLE-BOOKING PREVENTION & LOCKS
# ============================================================================

@router.post(
    "/{hotel_id}/check-conflict",
    response_model=DoubleBookingCheckResponse,
    summary="Check if a room is available across all channels without double-booking risk",
)
async def check_booking_conflict(
    hotel_id: uuid.UUID,
    payload: DoubleBookingCheckRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.check_double_booking_conflict(hotel_id, payload, current_user=current_user)


@router.post(
    "/{hotel_id}/acquire-lock",
    response_model=DoubleBookingLockResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Lock room inventory atomically and broadcast block to counterpart channels",
)
async def acquire_booking_lock(
    hotel_id: uuid.UUID,
    payload: AcquireBookingLockRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.acquire_booking_lock(hotel_id, payload, current_user=current_user)


@router.get(
    "/{hotel_id}/locks",
    response_model=List[DoubleBookingLockResponse],
    summary="List recent atomic double-booking locks and active reservations across channels",
)
async def list_booking_locks(
    hotel_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=200),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.list_locks(hotel_id, limit=limit, current_user=current_user)


# ============================================================================
# 4. INTERACTIVE SIMULATION TEST BENCH
# ============================================================================

@router.post(
    "/{hotel_id}/simulate-booking",
    response_model=BookingSimulationResponse,
    summary="Simulate incoming reservation and test atomic double-booking prevention in real time",
)
async def simulate_booking(
    hotel_id: uuid.UUID,
    payload: BookingSimulationRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    return await service.simulate_cross_channel_booking(hotel_id, payload, current_user=current_user)


# ============================================================================
# 5. AI DYNAMIC PRICING (Eid, Puja, Holidays & Demand Multipliers)
# ============================================================================

@router.get(
    "/{hotel_id}/dynamic-pricing/recommendations",
    response_model=DynamicPricingRecommendationsResponse,
    summary="Get AI dynamic price recommendations and revenue lift forecast for festivals and weekends",
)
async def get_dynamic_pricing_recommendations(
    hotel_id: uuid.UUID,
    days: int = Query(14, ge=7, le=60),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = AiDynamicPricingService(db)
    return await service.generate_recommendations(hotel_id, days_ahead=days, current_user=current_user)


@router.post(
    "/{hotel_id}/dynamic-pricing/apply",
    response_model=ApplyDynamicRatesResponse,
    summary="One-click apply dynamic rates and broadcast updated prices to Booking.com, Airbnb, and ShopnoJatra",
)
async def apply_dynamic_pricing_rates(
    hotel_id: uuid.UUID,
    payload: ApplyDynamicRatesRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = AiDynamicPricingService(db)
    return await service.apply_dynamic_rates(hotel_id, payload, current_user=current_user)


@router.get(
    "/{hotel_id}/dynamic-pricing/rules",
    response_model=List[AiPricingRuleResponse],
    summary="List active AI holiday and demand pricing rules",
)
async def list_ai_pricing_rules(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = AiDynamicPricingService(db)
    return await service.get_or_seed_default_rules(hotel_id, current_user=current_user)


@router.post(
    "/{hotel_id}/dynamic-pricing/rules",
    response_model=AiPricingRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or customize an AI dynamic pricing rule",
)
async def create_ai_pricing_rule(
    hotel_id: uuid.UUID,
    payload: AiPricingRuleCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = AiDynamicPricingService(db)
    return await service.create_ai_rule(hotel_id, payload, current_user=current_user)


@router.patch(
    "/{hotel_id}/rules/{rule_id}/toggle",
    response_model=AiPricingRuleResponse,
    summary="Toggle active status of an AI dynamic pricing rule",
)
@router.patch(
    "/rules/{rule_id}/toggle",
    response_model=AiPricingRuleResponse,
    summary="Toggle active status of an AI dynamic pricing rule by rule ID",
)
async def toggle_ai_pricing_rule(
    rule_id: uuid.UUID,
    hotel_id: Optional[uuid.UUID] = None,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = AiDynamicPricingService(db)
    return await service.toggle_ai_rule(rule_id, hotel_id=hotel_id, current_user=current_user)


@router.get(
    "/{hotel_id}/holidays",
    response_model=List[HolidayEventResponse],
    summary="List dynamic holiday and festival event windows for the hotel",
)
async def list_holiday_events(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = AiDynamicPricingService(db)
    return await service.list_holiday_events(hotel_id, current_user=current_user)


@router.post(
    "/{hotel_id}/holidays",
    response_model=HolidayEventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom holiday or festival event window (Eid, Puja, Boishakh, etc.)",
)
async def create_holiday_event(
    hotel_id: uuid.UUID,
    payload: HolidayEventCreateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = AiDynamicPricingService(db)
    return await service.create_holiday_event(hotel_id, payload, current_user=current_user)


# ============================================================================
# 6. iCal CALENDAR FEED (RFC-5545)
# ============================================================================

@router.get(
    "/{hotel_id}/ical/feeds",
    response_model=List[IcalFeedResponse],
    summary="List all configured iCalendar export and import feeds for the hotel",
)
async def list_ical_feeds(
    hotel_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    feeds = await service.list_ical_feeds(hotel_id, current_user=current_user)
    result = []
    for feed in feeds:
        item = IcalFeedResponse.model_validate(feed)
        item.public_export_url = f"/api/v1/channel-manager/ical/{feed.feed_token}.ics"
        result.append(item)
    return result


@router.get(
    "/{hotel_id}/ical/feed-url",
    response_model=IcalFeedResponse,
    summary="Generate or retrieve an exportable iCal subscription URL for Airbnb and Booking.com",
)
async def get_ical_feed_url(
    hotel_id: uuid.UUID,
    room_unit_id: Optional[uuid.UUID] = Query(None),
    channel: str = Query("generic"),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    feed = await service.get_or_create_ical_export_feed(
        hotel_id, room_unit_id, channel, current_user=current_user
    )
    resp = IcalFeedResponse.model_validate(feed)
    resp.public_export_url = f"/api/v1/channel-manager/ical/{feed.feed_token}.ics"
    return resp


@router.get(
    "/ical/{feed_token}.ics",
    response_class=Response,
    summary="Token-authenticated RFC-5545 iCalendar endpoint for external OTA sync",
)
async def get_public_ical_calendar(
    feed_token: str,
    db: AsyncSession = Depends(get_db),
):
    service = ChannelManagerService(db)
    content = await service.generate_ical_calendar_content(feed_token)
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename=shopnojatra_calendar_{feed_token[:8]}.ics",
            "Cache-Control": "no-cache, no-store, must-revalidate",
        },
    )
