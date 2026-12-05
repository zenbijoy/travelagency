"""
Pydantic Schemas for AI-Powered Travel Discovery, Smart Trip Planner,
Budget Estimator, Wishlist, Search History, and Personalized Recommendations.
"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Literal, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------------------------------------------------------------------------
# Destination Discovery Schemas
# ---------------------------------------------------------------------------

class DestinationAttractionSchema(BaseModel):
    name: str
    description: str
    image: Optional[str] = None


class DestinationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str
    bengali_name: Optional[str] = None
    country: str = "Bangladesh"
    division: str
    category: str
    categories: List[str] = Field(default_factory=list)
    tagline: str
    overview: str
    best_time_to_visit: str
    estimated_budget_min: Decimal = Decimal("0.00")
    estimated_budget_max: Decimal = Decimal("0.00")
    currency: str = "BDT"
    hero_image: str
    gallery: List[str] = Field(default_factory=list)
    highlights: List[str] = Field(default_factory=list)
    top_attractions: List[DestinationAttractionSchema] = Field(default_factory=list)
    activities: List[str] = Field(default_factory=list)
    is_featured: bool = False
    is_popular: bool = False
    is_trending: bool = False
    trending_rank: Optional[int] = None
    popularity_score: int = 0


class TourSummarySchema(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    description: Optional[str] = None
    cover_image: str
    destination: str
    destination_country: str = "Bangladesh"
    duration_days: int
    estimated_budget: Decimal
    currency: str = "BDT"
    travel_category: str
    difficulty_level: str
    rating: Decimal = Decimal("0.00")
    review_count: int = 0
    highlights: List[str] = Field(default_factory=list)
    included_services: List[str] = Field(default_factory=list)
    excluded_services: List[str] = Field(default_factory=list)
    is_featured: bool = False
    availability_status: str = "inquiry_required"
    price_is_estimate: bool = True
    agency_name: Optional[str] = None
    days: List[Dict[str, Any]] = Field(default_factory=list)


class DestinationDetailResponse(DestinationResponse):
    related_tours: List[TourSummarySchema] = Field(default_factory=list)
    related_destinations: List[DestinationResponse] = Field(default_factory=list)


class DestinationListResponse(BaseModel):
    items: List[DestinationResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool
    facets: Dict[str, List[str]] = Field(default_factory=dict)


class TourSearchListResponse(BaseModel):
    items: List[TourSummarySchema]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


# ---------------------------------------------------------------------------
# AI Smart Trip Planner Schemas
# ---------------------------------------------------------------------------

class SmartTripPlanRequest(BaseModel):
    destination: str = Field(..., min_length=2, max_length=120, description="Destination or preferred region")
    start_date: Optional[str] = Field(None, description="Optional ISO start date YYYY-MM-DD")
    end_date: Optional[str] = Field(None, description="Optional ISO end date YYYY-MM-DD")
    duration_days: int = Field(3, ge=1, le=14, description="Trip duration in days")
    travelers_count: int = Field(2, ge=1, le=20, description="Number of travelers")
    budget: Optional[Decimal] = Field(None, ge=0, description="Target total budget")
    currency: str = Field("BDT", min_length=3, max_length=6)
    interests: List[str] = Field(default_factory=lambda: ["culture", "local food"])
    travel_style: str = Field("balanced", description="relaxed, balanced, adventure, luxury, budget, family, honeymoon")
    preferred_activities: List[str] = Field(default_factory=list)
    accommodation_preference: str = Field("mid-range", description="budget, mid-range, boutique, resort, eco-cottage")
    transportation_preference: str = Field("mixed", description="public, private, train, flight, mixed")
    save_to_account: bool = Field(False, description="Save generated plan if authenticated")

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        return value.strip().upper()


class SmartActivity(BaseModel):
    id: str = Field(..., description="Unique client/editor item identifier")
    slot: Literal["morning", "afternoon", "evening"]
    title: str = Field(..., min_length=2, max_length=160)
    description: str = Field(..., min_length=2, max_length=600)
    location: str = Field(..., min_length=1, max_length=160)
    estimated_cost: Decimal = Field(Decimal("0.00"), ge=0)
    is_estimate: bool = True
    travel_time_minutes: Optional[int] = Field(None, ge=0, le=1440)
    travel_time_note: Optional[str] = None
    alternatives: List[str] = Field(default_factory=list)


class SmartTripDay(BaseModel):
    day_number: int = Field(..., ge=1, le=14)
    theme: str = Field(..., min_length=2, max_length=160)
    activities: List[SmartActivity] = Field(default_factory=list)
    notes: Optional[str] = None


class SmartBudgetLineItem(BaseModel):
    category: str
    estimated_amount: Decimal = Field(Decimal("0.00"), ge=0)
    confirmed_amount: Decimal = Field(Decimal("0.00"), ge=0)
    is_estimate: bool = True
    label: str = "AI Estimate"
    notes: Optional[str] = None


class SmartTripPlanResponse(BaseModel):
    plan_id: Optional[uuid.UUID] = None
    title: str
    destination: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: int = Field(..., ge=1, le=14)
    travelers_count: int = Field(..., ge=1)
    currency: str = "BDT"
    travel_style: str = "balanced"
    accommodation_preference: str = "mid-range"
    transportation_preference: str = "mixed"
    ai_generated: bool = True
    provider: str = "fallback-deterministic"
    is_estimate: bool = True
    suggested_destinations: List[str] = Field(default_factory=list)
    days: List[SmartTripDay] = Field(default_factory=list)
    budget_breakdown: List[SmartBudgetLineItem] = Field(default_factory=list)
    total_estimated_cost: Decimal = Field(Decimal("0.00"), ge=0)
    per_person_estimated_cost: Decimal = Field(Decimal("0.00"), ge=0)
    practical_tips: List[str] = Field(default_factory=list)
    data_availability_notes: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Saved Itinerary CRUD & Sharing Schemas
# ---------------------------------------------------------------------------

class SavedTripPlanCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    destination: str = Field(..., min_length=2, max_length=120)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: int = Field(3, ge=1, le=14)
    travelers_count: int = Field(2, ge=1, le=20)
    budget: Optional[Decimal] = Field(None, ge=0)
    currency: str = "BDT"
    travel_style: Optional[str] = None
    accommodation_preference: Optional[str] = None
    transportation_preference: Optional[str] = None
    interests: List[str] = Field(default_factory=list)
    itinerary_data: Dict[str, Any] = Field(default_factory=dict)
    summary: Optional[str] = None


class SavedTripPlanUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=2, max_length=200)
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: Optional[int] = Field(None, ge=1, le=14)
    travelers_count: Optional[int] = Field(None, ge=1, le=20)
    budget: Optional[Decimal] = Field(None, ge=0)
    travel_style: Optional[str] = None
    accommodation_preference: Optional[str] = None
    transportation_preference: Optional[str] = None
    interests: Optional[List[str]] = None
    itinerary_data: Optional[Dict[str, Any]] = None
    summary: Optional[str] = None


class SavedTripPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    destination: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: int
    travelers_count: int = 1
    budget: Optional[Decimal] = None
    currency: str = "BDT"
    travel_style: Optional[str] = None
    accommodation_preference: Optional[str] = None
    transportation_preference: Optional[str] = None
    interests: List[str] = Field(default_factory=list)
    itinerary_data: Dict[str, Any] = Field(default_factory=dict)
    summary: Optional[str] = None
    is_public: bool = False
    share_token: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PublicSharedTripPlanResponse(BaseModel):
    """Sanitized public view of a shared trip plan (no user_id or private PII)."""
    title: str
    destination: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    duration_days: int
    travelers_count: int
    budget: Optional[Decimal] = None
    currency: str
    travel_style: Optional[str] = None
    interests: List[str] = Field(default_factory=list)
    itinerary_data: Dict[str, Any] = Field(default_factory=dict)
    summary: Optional[str] = None
    share_token: str


class ShareTripPlanRequest(BaseModel):
    is_public: bool = True


# ---------------------------------------------------------------------------
# Budget Estimator Schemas
# ---------------------------------------------------------------------------

class BudgetEstimateRequest(BaseModel):
    travelers_count: int = Field(2, ge=1, le=50)
    currency: str = Field("BDT", min_length=3, max_length=6)
    target_currency: Optional[str] = Field(None, min_length=3, max_length=6)
    accommodation_estimate: Decimal = Field(Decimal("0.00"), ge=0)
    transportation_estimate: Decimal = Field(Decimal("0.00"), ge=0)
    food_estimate: Decimal = Field(Decimal("0.00"), ge=0)
    activity_estimate: Decimal = Field(Decimal("0.00"), ge=0)
    additional_expenses_estimate: Decimal = Field(Decimal("0.00"), ge=0)
    tour_package_id: Optional[uuid.UUID] = Field(
        None,
        description="Optional backend tour/itinerary ID to fetch authoritative backend package price",
    )


class BudgetEstimateResponse(BaseModel):
    currency: str
    travelers_count: int
    estimated_breakdown: Dict[str, Decimal]
    confirmed_breakdown: Dict[str, Decimal]
    total_estimated_cost: Decimal
    total_confirmed_cost: Decimal
    combined_projected_total: Decimal
    per_person_estimated_cost: Decimal
    per_person_confirmed_cost: Decimal
    per_person_combined_cost: Decimal
    labels: Dict[str, str]
    fx_conversion_available: bool = False
    fx_note: str


# ---------------------------------------------------------------------------
# Wishlist, Search History & Recommendations Schemas
# ---------------------------------------------------------------------------

class WishlistItemCreate(BaseModel):
    item_kind: Literal["destination", "tour", "itinerary"]
    item_id: str = Field(..., min_length=1, max_length=120)
    title: str = Field(..., min_length=1, max_length=200)
    subtitle: Optional[str] = Field(None, max_length=400)
    href: str = Field(..., min_length=1, max_length=300)
    image: Optional[str] = Field(None, max_length=500)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WishlistItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    item_kind: str
    item_id: str
    title: str
    subtitle: Optional[str] = None
    href: str
    image: Optional[str] = None
    metadata_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class SearchHistoryItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    search_type: str
    query: Optional[str] = None
    filters_json: Dict[str, Any] = Field(default_factory=dict)
    result_count: int
    created_at: datetime


class RecommendationItemResponse(BaseModel):
    destination: DestinationResponse
    score: int
    reasons: List[str] = Field(default_factory=list)


class RecommendationsResponse(BaseModel):
    personalized: bool
    basis: str
    items: List[RecommendationItemResponse] = Field(default_factory=list)
