"""
Unit and Integration Tests for Hotel Channel Manager & AI Dynamic Pricing.
Tests:
- Holiday & Festival demand surge detection (Eid, Durga Puja, Weekends)
- AI Dynamic Pricing recommendations, yield calculations, and Bengali reasoning
- Atomic double-booking prevention locks across Booking.com, Airbnb, and ShopnoJatra
- Real-time cross-channel broadcast simulation
- RFC-5545 iCalendar (.ics) feed generation
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.models.hotel import Hotel, HotelRoom
from app.models.hotel_pms import HotelRoomUnit
from app.models.hotel_channel_manager import (
    HotelAiPricingRule,
    HotelChannelMapping,
    HotelDoubleBookingLock,
    HotelHolidayEvent,
    HotelIcalFeed,
    HotelOtaConnection,
)
from app.schemas.hotel_channel_manager import (
    AcquireBookingLockRequest,
    ApplyDynamicRatesRequest,
    BookingSimulationRequest,
    ChannelMappingCreateRequest,
    DoubleBookingCheckRequest,
    OtaConnectionCreateRequest,
)
from app.services.ai_dynamic_pricing_service import AiDynamicPricingService
from app.services.channel_manager_service import ChannelManagerService


# ============================================================================
# 1. AI DYNAMIC PRICING TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_holiday_catalog_contains_bengali_festivals():
    """Verifies that dynamic holiday seeding covers major festivals in Bangladesh without hardcoding."""
    mock_db = AsyncMock()
    mock_exec = MagicMock()
    mock_exec.scalars.return_value.all.return_value = []
    mock_db.execute.return_value = mock_exec

    service = AiDynamicPricingService(mock_db)
    hotel_id = uuid.uuid4()
    seeded = await service.get_or_seed_initial_holidays(hotel_id)

    categories = [h.category for h in seeded]
    assert "eid_holiday" in categories
    assert "puja_holiday" in categories
    assert "pohela_boishakh" in categories

    eid = next(h for h in seeded if h.category == "eid_holiday")
    assert eid.default_multiplier >= Decimal("1.40")
    assert "ঈদ" in eid.name_bn
    assert "পবিত্র" in eid.name_bn


@pytest.mark.asyncio
async def test_ai_pricing_recommendations_generation():
    """Tests recommendation generation with holiday detection and revenue projection."""
    mock_db = AsyncMock()

    hotel_id = uuid.uuid4()
    mock_hotel = MagicMock()
    mock_hotel.name = "Sea Pearl Beach Resort, Cox's Bazar"
    mock_db.get.return_value = mock_hotel

    # Mock room units
    mock_unit = MagicMock()
    mock_unit.id = uuid.uuid4()
    mock_unit.room_type_id = uuid.uuid4()
    mock_unit.base_nightly_rate_bdt = Decimal("8500.00")
    mock_unit.occupancy_status = "occupied"
    mock_unit.is_active = True

    # Mock rules
    mock_rule = MagicMock()
    mock_rule.rule_name = "উচ্চ চাহিদা"
    mock_rule.rule_category = "occupancy_demand"
    mock_rule.multiplier = Decimal("1.200")
    mock_rule.flat_adjustment_bdt = Decimal("0.00")
    mock_rule.min_price_floor_bdt = None
    mock_rule.max_price_ceiling_bdt = None
    mock_rule.occupancy_trigger_pct = None
    mock_rule.start_date = None
    mock_rule.end_date = None
    mock_rule.days_of_week = []
    mock_rule.ai_reasoning_bn = "চাহিদা বৃদ্ধির কারণে ভাড়া বৃদ্ধি।"
    mock_rule.ai_reasoning_en = "Demand increase."
    mock_rule.is_active = True

    # Mock holiday
    mock_holiday = MagicMock()
    mock_holiday.name_bn = "পবিত্র ঈদুল ফিতর"
    mock_holiday.name_en = "Eid-ul-Fitr"
    mock_holiday.category = "eid_holiday"
    mock_holiday.start_date = date.today() + timedelta(days=2)
    mock_holiday.end_date = date.today() + timedelta(days=5)
    mock_holiday.default_multiplier = Decimal("1.450")
    mock_holiday.description_bn = "ঈদের লম্বা ছুটি"
    mock_holiday.description_en = "Eid holidays"
    mock_holiday.is_active = True

    async def mock_execute(stmt, *args, **kwargs):
        res = MagicMock()
        s = str(stmt).lower()
        if "hotel_holiday_events" in s:
            res.scalars.return_value.all.return_value = [mock_holiday]
        elif "hotel_ai_pricing_rules" in s:
            res.scalars.return_value.all.return_value = [mock_rule]
        elif "hotel_room_units" in s:
            res.scalars.return_value.all.return_value = [mock_unit]
        elif "count" in s:
            res.scalar.return_value = 1
        else:
            res.scalars.return_value.all.return_value = []
            res.scalar.return_value = 0
        return res

    mock_db.execute.side_effect = mock_execute

    service = AiDynamicPricingService(mock_db)
    response = await service.generate_recommendations(hotel_id, days_ahead=7)

    assert response.hotel_id == hotel_id
    assert len(response.recommendations) == 7
    assert response.total_projected_extra_revenue_bdt >= Decimal("0.00")
    assert response.average_surge_multiplier >= Decimal("1.000")

    # Check that recommendation items contain Bengali reason
    for item in response.recommendations:
        assert item.base_rate_bdt > 0
        assert item.recommended_rate_bdt >= item.base_rate_bdt
        assert len(item.ai_recommendation_reason_bn) > 5


@pytest.mark.asyncio
async def test_apply_dynamic_rates_broadcast():
    """Tests applying dynamic rates to inventory and broadcasting to channels."""
    mock_db = AsyncMock()
    hotel_id = uuid.uuid4()

    mock_unit = MagicMock()
    mock_unit.id = uuid.uuid4()
    mock_unit.room_type_id = uuid.uuid4()
    mock_unit.base_nightly_rate_bdt = Decimal("7500.00")
    mock_unit.occupancy_status = "occupied"
    mock_unit.is_active = True

    mock_rule = MagicMock()
    mock_rule.rule_name = "উচ্চ চাহিদা"
    mock_rule.rule_category = "occupancy_demand"
    mock_rule.multiplier = Decimal("1.200")
    mock_rule.flat_adjustment_bdt = Decimal("0.00")
    mock_rule.min_price_floor_bdt = None
    mock_rule.max_price_ceiling_bdt = None
    mock_rule.occupancy_trigger_pct = None
    mock_rule.start_date = None
    mock_rule.end_date = None
    mock_rule.days_of_week = []
    mock_rule.ai_reasoning_bn = "চাহিদা বৃদ্ধির কারণে ভাড়া বৃদ্ধি।"
    mock_rule.ai_reasoning_en = "Demand increase."
    mock_rule.is_active = True

    async def mock_execute(stmt, *args, **kwargs):
        res = MagicMock()
        s = str(stmt).lower()
        if "hotel_room_units" in s:
            res.scalars.return_value.all.return_value = [mock_unit]
        elif "hotel_ai_pricing_rules" in s:
            res.scalars.return_value.all.return_value = [mock_rule]
        elif "count" in s:
            res.scalar.return_value = 1
        else:
            res.scalars.return_value.all.return_value = []
            res.scalar.return_value = 0
        return res

    mock_db.execute.side_effect = mock_execute
    mock_db.get.return_value = None

    service = AiDynamicPricingService(mock_db)
    req = ApplyDynamicRatesRequest(
        stay_dates=[date.today(), date.today() + timedelta(days=1)],
        broadcast_to_channels=True,
    )
    result = await service.apply_dynamic_rates(hotel_id, req)

    assert result.success is True
    assert result.applied_dates_count == 2
    assert "booking_com" in result.broadcast_status
    assert "airbnb" in result.broadcast_status
    assert "shopnojatra" in result.broadcast_status
    assert "কার্যকর" in result.message_bn


# ============================================================================
# 2. CHANNEL MANAGER & DOUBLE BOOKING PREVENTION TESTS
# ============================================================================

@pytest.mark.asyncio
async def test_double_booking_conflict_prevention():
    """Verifies that an existing lock prevents a second channel from double-booking."""
    mock_db = AsyncMock()
    hotel_id = uuid.uuid4()
    room_id = uuid.uuid4()

    # Create an active lock by Booking.com
    existing_lock = HotelDoubleBookingLock(
        id=uuid.uuid4(),
        hotel_id=hotel_id,
        room_unit_id=room_id,
        check_in_date=date(2026, 6, 1),
        check_out_date=date(2026, 6, 4),
        locked_by_channel="booking_com",
        external_booking_ref="BKG-9912",
        lock_status="active",
    )

    mock_exec = MagicMock()
    mock_exec.scalar_one_or_none.return_value = existing_lock
    mock_db.execute.return_value = mock_exec

    service = ChannelManagerService(mock_db)

    # Airbnb tries to book the same room for overlapping dates (June 2 - 5)
    check_req = DoubleBookingCheckRequest(
        room_unit_id=room_id,
        check_in_date=date(2026, 6, 2),
        check_out_date=date(2026, 6, 5),
        requesting_channel="airbnb",
    )
    result = await service.check_double_booking_conflict(hotel_id, check_req)

    assert result.is_available is False
    assert result.conflicting_channel == "booking_com"
    assert "BOOKING_COM" in result.conflict_reason


@pytest.mark.asyncio
async def test_acquire_booking_lock_and_broadcast():
    """Tests acquiring an atomic lock and broadcasting instant blocks to other channels."""
    mock_db = AsyncMock()
    hotel_id = uuid.uuid4()
    room_id = uuid.uuid4()

    # No existing conflict
    mock_exec_conflict = MagicMock()
    mock_exec_conflict.scalar_one_or_none.return_value = None

    mock_db.execute.return_value = mock_exec_conflict
    mock_db.get.return_value = None

    service = ChannelManagerService(mock_db)
    lock_req = AcquireBookingLockRequest(
        room_unit_id=room_id,
        check_in_date=date(2026, 7, 10),
        check_out_date=date(2026, 7, 12),
        locked_by_channel="airbnb",
        external_booking_ref="HM-ABNB-5541",
        guest_name="Elena Rostova",
        total_amount_bdt=Decimal("17000.00"),
    )

    lock = await service.acquire_booking_lock(hotel_id, lock_req)

    assert lock.locked_by_channel == "airbnb"
    assert lock.lock_status == "active"
    assert lock.instant_broadcast_status["airbnb"] == "origin_booking_active"
    assert lock.instant_broadcast_status["booking_com"] == "blocked_synchronized"
    assert lock.instant_broadcast_status["shopnojatra"] == "blocked_synchronized"


@pytest.mark.asyncio
async def test_cross_channel_simulation_with_millisecond_telemetry():
    """Tests the interactive simulation test bench for booking arrival and conflict."""
    mock_db = AsyncMock()
    hotel_id = uuid.uuid4()

    mock_unit = MagicMock()
    mock_unit.id = uuid.uuid4()
    mock_unit.room_number = "201"
    mock_exec_room = MagicMock()
    mock_exec_room.scalar_one_or_none.return_value = mock_unit

    mock_exec_conflict = MagicMock()
    mock_exec_conflict.scalar_one_or_none.return_value = None

    mock_db.execute.side_effect = [mock_exec_room, mock_exec_conflict, mock_exec_conflict]
    mock_db.get.return_value = None

    service = ChannelManagerService(mock_db)
    sim_req = BookingSimulationRequest(
        room_number="201",
        origin_channel="booking_com",
        guest_name="কবির আহমেদ (Kabir Ahmed)",
        nights=3,
        check_in_date=date(2026, 8, 1),
    )

    result = await service.simulate_cross_channel_booking(hotel_id, sim_req)

    assert result.success is True
    assert result.room_number == "201"
    assert result.sync_latency_ms < 100
    assert result.broadcast_results["booking_com"] == "RESERVED_CONFIRMED"
    assert result.broadcast_results["airbnb"] == "INSTANT_BLOCKED_OK"
    assert result.broadcast_results["shopnojatra"] == "INSTANT_BLOCKED_OK"
    assert "মিলি-সেকেন্ডের মধ্যে" in result.explanation_bn


@pytest.mark.asyncio
async def test_ical_calendar_generation_rfc5545():
    """Validates that exported iCal feeds comply with RFC 5545 standards."""
    mock_db = AsyncMock()
    hotel_id = uuid.uuid4()
    feed_token = "feed_test_token_12345"

    mock_feed = MagicMock()
    mock_feed.hotel_id = hotel_id
    mock_feed.feed_token = feed_token
    mock_feed.room_unit_id = None

    mock_hotel = MagicMock()
    mock_hotel.name = "Sea Crown Resort"

    mock_lock = MagicMock()
    mock_lock.id = uuid.uuid4()
    mock_lock.check_in_date = date(2026, 6, 10)
    mock_lock.check_out_date = date(2026, 6, 13)
    mock_lock.locked_by_channel = "booking_com"
    mock_lock.external_booking_ref = "BKG-77112"

    mock_exec_feed = MagicMock()
    mock_exec_feed.scalar_one_or_none.return_value = mock_feed

    mock_exec_locks = MagicMock()
    mock_exec_locks.scalars.return_value.all.return_value = [mock_lock]

    mock_db.execute.side_effect = [mock_exec_feed, mock_exec_locks]
    mock_db.get.return_value = mock_hotel

    service = ChannelManagerService(mock_db)
    ical_content = await service.generate_ical_calendar_content(feed_token)

    assert "BEGIN:VCALENDAR" in ical_content
    assert "VERSION:2.0" in ical_content
    assert "PRODID:-//ShopnoJatra PMS//Channel Manager 2.0//EN" in ical_content
    assert "BEGIN:VEVENT" in ical_content
    assert "DTSTART;VALUE=DATE:20260610" in ical_content
    assert "DTEND;VALUE=DATE:20260613" in ical_content
    assert "SUMMARY:RESERVED (BOOKING_COM)" in ical_content
    assert "END:VCALENDAR" in ical_content
