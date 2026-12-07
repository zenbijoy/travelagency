from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.api.v1.endpoints.admin_hotels import (
    InventoryDateUpdate,
    InventoryUpdate,
    PricingRuleInput,
    RoomCreate,
    _hotel_slug,
    router,
)
from app.core.exceptions import BadRequestError
from app.services.channel_manager_service import (
    OTA_PROVIDER_ADAPTERS,
    OtaAdapterNotConfigured,
)


def test_admin_hotel_routes_cover_catalog_inventory_pricing_policies_and_reservations():
    registered = {
        (method, route.path)
        for route in router.routes
        for method in (route.methods or set())
    }

    assert ("POST", "/admin/hotels") in registered
    assert ("PATCH", "/admin/hotels/{hotel_id}") in registered
    assert ("DELETE", "/admin/hotels/{hotel_id}") in registered
    assert ("POST", "/admin/hotels/{hotel_id}/rooms") in registered
    assert ("PATCH", "/admin/hotels/{hotel_id}/rooms/{room_id}/inventory") in registered
    assert ("GET", "/admin/hotels/{hotel_id}/pricing") in registered
    assert ("PUT", "/admin/hotels/{hotel_id}/policies") in registered
    assert ("GET", "/admin/hotels/{hotel_id}/reservations") in registered
    assert any(path.endswith("/voucher") and method == "GET" for method, path in registered)


def test_hotel_slug_normalizes_names_and_rejects_empty_values():
    assert _hotel_slug("  Cox's Bazar Resort  ") == "cox-s-bazar-resort"
    with pytest.raises(BadRequestError, match="Hotel slug"):
        _hotel_slug("!!!")


def test_room_inventory_and_pricing_inputs_validate_business_ranges():
    start = date.today()
    room = RoomCreate(
        name="Deluxe Room",
        room_type="deluxe",
        base_price_per_night="4200.00",
        inventory_count=12,
        inventory_start=start,
        inventory_end=start + timedelta(days=30),
    )
    assert room.inventory_count == 12

    with pytest.raises(ValidationError):
        RoomCreate(
            name="Bad dates",
            base_price_per_night=100,
            inventory_start=start,
            inventory_end=start - timedelta(days=1),
        )
    with pytest.raises(ValidationError):
        PricingRuleInput(rule_name="Weekend", rule_type="weekend", days_of_week=[7])
    with pytest.raises(ValidationError):
        InventoryUpdate(dates=[
            InventoryDateUpdate(available_date=start, available_count=2, status="maintenance"),
            InventoryDateUpdate(available_date=start, available_count=1, status="blocked"),
        ])


@pytest.mark.asyncio
async def test_booking_com_expedia_and_hotelbeds_adapters_fail_explicitly_when_unconfigured():
    assert {"booking_com", "expedia", "hotelbeds"} <= set(OTA_PROVIDER_ADAPTERS)
    for adapter in OTA_PROVIDER_ADAPTERS.values():
        with pytest.raises(OtaAdapterNotConfigured, match="adapter is not configured"):
            await adapter.push_inventory(None, {"rooms": []})
