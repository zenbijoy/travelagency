"""
Comprehensive Tests for AI-Powered Travel Discovery, Advanced Tour Search,
Smart Trip Planner, Budget Estimator, Wishlist, and Recommendations.
"""

from decimal import Decimal
import json
from unittest.mock import AsyncMock, patch
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.itinerary import Itinerary
from app.schemas.ai import AICompletionResponse
from tests.conftest import make_test_jwt


@pytest.mark.asyncio
async def test_destination_discovery_search_filters_and_pagination(client: AsyncClient):
    # List all with pagination
    res = await client.get("/api/v1/discovery/destinations?page=1&page_size=3")
    assert res.status_code == 200
    body = res.json()
    assert body["success"] is True
    assert len(body["data"]["items"]) == 3
    assert body["data"]["total"] >= 8
    assert body["data"]["has_next"] is True

    # Filter by category=Beach
    beach_res = await client.get("/api/v1/discovery/destinations?category=Beach")
    assert beach_res.status_code == 200
    beach_items = beach_res.json()["data"]["items"]
    assert len(beach_items) >= 1
    assert any(d["slug"] == "coxs-bazar" for d in beach_items)

    # Search by keyword
    search_res = await client.get("/api/v1/discovery/destinations?search=Sajek")
    assert search_res.status_code == 200
    assert search_res.json()["data"]["items"][0]["slug"] == "sajek-valley"


@pytest.mark.asyncio
async def test_destination_detail_and_not_found(client: AsyncClient):
    ok_res = await client.get("/api/v1/discovery/destinations/coxs-bazar")
    assert ok_res.status_code == 200
    detail = ok_res.json()["data"]
    assert detail["name"] == "Cox's Bazar"
    assert "best_time_to_visit" in detail
    assert isinstance(detail["related_destinations"], list)

    missing_res = await client.get("/api/v1/discovery/destinations/nonexistent-place-xyz")
    assert missing_res.status_code == 404


@pytest.mark.asyncio
async def test_advanced_tour_search_filters_and_history(client: AsyncClient, db_session: AsyncSession):
    creator_id = uuid.uuid4()
    tour_a = Itinerary(
        id=uuid.uuid4(),
        creator_id=creator_id,
        title="Cox's Bazar Coastal Escape",
        slug=f"coxs-escape-{uuid.uuid4().hex[:6]}",
        description="3-day beach trip",
        cover_image="https://example.com/cox.jpg",
        destination="Cox's Bazar",
        destination_country="Bangladesh",
        duration_days=3,
        estimated_budget=Decimal("12000.00"),
        currency="BDT",
        travel_category="Beach",
        difficulty_level="easy",
        visibility="public",
        rating=Decimal("4.80"),
        review_count=12,
    )
    tour_b = Itinerary(
        id=uuid.uuid4(),
        creator_id=creator_id,
        title="Bandarban Ridge Trek",
        slug=f"bandarban-trek-{uuid.uuid4().hex[:6]}",
        description="5-day trekking trip",
        cover_image="https://example.com/bandarban.jpg",
        destination="Bandarban",
        destination_country="Bangladesh",
        duration_days=5,
        estimated_budget=Decimal("22000.00"),
        currency="BDT",
        travel_category="Adventure",
        difficulty_level="challenging",
        visibility="public",
        rating=Decimal("4.20"),
        review_count=5,
    )
    db_session.add_all([tour_a, tour_b])
    await db_session.commit()

    user_id = uuid.uuid4()
    token = make_test_jwt(user_id)

    res = await client.get(
        "/api/v1/discovery/tours?destination=Cox&max_budget=15000&min_rating=4.5",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    items = res.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["title"] == "Cox's Bazar Coastal Escape"
    assert items[0]["price_is_estimate"] is True

    # Strictly available_only must not fabricate live inventory for template itineraries
    avail_res = await client.get("/api/v1/discovery/tours?available_only=true")
    assert avail_res.status_code == 200
    assert avail_res.json()["data"]["items"] == []

    # Search history recorded for authenticated user
    hist_res = await client.get(
        "/api/v1/discovery/search-history",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert hist_res.status_code == 200
    assert len(hist_res.json()["data"]) >= 1


@pytest.mark.asyncio
async def test_ai_planner_schema_validation_and_fallbacks(client: AsyncClient):
    payload = {
        "destination": "Sylhet",
        "duration_days": 2,
        "travelers_count": 2,
        "budget": 15000,
        "currency": "BDT",
        "interests": ["Nature", "Tea"],
        "travel_style": "relaxed",
        "preferred_activities": ["Swamp boat tour"],
        "accommodation_preference": "eco-cottage",
        "transportation_preference": "train",
        "save_to_account": False,
    }

    # 1. Valid structured AI JSON response
    valid_ai_json = json.dumps(
        {
            "title": "2-Day Sylhet Tea & Swamp Retreat",
            "destination": "Sylhet",
            "duration_days": 2,
            "travelers_count": 2,
            "currency": "BDT",
            "suggested_destinations": ["Sylhet", "Sreemangal"],
            "days": [
                {
                    "day_number": 1,
                    "theme": "Arrival & Tea Estates",
                    "activities": [
                        {
                            "id": "d1-m",
                            "slot": "morning",
                            "title": "Train Arrival & Tea Garden Walk",
                            "description": "Walk through emerald tea slopes.",
                            "location": "Sreemangal",
                            "estimated_cost": 1500,
                            "is_estimate": True,
                            "travel_time_minutes": 45,
                            "travel_time_note": "Road transfer from station.",
                            "alternatives": ["Local tea museum visit"],
                        }
                    ],
                }
            ],
            "budget_breakdown": [
                {
                    "category": "Accommodation",
                    "estimated_amount": 6000,
                    "confirmed_amount": 0,
                    "is_estimate": True,
                    "label": "AI Estimate",
                }
            ],
            "total_estimated_cost": 14000,
            "per_person_estimated_cost": 7000,
            "practical_tips": ["Bring light rain gear."],
            "data_availability_notes": ["All prices are AI estimates."],
        }
    )
    with patch(
        "app.services.gemini_service.GeminiConciergeService.text_completion",
        new=AsyncMock(
            return_value=AICompletionResponse(text=valid_ai_json, provider="gemini", model="gemini-2.0-flash")
        ),
    ):
        ok_res = await client.post("/api/v1/discovery/trip-planner/generate", json=payload)
        assert ok_res.status_code == 200
        data = ok_res.json()["data"]
        assert data["title"] == "2-Day Sylhet Tea & Swamp Retreat"
        assert data["provider"] == "gemini"
        assert data["is_estimate"] is True

    # 2. Invalid AI JSON output -> graceful deterministic fallback
    with patch(
        "app.services.gemini_service.GeminiConciergeService.text_completion",
        new=AsyncMock(
            return_value=AICompletionResponse(text="{not-valid-json", provider="gemini", model="gemini-2.0-flash")
        ),
    ):
        bad_json_res = await client.post("/api/v1/discovery/trip-planner/generate", json=payload)
        assert bad_json_res.status_code == 200
        fallback_data = bad_json_res.json()["data"]
        assert fallback_data["provider"] == "fallback-deterministic"
        assert len(fallback_data["days"]) == 2

    # 3. AI provider exception -> graceful deterministic fallback
    with patch(
        "app.services.gemini_service.GeminiConciergeService.text_completion",
        new=AsyncMock(side_effect=RuntimeError("AI upstream timeout")),
    ):
        err_res = await client.post("/api/v1/discovery/trip-planner/generate", json=payload)
        assert err_res.status_code == 200
        assert err_res.json()["data"]["provider"] == "fallback-deterministic"


@pytest.mark.asyncio
async def test_budget_estimator_decimal_precision_and_no_invented_fx(client: AsyncClient):
    res = await client.post(
        "/api/v1/discovery/budget-estimate",
        json={
            "travelers_count": 3,
            "currency": "BDT",
            "target_currency": "USD",
            "accommodation_estimate": 1000.10,
            "transportation_estimate": 500.20,
            "food_estimate": 300.30,
            "activity_estimate": 200.40,
            "additional_expenses_estimate": 100.00,
        },
    )
    assert res.status_code == 200
    data = res.json()["data"]
    assert Decimal(str(data["total_estimated_cost"])) == Decimal("2101.00")
    assert Decimal(str(data["total_confirmed_cost"])) == Decimal("0.00")
    assert Decimal(str(data["per_person_estimated_cost"])) == Decimal("700.33")
    assert data["fx_conversion_available"] is False
    assert "unavailable" in data["fx_note"].lower()


@pytest.mark.asyncio
async def test_itinerary_crud_ownership_and_safe_sharing(client: AsyncClient):
    owner_token = make_test_jwt(uuid.uuid4())
    other_token = make_test_jwt(uuid.uuid4())

    # Unauthenticated save rejected
    unauth = await client.post(
        "/api/v1/discovery/trip-planner/plans",
        json={"title": "My Trip", "destination": "Sylhet", "duration_days": 2, "travelers_count": 1},
    )
    assert unauth.status_code in (401, 403)

    # Owner creates plan
    create_res = await client.post(
        "/api/v1/discovery/trip-planner/plans",
        json={
            "title": "Sylhet Weekend",
            "destination": "Sylhet",
            "duration_days": 2,
            "travelers_count": 2,
            "itinerary_data": {"days": [{"day_number": 1, "theme": "Tea Gardens", "activities": []}]},
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert create_res.status_code == 201
    plan_id = create_res.json()["data"]["id"]

    # Non-owner cannot edit or delete
    forbidden = await client.patch(
        f"/api/v1/discovery/trip-planner/plans/{plan_id}",
        json={"title": "Hijacked"},
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden.status_code == 403

    # Owner edits, duplicates, and shares
    patch_res = await client.patch(
        f"/api/v1/discovery/trip-planner/plans/{plan_id}",
        json={"title": "Sylhet Updated"},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["data"]["title"] == "Sylhet Updated"

    dup_res = await client.post(
        f"/api/v1/discovery/trip-planner/plans/{plan_id}/duplicate",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert dup_res.status_code == 201
    assert "(Copy)" in dup_res.json()["data"]["title"]

    share_res = await client.post(
        f"/api/v1/discovery/trip-planner/plans/{plan_id}/share",
        json={"is_public": True},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert share_res.status_code == 200
    share_token = share_res.json()["data"]["share_token"]

    # Public shared view returns plan without user_id
    pub_res = await client.get(f"/api/v1/discovery/trip-planner/shared/{share_token}")
    assert pub_res.status_code == 200
    pub_data = pub_res.json()["data"]
    assert pub_data["title"] == "Sylhet Updated"
    assert "user_id" not in pub_data


@pytest.mark.asyncio
async def test_wishlist_ownership_and_recommendations(client: AsyncClient):
    user_a = make_test_jwt(uuid.uuid4())
    user_b = make_test_jwt(uuid.uuid4())

    # Unauthenticated wishlist rejected
    unauth = await client.get("/api/v1/discovery/wishlist")
    assert unauth.status_code in (401, 403)

    # User A saves item
    add_res = await client.post(
        "/api/v1/discovery/wishlist",
        json={
            "item_kind": "destination",
            "item_id": "dest-coxs-bazar",
            "title": "Cox's Bazar",
            "href": "/destinations/coxs-bazar",
            "metadata": {"category": "Beach"},
        },
        headers={"Authorization": f"Bearer {user_a}"},
    )
    assert add_res.status_code == 201

    # User B cannot delete User A's item
    del_b = await client.delete(
        "/api/v1/discovery/wishlist/destination/dest-coxs-bazar",
        headers={"Authorization": f"Bearer {user_b}"},
    )
    assert del_b.status_code == 404

    # Anonymous recommendations do not fabricate user history
    anon_rec = await client.get("/api/v1/discovery/recommendations")
    assert anon_rec.status_code == 200
    assert anon_rec.json()["data"]["personalized"] is False

    # User A recommendations reflect saved Beach interest
    auth_rec = await client.get(
        "/api/v1/discovery/recommendations",
        headers={"Authorization": f"Bearer {user_a}"},
    )
    assert auth_rec.status_code == 200
    assert auth_rec.json()["data"]["personalized"] is True
