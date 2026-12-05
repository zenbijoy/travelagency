"""
AI-Powered Travel Discovery, Advanced Tour Search, Smart Trip Planner,
Budget Estimator, Wishlist, and Personalized Recommendations Endpoints.
"""

from decimal import Decimal
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_optional_user
from app.core.rate_limit import limiter
from app.schemas.common import StandardResponse
from app.schemas.discovery import (
    BudgetEstimateRequest,
    BudgetEstimateResponse,
    DestinationDetailResponse,
    DestinationListResponse,
    PublicSharedTripPlanResponse,
    RecommendationsResponse,
    SavedTripPlanCreate,
    SavedTripPlanResponse,
    SavedTripPlanUpdate,
    SearchHistoryItemResponse,
    ShareTripPlanRequest,
    SmartTripPlanRequest,
    SmartTripPlanResponse,
    TourSearchListResponse,
    WishlistItemCreate,
    WishlistItemResponse,
)
from app.schemas.user import CurrentUser
from app.services.discovery_service import DiscoveryService

router = APIRouter(prefix="/discovery", tags=["Travel Discovery & Smart Trip Planner"])


# ---------------------------------------------------------------------------
# 1. Destination Discovery
# ---------------------------------------------------------------------------

@router.get("/destinations", response_model=StandardResponse[DestinationListResponse])
@limiter.limit("90/minute")
async def list_destinations(
    request: Request,
    search: Optional[str] = Query(None, description="Search destination, division, country, or category"),
    category: Optional[str] = Query(None, description="Beach, Mountain, Adventure, Cultural, Historical, Honeymoon, Family, Budget"),
    country: Optional[str] = Query(None),
    division: Optional[str] = Query(None),
    featured: Optional[bool] = Query(None),
    popular: Optional[bool] = Query(None),
    trending: Optional[bool] = Query(None),
    sort_by: str = Query("popular", description="popular, trending, budget_low, budget_high, name"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    data = await DiscoveryService.list_destinations(
        db,
        search=search,
        category=category,
        country=country,
        division=division,
        featured=featured,
        popular=popular,
        trending=trending,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )
    return StandardResponse(
        success=True,
        message=f"Retrieved {len(data.items)} destinations",
        data=data,
    )


@router.get("/destinations/{slug}", response_model=StandardResponse[DestinationDetailResponse])
@limiter.limit("90/minute")
async def get_destination_detail(
    request: Request,
    slug: str,
    db: AsyncSession = Depends(get_db),
):
    data = await DiscoveryService.get_destination_by_slug(db, slug)
    return StandardResponse(
        success=True,
        message="Destination details retrieved",
        data=data,
    )


# ---------------------------------------------------------------------------
# 2. Advanced Tour Search
# ---------------------------------------------------------------------------

@router.get("/tours", response_model=StandardResponse[TourSearchListResponse])
@limiter.limit("90/minute")
async def search_tours(
    request: Request,
    q: Optional[str] = Query(None),
    destination: Optional[str] = Query(None),
    travel_date: Optional[str] = Query(None),
    duration_min: Optional[int] = Query(None, ge=1, le=30),
    duration_max: Optional[int] = Query(None, ge=1, le=60),
    travelers: Optional[int] = Query(None, ge=1, le=50),
    min_budget: Optional[Decimal] = Query(None, ge=0),
    max_budget: Optional[Decimal] = Query(None, ge=0),
    category: Optional[str] = Query(None),
    min_rating: Optional[float] = Query(None, ge=0.0, le=5.0),
    available_only: bool = Query(False),
    agency: Optional[str] = Query(None),
    sort_by: str = Query("popular", description="popular, budget_low, budget_high, duration_short, rating, latest"),
    page: int = Query(1, ge=1),
    page_size: int = Query(12, ge=1, le=50),
    current_user: Optional[CurrentUser] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    data = await DiscoveryService.search_tours(
        db,
        user_id=current_user.id if current_user else None,
        q=q,
        destination=destination,
        travel_date=travel_date,
        duration_min=duration_min,
        duration_max=duration_max,
        travelers=travelers,
        min_budget=min_budget,
        max_budget=max_budget,
        category=category,
        min_rating=min_rating,
        available_only=available_only,
        agency=agency,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )
    return StandardResponse(
        success=True,
        message=f"Found {data.total} tours",
        data=data,
    )


# ---------------------------------------------------------------------------
# 3. Personalized Recommendations
# ---------------------------------------------------------------------------

@router.get("/recommendations", response_model=StandardResponse[RecommendationsResponse])
@limiter.limit("60/minute")
async def get_recommendations(
    request: Request,
    interests: Optional[List[str]] = Query(None),
    max_budget: Optional[Decimal] = Query(None, ge=0),
    travel_style: Optional[str] = Query(None),
    limit: int = Query(6, ge=1, le=20),
    current_user: Optional[CurrentUser] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    data = await DiscoveryService.get_recommendations(
        db,
        user_id=current_user.id if current_user else None,
        interests=interests,
        max_budget=max_budget,
        travel_style=travel_style,
        limit=limit,
    )
    return StandardResponse(
        success=True,
        message="Recommendations generated",
        data=data,
    )


# ---------------------------------------------------------------------------
# 4. AI Smart Trip Planner & Saved Itineraries
# ---------------------------------------------------------------------------

@router.post("/trip-planner/generate", response_model=StandardResponse[SmartTripPlanResponse])
@limiter.limit("30/minute")
async def generate_smart_trip(
    request: Request,
    payload: SmartTripPlanRequest,
    current_user: Optional[CurrentUser] = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await DiscoveryService.generate_smart_trip_plan(
        db,
        user_id=current_user.id if current_user else None,
        request=payload,
    )
    return StandardResponse(
        success=True,
        message="Smart trip itinerary generated (all prices are planning estimates)",
        data=plan,
    )


@router.get("/trip-planner/plans", response_model=StandardResponse[List[SavedTripPlanResponse]])
async def list_my_trip_plans(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plans = await DiscoveryService.list_saved_plans(db, current_user.id)
    return StandardResponse(success=True, message=f"Retrieved {len(plans)} saved trips", data=plans)


@router.post(
    "/trip-planner/plans",
    response_model=StandardResponse[SavedTripPlanResponse],
    status_code=status.HTTP_201_CREATED,
)
async def save_trip_plan(
    payload: SavedTripPlanCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await DiscoveryService.create_saved_plan(db, current_user.id, payload)
    return StandardResponse(success=True, message="Trip plan saved", data=plan)


@router.get("/trip-planner/plans/{plan_id}", response_model=StandardResponse[SavedTripPlanResponse])
async def get_my_trip_plan(
    plan_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await DiscoveryService.get_saved_plan(db, current_user.id, plan_id)
    return StandardResponse(success=True, message="Trip plan retrieved", data=plan)


@router.patch("/trip-planner/plans/{plan_id}", response_model=StandardResponse[SavedTripPlanResponse])
async def update_my_trip_plan(
    plan_id: uuid.UUID,
    payload: SavedTripPlanUpdate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await DiscoveryService.update_saved_plan(db, current_user.id, plan_id, payload)
    return StandardResponse(success=True, message="Trip plan updated", data=plan)


@router.post(
    "/trip-planner/plans/{plan_id}/duplicate",
    response_model=StandardResponse[SavedTripPlanResponse],
    status_code=status.HTTP_201_CREATED,
)
async def duplicate_my_trip_plan(
    plan_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await DiscoveryService.duplicate_saved_plan(db, current_user.id, plan_id)
    return StandardResponse(success=True, message="Trip plan duplicated", data=plan)


@router.delete("/trip-planner/plans/{plan_id}", response_model=StandardResponse[dict])
async def delete_my_trip_plan(
    plan_id: uuid.UUID,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await DiscoveryService.delete_saved_plan(db, current_user.id, plan_id)
    return StandardResponse(success=True, message="Trip plan deleted", data={"deleted": True})


@router.post("/trip-planner/plans/{plan_id}/share", response_model=StandardResponse[SavedTripPlanResponse])
async def share_my_trip_plan(
    plan_id: uuid.UUID,
    payload: ShareTripPlanRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    plan = await DiscoveryService.share_saved_plan(db, current_user.id, plan_id, payload.is_public)
    return StandardResponse(success=True, message="Trip plan sharing updated", data=plan)


@router.get("/trip-planner/shared/{share_token}", response_model=StandardResponse[PublicSharedTripPlanResponse])
@limiter.limit("60/minute")
async def get_shared_trip_plan(
    request: Request,
    share_token: str,
    db: AsyncSession = Depends(get_db),
):
    plan = await DiscoveryService.get_shared_plan_by_token(db, share_token)
    return StandardResponse(success=True, message="Shared itinerary retrieved", data=plan)


# ---------------------------------------------------------------------------
# 5. Budget Estimator
# ---------------------------------------------------------------------------

@router.post("/budget-estimate", response_model=StandardResponse[BudgetEstimateResponse])
@limiter.limit("60/minute")
async def estimate_budget(
    request: Request,
    payload: BudgetEstimateRequest,
    db: AsyncSession = Depends(get_db),
):
    data = await DiscoveryService.calculate_budget_estimate(db, payload)
    return StandardResponse(success=True, message="Budget estimate calculated", data=data)


# ---------------------------------------------------------------------------
# 6. Wishlist & Search History
# ---------------------------------------------------------------------------

@router.get("/wishlist", response_model=StandardResponse[List[WishlistItemResponse]])
async def list_wishlist(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items = await DiscoveryService.list_wishlist(db, current_user.id)
    return StandardResponse(success=True, message=f"Retrieved {len(items)} wishlist items", data=items)


@router.post(
    "/wishlist",
    response_model=StandardResponse[WishlistItemResponse],
    status_code=status.HTTP_201_CREATED,
)
async def add_wishlist_item(
    payload: WishlistItemCreate,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    item = await DiscoveryService.add_wishlist_item(db, current_user.id, payload)
    return StandardResponse(success=True, message="Saved to wishlist", data=item)


@router.delete("/wishlist/{item_kind}/{item_id}", response_model=StandardResponse[dict])
async def remove_wishlist_item(
    item_kind: str,
    item_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await DiscoveryService.remove_wishlist_item(db, current_user.id, item_kind, item_id)
    return StandardResponse(success=True, message="Removed from wishlist", data={"deleted": True})


@router.get("/search-history", response_model=StandardResponse[List[SearchHistoryItemResponse]])
async def list_search_history(
    limit: int = Query(10, ge=1, le=50),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items = await DiscoveryService.list_search_history(db, current_user.id, limit=limit)
    return StandardResponse(success=True, message=f"Retrieved {len(items)} search history entries", data=items)
